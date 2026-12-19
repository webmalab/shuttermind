"""Manueller Modus: Pause nach Handbedienung, Raum-Cover, Knopf, Sensor."""
import itertools
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import CoreState
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.manuell import (
    ManuellEinstellungen,
    Spielschutz,
    Wandschalter,
    berechne_pause_ende,
    ist_zwischenereignis,
    wandschalter_art,
    wandschalter_ausgeloest,
    zerlege_aktion,
)
from custom_components.shuttermind.logic.modell import Rollladen
from custom_components.shuttermind.logic.sonne import ereignis_zeiten

COVER = "cover.buero"
TZ = ZoneInfo("Europe/Berlin")
BREITE, LAENGE = 52.52, 13.405  # Berlin


def beobachte(hass, dienst: str) -> list:
    aufrufe: list = []

    def _bei(ereignis):
        d = ereignis.data
        daten = d.get("service_data", {})
        if d.get("domain") == "cover" and d.get("service") == dienst and daten.get("entity_id") == COVER:
            aufrufe.append(type("Aufruf", (), {"data": daten})())

    hass.bus.async_listen("call_service", _bei)
    return aufrufe


def _ereignisse(tag):
    return ereignis_zeiten(tag, BREITE, LAENGE, TZ)


# --- reine Logik -------------------------------------------------------------------------


def test_pause_endet_beim_naechsten_sonnenereignis():
    jetzt = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)
    bis, grund = berechne_pause_ende(ManuellEinstellungen(), jetzt, _ereignisse, TZ)
    assert grund == "Sonnenuntergang Ende"
    assert datetime(2026, 11, 27, 15, 55, tzinfo=TZ) < bis < datetime(2026, 11, 27, 16, 10, tzinfo=TZ)


def test_pause_hoechstens_nach_x_stunden():
    jetzt = datetime(2026, 11, 27, 17, 30, tzinfo=TZ)
    einst = ManuellEinstellungen(ende_ereignisse=["sunriseStart", "sunsetEnd"], max_stunden=2)
    bis, grund = berechne_pause_ende(einst, jetzt, _ereignisse, TZ)
    assert bis == jetzt + timedelta(hours=2)
    assert grund == "nach 2 Stunden"


def test_pause_ohne_ereignisse_nur_stunden():
    jetzt = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)
    bis, grund = berechne_pause_ende(ManuellEinstellungen(ende_ereignisse=[]), jetzt, _ereignisse, TZ)
    assert bis == jetzt + timedelta(hours=12)
    assert grund == "nach 12 Stunden"


def test_einstellungen_werden_geprueft():
    assert ManuellEinstellungen().pruefe() == []
    assert ManuellEinstellungen(ende_ereignisse=["gibtsnicht"]).pruefe()
    assert ManuellEinstellungen(max_stunden=0).pruefe()
    rollladen = {
        "name": "X", "cover": {"entity_id": COVER},
        "modi": [{"id": "manuell", "typ": "manuell", "name": "Manuell",
                  "einstellungen": {"ende_ereignisse": ["gibtsnicht"]}}],
    }
    assert any("unbekanntes Sonnenereignis" in f for f in Rollladen.aus_dict(rollladen).pruefe())


# --- Ende-zu-Ende ---------------------------------------------------------------------------


def _daten(
    ende=None, max_stunden=12, ende_bei_automatik=True, invertiert=False, wandschalter=None,
    abstand=None, spielschutz=None,
) -> dict:
    einst = {"max_stunden": max_stunden, "ende_bei_automatik": ende_bei_automatik}
    if spielschutz is not None:
        einst["spielschutz"] = spielschutz
    if wandschalter is not None:
        einst["wandschalter"] = wandschalter
    if ende is not None:
        einst["ende_ereignisse"] = ende
    return {
        "name": "Büro OG",
        "cover": {"entity_id": COVER, "invertiert": invertiert},
        "standardposition": 100,
        "start_wartezeit_s": 0,
        "mindest_abstand_s": 0,
        "testbetrieb": False,
        "modi": [
            {"id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
             "mindest_abstand_s": abstand,
             "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
             "einstellungen": einst},
            {
                "id": "zeit", "typ": "zeit", "name": "Zeit",
                "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
                "einstellungen": {
                    "jahreszeit_modus": "winter",
                    "plaene": {"winter": {
                        "aktiv": True,
                        "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "20:00"}, "position": 0},
                        "auffahren": {"aktiv": False, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}},
                    }},
                },
            },
        ],
    }


@pytest.fixture
async def start(hass, freezer):
    async def _start(daten):
        hass.config.time_zone = "Europe/Berlin"
        hass.config.latitude, hass.config.longitude = BREITE, LAENGE
        freezer.move_to(datetime(2026, 11, 27, 14, 0, tzinfo=TZ))
        hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
        eintrag = MockConfigEntry(
            domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0, "stopp_probe_prozent": 0},
            subentries_data=[ConfigSubentryData(
                data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
                subentry_id="buero", unique_id="buero",
            )],
        )
        eintrag.add_to_hass(hass)
        assert await hass.config_entries.async_setup(eintrag.entry_id)
        await hass.async_block_till_done()
        await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, tzinfo=TZ))
        return eintrag

    return _start


async def _weiter(hass, freezer, bis: datetime) -> None:
    freezer.move_to(bis)
    async_fire_time_changed(hass, bis)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, bis + timedelta(seconds=2))
    await hass.async_block_till_done()


def _id(hass, plattform, schluessel):
    entity_id = er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"buero_{schluessel}")
    assert entity_id, f"{plattform}.{schluessel} fehlt"
    return entity_id


async def test_entitaeten_nur_mit_manuellem_modus(hass, start):
    await start(_daten())
    assert _id(hass, "cover", "raum_cover")
    assert _id(hass, "button", "pause_beenden")
    assert _id(hass, "sensor", "manuell_bis")
    assert hass.states.get(_id(hass, "cover", "raum_cover")).state == "open"


async def test_handbedienung_am_echten_cover_pausiert_die_automatik(hass, freezer, start):
    await start(_daten(ende=[], max_stunden=12))
    schliessen = beobachte(hass, "close_cover")
    # Wandschalter: Rollladen fährt von Hand auf 60 %
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 30, tzinfo=TZ))
    sensor = hass.states.get(_id(hass, "sensor", "manuell_bis"))
    assert sensor.state != "unknown"
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "manuell"
    # 20:00: Zeit würde zufahren, die Pause (12 h) hält die Automatik zurück
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert schliessen == []
    # Pause vorbei (nach 12 h = 02:30): Zeit-Modus (zu seit 20:00) übernimmt wieder
    await _weiter(hass, freezer, datetime(2026, 11, 28, 2, 45, tzinfo=TZ))
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert len(schliessen) == 1, (status.state, dict(attribute_intern(status.attributes)))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


