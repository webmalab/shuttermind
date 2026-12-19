"""Betriebssicherheit: Hauptschalter, Sperr-Entität, Fahrt-Verifikation, globaler Mindestabstand, Ereignisse."""
import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.zentrale import Fahrdienst

COVER = "cover.buero"
KONTAKT = "binary_sensor.buero_fenster"
TZ = ZoneInfo("Europe/Berlin")


def _daten(**extra) -> dict:
    d = {
        "name": "Büro OG",
        "cover": {"entity_id": COVER, "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"},
        "standardposition": 60,
        "start_wartezeit_s": 0,
        "mindest_abstand_s": 0,
        "kontakte": [{"id": "fenster", "name": "Fenster", "entity_id": KONTAKT}],
        "fensterzustaende": [
            {"id": "offen", "name": "Offen", "bedingungen": [{"kontakt_id": "fenster", "ist": "offen"}]}
        ],
        # Bei offenem Fenster soll der Rollladen auf 100 % (eine Grenze/Sperre, die nur dann fest fährt)
        "modi": [{
            "id": "offen100", "typ": "begrenzer", "name": "Offen 100",
            "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
            "einstellungen": {"art": "fest", "fest_position": 100, "bedingung": {
                "verknuepfung": "und",
                "konditionen": [{"id": "k", "entity_id": KONTAKT, "art": "binaer", "erwartet": "on"}]}},
        }],
    }
    d.update(extra)
    return d


async def _einrichten(hass, freezer, daten=None, options=None, subentry_id="buero", position=60):
    hass.config.time_zone = "Europe/Berlin"
    freezer.move_to(datetime(2026, 11, 27, 14, 0, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": position, "supported_features": 15})
    hass.states.async_set(KONTAKT, "off")
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options=options or {},
        subentries_data=[ConfigSubentryData(
            data=daten or _daten(), subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
            subentry_id=subentry_id, unique_id=subentry_id)],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def _weiter(hass, freezer, sekunden: float = 2) -> None:
    freezer.tick(timedelta(seconds=sekunden))
    from homeassistant.util import dt as dt_util

    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


def _id(hass, plattform, schluessel, subentry="buero"):
    entity_id = er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"{subentry}_{schluessel}")
    assert entity_id, f"{plattform}.{schluessel} fehlt"
    return entity_id


def _zentrale_id(hass, schluessel, eintrag):
    entity_id = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{eintrag.entry_id}_{schluessel}")
    assert entity_id
    return entity_id


async def _testbetrieb_aus(hass):
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )


# --- Hauptschalter -------------------------------------------------------------------------


