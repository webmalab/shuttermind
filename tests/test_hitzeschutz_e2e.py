"""Hitzeschutz im simulierten Home Assistant (Sommertag, Berlin): Eingänge, Verzögerung, Entspannen."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

COVER = "cover.buero"
LUX, INNEN, AUSSEN = "sensor.lux", "sensor.innen", "sensor.aussen"
TZ = ZoneInfo("Europe/Berlin")


def _t(stunde, minute=0, sekunde=0):
    return datetime(2026, 6, 21, stunde, minute, sekunde, tzinfo=TZ)


def _einst(**kw):
    einst = {
        "position": 5, "innen_temp_entity": INNEN, "schwelle_innen": 22, "schwelle_aussen": 20,
        "verzoegerung_zu_min": 5, "verzoegerung_auf_min": 5, "startup_fenster_min": 0,
    }
    einst.update(kw)
    return einst


def _daten(einst=None):
    return {
        "name": "Büro OG", "cover": {"entity_id": COVER}, "standardposition": 100,
        "start_wartezeit_s": 0, "mindest_abstand_s": 0, "testbetrieb": False,
        "modi": [{
            "id": "hitze", "typ": "hitzeschutz", "name": "Hitzeschutz",
            "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
            "einstellungen": einst or _einst(),
        }],
    }


@pytest.fixture
async def start(hass, freezer):
    # Mittag im Juni in Berlin: klarer Himmel ca. 100000 lx, 80000 lx = ca. 80 % Klarheit (zufahren ab 65 %)
    async def _start(daten=None, lux="80000", innen="25", aussen="26", optionen=None):
        hass.config.time_zone = "Europe/Berlin"
        hass.config.latitude, hass.config.longitude = 52.52, 13.405
        freezer.move_to(_t(12))
        hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
        hass.states.async_set(LUX, lux)
        hass.states.async_set(INNEN, innen)
        hass.states.async_set(AUSSEN, aussen)
        eintrag = MockConfigEntry(
            domain=DOMAIN, title="Shuttermind", data={},
            options={
                "lux_entity": LUX, "aussentemperatur_entity": AUSSEN,
                "mindestabstand_global_s": 0, "stopp_probe_prozent": 0, **(optionen or {}),
            },
            subentries_data=[ConfigSubentryData(
                data=daten or _daten(), subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
                subentry_id="buero", unique_id="buero",
            )],
        )
        eintrag.add_to_hass(hass)
        assert await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()
        await _weiter(hass, freezer, _t(12))
        return eintrag

    return _start


async def _weiter(hass, freezer, bis):
    freezer.move_to(bis)
    async_fire_time_changed(hass, bis)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, bis + timedelta(seconds=2))
    await hass.async_block_till_done()


def _id(hass, plattform, schluessel):
    entity_id = er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"buero_{schluessel}")
    assert entity_id, f"{plattform}.{schluessel} fehlt"
    return entity_id


def _sensor(hass):
    return hass.states.get(_id(hass, "sensor", "hitzeschutz"))


async def test_zufaehrt_erst_nach_der_verzoegerung_auf_die_hitzeschutz_position(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    ereignisse = []
    hass.bus.async_listen(f"{DOMAIN}_heat_protection", lambda e: ereignisse.append(e.data))
    await start()
    assert _sensor(hass).state == "waiting_to_close" and setze == []
    await _weiter(hass, freezer, _t(12, 4))
    assert setze == []
    await _weiter(hass, freezer, _t(12, 5, 30))  # ohne weitere Zustandsänderung: nur Ablauf der Verzögerung
    assert [a.data["position"] for a in setze] == [5]
    assert _sensor(hass).state == "closed"
    assert attribute_intern(_sensor(hass).attributes)["protokoll"][0]["ereignis"] == "zugefahren"
    assert ereignisse and ereignisse[0]["state"] == "closed"
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "hitze"


async def test_sensor_zeigt_die_werte_der_entscheidung(hass, freezer, start):
    async_mock_service(hass, "cover", "set_cover_position")
    await start()
    a = attribute_intern(_sensor(hass).attributes)
    assert (a["lux"], a["innentemperatur"], a["aussentemperatur"]) == (80000, 25, 26)
    assert 50 < a["sonnenhoehe"] < 70  # Sommer-Mittag in Berlin
    assert 70 < a["klarheit"] < 95 and a["lux_klar"] > 80000  # klarer Himmel wäre heller als 80000 lx
    assert a["schwelle_zu_lux"] > a["schwelle_auf_lux"] and "bewoelkung" not in a and "regel" not in a


async def test_nur_mit_beiden_temperaturen(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await start(innen="20")  # Innen unter der Schwelle
    await _weiter(hass, freezer, _t(12, 30))
    assert setze == [] and _sensor(hass).state == "ready"
    hass.states.async_set(INNEN, "25")  # der Lux-Timer lief die ganze Zeit mit: sofort zugefahren
    await _weiter(hass, freezer, _t(12, 31))
    assert [a.data["position"] for a in setze] == [5]


async def test_entspannen_nach_verzoegerung_gibt_an_die_standardposition_zurueck(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await start()
    await _weiter(hass, freezer, _t(12, 5, 30))
    hass.states.async_set(COVER, "open", {"current_position": 5, "supported_features": 15})
    hass.states.async_set(LUX, "30000")  # ca. 30 % Klarheit: unter „entspannen unter“ (45 %)
    await _weiter(hass, freezer, _t(13))
    assert _sensor(hass).state == "relaxing_soon" and oeffnen == []
    await _weiter(hass, freezer, _t(13, 5, 30))
    assert _sensor(hass).state == "ready"
    assert len(oeffnen) == 1  # fährt nie von selbst auf – hier übernimmt die Standardposition 100 %
    assert len(setze) == 1


async def test_klarheit_statt_regeln_alte_regeln_und_bewoelkung_werden_ignoriert(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    einst = _einst(regeln=[{"zu_lux": 999999, "auf_lux": 1}], bewoelkung_entity="weather.gibts_nicht")
    await start(_daten(einst), optionen={"bewoelkung_entity": "weather.zuhause", "bewoelkung_max_alter_min": 5})
    await _weiter(hass, freezer, _t(12, 6))
    assert [a.data["position"] for a in setze] == [5]  # die alten Regeln (999999 lx) spielen keine Rolle mehr


async def test_zeitfenster_aktiv_von_haelt_den_hitzeschutz_bis_zur_uhrzeit_zurueck(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await start(_daten(_einst(aktiv_von={"art": "uhrzeit", "wert": "14:00"})))
    await _weiter(hass, freezer, _t(13, 30))
    assert _sensor(hass).state == "outside_hours" and setze == []
    await _weiter(hass, freezer, _t(14))
    assert _sensor(hass).state == "waiting_to_close"
    await _weiter(hass, freezer, _t(14, 6))
    assert [a.data["position"] for a in setze] == [5]


async def test_mindest_sonnenhoehe_morgens_gilt_vor_dem_sonnenhoechststand(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    # 12:00 Uhr (Sommerzeit) in Berlin: die Sonne steht noch im Südosten (vormittags), ca. 60 Grad hoch
    await start(_daten(_einst(min_hoehe_morgens=80, min_hoehe_abends=5)))
    await _weiter(hass, freezer, _t(12, 30))
    assert _sensor(hass).state == "sun_too_low" and "morgens" in attribute_intern(_sensor(hass).attributes)["grund"] and setze == []


async def test_nachts_wird_nicht_zugefahren(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await start()
    await _weiter(hass, freezer, _t(23, 30))
    assert _sensor(hass).state == "night"
    assert setze == [] or all(a.data["position"] == 5 for a in setze)
    assert not attribute_intern(_sensor(hass).attributes)["zugefahren"]


async def test_fehlende_lux_werte_tun_nichts(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await start(lux="unavailable")
    await _weiter(hass, freezer, _t(12, 30))
    assert setze == [] and _sensor(hass).state == "no_data"


async def test_eigene_wetterstation_des_rollladens_hat_vorrang(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    hass.states.async_set("sensor.lux_dach", "80000")
    await start(_daten(_einst(lux_entity="sensor.lux_dach")), lux="1000")  # zentrale Station: dunkel
    await _weiter(hass, freezer, _t(12, 6))
    assert [a.data["position"] for a in setze] == [5]


async def test_schalter_aus_und_reset_vergessen_den_zustand(hass, freezer, start):
    async_mock_service(hass, "cover", "set_cover_position")
    async_mock_service(hass, "cover", "open_cover")
    await start()
    await _weiter(hass, freezer, _t(12, 5, 30))
    assert _sensor(hass).state == "closed"
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    await _weiter(hass, freezer, _t(12, 6))
    assert attribute_intern(_sensor(hass).attributes)["protokoll"][0]["grund"] == "Reset" or _sensor(hass).state != "closed"
    # Lux ist weiter hoch: die Verzögerung beginnt neu
    assert _sensor(hass).state == "waiting_to_close"
    schalter = _id(hass, "switch", "modus_hitze")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(12, 20))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] != "hitze"


async def test_zustand_ueberlebt_neustart(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await start()
    await _weiter(hass, freezer, _t(12, 5, 30))
    hass.states.async_set(COVER, "open", {"current_position": 5, "supported_features": 15})
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _t(12, 10))
    assert _sensor(hass).state == "closed"
    assert len(setze) == 1  # nicht noch einmal gefahren


async def test_verschattung_durch_horizontprofil_verhindert_das_zufahren(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    geo = {"ausrichtung": 180, "neigung": 90, "verschattungen": [
        {"typ": "horizont", "name": "Nachbarhaus", "bereiche": [{"von": 120, "bis": 200, "hoehe": 80}]}]}
    await start(_daten(_einst(geometrie=geo)))
    await _weiter(hass, freezer, _t(12, 30))
    a = attribute_intern(_sensor(hass).attributes)
    assert _sensor(hass).state == "shaded" and a["verschattet"] is True
    assert a["verschatter"] == "Nachbarhaus" and a["einstrahlung"] is True and 100 < a["sonnenrichtung"] < 200
    assert setze == []


async def test_fenster_nach_norden_bekommt_im_sommer_mittag_keine_sonne(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await start(_daten(_einst(geometrie={"ausrichtung": 0, "neigung": 90})))
    await _weiter(hass, freezer, _t(12, 30))
    a = attribute_intern(_sensor(hass).attributes)
    assert _sensor(hass).state == "no_sun" and a["einstrahlung"] is False and a["einstrahlung_kosinus"] < 0.1
    assert setze == []


async def test_suedfenster_ohne_verschattung_faehrt_zu(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await start(_daten(_einst(geometrie={"ausrichtung": 180, "neigung": 90})))
    await _weiter(hass, freezer, _t(12, 6))
    assert [a.data["position"] for a in setze] == [5]
    assert attribute_intern(_sensor(hass).attributes)["einstrahlung"] is True and attribute_intern(_sensor(hass).attributes)["verschattet"] is False


async def test_nie_auffahren_laesst_den_tieferen_rollladen_stehen(hass, freezer, start):
    dienste = [async_mock_service(hass, "cover", d) for d in ("set_cover_position", "open_cover", "close_cover")]
    await start(_daten(_einst(position=30, nie_auffahren=True)))
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, _t(12, 5, 30))
    assert _sensor(hass).state == "closed"
    assert dienste == [[], [], []]


async def test_zentraler_sensor_faktor_gilt_und_alte_vorgaben_werden_umgestellt(hass, freezer, start):
    eintrag = await start(_daten(_einst(sensor_faktor=100)), optionen={"hitze_sensor_faktor": 200})
    assert eintrag.minor_version == 2
    gespeichert = eintrag.subentries["buero"].data["modi"][0]["einstellungen"]
    assert "sensor_faktor" not in gespeichert
    koordinator = eintrag.runtime_data["buero"]
    assert koordinator._hitze_einstellungen(koordinator.rollladen.modi[0]).sensor_faktor == 200


async def test_nie_auffahren_rechnet_bei_invertiertem_antrieb_richtig(hass, freezer, start):
    dienste = [async_mock_service(hass, "cover", d) for d in ("set_cover_position", "open_cover", "close_cover")]
    daten = _daten(_einst(position=30, nie_auffahren=True))
    daten["cover"]["invertiert"] = True
    await start(daten)
    hass.states.async_set(COVER, "open", {"current_position": 98, "supported_features": 15})  # logisch 2 %
    await _weiter(hass, freezer, _t(12, 5, 30))
    assert _sensor(hass).state == "closed"
    assert dienste[0] == []  # keine Fahrt auf die Hitzeschutz-Position (roh 70)


async def test_nie_auffahren_beendet_die_pause_naechste_fahrt_nicht(hass, freezer, start):
    async_mock_service(hass, "cover", "set_cover_position")
    daten = _daten(_einst(position=30, nie_auffahren=True))
    daten["modi"].insert(0, {
        "id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"ende_art": "naechste_fahrt", "ende_ereignisse": [], "max_stunden": 12},
    })
    eintrag = await start(daten)
    hass.states.async_set(COVER, "open", {"current_position": 2, "supported_features": 15})
    await _weiter(hass, freezer, _t(12, 5, 30))
    await _weiter(hass, freezer, _t(12, 30))
    koordinator = eintrag.runtime_data["buero"]
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})  # von Hand
    await _weiter(hass, freezer, _t(12, 40))
    await _weiter(hass, freezer, _t(12, 50))
    assert koordinator.manuell_bis is not None


async def test_begrenzung_rechnet_bei_invertiertem_antrieb_richtig(hass, freezer, start):
    dienste = [async_mock_service(hass, "cover", d) for d in ("set_cover_position", "open_cover", "close_cover")]
    daten = _daten()
    daten["cover"]["invertiert"] = True
    daten["standardposition"] = 100
    daten["modi"] = [{
        "id": "katze", "typ": "begrenzer", "name": "Katze",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"art": "grenzen", "max_position": 60},
    }]
    await start(daten)
    await _weiter(hass, freezer, _t(12, 5))
    # logisch 60 % = beim invertierten Antrieb 40 %
    assert [a.data["position"] for a in dienste[0]][-1] == 40


async def test_aussetzen_nur_wenn_er_wirkt_und_zuruecknehmbar(hass, freezer, start):
    setze = async_mock_service(hass, "cover", "set_cover_position")
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await start()
    schalter = _id(hass, "switch", "hitze_aussetzen")
    assert hass.states.get(schalter).state == "unavailable"  # wartet noch, bewirkt also nichts
    await _weiter(hass, freezer, _t(12, 5, 30))
    assert hass.states.get(schalter).state == "off"
    hass.states.async_set(COVER, "open", {"current_position": 5, "supported_features": 15})
    await _weiter(hass, freezer, _t(12, 10))
    await hass.services.async_call("switch", "turn_on", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(12, 11))
    assert len(oeffnen) == 1 and hass.states.get(schalter).state == "on"
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(12, 20))
    assert [a.data["position"] for a in setze] == [5, 5]  # beschattet sofort wieder