async def test_eigene_automatik_fahrt_zaehlt_nicht_als_manuell(hass, freezer, start):
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    # das echte Cover meldet die Fahrt zurück – das ist keine Handbedienung
    hass.states.async_set(COVER, "closing", {"current_position": 50, "supported_features": 15})
    await hass.async_block_till_done()
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 2, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


async def test_lange_fahrt_ohne_positionsmeldung_zaehlt_nicht_als_manuell(hass, freezer, start):
    """Das Cover meldet „fährt“, aber die Position erst am Ende – und die Fahrt dauert länger als
    das Zeitfenster der eigenen Fahrt. Der Positionssprung am Ende ist keine Handbedienung."""
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    hass.states.async_set(COVER, "closing", {"current_position": 100, "supported_features": 15})
    await hass.async_block_till_done()
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 4, tzinfo=TZ))  # 3 Min. unterwegs, ohne Zwischenstand
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] != "manuell"


async def test_cover_meldet_erst_das_ziel_und_dann_die_fahrt_zaehlt_nicht_als_manuell(hass, freezer, start):
    """„Zu, 0 %“ kommt sofort, danach „schliesst, 100 %“ und am Ende
    wieder „zu, 0 %“. Alles gehoert zu unserer Fahrt."""
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await hass.async_block_till_done()
    hass.states.async_set(COVER, "closing", {"current_position": 100, "supported_features": 15})
    await hass.async_block_till_done()
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, 27, tzinfo=TZ))
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 2, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


async def test_bedienung_von_hand_nach_einer_eigenen_langen_fahrt_wird_weiter_erkannt(hass, freezer, start):
    await start(_daten())
    beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    hass.states.async_set(COVER, "closing", {"current_position": 100, "supported_features": 15})
    await hass.async_block_till_done()
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 4, tzinfo=TZ))
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    # später bedient jemand von Hand: das zählt wieder
    hass.states.async_set(COVER, "open", {"current_position": 40, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


async def test_raum_cover_bedienung_pausiert_und_faehrt_das_echte_cover(hass, freezer, start):
    await start(_daten(ende=[]))
    setze = beobachte(hass, "set_cover_position")
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 40}, blocking=True)
    await hass.async_block_till_done()
    assert [(a.data["entity_id"], a.data["position"]) for a in setze] == [(COVER, 40)]
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


async def test_raum_cover_fahrt_auch_im_testbetrieb(hass, freezer, start):
    await start(_daten())
    oeffnen = beobachte(hass, "open_cover")
    schliessen = beobachte(hass, "close_cover")
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "close_cover", {"entity_id": raum}, blocking=True)
    await hass.async_block_till_done()
    assert len(schliessen) == 1 and oeffnen == []


async def test_invertiertes_cover_wird_im_raum_cover_gespiegelt(hass, freezer, start):
    await start(_daten(invertiert=True))
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(COVER, "open", {"current_position": 30, "supported_features": 15})
    await hass.async_block_till_done()
    raum = _id(hass, "cover", "raum_cover")
    assert attribute_intern(hass.states.get(raum).attributes)["current_position"] == 70  # Rollladen-Sicht
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 80}, blocking=True)
    await hass.async_block_till_done()
    assert setze[-1].data["position"] == 20
    await hass.services.async_call("cover", "open_cover", {"entity_id": raum}, blocking=True)
    await hass.async_block_till_done()
    assert len(schliessen) == 1  # „auf“ beim invertierten Cover = close_cover


async def test_knopf_beendet_die_pause(hass, freezer, start):
    await start(_daten(ende=[]))
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert schliessen == []
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "pause_beenden")}, blocking=True)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 35, tzinfo=TZ))
    assert len(schliessen) == 1
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


