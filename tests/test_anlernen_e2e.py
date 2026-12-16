"""Wandschalter anlernen in Home Assistant: Aufnahme, Auswertung, Ruhe der Taster, Betrieb mit Angelerntem."""
import asyncio

from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.manuell import Wandschalter

from . import test_betrieb

TEXT = {
    "id": "w", "name": "Flur", "auf_entity": "sensor.aktion", "zu_entity": "sensor.aktion",
    "angelernt": {
        "auf": {"quell_entity": "sensor.aktion", "typ": "text", "kurz": "up_single", "lang": "up_hold"},
        "zu": {"quell_entity": "sensor.aktion", "typ": "text", "kurz": "down_single", "lang": "down_hold"},
    },
}


def test_ohne_anlernen_wie_bisher_und_kein_zusatzfeld():
    w = Wandschalter.aus_dict({"id": "w", "auf_entity": "event.auf", "zu_entity": None})
    assert "angelernt" not in w.zu_dict()
    arten = ["press_short", "press_long", "press_long_release"]
    assert w.ausgeloest("event.auf", "a", "b", "press_short", arten) == "auf"
    assert w.ausgeloest("event.auf", "a", "b", "press_long", arten) is None


def test_angelernte_meldungen_auch_mit_fremden_namen():
    w = Wandschalter.aus_dict({"id": "w", "auf_entity": "event.auf", "angelernt": {
        "auf": {"quell_entity": "event.auf", "typ": "ereignis", "kurz": "tipp", "lang": "gehalten_ende"}}})
    assert w.ausgeloest("event.auf", "a", "b", "tipp") == "auf"
    assert w.ausgeloest("event.auf", "a", "b", "gehalten_anfang") is None  # sonst zählte lang doppelt
    assert w.ausgeloest("event.auf", "a", "b", "gehalten_ende") == "auf"


def test_text_sensor_eine_entitaet_fuer_beide_richtungen_und_eigene_lang_entitaet():
    w = Wandschalter.aus_dict(TEXT)
    assert w.pruefe(1) == []
    assert w.ausgeloest("sensor.aktion", "", "down_hold") == "zu"
    assert w.ausgeloest("sensor.aktion", "", "up_single") == "auf"
    assert w.ausgeloest("sensor.aktion", "", "irgendwas") is None
    w = Wandschalter.aus_dict({"id": "w", "auf_entity": "event.kurz", "angelernt": {
        "auf": {"quell_entity": "event.kurz", "typ": "zwei_entitaeten", "lang_entity": "event.lang"}}})
    assert w.entitaeten() == [("auf", "event.kurz"), ("auf", "event.lang")]
    assert w.ausgeloest("event.lang", "a", "b", "x") == "auf"


def test_angelerntes_gilt_nicht_mehr_nach_wechsel_der_entitaet():
    w = Wandschalter.aus_dict({**TEXT, "auf_entity": "binary_sensor.neu"})
    assert w.gelernt("auf") is None and w.gelernt("zu")
    assert w.ausgeloest("binary_sensor.neu", "off", "on") == "auf"


def test_text_sensor_ohne_anlernen_bleibt_ungueltig():
    w = Wandschalter.aus_dict({"id": "w", "auf_entity": "sensor.aktion"})
    assert "wird nicht unterstützt" in w.pruefe(1)[0]


async def _start(hass, freezer=None):
    if freezer is not None:
        freezer.move_to("2026-11-27 13:00:00+00:00")
    hass.states.async_set("cover.a", "open", {"current_position": 60, "supported_features": 15})
    modus = {"id": "manuell", "typ": "manuell", "name": "Manuell", "einstellungen": {
        "wandschalter": [{"id": "w", "name": "Flur", "auf_entity": "binary_sensor.auf"}]}}
    daten = test_betrieb._daten(name="a", cover={"entity_id": "cover.a"}, kontakte=[], fensterzustaende=[],
                                modi=[modus], testbetrieb=False)
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0},
        subentries_data=[ConfigSubentryData(data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="a",
                                            subentry_id="a", unique_id="a")],
    )
    eintrag.add_to_hass(hass)
    hass.states.async_set("binary_sensor.auf", "off")
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def test_aufnehmen_auswerten_und_taster_ruhen(hass, hass_ws_client):
    auf = async_mock_service(hass, "cover", "open_cover")
    fahrten = async_mock_service(hass, "cover", "set_cover_position")
    await _start(hass)
    ws = await hass_ws_client(hass)

    async def druecke(dauer):
        await ws.send_json_auto_id({"type": f"{DOMAIN}/anlernen", "aktion": "aufnehmen", "rollladen_id": "a",
                                    "ruhe_s": 0.2, "ruhe_an_s": 2, "hoechstens_s": 5})
        await asyncio.sleep(0.05)
        hass.states.async_set("sensor.temperatur", "20.5", {"device_class": "temperature"})
        hass.states.async_set("binary_sensor.auf", "on")
        await asyncio.sleep(dauer)
        hass.states.async_set("binary_sensor.auf", "off")
        return (await ws.receive_json())["result"]

    vorher = len(auf) + len(fahrten)
    aufnahmen = {}
    for schritt, dauer in (("kurz", 0.05), ("lang", 0.9), ("kurz2", 0.05)):
        antwort = await druecke(dauer)
        assert antwort["ok"] and antwort["antrieb_gefahren"] is False
        assert [m["zustand"] for m in antwort["meldungen"]] == ["on", "off"]
        aufnahmen[schritt] = antwort["meldungen"]
    await hass.async_block_till_done()
    assert len(auf) + len(fahrten) == vorher  # die Taster ruhen währenddessen

    await ws.send_json_auto_id({"type": f"{DOMAIN}/anlernen", "aktion": "auswerten",
                                "aufnahmen": {"auf": aufnahmen}, "antworten": {"eine_taste": False}})
    ergebnis = (await ws.receive_json())["result"]["ergebnis"]
    assert ergebnis["tasten"]["auf"]["typ"] == "dauer" and ergebnis["unterstuetzt"]
    assert ergebnis["uebernahme"]["auf_entity"] == "binary_sensor.auf"

    await ws.send_json_auto_id({"type": f"{DOMAIN}/anlernen", "aktion": "beenden"})
    assert (await ws.receive_json())["result"]["ok"]
    assert not hass.data[DOMAIN][next(iter(hass.data[DOMAIN]))].anlernt_gerade()


async def test_cover_faehrt_beim_druecken_und_bus_ereignis(hass, hass_ws_client):
    async_mock_service(hass, "cover", "set_cover_position")
    await _start(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/anlernen", "aktion": "aufnehmen", "rollladen_id": "a",
                                "ruhe_s": 0.2, "hoechstens_s": 3})
    await asyncio.sleep(0.05)
    hass.states.async_set("cover.a", "opening", {"current_position": 61, "supported_features": 15})
    hass.bus.async_fire("zha_event", {"device_ieee": "aa", "command": "on"})
    antwort = (await ws.receive_json())["result"]
    assert antwort["antrieb_gefahren"] is True
    assert [(m["entity_id"], m["event_type"]) for m in antwort["meldungen"]] == [("bus:zha_event:aa", "on")]
