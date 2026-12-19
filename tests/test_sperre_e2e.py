"""Sperre (Grenze/Sperre-Art): Alarm, Wetterschutz, Fenster, Nachversuche, Handbedienung."""
from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.arbiter import ModusMeldung
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from . import test_alarm, test_betrieb, test_hitzeschutz_e2e, test_wetterschutz
from .test_manuell import COVER, _id, _weiter, beobachte

hitze_start = test_hitzeschutz_e2e.start


def _sperre(**einstellungen):
    return {
        "id": "sperre", "typ": "begrenzer", "name": "Frost",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"art": "sperre", **einstellungen},
    }


def _status(hass):
    return attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)


async def test_alarm_faehrt_trotz_sperre(hass, freezer):
    oeffnen = beobachte(hass, "open_cover")
    schliessen = beobachte(hass, "close_cover")
    alarme = [{"id": "rauch", "name": "Rauch", "entity_id": "binary_sensor.rauch", "position": 100}]
    daten = test_alarm._daten()
    daten["modi"] = [*daten["modi"], _sperre()]
    await test_alarm._start(hass, freezer, alarme, {"modi": daten["modi"]})
    await _weiter(hass, freezer, test_alarm.JETZT + timedelta(seconds=5))
    assert schliessen == []  # abends zu: gesperrt
    test_alarm._meldung(hass, "closed", 0)
    hass.states.async_set("binary_sensor.rauch", "on")
    await _weiter(hass, freezer, test_alarm.JETZT + timedelta(seconds=10))
    assert len(oeffnen) == 1 and _status(hass)["sperre_blockiert"] is None


async def _sturm(hass, freezer, monkeypatch, **sperre):
    original = test_wetterschutz._daten

    def mit_sperre():
        d = original()
        d["modi"] = [*d["modi"], _sperre(**sperre)]
        return d

    monkeypatch.setattr(test_wetterschutz, "_daten", mit_sperre)
    schliessen = beobachte(hass, "close_cover")
    await test_wetterschutz._start(
        hass, freezer, {"ausloeser": [{"art": "sturm", "aktiv": True, "position": 0, "freigeben_nach_min": 5}]})
    hass.states.async_set("sensor.boeen", "75")
    await _weiter(hass, freezer, test_wetterschutz.JETZT + timedelta(seconds=20))
    assert _status(hass)["gewinner"] == "wetter"
    return schliessen


async def test_wetterschutz_ist_standardmaessig_gesperrt(hass, freezer, monkeypatch):
    assert await _sturm(hass, freezer, monkeypatch) == []
    assert _status(hass)["sperre_blockiert"] == "Gesperrt durch Frost (keine Fahrt)"


async def test_wetterschutz_darf_fahren_wenn_erlaubt(hass, freezer, monkeypatch):
    assert len(await _sturm(hass, freezer, monkeypatch, sperr_wetter=True)) == 1


async def test_offenes_fenster_faehrt_nicht_trotz_sperre(hass, freezer):
    daten = test_betrieb._daten()
    daten["modi"].append(_sperre())
    await test_betrieb._einrichten(hass, freezer, daten)
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await test_betrieb._testbetrieb_aus(hass)
    hass.states.async_set(test_betrieb.KONTAKT, "on")
    await test_betrieb._weiter(hass, freezer)
    assert oeffnen == [] and _status(hass)["sperre_blockiert"]