@pytest.mark.parametrize(("ende_bei_automatik", "pause_bleibt"), [(True, False), (False, True)])
async def test_automatik_wechsel_beendet_pause_je_nach_einstellung(
    hass, freezer, start, ende_bei_automatik, pause_bleibt
):
    await start(_daten(ende=[], ende_bei_automatik=ende_bei_automatik))
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 30, tzinfo=TZ))
    automatik = _id(hass, "switch", "automatik")
    await hass.services.async_call("switch", "turn_off", {"entity_id": automatik}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": automatik}, blocking=True)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 40, tzinfo=TZ))
    laeuft = hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"
    assert laeuft is pause_bleibt


# --- Wandschalter ---------------------------------------------------------------------------


def test_wandschalter_art_wird_aus_der_domain_erkannt():
    assert wandschalter_art("event.flur") == "ereignis"
    assert wandschalter_art("button.flur") == "ereignis"
    assert wandschalter_art("switch.flur") == "ein"
    assert wandschalter_art("binary_sensor.flur") == "ein"
    assert wandschalter_art("light.flur") is None


@pytest.mark.parametrize(
    ("entity", "alt", "neu", "erwartet"),
    [
        ("event.s", "2026-11-27T14:00:00.000+00:00", "2026-11-27T14:01:00.000+00:00", True),
        ("event.s", "unknown", "2026-11-27T14:01:00.000+00:00", True),  # erste Betätigung überhaupt
        ("event.s", "unavailable", "2026-11-27T14:01:00.000+00:00", False),  # Entität kam gerade wieder
        ("event.s", "2026-11-27T14:00:00.000+00:00", "unavailable", False),
        ("button.s", "2026-11-27T14:00:00.000+00:00", "2026-11-27T14:05:00.000+00:00", True),
        ("switch.s", "off", "on", True),
        ("switch.s", "on", "off", False),  # Loslassen zählt nicht
        ("binary_sensor.s", "off", "on", True),
        ("binary_sensor.s", "unavailable", "on", False),
        ("light.s", "off", "on", False),
    ],
)
def test_wandschalter_ausloesen(entity, alt, neu, erwartet):
    assert wandschalter_ausgeloest(entity, alt, neu) is erwartet


def test_wandschalter_pruefung():
    assert Wandschalter("a", "A", "event.a", "event.b").pruefe(1) == []
    assert Wandschalter("a", "A", "event.a", None).pruefe(1) == []
    assert any("mindestens eine" in f for f in Wandschalter("a", "A").pruefe(1))
    assert any("nicht unterstützt" in f for f in Wandschalter("a", "A", "light.a").pruefe(1))
    assert any("keine gültige Entität" in f for f in Wandschalter("a", "A", "kaputt").pruefe(1))
    doppelt = ManuellEinstellungen(wandschalter=[Wandschalter("a", "A", "event.a"), Wandschalter("a", "B", "event.b")])
    assert any("mehrfach" in f for f in doppelt.pruefe())


WAND = [{"id": "flur", "name": "Schalter Flur", "auf_entity": "event.flur_auf", "zu_entity": "binary_sensor.flur_zu"}]


async def test_wandschalter_ereignis_pausiert_die_automatik(hass, freezer, start):
    schliessen = beobachte(hass, "close_cover")
    ausgeloest = []
    hass.bus.async_listen(f"{DOMAIN}_manual_override", lambda e: ausgeloest.append(e.data))
    hass.states.async_set("event.flur_auf", "unknown")
    hass.states.async_set("binary_sensor.flur_zu", "off")
    await start(_daten(ende=[], wandschalter=WAND))
    # Auf-Taste gedrückt: Cover meldet nichts (z. B. Antrieb ohne Rückmeldung), nur das Ereignis kommt an
    hass.states.async_set("event.flur_auf", "2026-11-27T14:10:00.000+00:00")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 15, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"
    assert ausgeloest and ausgeloest[0]["source"] == "wall_switch"
    assert ausgeloest[0]["wall_switch"] == "Schalter Flur" and ausgeloest[0]["direction"] == "up"
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert schliessen == []


async def test_wandschalter_zu_taste_als_binaersensor(hass, freezer, start):
    hass.states.async_set("event.flur_auf", "unknown")
    hass.states.async_set("binary_sensor.flur_zu", "off")
    await start(_daten(ende=[], wandschalter=WAND))
    hass.states.async_set("binary_sensor.flur_zu", "on")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


async def test_wandschalter_ignoriert_loslassen_und_fremde_entitaeten(hass, freezer, start):
    hass.states.async_set("binary_sensor.flur_zu", "on")
    hass.states.async_set("event.flur_auf", "unknown")
    hass.states.async_set("event.anderer", "unknown")
    await start(_daten(ende=[], wandschalter=WAND))
    hass.states.async_set("binary_sensor.flur_zu", "off")  # Loslassen
    hass.states.async_set("event.anderer", "2026-11-27T14:10:00.000+00:00")  # nicht konfiguriert
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 15, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


async def test_wandschalter_wirkt_auch_waehrend_eigener_fahrt(hass, freezer, start):
    """Eine Taste ist eindeutig von Hand – auch direkt nach einem Automatik-Befehl."""
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set("event.flur_auf", "unknown")
    hass.states.async_set("binary_sensor.flur_zu", "off")
    await start(_daten(wandschalter=WAND))
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    hass.states.async_set("event.flur_auf", "2026-11-27T20:01:30.000+00:00")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 2, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


# --- Wandtaster steuern den Rollladen -------------------------------------------------------

TASTER = [{"id": "flur", "name": "Flur", "auf_entity": "event.auf", "zu_entity": "event.zu"}]
HM_TYPEN = ["press_short", "press_long", "press_long_start", "press_cont", "press_long_release"]


_DRUECKE = itertools.count(1)


def _druck(hass, taste, art="press_short"):
    hass.states.async_set(
        f"event.{taste}", f"2026-11-27T14:00:00.{next(_DRUECKE):03d}+00:00", {"event_type": art, "event_types": HM_TYPEN}
    )


async def _taster(hass, start, daten=None, position=100):
    hass.states.async_set("event.auf", "unknown")
    hass.states.async_set("event.zu", "unknown")
    aufrufe = {d: beobachte(hass, f"{d}_cover") for d in ("open", "close", "stop", "set_cover_position")
               if d != "set_cover_position"}
    aufrufe["position"] = beobachte(hass, "set_cover_position")
    await start(daten or _daten(ende=[], wandschalter=TASTER))
    hass.states.async_set(
        COVER, "open" if position else "closed", {"current_position": position, "supported_features": 15}
    )
    await hass.async_block_till_done()
    return aufrufe


def _anzahl(aufrufe):
    return {k: len(v) for k, v in aufrufe.items() if v}


def _pause(hass):
    return hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


@pytest.mark.parametrize(("event_type", "typen", "zwischen"), [
    ("press_long", HM_TYPEN, True),
    ("press_cont", HM_TYPEN, True),
    ("press_long_release", HM_TYPEN, False),
    ("press_short", HM_TYPEN, False),
    ("press_long", ["press_short", "press_long"], False),  # ohne Loslass-Meldung zählt „lang“ selbst
    ("initial_press", ["initial_press", "short_release", "long_press", "long_release"], True),
    ("short_release", ["initial_press", "short_release"], False),
    ("btn_down", ["btn_down", "btn_up", "single_push", "long_push"], True),
    ("long_push", ["btn_down", "single_push", "long_push"], False),
    (None, None, False),
])
def test_zwischenmeldungen_zaehlen_nicht(event_type, typen, zwischen):
    assert ist_zwischenereignis(event_type, typen) is zwischen


async def test_taster_zu_faehrt_und_pausiert(hass, freezer, start):
    aufrufe = await _taster(hass, start)
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}
    assert _pause(hass)


async def test_taster_langer_druck_zaehlt_einmal(hass, freezer, start):
    aufrufe = await _taster(hass, start)
    for art in ("press_long_start", "press_long", "press_cont", "press_cont", "press_long_release"):
        _druck(hass, "zu", art)
        await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}


@pytest.mark.parametrize("taste", ["auf", "zu"])
async def test_taster_waehrend_der_fahrt_stoppt(hass, freezer, start, taste):
    aufrufe = await _taster(hass, start)
    hass.states.async_set(COVER, "closing", {"current_position": 50, "supported_features": 15})
    _druck(hass, taste)
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"stop": 1}
    assert _pause(hass)


async def test_taster_bei_ausgeschaltetem_manuell_faehrt_ohne_pause(hass, freezer, start):
    aufrufe = await _taster(hass, start)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_manuell")}, blocking=True
    )
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}
    assert not _pause(hass)


async def test_taster_im_testbetrieb_sendet_nichts(hass, freezer, start):
    daten = _daten(ende=[], wandschalter=TASTER)
    daten["testbetrieb"] = True
    aufrufe = await _taster(hass, start, daten)
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {}
    assert _pause(hass)


async def test_schalter_am_antrieb_sendet_nichts(hass, freezer, start):
    daten = _daten(ende=[], wandschalter=TASTER)
    daten["modi"][0]["einstellungen"]["wandschalter_fahren"] = False
    aufrufe = await _taster(hass, start, daten)
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {}
    assert _pause(hass)


async def test_taster_bei_spielschutz_ohne_wirkung_stopp_geht(hass, freezer, start):
    aufrufe = await _taster(hass, start, _daten(ende=[], spielschutz=SPIEL, wandschalter=TASTER))
    for _ in range(3):
        _druck(hass, "zu")
        await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 3}  # der auslösende Druck wirkt noch
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 3}
    hass.states.async_set(COVER, "closing", {"current_position": 50, "supported_features": 15})
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 3, "stop": 1}