async def test_hauptschalter_aus_verhindert_fahren_und_an_holt_nach(hass, freezer):
    eintrag = await _einrichten(hass, freezer)
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await _testbetrieb_aus(hass)
    schalter = _zentrale_id(hass, "hauptschalter", eintrag)
    assert hass.states.get(schalter).state == "on"

    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    hass.states.async_set(KONTAKT, "on")  # Fenster auf -> würde auf 100 % fahren
    await _weiter(hass, freezer)
    assert oeffnen == []
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(status.attributes)["fahrplan"] == "Hauptschalter aus"
    # Die Karte zeigt, dass nicht gefahren wird, und nennt das Ziel nur als „sonst“
    assert status.state.startswith("Hauptschalter aus – fährt nicht automatisch (sonst 100 %")
    assert attribute_intern(status.attributes)["automatik_gesperrt"] == "Hauptschalter aus"
    assert attribute_intern(status.attributes)["shuttermind_kurz"] == "Hauptschalter aus"

    await hass.services.async_call("switch", "turn_on", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert status.state.startswith("100 %")
    assert attribute_intern(status.attributes)["automatik_gesperrt"] is None


async def test_hauptschalter_zustand_bleibt_nach_neuladen(hass, freezer):
    eintrag = await _einrichten(hass, freezer)
    schalter = _zentrale_id(hass, "hauptschalter", eintrag)
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(schalter).state == "off"


# --- Sperr-Entität -----------------------------------------------------------------------------


async def test_sperr_entitaet_stoppt_automatische_fahrt_und_holt_nach(hass, freezer):
    await _einrichten(hass, freezer, _daten(sperr_entity="input_boolean.fenster_putzen"))
    hass.states.async_set("input_boolean.fenster_putzen", "on")
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await _testbetrieb_aus(hass)

    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert oeffnen == []
    assert "gesperrt durch input_boolean.fenster_putzen" in attribute_intern(hass.states.get(
        _id(hass, "sensor", "status")
    ).attributes)["fahrplan"]

    hass.states.async_set("input_boolean.fenster_putzen", "off")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1  # Sperre aufgehoben: es wird nachgeholt


# --- Ereignisse und Verifikation ----------------------------------------------------------------


async def test_cover_moved_ereignis(hass, freezer):
    await _einrichten(hass, freezer)
    ereignisse = async_capture_events(hass, f"{DOMAIN}_cover_moved")
    async_mock_service(hass, "cover", "open_cover")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(ereignisse) == 1
    daten = ereignisse[0].data
    assert daten["entity_id"] == COVER and daten["position"] == 100 and daten["mode"] == "offen100"


async def test_verifikation_wiederholt_und_meldet_fehlschlag(hass, freezer):
    await _einrichten(hass, freezer, options={"verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 1,
                                              "mindestabstand_global_s": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    fehler = async_capture_events(hass, f"{DOMAIN}_cover_failed")
    await _testbetrieb_aus(hass)

    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1  # Cover bleibt bei 60 % stehen (Mock bewegt nichts)

    await _weiter(hass, freezer, 11)  # Prüfung: nicht erreicht -> 1 Wiederholung
    assert len(oeffnen) == 2 and fehler == []

    await _weiter(hass, freezer, 11)  # nach dem Versuchslimit: Fehlschlag melden
    assert len(fehler) == 1
    assert fehler[0].data["requested"] == 100 and fehler[0].data["actual"] == 60


async def test_verifikation_gibt_auf_auch_wenn_rollladen_sich_bewegt(hass, freezer):
    """Frueher: nach dem Fehlschlag neuer Durchgang mit Zaehler 0 -> endlos, solange er ein Stueck weiterfaehrt."""
    await _einrichten(hass, freezer, options={"verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2,
                                              "mindestabstand_global_s": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    fehler = async_capture_events(hass, f"{DOMAIN}_cover_failed")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    for pos in (65, 70, 75, 80):  # jeder Versuch bringt ein Stueck, erreicht aber nie 100 %
        hass.states.async_set(COVER, "open", {"current_position": pos, "supported_features": 15})
        await _weiter(hass, freezer, 11)
    assert len(oeffnen) == 3  # 1 Fahrt + 2 Wiederholungen, dann Schluss
    assert len(fehler) == 1 and fehler[0].data["attempts"] == 2
    await _weiter(hass, freezer, 600)  # auch der naechste Takt faehrt nicht erneut
    assert len(oeffnen) == 3


async def test_verifikation_frost_staffel_verdoppelt_die_pause(hass, freezer):
    hass.states.async_set("sensor.aussen", "-1.5")
    await _einrichten(hass, freezer, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2, "mindestabstand_global_s": 0,
        "aussentemperatur_entity": "sensor.aussen", "frost_pause_min": 30, "frost_versuche": 2, "frost_schnell": 1})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    fehler = async_capture_events(hass, f"{DOMAIN}_cover_failed")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1

    await _weiter(hass, freezer, 11)  # Frost: ein schneller Nachversuch (eingestellt)
    assert len(oeffnen) == 2
    await _weiter(hass, freezer, 11)  # fehlgeschlagen -> jetzt 30 Minuten warten
    assert len(oeffnen) == 2 and fehler == []
    await _weiter(hass, freezer, 29 * 60)
    assert len(oeffnen) == 2
    await _weiter(hass, freezer, 2 * 60)  # 30 Min. um: 1. verzoegerter Versuch
    assert len(oeffnen) == 3
    await _weiter(hass, freezer, 11)  # wieder fehlgeschlagen -> 60 Minuten
    await _weiter(hass, freezer, 59 * 60)
    assert len(oeffnen) == 3
    await _weiter(hass, freezer, 2 * 60)  # 2. verzoegerter Versuch
    assert len(oeffnen) == 4 and fehler == []
    await _weiter(hass, freezer, 11)  # Zaehler (2) aufgebraucht: aufgeben
    assert len(fehler) == 1 and fehler[0].data["frost"] is True and fehler[0].data["attempts"] == 3
    await _weiter(hass, freezer, 4 * 3600)
    assert len(oeffnen) == 4


async def test_frost_blockade_ohne_schnellen_nachversuch_mit_hinweis(hass, freezer):
    """Bei Frost nicht gleich nachfahren."""
    hass.states.async_set("sensor.aussen", "-0.1")
    eintrag = await _einrichten(hass, freezer, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2, "mindestabstand_global_s": 0,
        "aussentemperatur_entity": "sensor.aussen", "frost_pause_min": 30, "frost_versuche": 1})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    k = eintrag.runtime_data["buero"]
    gemeldet = []
    k.zentrale.benachrichtiger.melde = lambda anlass, name, text: gemeldet.append((anlass, text))
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    await _weiter(hass, freezer, 11)  # nicht erreicht: kein schneller Nachversuch, Hinweis
    assert len(oeffnen) == 1
    assert gemeldet == [("fahrt", "gestoppt (Frost, Hindernis oder von Hand angehalten): sollte auf 100 %, steht auf 60 % bei -0,1 °C")]
    assert any("Blockade bei -0,1 °C" in e["text"] and "Frost" in e["text"] for e in k.protokoll)
    (b,) = k.antriebstest_anzeige()["blockaden"]
    assert b["ziel"] == 100 and b["position"] == 60 and b["temp"] == -0.1 and b["frost"] is True
    await _weiter(hass, freezer, 31 * 60)  # nach der Pause der verzögerte Versuch zum Antauen
    assert len(oeffnen) == 2


async def test_blockade_ohne_frost_wird_mit_temperatur_gemerkt(hass, freezer):
    hass.states.async_set("sensor.aussen", "12")
    eintrag = await _einrichten(hass, freezer, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 1, "mindestabstand_global_s": 0,
        "aussentemperatur_entity": "sensor.aussen"})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    await _weiter(hass, freezer, 11)
    assert len(oeffnen) == 2  # ohne Frost wie bisher gleich wiederholt
    await _weiter(hass, freezer, 11)
    blockaden = eintrag.runtime_data["buero"].antriebstest_anzeige()["blockaden"]
    assert len(blockaden) == 1 and blockaden[0]["frost"] is False and blockaden[0]["temp"] == 12


async def test_frost_ohne_verzoegerte_versuche_meldet_nur_einmal(hass, freezer):
    """Bei frost_versuche=0 gibt es keinen zweiten Hinweis „fehlgeschlagen“ zum „festgefroren“."""
    hass.states.async_set("sensor.aussen", "-1")
    eintrag = await _einrichten(hass, freezer, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 2, "mindestabstand_global_s": 0,
        "aussentemperatur_entity": "sensor.aussen", "frost_versuche": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    fehler = async_capture_events(hass, f"{DOMAIN}_cover_failed")
    k = eintrag.runtime_data["buero"]
    gemeldet = []
    k.zentrale.benachrichtiger.melde = lambda anlass, name, text: gemeldet.append((anlass, text))
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    await _weiter(hass, freezer, 11)
    await _weiter(hass, freezer, 3600)
    assert len(oeffnen) == 1 and len(fehler) == 1
    assert len(gemeldet) == 1 and "Frost" in gemeldet[0][1]


@pytest.mark.parametrize("wert", ["nan", "unavailable", "inf"])
async def test_ungueltige_aussentemperatur_zaehlt_nicht_als_frost(hass, freezer, wert):
    hass.states.async_set("sensor.aussen", wert)
    eintrag = await _einrichten(hass, freezer, options={
        "verifikation_s": 10, "stopp_probe_prozent": 0, "verifikation_versuche": 1, "mindestabstand_global_s": 0,
        "aussentemperatur_entity": "sensor.aussen"})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    k = eintrag.runtime_data["buero"]
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    await _weiter(hass, freezer, 11)
    assert len(oeffnen) == 2  # wie ohne Frost gleich wiederholt
    (b,) = k.antriebstest_anzeige()["blockaden"]
    assert b["temp"] is None and b["frost"] is False
    assert any("Blockade: Position" in e["text"] for e in k.protokoll)


async def test_blockaden_bei_invertiertem_antrieb_in_anzeigesicht_und_nach_neuladen(hass, freezer):
    daten = _daten()
    daten["cover"] = {**daten["cover"], "invertiert": True}
    eintrag = await _einrichten(hass, freezer, daten=daten)
    k = eintrag.runtime_data["buero"]
    k._merke_blockade(0, 40.0, 3.5, False)  # HA-Sicht: sollte auf 0, steht auf 40
    await k._speichern()
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    (b,) = eintrag.runtime_data["buero"].antriebstest_anzeige()["blockaden"]
    assert b["ziel"] == 100 and b["position"] == 60 and b["temp"] == 3.5


async def test_verifikation_erfolgreich_keine_wiederholung(hass, freezer):
    from homeassistant.util import dt as dt_util

    await _einrichten(hass, freezer, options={"verifikation_s": 10, "stopp_probe_prozent": 0, "mindestabstand_global_s": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    fehler = async_capture_events(hass, f"{DOMAIN}_cover_failed")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})  # angekommen
    freezer.tick(timedelta(seconds=20))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert len(oeffnen) == 1 and fehler == []


async def test_letztes_ziel_ueberlebt_neuladen_kein_doppelter_befehl(hass, freezer):
    eintrag = await _einrichten(hass, freezer, options={"verifikation_s": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})  # der Antrieb ist angekommen
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, 5)
    assert len(oeffnen) == 1  # Ziel unverändert und Position stimmt: nicht erneut gesendet


# --- Fahrdienst: globaler Mindestabstand ------------------------------------------------------------


async def test_fahrdienst_haelt_mindestabstand_ein_und_verwirft_nichts():
    aufrufe: list[tuple[str, float]] = []

    async def async_call(domain, dienst, daten, blocking=False, context=None):
        aufrufe.append((dienst, asyncio.get_running_loop().time()))

    hass = SimpleNamespace(services=SimpleNamespace(async_call=async_call))
    dienst = Fahrdienst(hass, lambda: 0.2)
    await asyncio.gather(
        dienst.sende("open_cover", {"entity_id": "cover.a"}),
        dienst.sende("close_cover", {"entity_id": "cover.b"}),
        dienst.sende("open_cover", {"entity_id": "cover.c"}),
    )
    assert [a[0] for a in aufrufe] == ["open_cover", "close_cover", "open_cover"]
    abstaende = [aufrufe[i + 1][1] - aufrufe[i][1] for i in range(2)]
    assert all(a >= 0.18 for a in abstaende), abstaende


async def test_fahrdienst_ohne_abstand_wartet_nicht():
    aufrufe: list[float] = []

    async def async_call(domain, dienst, daten, blocking=False, context=None):
        aufrufe.append(asyncio.get_running_loop().time())

    hass = SimpleNamespace(services=SimpleNamespace(async_call=async_call))
    dienst = Fahrdienst(hass, lambda: 0)
    await asyncio.gather(*(dienst.sende("open_cover", {}) for _ in range(5)))
    assert len(aufrufe) == 5 and max(aufrufe) - min(aufrufe) < 0.1


async def test_fenster_standard_gilt_fuer_modi_mit_standard_auch_ohne_eigene_fensterzustaende(hass, freezer):
    """Ohne eigene Zustaende gilt „geoeffnet“; der Modus uebernimmt die Einstellung aus dem Reiter Fenster."""
    daten = _daten(
        fensterzustaende=[], fenster_modus=None, fenster_standard={"aktion": "position", "wert": 40},
        modi=[{
            "id": "schlaf", "typ": "begrenzer", "name": "Schlaf",
            "einstellungen": {"art": "fest", "fest_position": 10},
            "fenster_verhalten": {"standard": {"aktion": "standard"}, "pro_zustand": {}},
        }],
    )
    await _einrichten(hass, freezer, daten)
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await _testbetrieb_aus(hass)
    await _weiter(hass, freezer)
    assert [a.data["position"] for a in setze] == [10]  # Fenster zu: der Modus faehrt seine 10 %

    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert [a.data["position"] for a in setze] == [10, 40]  # offen: Einstellung aus dem Reiter Fenster
    assert hass.states.get(_id(hass, "sensor", "fensterzustand")).state == "geoeffnet"


async def test_gestoppter_koordinator_rechnet_und_plant_nichts_mehr(hass, freezer):
    """Ein schon angelaufener Timer darf nach dem Neuladen nicht mit dem alten Koordinator weiterrechnen."""
    eintrag = await _einrichten(hass, freezer)
    koordinator = eintrag.runtime_data["buero"]
    await koordinator.async_stop()
    koordinator.anfordern()
    assert koordinator._geplant is None
    await koordinator.async_berechne()
    koordinator._plane_nachlauf(datetime(2026, 11, 27, 20, 0, tzinfo=TZ))
    assert koordinator._wiederholen is None


@pytest.mark.parametrize(("optionen", "erwartet"), [({}, 60), ({"karten_zuklappen_s": 0}, 0), ({"karten_zuklappen_s": 120}, 120)])
async def test_hauptschalter_nennt_den_karten_die_zuklappzeit(hass, optionen, erwartet):
    eintrag = MockConfigEntry(domain=DOMAIN, title="Shuttermind", data={}, options=optionen)
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    zustand = hass.states.get(_zentrale_id(hass, "hauptschalter", eintrag))
    assert attribute_intern(zustand.attributes)["shuttermind_zuklappen_s"] == erwartet


# --- Stopp vor dem Ziel: Hand oder Hindernis? (Probe-Fahrt) -------------------------------------------

_PROBE_OPTIONEN = {"verifikation_s": 10, "verifikation_versuche": 2, "mindestabstand_global_s": 0}


async def test_stopp_probe_von_hand_angehalten_faehrt_zurueck_ohne_nachfahren(hass, freezer):
    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    k = eintrag.runtime_data["buero"]
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1  # Fahrt auf 100 %, der Rollladen bleibt bei 60 % stehen
    await _weiter(hass, freezer, 11)
    assert [a.data["position"] for a in positionen] == [65]  # Probe-Fahrt
    hass.states.async_set(COVER, "open", {"current_position": 65, "supported_features": 15})  # er folgt: nur angehalten
    await _weiter(hass, freezer, 70)
    assert [a.data["position"] for a in positionen] == [65, 60]  # zurück an die Stopp-Position
    assert len(oeffnen) == 1  # und kein Nachfahren gegen die Hand
    assert any("Von Hand angehalten bei 60 %" in e["text"] for e in k.protokoll)


async def test_stopp_probe_rueckfahrt_entfaellt_bei_gesperrtem_hauptschalter(hass, freezer):
    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    k = eintrag.runtime_data["buero"]
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    await _weiter(hass, freezer, 11)
    assert [a.data["position"] for a in positionen] == [65]  # Probe-Fahrt
    k._sperrgrund = lambda: "Hauptschalter aus"  # geht während der Probe aus
    hass.states.async_set(COVER, "open", {"current_position": 65, "supported_features": 15})
    await _weiter(hass, freezer, 70)
    assert [a.data["position"] for a in positionen] == [65]  # keine Rückfahrt
    assert any("Rückfahrt an die Stopp-Position entfällt" in e["text"] for e in k.protokoll)


async def test_stopp_probe_startet_nicht_bei_nur_befehle_alarm_wetterschutz_oder_wiederholung(hass, freezer):
    from custom_components.shuttermind.logic.ausgabe import Fahrbefehl

    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    async_mock_service(hass, "cover", "set_cover_position")
    k = eintrag.runtime_data["buero"]
    befehl = Fahrbefehl("close", None, 0)
    k._markiere_eigene_fahrt = lambda *a, **kw: None
    assert await k._starte_probe(befehl, 60) is True  # Ausgangslage: die Probe startet
    k._stopp_probe = None
    k._probe_fuer = None
    k.rollladen.cover.handbedienung = "befehle"  # Handbedienung am Antrieb gar nicht erwartet
    assert await k._starte_probe(befehl, 60) is False
    k.rollladen.cover.handbedienung = None  # leerer Wert verhält sich wie „Auch am Antrieb selbst“
    assert await k._starte_probe(befehl, 60) is True
    k._stopp_probe = None
    k._probe_fuer = None
    alt = k.entscheidung
    k.entscheidung = SimpleNamespace(gesperrt=True)  # Alarm
    assert await k._starte_probe(befehl, 60) is False
    k.entscheidung = alt
    k._wetter_zwingend = lambda: True  # Wetterschutz
    assert await k._starte_probe(befehl, 60) is False


async def test_stopp_probe_kennzeichen_ueberlebt_das_neuladen(hass, freezer):
    from custom_components.shuttermind.logic.ausgabe import Fahrbefehl

    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    k = eintrag.runtime_data["buero"]
    befehl = Fahrbefehl("close", None, 0)
    k._letzter_befehl_obj = befehl
    k._pruefung_um = dt_util.utcnow() + timedelta(seconds=30)
    k._probe_fuer = befehl  # die Probe lief schon
    daten = k._kontrolle_zu_dict()
    assert daten["probe"] is True
    k._probe_fuer = None
    k._lade_kontrolle(daten)
    assert k._probe_fuer is k._letzter_befehl_obj  # nach dem Neuladen keine zweite Probe


async def test_stopp_probe_rueckfahrt_entfaellt_im_motorschutz(hass, freezer):
    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    k = eintrag.runtime_data["buero"]
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    assert len(oeffnen) == 1
    await _weiter(hass, freezer, 11)
    assert [a.data["position"] for a in positionen] == [65]
    k._motorschutz_bis = lambda befehl, jetzt: dt_util.utcnow() + timedelta(minutes=5)
    hass.states.async_set(COVER, "open", {"current_position": 65, "supported_features": 15})
    await _weiter(hass, freezer, 70)
    assert [a.data["position"] for a in positionen] == [65]
    assert any("Rückfahrt an die Stopp-Position entfällt" in e["text"] for e in k.protokoll)


async def test_stopp_probe_hindernis_laeuft_den_normalen_ablauf(hass, freezer):
    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    k = eintrag.runtime_data["buero"]
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    await _weiter(hass, freezer, 11)
    assert [a.data["position"] for a in positionen] == [65]
    await _weiter(hass, freezer, 70)  # Position bleibt bei 60 %: es hält etwas fest
    assert any("Hindernis bei 60 %" in e["text"] for e in k.protokoll)
    assert len(oeffnen) >= 2  # der Befehl wird wie bisher wiederholt
    assert [a.data["position"] for a in positionen] == [65]  # keine zweite Probe


async def test_stopp_probe_aus_ohne_probe(hass, freezer):
    eintrag = await _einrichten(hass, freezer, options={**_PROBE_OPTIONEN, "stopp_probe_prozent": 0})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    await _weiter(hass, freezer, 11)
    assert positionen == [] and len(oeffnen) == 2  # wie bisher: Befehl wiederholen
    assert eintrag.runtime_data["buero"].zentrale.stopp_probe_prozent == 0


async def test_stopp_probe_faehrt_auch_bei_frost_erst_dann_gilt_der_frostfall(hass, freezer):
    hass.states.async_set("sensor.aussen", "-1")
    eintrag = await _einrichten(hass, freezer, options={
        **_PROBE_OPTIONEN, "aussentemperatur_entity": "sensor.aussen", "frost_pause_min": 30, "frost_versuche": 1})
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    k = eintrag.runtime_data["buero"]
    gemeldet = []
    k.zentrale.benachrichtiger.melde = lambda anlass, name, text: gemeldet.append((anlass, text))
    await _testbetrieb_aus(hass)
    hass.states.async_set(KONTAKT, "on")
    await _weiter(hass, freezer)
    await _weiter(hass, freezer, 11)
    assert [a.data["position"] for a in positionen] == [65]  # die Probe fährt auch bei Frost
    await _weiter(hass, freezer, 70)  # sie kommt nicht weiter: jetzt der Frostfall, ohne „von Hand“ als Möglichkeit
    assert any("Frost oder Hindernis" in e["text"] for e in k.protokoll)
    assert gemeldet and "festgefroren oder blockiert" in gemeldet[0][1]
    assert len(oeffnen) == 1  # bei Frost nicht gleich nachfahren (Standard)


async def test_stopp_probe_alarm_oder_neuer_befehl_verwirft_sie(hass, freezer):
    from custom_components.shuttermind.logic.ausgabe import Fahrbefehl

    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    k = eintrag.runtime_data["buero"]
    probe = Fahrbefehl("set_position", 55, 55)
    k._stopp_probe = {"befehl": Fahrbefehl("close", None, 0), "probe_befehl": probe, "stopp": 60, "probe": 55, "bis": None}
    async_mock_service(hass, "cover", "close_cover")
    await k._sende(Fahrbefehl("close", None, 30))  # die Automatik will inzwischen etwas anderes
    assert k._stopp_probe is None


async def test_stopp_probe_urteil_anders_bei_bedienung_waehrend_der_probe(hass, freezer):
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.shuttermind.logic.ausgabe import Fahrbefehl

    eintrag = await _einrichten(hass, freezer, options=dict(_PROBE_OPTIONEN))
    k = eintrag.runtime_data["buero"]
    positionen = async_mock_service(hass, "cover", "set_cover_position")
    aufrufe = []
    k._handbedienung = lambda quelle, zusatz=None, oeffnet=True, vorgabe=None: aufrufe.append(oeffnet)
    original = Fahrbefehl("close", None, 0)
    k._stopp_probe = {"befehl": original, "probe_befehl": Fahrbefehl("set_position", 55, 55), "stopp": 60, "probe": 55,
                      "bis": dt_util.utcnow() - timedelta(seconds=1)}
    await k._werte_probe_aus(10)  # deutlich über die Probe hinaus: jemand anderes hat bedient
    assert positionen == [] and aufrufe == [False] and k._stopp_probe is None  # keine Rückfahrt, Handbedienung (zu)


async def test_stopp_probe_invertierter_antrieb_meldet_die_richtung_im_sinn_des_rollladens(hass, freezer):
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.shuttermind.logic.ausgabe import Fahrbefehl

    daten = _daten()
    daten["cover"] = {**daten["cover"], "invertiert": True}
    eintrag = await _einrichten(hass, freezer, daten=daten, options=dict(_PROBE_OPTIONEN))
    k = eintrag.runtime_data["buero"]
    async_mock_service(hass, "cover", "set_cover_position")
    aufrufe = []
    k._handbedienung = lambda quelle, zusatz=None, oeffnet=True, vorgabe=None: aufrufe.append(oeffnet)
    k._stopp_probe = {"befehl": Fahrbefehl("set_position", 100, 100), "probe_befehl": Fahrbefehl("set_position", 65, 65),
                      "stopp": 60, "probe": 65, "bis": dt_util.utcnow() - timedelta(seconds=1)}
    await k._werte_probe_aus(65)  # Antrieb fährt von 60 auf 100 = für den Rollladen zu (invertiert), er wurde angehalten
    assert aufrufe == [False]