async def test_nachversuch_entfaellt_bei_sperre_und_ziel_wird_spaeter_nachgeholt(hass, freezer):
    sperre = _sperre(bedingung={"verknuepfung": "und", "konditionen": [
        {"id": "f", "entity_id": "binary_sensor.frost", "art": "binaer", "erwartet": "on"}]})
    daten = test_betrieb._daten()
    daten["modi"].append(sperre)
    hass.states.async_set("binary_sensor.frost", "off")
    await test_betrieb._einrichten(
        hass, freezer, daten, options={"verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2, "mindestabstand_global_s": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    fehler = []
    hass.bus.async_listen(f"{DOMAIN}_cover_failed", fehler.append)
    await test_betrieb._testbetrieb_aus(hass)
    hass.states.async_set(test_betrieb.KONTAKT, "on")
    await test_betrieb._weiter(hass, freezer)
    assert len(oeffnen) == 1  # Cover bleibt bei 60 % stehen
    hass.states.async_set("binary_sensor.frost", "on")
    await test_betrieb._weiter(hass, freezer, 1)
    await test_betrieb._weiter(hass, freezer, 11)
    await test_betrieb._weiter(hass, freezer, 11)
    assert len(oeffnen) == 1 and fehler == []
    hass.states.async_set("binary_sensor.frost", "off")
    await test_betrieb._weiter(hass, freezer)
    assert len(oeffnen) == 2
    assert attribute_intern(hass.states.get(COVER).attributes)["current_position"] == 60


# --- Richtung, Antriebsarten, Betriebszustaende -----------------------------------------------------------


async def _fahrt(hass, freezer, richtung, *, standard, position=None, nur_auf_zu=False, invertiert=False, **extra):
    """Ein Rollladen mit Sperre, der beim Scharfschalten auf die Standardposition fahren will."""
    daten = test_betrieb._daten(standardposition=standard, **extra)
    daten["cover"] = {**daten["cover"], "position": "nein" if nur_auf_zu else "ja", "invertiert": invertiert}
    daten["modi"] = [_sperre(sperr_richtung=richtung)]
    await test_betrieb._einrichten(hass, freezer, daten, position=position if position is not None else 60)
    if position is None:
        hass.states.async_set(COVER, "open", {"supported_features": 15})
    befehle = [async_mock_service(hass, "cover", d) for d in ("open_cover", "close_cover", "set_cover_position")]
    await test_betrieb._testbetrieb_aus(hass)
    await test_betrieb._weiter(hass, freezer)
    return [len(b) for b in befehle]


@pytest.mark.parametrize(("richtung", "standard", "position", "invertiert", "faehrt"), [
    ("auf", 60, 70, False, False),  # open = Auffahren, obwohl das Ziel unter der gemeldeten Position liegt
    ("zu", 60, 70, False, True),
    ("auf", 40, 30, False, True),  # close = Zufahren, obwohl das Ziel ueber der gemeldeten Position liegt
    ("zu", 40, 30, False, False),
    ("auf", 50, 20, True, True),  # invertiert, Ziel 50: open am Antrieb ist logisch Zufahren
    ("zu", 50, 20, True, False),
    ("auf", 50, None, True, True),
    ("zu", 50, None, True, False),
])
async def test_antrieb_nur_auf_zu_richtung_nach_befehl(hass, freezer, richtung, standard, position, invertiert, faehrt):
    befehle = await _fahrt(
        hass, freezer, richtung, standard=standard, position=position, nur_auf_zu=True, invertiert=invertiert)
    assert (sum(befehle) == 1) is faehrt


@pytest.mark.parametrize(("richtung", "faehrt"), [("auf", False), ("zu", True)])
async def test_invertierter_antrieb_mit_position(hass, freezer, richtung, faehrt):
    # roh 70 = logisch 30, Ziel logisch 60: das ist Auffahren
    befehle = await _fahrt(hass, freezer, richtung, standard=60, position=70, invertiert=True)
    assert (sum(befehle) == 0) is not faehrt


@pytest.mark.parametrize("richtung", ["auf", "zu"])
async def test_unbekannte_position_sperrt_jede_richtung(hass, freezer, richtung):
    assert await _fahrt(hass, freezer, richtung, standard=60) == [0, 0, 0]


async def test_sperre_gilt_auch_bei_automatik_aus_und_im_testwerkzeug(hass, freezer):
    daten = test_betrieb._daten()
    daten["modi"].append(_sperre())
    eintrag = await test_betrieb._einrichten(hass, freezer, daten)
    befehle = async_mock_service(hass, "cover", "open_cover")
    await test_betrieb._testbetrieb_aus(hass)
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True)
    hass.states.async_set(test_betrieb.KONTAKT, "on")
    await test_betrieb._weiter(hass, freezer)
    assert befehle == [] and _status(hass)["sperren"]
    await eintrag.runtime_data["buero"].async_test_modus("offen100")
    await test_betrieb._weiter(hass, freezer)
    assert befehle == [] and _status(hass)["sperre_blockiert"]


async def test_handbedienung_geht_trotz_sperre(hass, freezer):
    daten = test_betrieb._daten()
    daten["modi"].append(_sperre())
    eintrag = await test_betrieb._einrichten(hass, freezer, daten)
    befehle = async_mock_service(hass, "cover", "open_cover")
    await eintrag.runtime_data["buero"].async_bediene("open_cover")
    await test_betrieb._weiter(hass, freezer)
    assert len(befehle) == 1


async def test_korrektur_nach_neustart_faehrt_nicht_trotz_sperre(hass, freezer):
    daten = test_betrieb._daten()
    daten["modi"].append(_sperre())
    eintrag = await test_betrieb._einrichten(hass, freezer, daten, position=10)
    befehle = [async_mock_service(hass, "cover", d) for d in ("open_cover", "set_cover_position")]
    await test_betrieb._testbetrieb_aus(hass)
    koordinator = eintrag.runtime_data["buero"]
    koordinator.letztes_ziel, koordinator._korrektur_offen = 60, True
    koordinator.anfordern()
    await test_betrieb._weiter(hass, freezer)
    assert befehle == [[], []] and koordinator.letztes_ziel is None


@pytest.mark.parametrize("was", ["sperr_entity", "hauptschalter"])
@pytest.mark.parametrize("frost", [False, True])
async def test_nachversuche_beachten_sperr_entity_und_hauptschalter(hass, freezer, was, frost):
    hass.states.async_set("sensor.aussen", "-2" if frost else "10")
    daten = test_betrieb._daten(sperr_entity="input_boolean.putzen")
    eintrag = await test_betrieb._einrichten(hass, freezer, daten, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2, "mindestabstand_global_s": 0,
        "aussentemperatur_entity": "sensor.aussen", "frost_pause_min": 30, "frost_versuche": 2})
    befehle = async_mock_service(hass, "cover", "open_cover")
    await test_betrieb._testbetrieb_aus(hass)
    hass.states.async_set(test_betrieb.KONTAKT, "on")
    await test_betrieb._weiter(hass, freezer)
    if frost:  # erst der schnelle Nachversuch, danach wartet der verzoegerte Frost-Versuch
        await test_betrieb._weiter(hass, freezer, 11)
        await test_betrieb._weiter(hass, freezer, 11)
    vorher = len(befehle)
    schalter = test_betrieb._zentrale_id(hass, "hauptschalter", eintrag)
    if was == "sperr_entity":
        hass.states.async_set("input_boolean.putzen", "on")
    else:
        await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await test_betrieb._weiter(hass, freezer, 11)
    await test_betrieb._weiter(hass, freezer, 31 * 60)
    assert len(befehle) == vorher
    if was == "sperr_entity":
        hass.states.async_set("input_boolean.putzen", "off")
    else:
        await hass.services.async_call("switch", "turn_on", {"entity_id": schalter}, blocking=True)
    await test_betrieb._weiter(hass, freezer)
    assert len(befehle) == vorher + 1  # nachgeholt