def _mit_fenster(aktion=60):
    daten = _daten(ende=[], wandschalter=TASTER)
    daten["fenster_standard"] = {"aktion": "min_position", "wert": aktion}
    daten["kontakte"] = [{"entity_id": "binary_sensor.tuer", "zustand": "geoeffnet"}]
    daten["fenster_entprellung_offen_s"] = 0
    return daten


async def test_taster_zu_haelt_die_mindestoeffnung_bei_offener_tuer(hass, freezer, start):
    hass.states.async_set("binary_sensor.tuer", "on")
    aufrufe = await _taster(hass, start, _mit_fenster())
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    aufrufe["position"].clear()
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert [a.data["position"] for a in aufrufe["position"]] == [60]
    assert aufrufe["close"] == []


async def test_nichts_aendern_im_fenster_aber_eigenes_verhalten_im_modus(hass, freezer, start):
    """Reiter „Fenster“: nichts. Der Zeit-Modus legt für sich trotzdem eine Mindestöffnung fest."""
    daten = _mit_fenster()
    daten["fenster_standard"] = {"aktion": "ignorieren"}
    zeit = next(m for m in daten["modi"] if m["id"] == "zeit")
    zeit["fenster_verhalten"] = {"standard": {"aktion": "min_position", "wert": 30}, "pro_zustand": {}}
    hass.states.async_set("binary_sensor.tuer", "on")
    aufrufe = await _taster(hass, start, daten)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    assert _anzahl(aufrufe) == {}  # tagsüber löst die offene Tür nichts aus
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert [a.data["position"] for a in aufrufe["position"]] == [30]
    assert aufrufe["close"] == []


def _mit_wartezeit():
    daten = _daten(ende=[], wandschalter=TASTER)
    daten["start_wartezeit_s"] = 60
    return daten


async def test_nach_dem_neuladen_keine_startwartezeit(hass, freezer, start):
    """Home Assistant läuft schon (Speichern im Panel): Taster und Automatik reagieren sofort."""
    aufrufe = await _taster(hass, start, _mit_wartezeit())
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}


async def test_beim_ha_start_wird_gewartet_und_protokolliert(hass, freezer, start):
    hass.set_state(CoreState.starting)
    aufrufe = await _taster(hass, start, _mit_wartezeit())
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {}
    koordinator = next(iter(hass.config_entries.async_entries(DOMAIN)[0].runtime_data.values()))
    texte = [p["text"] for p in koordinator.protokoll]
    assert any("Automatik und Wandschalter reagieren ab" in t for t in texte), texte
    assert any("Home Assistant startet noch" in t for t in texte), texte
    hass.set_state(CoreState.running)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 2, tzinfo=TZ))
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}


def _mit_begrenzer(unter_manuell=False, **einst):
    daten = _daten(ende=[], wandschalter=TASTER)
    daten["modi"].insert(1 if unter_manuell else 0, {
        "id": "b", "typ": "begrenzer", "name": "Schlafen", "automatik_gesteuert": False,
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}}, "einstellungen": einst,
    })
    return daten


@pytest.mark.parametrize(("unter_manuell", "erwartet"), [(False, {}), (True, {"open": 1})])
async def test_taster_im_schlafmodus_je_nach_reihenfolge(hass, freezer, start, unter_manuell, erwartet):
    daten = _mit_begrenzer(unter_manuell, art="fest", fest_position=10)
    aufrufe = await _taster(hass, start, daten, position=10)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    for liste in aufrufe.values():
        liste.clear()
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == erwartet


async def test_taster_zu_mit_hoechstposition_uebergeht_die_mindestoeffnung(hass, freezer, start):
    daten = _mit_begrenzer(art="grenzen", max_position=25)
    daten.update({k: v for k, v in _mit_fenster().items() if k.startswith(("fenster", "kontakte"))})
    hass.states.async_set("binary_sensor.tuer", "on")
    aufrufe = await _taster(hass, start, daten, position=25)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    aufrufe["close"].clear()
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert len(aufrufe["close"]) == 1


@pytest.mark.parametrize(("taste", "grenze", "start_pos", "ziel"), [
    ("auf", {"max_position": 20}, 0, 20),
    ("zu", {"min_position": 15}, 100, 15),
])
async def test_taster_haelt_die_grenzen_des_begrenzers(hass, freezer, start, taste, grenze, start_pos, ziel):
    aufrufe = await _taster(hass, start, _mit_begrenzer(art="grenzen", **grenze), position=start_pos)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    for liste in aufrufe.values():
        liste.clear()
    _druck(hass, taste)
    await hass.async_block_till_done()
    assert [a.data["position"] for a in aufrufe["position"]] == [ziel]
    assert aufrufe["open"] == [] and aufrufe["close"] == []


async def test_taster_auf_oberhalb_der_grenze_schliesst_nicht(hass, freezer, start):
    aufrufe = await _taster(hass, start, _mit_begrenzer(art="grenzen", max_position=20))
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    for liste in aufrufe.values():
        liste.clear()
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {}


async def test_begrenzer_unter_manuell_wird_ueberfahren_und_der_stand_bleibt(hass, freezer, start):
    daten = _mit_begrenzer(True, art="grenzen", max_position=20)
    aufrufe = await _taster(hass, start, daten, position=20)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    for liste in aufrufe.values():
        liste.clear()
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"open": 1}
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 10, tzinfo=TZ))
    assert _anzahl(aufrufe) == {"open": 1}  # nichts holt den Rollladen zurück
    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, "button", "pause_beenden")}, blocking=True
    )
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 15, tzinfo=TZ))
    assert [a.data["position"] for a in aufrufe["position"]] == [20]  # nach der Pause gilt die Grenze wieder


@pytest.mark.parametrize(("unter_manuell", "zurueck"), [(True, []), (False, [20])])
async def test_raum_cover_folgt_derselben_reihenfolge(hass, freezer, start, unter_manuell, zurueck):
    daten = _mit_begrenzer(unter_manuell, art="grenzen", max_position=20)
    aufrufe = await _taster(hass, start, daten, position=20)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    for liste in aufrufe.values():
        liste.clear()
    await hass.services.async_call(
        "cover", "open_cover", {"entity_id": _id(hass, "cover", "raum_cover")}, blocking=True
    )
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert [a.data["position"] for a in aufrufe["position"]] == zurueck


# --- Mindestabstand der Handbedienung -------------------------------------------------------


async def test_handbedienung_mindestabstand_verzoegert_und_letzter_gewinnt(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    await start(_daten(ende=[], abstand=10))
    raum = _id(hass, "cover", "raum_cover")

    async def position(p):
        await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": p}, blocking=True)
        await hass.async_block_till_done()  # der Befehl an das echte Cover wird als Aufgabe abgearbeitet

    await position(80)
    assert [a.data["position"] for a in setze] == [80]  # erster Befehl sofort
    await position(60)
    await position(40)  # beide zu früh: warten, der letzte gewinnt
    assert [a.data["position"] for a in setze] == [80]
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 11, tzinfo=TZ))
    assert [a.data["position"] for a in setze] == [80, 40]


