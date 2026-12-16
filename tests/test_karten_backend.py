"""Grundlage der Karten: Rollen-Attribute an allen Entitäten und die Reset-Knöpfe."""
# ruff: noqa: F811
from datetime import datetime

from homeassistant.helpers import entity_registry as er

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_manuell import (  # noqa: F401 - Fixture `start` und Helfer wiederverwenden
    COVER,
    TZ,
    WAND,
    _daten,
    _id,
    _weiter,
    start,
)


def _alle_entitaeten(hass):
    return [s for s in hass.states.async_all() if "shuttermind_rolle" in attribute_intern(s.attributes)]


async def test_alle_entitaeten_tragen_rolle_und_rollladen(hass, start):
    await start(_daten(ende=[], spielschutz={"aktiv": True}, wandschalter=WAND))
    rollen = {attribute_intern(s.attributes)["shuttermind_rolle"] for s in _alle_entitaeten(hass)}
    for erwartet in (
        "automatik", "testbetrieb", "status", "aktiver_modus", "fensterzustand", "naechste_aenderung",
        "manuell_bis", "gesperrt_bis", "raum_cover", "pause_beenden", "sperre_aufheben", "reset",
        "modus_manuell", "modus_zeit", "hauptschalter", "reset_alle",
    ):
        assert erwartet in rollen, erwartet
    for s in _alle_entitaeten(hass):
        if attribute_intern(s.attributes)["shuttermind_rolle"] not in ("hauptschalter", "reset_alle"):
            assert attribute_intern(s.attributes)["shuttermind_rollladen"] == "buero"
    modus = hass.states.get(_id(hass, "switch", "modus_zeit"))
    assert attribute_intern(modus.attributes)["shuttermind_modus"] == "zeit"


async def test_vorhandene_attribute_bleiben_erhalten(hass, freezer, start):
    await start(_daten(ende=[]))
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 5, tzinfo=TZ))
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(status.attributes)["shuttermind_rolle"] == "status"
    assert "ziel_position" in attribute_intern(status.attributes)  # eigene Attribute weiter vorhanden
    raum = hass.states.get(_id(hass, "cover", "raum_cover"))
    assert attribute_intern(raum.attributes)["original"] == COVER


async def test_reset_knopf_vergisst_pause_und_sperre(hass, freezer, start):
    ereignisse = []
    hass.bus.async_listen(f"{DOMAIN}_reset", lambda e: ereignisse.append(e.data))
    await start(_daten(ende=[], spielschutz={"aktiv": True, "anzahl": 2}))
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    raum = _id(hass, "cover", "raum_cover")
    for _ in range(2):
        await hass.services.async_call("cover", "open_cover", {"entity_id": raum}, blocking=True)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state != "unknown"

    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state == "unknown"
    assert ereignisse and ereignisse[0]["name"] == "Büro OG"


async def test_reset_behaelt_schalter(hass, start):
    await start(_daten(ende=[]))
    modus = _id(hass, "switch", "modus_zeit")
    testbetrieb = _id(hass, "switch", "testbetrieb")
    await hass.services.async_call("switch", "turn_off", {"entity_id": modus}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": testbetrieb}, blocking=True)
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(modus).state == "off"
    assert hass.states.get(testbetrieb).state == "off"


async def test_zentraler_reset_wirkt_auf_alle_rollllaeden(hass, freezer, start):
    await start(_daten(ende=[]))
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, 5, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"
    reset_alle = next(
        e.entity_id for e in er.async_get(hass).entities.values() if e.unique_id.endswith("_reset_alle")
    )
    await hass.services.async_call("button", "press", {"entity_id": reset_alle}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