async def test_keine_falsche_ankuendigung_bei_nie_auffahren(hass, freezer, hitze_start):
    hz = test_hitzeschutz_e2e
    async_mock_service(hass, "cover", "set_cover_position")
    daten = hz._daten(hz._einst(position=30, nie_auffahren=True))
    daten["modi"].insert(0, {
        "id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"ende_art": "naechste_fahrt", "ende_ereignisse": [], "max_stunden": 12},
    })
    eintrag = await hitze_start(daten)

    def stelle(position):
        hass.states.async_set(hz.COVER, "open", {"current_position": position, "supported_features": 15})

    stelle(2)
    await hz._weiter(hass, freezer, hz._t(12, 5, 30))
    await hz._weiter(hass, freezer, hz._t(12, 30))
    koordinator = eintrag.runtime_data["buero"]
    stelle(60)
    await hz._weiter(hass, freezer, hz._t(12, 40))
    stelle(10)
    for minute in (45, 52):  # krumme Zeit wie im Betrieb: sonst faellt die falsche Fahrt zufaellig heraus
        await hz._weiter(hass, freezer, hz._t(12, minute) + timedelta(microseconds=900000))
        assert koordinator.manuell_bis is not None
        assert koordinator.geplante_fahrt is None, koordinator.naechste_aenderung_text