async def test_stopp_wird_nie_gebremst_und_verwirft_wartenden_befehl(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    stopp = beobachte(hass, "stop_cover")
    await start(_daten(ende=[], abstand=60))
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 80}, blocking=True)
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 20}, blocking=True)
    await hass.services.async_call("cover", "stop_cover", {"entity_id": raum}, blocking=True)
    await hass.async_block_till_done()  # läuft als eigene Aufgabe; die Uhr steht dabei
    assert len(stopp) == 1  # sofort
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 2, tzinfo=TZ))
    assert [a.data["position"] for a in setze] == [80]  # wartender Befehl wurde durch Stopp verworfen


async def test_ohne_abstand_wird_sofort_gefahren(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    await start(_daten(ende=[]))
    raum = _id(hass, "cover", "raum_cover")
    for p in (80, 60, 40):
        await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": p}, blocking=True)
        # der Befehl an das echte Cover läuft als eigene Aufgabe (blocking=False); ohne Warten ist ihre
        # Reihenfolge im Test nicht festgelegt (auf GitHub einmal 80, 40, 60)
        await hass.async_block_till_done()
    assert [a.data["position"] for a in setze] == [80, 60, 40]


# --- Spielschutz ----------------------------------------------------------------------------


def test_spielschutz_wird_geprueft():
    assert Spielschutz().pruefe() == []
    assert Spielschutz(aktiv=True, anzahl=1).pruefe()
    assert Spielschutz(aktiv=True, zeitraum_s=1).pruefe()
    assert Spielschutz(aktiv=True, sperre_min=0).pruefe()
    assert ManuellEinstellungen.aus_dict({"spielschutz": {"aktiv": True, "anzahl": 3}}).spielschutz.anzahl == 3
    assert ManuellEinstellungen.aus_dict({}).spielschutz.aktiv is False


SPIEL = {"aktiv": True, "anzahl": 3, "zeitraum_s": 30, "sperre_min": 10}


async def _druecke(hass, raum, dienst="open_cover", **daten):
    await hass.services.async_call("cover", dienst, {"entity_id": raum, **daten}, blocking=True)
    await hass.async_block_till_done()


async def test_spielschutz_sperrt_nach_zu_vielen_bedienungen(hass, freezer, start):
    from homeassistant.exceptions import ServiceValidationError

    oeffnen = beobachte(hass, "open_cover")
    ereignisse = []
    hass.bus.async_listen(f"{DOMAIN}_play_protection", lambda e: ereignisse.append(e.data))
    await start(_daten(ende=[], spielschutz=SPIEL))
    raum = _id(hass, "cover", "raum_cover")
    for _ in range(3):
        await _druecke(hass, raum)
    assert len(oeffnen) == 3  # die auslösende Betätigung selbst geht noch durch
    assert ereignisse and ereignisse[0]["state"] == "locked"
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 5, tzinfo=TZ))
    sensor = hass.states.get(_id(hass, "sensor", "gesperrt_bis"))
    assert sensor.state != "unknown"
    with pytest.raises(ServiceValidationError):
        await _druecke(hass, raum)
    assert len(oeffnen) == 3
    # Stopp bleibt erlaubt
    stopp = beobachte(hass, "stop_cover")
    await _druecke(hass, raum, "stop_cover")
    assert len(stopp) == 1


async def test_spielschutz_sperre_laeuft_ab_und_knopf_hebt_auf(hass, freezer, start):
    oeffnen = beobachte(hass, "open_cover")
    await start(_daten(ende=[], spielschutz=SPIEL))
    raum = _id(hass, "cover", "raum_cover")
    for _ in range(3):
        await _druecke(hass, raum)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 11, 0, tzinfo=TZ))  # 10 min Sperre vorbei
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state == "unknown"
    await _druecke(hass, raum)
    assert len(oeffnen) == 4
    # erneut sperren, dann per Knopf aufheben
    for _ in range(2):
        await _druecke(hass, raum)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 11, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state != "unknown"
    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, "button", "sperre_aufheben")}, blocking=True
    )
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state == "unknown"
    await _druecke(hass, raum)
    assert len(oeffnen) == 7


async def test_spielschutz_zaehlt_langsame_bedienung_nicht(hass, freezer, start):
    oeffnen = beobachte(hass, "open_cover")
    await start(_daten(ende=[], spielschutz=SPIEL))
    raum = _id(hass, "cover", "raum_cover")
    zeit = datetime(2026, 11, 27, 14, 0, tzinfo=TZ)
    for _ in range(4):  # alle 40 s: nie 3 innerhalb von 30 s
        await _druecke(hass, raum)
        zeit += timedelta(seconds=40)
        freezer.move_to(zeit)
    assert len(oeffnen) == 4
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state == "unknown"


async def test_spielschutz_zaehlt_wandschalter_mit(hass, freezer, start):
    from homeassistant.exceptions import ServiceValidationError

    hass.states.async_set("event.flur_auf", "unknown")
    hass.states.async_set("binary_sensor.flur_zu", "off")
    await start(_daten(ende=[], spielschutz=SPIEL, wandschalter=WAND))
    raum = _id(hass, "cover", "raum_cover")
    for n in range(3):
        hass.states.async_set("event.flur_auf", f"2026-11-27T14:0{n}:00.000+00:00")
        await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError):
        await _druecke(hass, raum)


async def test_ohne_spielschutz_keine_entitaeten_und_keine_sperre(hass, freezer, start):
    oeffnen = beobachte(hass, "open_cover")
    await start(_daten(ende=[]))
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "buero_gesperrt_bis") is None
    raum = _id(hass, "cover", "raum_cover")
    for _ in range(10):
        await _druecke(hass, raum)
    assert len(oeffnen) == 10


# --- Fähigkeiten und Fahrzeit (Rollladen ohne Fahrstatus) --------------------------


def _cover_daten(**cover) -> dict:
    daten = _daten(ende=[])
    daten["cover"] = {"entity_id": COVER, **cover}
    return daten


async def test_ohne_fahrstatus_wird_die_fahrt_nach_fahrzeit_angenommen(hass, freezer, start):
    beobachte(hass, "close_cover")
    await start(_cover_daten(fahrstatus="nein", fahrzeit_zu_s=30, fahrzeit_auf_s=30))
    raum = _id(hass, "cover", "raum_cover")
    assert hass.states.get(raum).state == "open"
    await _druecke(hass, raum, "close_cover")
    await hass.async_block_till_done()
    assert hass.states.get(raum).state == "closing"  # Cover selbst meldet nichts
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 31, tzinfo=TZ))
    assert hass.states.get(raum).state != "closing"