async def test_alarm_nachversuch_auch_bei_hauptschalter_aus(hass, freezer):
    hass.states.async_set("binary_sensor.rauch", "off")
    eintrag = await test_betrieb._einrichten(hass, freezer, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2, "mindestabstand_global_s": 0,
        "alarme": [{"id": "rauch", "name": "Rauch", "entity_id": "binary_sensor.rauch", "position": 100}]})
    befehle = async_mock_service(hass, "cover", "open_cover")
    await test_betrieb._testbetrieb_aus(hass)
    schalter = test_betrieb._zentrale_id(hass, "hauptschalter", eintrag)
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    hass.states.async_set("binary_sensor.rauch", "on")
    await test_betrieb._weiter(hass, freezer)
    assert len(befehle) == 1
    await test_betrieb._weiter(hass, freezer, 11)  # Ziel nicht erreicht
    assert len(befehle) == 2 and eintrag.runtime_data["buero"].letztes_ziel == 100


async def test_ankuendigung_nennt_gehaltene_position(hass, freezer, hitze_start):
    hz = test_hitzeschutz_e2e
    daten = hz._daten(hz._einst(position=30, nie_auffahren=True))
    eintrag = await hitze_start(daten)
    koordinator = eintrag.runtime_data["buero"]
    modus = koordinator._hitze_modi()[0]
    jetzt = dt_util.now()
    koordinator.manuell_bis = jetzt + timedelta(hours=1)
    koordinator._pause_merk = {}
    gehalten = ModusMeldung(
        modus_id=modus.id, name=modus.name, aktiv=True, position=10,
        automatik_gesteuert=modus.automatik_gesteuert, fenster_verhalten=modus.fenster_verhalten)
    fahrt = koordinator._suche_geplante_fahrt(jetzt, [gehalten], "geschlossen")
    assert fahrt is not None and fahrt[2] == 10  # nicht die eingestellten 30


async def test_sensor_wird_nach_eigener_fahrt_ignoriert(hass, freezer):
    bedingung = {"verknuepfung": "und", "konditionen": [
        {"id": "f", "entity_id": "binary_sensor.frost", "art": "binaer", "erwartet": "on"}]}
    daten = test_betrieb._daten()
    daten["modi"].append(_sperre(bedingung=bedingung, ignorieren_s=30))
    hass.states.async_set("binary_sensor.frost", "off")
    await test_betrieb._einrichten(hass, freezer, daten, options={"mindestabstand_global_s": 0})
    k = next(iter(next(iter(hass.data[DOMAIN].values())).koordinatoren.values()))
    await k.async_berechne()
    k._markiere_eigene_fahrt(0)
    hass.states.async_set("binary_sensor.frost", "on")  # von der Fahrt selbst ausgelöst
    await k.async_berechne()
    assert not k.entscheidung.sperren
    freezer.tick(timedelta(seconds=120))
    await k.async_berechne()
    assert k.entscheidung.sperren