async def test_stopp_beendet_die_angenommene_fahrt(hass, freezer, start):
    beobachte(hass, "close_cover")
    stopp = beobachte(hass, "stop_cover")
    await start(_cover_daten(fahrstatus="nein", fahrzeit_zu_s=30, fahrzeit_auf_s=30))
    raum = _id(hass, "cover", "raum_cover")
    await _druecke(hass, raum, "close_cover")
    await hass.async_block_till_done()
    assert hass.states.get(raum).state == "closing"
    await _druecke(hass, raum, "stop_cover")
    await hass.async_block_till_done()
    assert len(stopp) == 1
    assert hass.states.get(raum).state != "closing"


async def test_teilfahrt_wird_anteilig_berechnet(hass, freezer, start):
    beobachte(hass, "set_cover_position")
    await start(_cover_daten(fahrstatus="nein", fahrzeit_zu_s=40, fahrzeit_auf_s=40))
    raum = _id(hass, "cover", "raum_cover")
    await _druecke(hass, raum, "set_cover_position", position=50)  # 100 -> 50 = halbe Fahrzeit = 20 s
    await hass.async_block_till_done()
    assert hass.states.get(raum).state == "closing"
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 21, tzinfo=TZ))
    assert hass.states.get(raum).state != "closing"


async def test_ohne_fahrzeit_keine_simulation(hass, freezer, start):
    beobachte(hass, "close_cover")
    await start(_cover_daten(fahrstatus="nein"))
    raum = _id(hass, "cover", "raum_cover")
    await _druecke(hass, raum, "close_cover")
    await hass.async_block_till_done()
    assert hass.states.get(raum).state != "closing"


async def test_mit_fahrstatus_wird_nichts_simuliert(hass, freezer, start):
    beobachte(hass, "close_cover")
    await start(_cover_daten(fahrstatus="ja", fahrzeit_zu_s=30, fahrzeit_auf_s=30))
    raum = _id(hass, "cover", "raum_cover")
    await _druecke(hass, raum, "close_cover")
    await hass.async_block_till_done()
    assert hass.states.get(raum).state != "closing"
    hass.states.async_set(COVER, "closing", {"current_position": 70, "supported_features": 15})  # echte Meldung
    await hass.async_block_till_done()
    assert hass.states.get(raum).state == "closing"


async def test_fahrstatus_wird_im_betrieb_gelernt(hass, freezer, start):
    beobachte(hass, "close_cover")
    await start(_cover_daten(fahrzeit_zu_s=30, fahrzeit_auf_s=30))  # fahrstatus = auto
    raum = _id(hass, "cover", "raum_cover")
    # noch nie „fährt“ gemeldet: Simulation greift
    await _druecke(hass, raum, "close_cover")
    await hass.async_block_till_done()
    assert hass.states.get(raum).state == "closing"
    # das Cover meldet echte Fahrten -> ab jetzt keine Simulation mehr
    hass.states.async_set(COVER, "closing", {"current_position": 50, "supported_features": 15})
    await hass.async_block_till_done()
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 3, tzinfo=TZ))
    await _druecke(hass, raum, "open_cover")
    await hass.async_block_till_done()
    assert hass.states.get(raum).state != "opening"


async def test_stopp_faehigkeit_aus_attributen_und_einstellung(hass, freezer, start):
    from homeassistant.components.cover import CoverEntityFeature

    await start(_cover_daten())
    raum = _id(hass, "cover", "raum_cover")
    assert attribute_intern(hass.states.get(raum).attributes)["supported_features"] & CoverEntityFeature.STOP


async def test_stopp_ueberschreibung_nein_entfernt_stopp(hass, freezer, start):
    from homeassistant.components.cover import CoverEntityFeature

    await start(_cover_daten(stopp="nein"))
    raum = _id(hass, "cover", "raum_cover")
    assert not attribute_intern(hass.states.get(raum).attributes)["supported_features"] & CoverEntityFeature.STOP
    assert attribute_intern(hass.states.get(raum).attributes)["supported_features"] & CoverEntityFeature.OPEN


async def test_ohne_position_und_fahrstatus_zaehlt_wechsel_offen_zu_als_handbedienung(hass, freezer, start):
    hass.states.async_set(COVER, "open", {"supported_features": 3})  # nur Auf/Zu, keine Position
    await start(_cover_daten(position="nein", fahrstatus="nein"))
    hass.states.async_set(COVER, "closed", {"supported_features": 3})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


# --- Positionskontrolle darf nach Handbedienung nicht gegenarbeiten -----------------------------


async def test_positionskontrolle_wiederholt_nach_handbedienung_nicht_den_alten_befehl(hass, freezer, start):
    """Zeit schließt um 20:00; der Rollladen wird kurz danach von Hand verstellt (Pause läuft).

    Die Positionskontrolle (90 s nach dem Befehl) sieht eine falsche Position – sie darf den
    Schließbefehl trotzdem nicht wiederholen, solange die Pause gilt.
    """
    schliessen = beobachte(hass, "close_cover")
    await start(_daten(ende=[], max_stunden=12))
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 2, 10, tzinfo=TZ))  # nach dem Fenster der eigenen Fahrt
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})  # von Hand
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 2, 20, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"  # Pause läuft
    for minute in (3, 5, 8):  # Positionskontrolle und Wiederholungen hätten hier gefeuert
        await _weiter(hass, freezer, datetime(2026, 11, 27, 20, minute, tzinfo=TZ))
    assert len(schliessen) == 1, "die Positionskontrolle hat gegen die manuelle Pause zugefahren"


async def test_zwischenposition_wird_nur_angezeigt(hass, freezer, start):
    beobachte(hass, "close_cover")
    eintrag = await start(_cover_daten(fahrstatus="nein", fahrzeit_zu_s=20, fahrzeit_auf_s=20))
    raum = _id(hass, "cover", "raum_cover")
    k = next(iter(eintrag.runtime_data.values()))
    await _druecke(hass, raum, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 10, tzinfo=TZ))
    assert 40 <= attribute_intern(hass.states.get(raum).attributes)["current_position"] <= 60
    assert k._aktuelle_position() == 100  # die Automatik sieht nur die echte Meldung
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await hass.async_block_till_done()
    assert attribute_intern(hass.states.get(raum).attributes)["current_position"] == 0 and k.geschaetzte_position is None


async def test_stopp_behaelt_die_geschaetzte_position(hass, freezer, start):
    beobachte(hass, "close_cover")
    eintrag = await start(_cover_daten(fahrstatus="nein", fahrzeit_zu_s=20, fahrzeit_auf_s=20))
    raum = _id(hass, "cover", "raum_cover")
    k = next(iter(eintrag.runtime_data.values()))
    await _druecke(hass, raum, "close_cover")
    freezer.move_to(datetime(2026, 11, 27, 14, 0, 10, tzinfo=TZ))
    vorher = k.geschaetzte_position
    assert 40 <= vorher <= 60
    await _druecke(hass, raum, "stop_cover")
    assert k.geschaetzte_position == vorher


async def test_taster_rechnet_vorher_neu(hass, freezer, start):
    """Gerade erst eingeschaltetes „Schlafen“ gilt auch, wenn noch nicht neu gerechnet wurde."""
    daten = _mit_begrenzer(art="fest", fest_position=10)
    aufrufe = await _taster(hass, start, daten, position=10)
    k = hass.config_entries.async_entries("shuttermind")[0].runtime_data["buero"]
    k.modus_an["b"] = False
    await k.async_berechne()
    await hass.async_block_till_done()
    for liste in aufrufe.values():
        liste.clear()
    k.modus_an["b"] = True
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {}


async def test_sensor_jahreszeit_mit_grund_auch_bei_ausgeschaltetem_zeit_modus(hass, freezer, start):
    eintrag = await start(_daten())
    sensor = hass.states.get(_id(hass, "sensor", "jahreszeit"))
    assert sensor.state == "winter" and attribute_intern(sensor.attributes)["grund"] == "fest eingestellt: Winter"
    k = eintrag.runtime_data["buero"]
    k.modus_an["zeit"] = False
    await k.async_berechne()
    await hass.async_block_till_done()
    assert hass.states.get(_id(hass, "sensor", "jahreszeit")).state == "winter"


async def test_abfrage_nach_dem_speichern_und_anfahren(hass, freezer, start):
    eintrag = await start(_daten(ende=[]))
    oeffnen, stellen = beobachte(hass, "open_cover"), beobachte(hass, "set_cover_position")
    k = eintrag.runtime_data["buero"]
    assert await k.async_abweichung() is None  # steht, wo die Automatik ihn will

    await k.async_bediene("set_cover_position", {"position": 40}, ziel=40)
    hass.states.async_set(COVER, "open", {"current_position": 40, "supported_features": 15})
    await hass.async_block_till_done()
    assert len(stellen) == 1 and await k.async_abweichung() is None  # die Fahrt läuft vielleicht noch

    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert await k.async_abweichung() == {"position": 40, "ziel": 100, "pause": True}
    assert oeffnen == []  # fragen allein fährt nicht

    await k.async_fahre_berechnet()
    await hass.async_block_till_done()
    assert len(oeffnen) == 1 and k.manuell_bis is None


async def test_keine_abfrage_im_testbetrieb(hass, freezer, start):
    eintrag = await start(_daten())
    k = eintrag.runtime_data["buero"]
    hass.states.async_set(COVER, "open", {"current_position": 40, "supported_features": 15})
    await hass.async_block_till_done()
    k.testbetrieb = True
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert await k.async_abweichung() is None


async def test_schalter_meldet_die_bestaetigung_fuer_die_karte(hass, freezer, start):
    daten = _daten()
    daten["modi"][1]["karte_bestaetigen"] = "aus"
    daten["modi"][0]["karte_bestaetigen"] = "quatsch"
    await start(daten)
    assert attribute_intern(hass.states.get(_id(hass, "switch", "modus_zeit")).attributes)["shuttermind_karte_bestaetigen"] == "aus"
    assert attribute_intern(hass.states.get(_id(hass, "switch", "modus_manuell")).attributes)["shuttermind_karte_bestaetigen"] == "nein"


# --- Aktionen je Taste und Druckart ---------------------------------------------------------

def _gelernt(richtung, entity, **werte):
    return {richtung: {"quell_entity": entity, "typ": "ereignis", "kurz": "press_short", "lang": "press_long_release",
                       **werte}}


def _taster_mit(aktionen=None, fahrstatus=None, **extra):
    wand = {"id": "flur", "name": "Flur", "auf_entity": "event.auf", "zu_entity": "event.zu",
            "angelernt": {**_gelernt("auf", "event.auf"), **_gelernt("zu", "event.zu")}, **extra}
    if aktionen:
        wand["aktionen"] = aktionen
    daten = _daten(ende=[], wandschalter=[wand])
    if fahrstatus:
        daten["cover"]["fahrstatus"] = fahrstatus
    return daten


async def test_aktion_position_bei_kurz_und_stopp_bei_lang(hass, freezer, start):
    aufrufe = await _taster(hass, start, _taster_mit(
        {"auf": {"kurz": "position:30", "lang": "stopp"}}, fahrstatus="ja"))
    _druck(hass, "auf", "press_short")
    await hass.async_block_till_done()
    assert [a.data["position"] for a in aufrufe["position"]] == [30]
    assert _pause(hass)
    hass.states.async_set(COVER, "closing", {"current_position": 60, "supported_features": 15})
    _druck(hass, "auf", "press_long_release")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"position": 1, "stop": 1}


@pytest.mark.parametrize(("fahrstatus", "stopps"), [("ja", 0), ("nein", 1)])
async def test_aktion_stopp_nur_wenn_der_rollladen_faehrt_oder_nichts_gemeldet_wird(
    hass, freezer, start, fahrstatus, stopps
):
    aufrufe = await _taster(hass, start, _taster_mit({"zu": {"kurz": "stopp"}}, fahrstatus=fahrstatus))
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert len(aufrufe["stop"]) == stopps and not aufrufe["close"]


async def test_aktion_modus_wechselt_ein_und_aus(hass, freezer, start):
    aufrufe = await _taster(hass, start, _taster_mit({"auf": {"kurz": "modus:zeit"}}))
    schalter = _id(hass, "switch", "modus_zeit")
    vorher = hass.states.get(schalter).state
    _druck(hass, "auf")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert hass.states.get(schalter).state != vorher
    _druck(hass, "auf")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 10, tzinfo=TZ))
    assert hass.states.get(schalter).state == vorher
    assert not _anzahl(aufrufe)  # es wird nicht gefahren


async def test_aktion_pause_und_nichts(hass, freezer, start):
    aufrufe = await _taster(hass, start, _taster_mit({"auf": {"kurz": "pause", "lang": "nichts"}}))
    _druck(hass, "auf", "press_long_release")
    await hass.async_block_till_done()
    assert not _pause(hass)
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert _pause(hass) and not _anzahl(aufrufe)


async def test_ohne_anlernen_ignoriert_gespeicherte_aktionen(hass, freezer, start):
    wand = {"id": "flur", "name": "Flur", "auf_entity": "event.auf", "zu_entity": "event.zu",
            "aktionen": {"zu": {"kurz": "nichts"}}}
    aufrufe = await _taster(hass, start, _daten(ende=[], wandschalter=[wand]))
    _druck(hass, "zu")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}


@pytest.mark.parametrize(("fahrstatus", "stopps"), [("ja", 1), ("nein", 2)])
async def test_faehrt_solange_an_stoppt_beim_ausschalten(hass, freezer, start, fahrstatus, stopps):
    hass.states.async_set("binary_sensor.rast", "off")
    wand = {"id": "k", "name": "Keller", "zu_entity": "binary_sensor.rast", "betrieb": {"zu": "fahren"},
            "angelernt": {"zu": {"quell_entity": "binary_sensor.rast", "typ": "rast"}}}
    daten = _daten(ende=[], wandschalter=[wand])
    daten["cover"]["fahrstatus"] = fahrstatus
    aufrufe = await _taster(hass, start, daten)
    hass.states.async_set("binary_sensor.rast", "on")
    await hass.async_block_till_done()
    assert len(aufrufe["close"]) == 1
    hass.states.async_set(COVER, "closing", {"current_position": 50, "supported_features": 15})
    hass.states.async_set("binary_sensor.rast", "off")  # Schalter zurück: anhalten
    await hass.async_block_till_done()
    assert len(aufrufe["stop"]) == 1
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})  # am Anschlag
    hass.states.async_set("binary_sensor.rast", "on")
    await hass.async_block_till_done()
    hass.states.async_set("binary_sensor.rast", "off")
    await hass.async_block_till_done()
    assert len(aufrufe["stop"]) == stopps  # ohne Fahrstatus immer ein Stopp, sonst nur während der Fahrt


async def test_fahren_solange_an_schnelles_an_aus_haelt_den_rollladen_an(hass, freezer, start):
    hass.states.async_set("binary_sensor.rast", "off")
    wand = {"id": "k", "name": "Keller", "zu_entity": "binary_sensor.rast", "betrieb": {"zu": "fahren"},
            "angelernt": {"zu": {"quell_entity": "binary_sensor.rast", "typ": "rast"}}}
    daten = _daten(ende=[], wandschalter=[wand])
    daten["cover"]["fahrstatus"] = "ja"
    aufrufe = await _taster(hass, start, daten)
    hass.states.async_set("binary_sensor.rast", "on")
    hass.states.async_set("binary_sensor.rast", "off")  # im selben Takt: der Stopp darf nicht vor der Fahrt kommen
    await hass.async_block_till_done()
    assert len(aufrufe["close"]) == 1 and len(aufrufe["stop"]) == 1


async def test_fahren_solange_an_stoppt_nicht_bei_anderer_aktion(hass, freezer, start):
    hass.states.async_set("binary_sensor.rast", "off")
    wand = {"id": "k", "name": "Keller", "zu_entity": "binary_sensor.rast", "betrieb": {"zu": "fahren"},
            "aktionen": {"zu": {"kurz": "pause"}},
            "angelernt": {"zu": {"quell_entity": "binary_sensor.rast", "typ": "rast"}}}
    aufrufe = await _taster(hass, start, _daten(ende=[], wandschalter=[wand]))
    hass.states.async_set("binary_sensor.rast", "on")
    await hass.async_block_till_done()
    hass.states.async_set("binary_sensor.rast", "off")
    await hass.async_block_till_done()
    assert not _anzahl(aufrufe) and _pause(hass)


async def test_aktion_modus_und_pause_beachten_den_spielschutz(hass, freezer, start):
    daten = _taster_mit({"auf": {"kurz": "pause"}})
    daten["modi"][0]["einstellungen"]["spielschutz"] = {"aktiv": True, "anzahl": 2, "zeitraum_s": 30, "sperre_min": 10}
    await _taster(hass, start, daten)
    for _ in range(2):  # zwei Betätigungen lösen die Sperre aus
        _druck(hass, "zu")
        await hass.async_block_till_done()
    k = hass.config_entries.async_entries(DOMAIN)[0].runtime_data["buero"]
    assert k.gesperrt_bis is not None
    _druck(hass, "auf")  # gesperrt: die Pause-Aktion tut nichts
    await hass.async_block_till_done()
    assert any("Auf: ohne Wirkung" not in e["text"] and "Bedienung gesperrt" in e["text"] and "Auf" in e["text"]
               for e in k.protokoll)


def test_aktion_auf_nicht_vorhandenen_modus_wird_beim_speichern_beanstandet():
    wand = {"id": "w", "name": "Flur", "auf_entity": "event.auf", "aktionen": {"auf": {"kurz": "modus:gibtsnicht"}}}
    rollladen = {
        "name": "X", "cover": {"entity_id": COVER},
        "modi": [{"id": "manuell", "typ": "manuell", "name": "Manuell", "einstellungen": {"wandschalter": [wand]}}],
    }
    assert any("schaltet einen Modus, den es nicht gibt" in f for f in Rollladen.aus_dict(rollladen).pruefe())
    wand["aktionen"] = {"auf": {"kurz": "modus:manuell"}}
    assert not any("Modus, den es nicht gibt" in f for f in Rollladen.aus_dict(rollladen).pruefe())


async def test_ereignis_nennt_die_gedrueckte_taste_auch_bei_anderer_aktion(hass, freezer, start):
    ereignisse = []
    hass.bus.async_listen(f"{DOMAIN}_manual_override", lambda e: ereignisse.append(e.data))
    aufrufe = await _taster(hass, start, _taster_mit({"auf": {"kurz": "zu"}}))
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert _anzahl(aufrufe) == {"close": 1}
    assert ereignisse and ereignisse[0]["direction"] == "up"


def _mit_aufheben(aktion):
    """Taster „Auf“ kurz = ``aktion``; Schlummermodus und Manuell vorhanden."""
    daten = _taster_mit({"auf": {"kurz": aktion}})
    daten["modi"].insert(1, {
        "id": "kind", "typ": "schlummer", "name": "Schlummermodus", "aktiv": True,
        "einstellungen": {"trigger_positionen": [0], "halten_minuten": 0},
    })
    return daten


async def test_aktionen_zum_aufheben_ohne_wirkung_fahren_nicht(hass, freezer, start):
    for aktion in ("schlummer_aufheben", "hitze_aussetzen", "alles_aufheben"):
        assert zerlege_aktion(aktion) == (aktion, None)
    aufrufe = await _taster(hass, start, _mit_aufheben("schlummer_aufheben"))
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert not _anzahl(aufrufe) and not _pause(hass)


async def test_alles_aufheben_beendet_die_pause(hass, freezer, start):
    daten = _taster_mit({"auf": {"kurz": "alles_aufheben", "lang": "pause"}})
    aufrufe = await _taster(hass, start, daten)
    _druck(hass, "auf", "press_long_release")
    await hass.async_block_till_done()
    assert _pause(hass)
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert not _pause(hass) and "stop" not in _anzahl(aufrufe)

