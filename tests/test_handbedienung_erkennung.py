# ruff: noqa: F811
"""Woran Handbedienung erkannt wird: falsche und späte Meldungen des Antriebs, nur Befehle, Pause beenden.

Beispielhafte Meldungsfolgen eines Dachfensters.
"""
from datetime import timedelta

import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er

from .test_manuell import COVER, _id, _weiter, beobachte, start  # noqa: F401
from .test_schlummer_e2e import _daten, _latch, _t, _zu


def _melde(hass, zustand, position):
    hass.states.async_set(COVER, zustand, {"current_position": position, "supported_features": 15})


async def _meldungen(hass, *folge):
    for zustand, position in folge:
        _melde(hass, zustand, position)
        await hass.async_block_till_done()


def _pause(hass):
    return hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


def _befehle():
    daten = _daten()
    daten["cover"]["handbedienung"] = "befehle"
    return daten


async def _abends_zu(hass, freezer, start, daten):
    await start(daten)
    schliessen, oeffnen = beobachte(hass, "close_cover"), beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1 and _latch(hass).state == "set"
    return schliessen, oeffnen


# --- Rückmeldungen des Antriebs (Vorgabe) ------------------------------------------------------


async def test_spaete_korrektur_der_position_ist_keine_handbedienung(hass, freezer, start):
    schliessen, oeffnen = await _abends_zu(hass, freezer, start, _daten())
    await _meldungen(hass, ("closing", 100), ("closing", 0), ("closing", 16), ("open", 16), ("closing", 17), ("closing", 0))
    await _weiter(hass, freezer, _t(27, 20, 17))  # eine Viertelstunde später die wahre Position
    await _meldungen(hass, ("closing", 16), ("closing", 14), ("open", 17))
    await _weiter(hass, freezer, _t(27, 20, 18))
    assert _latch(hass).state == "set" and not _pause(hass)
    assert oeffnen == []
    # die Fahrtkontrolle bleibt zuständig: sie schließt noch einmal
    await _weiter(hass, freezer, _t(27, 20, 25))
    assert len(schliessen) >= 2 and oeffnen == []


async def test_zweite_meldung_am_fahrtende_ist_keine_handbedienung(hass, freezer, start):
    await _abends_zu(hass, freezer, start, _daten())
    await _meldungen(hass, ("closing", 100), ("closing", 0), ("open", 14), ("open", 17))
    await _weiter(hass, freezer, _t(27, 20, 2))
    assert _latch(hass).state == "set" and not _pause(hass)


async def test_oeffnen_von_hand_nach_der_fahrt_wird_weiter_erkannt(hass, freezer, start):
    await _abends_zu(hass, freezer, start, _daten())
    await _meldungen(hass, ("closing", 100), ("closed", 0))
    await _weiter(hass, freezer, _t(27, 20, 5))
    await _meldungen(hass, ("opening", 0), ("opening", 30), ("open", 60))
    await _weiter(hass, freezer, _t(27, 20, 6))
    assert _latch(hass).state == "clear"


# --- Nur Befehle in Home Assistant -------------------------------------------------------------


async def test_bei_befehlen_zaehlen_meldungen_nie(hass, freezer, start):
    _, oeffnen = await _abends_zu(hass, freezer, start, _befehle())
    await _meldungen(hass, ("closed", 0))
    await _weiter(hass, freezer, _t(27, 20, 30))
    await _meldungen(hass, ("open", 100))
    await _weiter(hass, freezer, _t(27, 20, 31))
    assert _latch(hass).state == "set" and not _pause(hass) and oeffnen == []


@pytest.mark.parametrize("ziel", ["entitaet", "bereich"])
async def test_direktes_oeffnen_des_covers_hebt_den_latch_auf(hass, freezer, start, ziel):
    bereich = ar.async_get(hass).async_create("Büro")
    register = er.async_get(hass)
    register.async_get_or_create("cover", "velux", "1", suggested_object_id="buero")
    register.async_update_entity(COVER, area_id=bereich.id)
    await _abends_zu(hass, freezer, start, _befehle())
    daten = {"entity_id": COVER} if ziel == "entitaet" else {"area_id": bereich.id}
    await hass.services.async_call("cover", "open_cover", daten, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 2))
    assert _latch(hass).state == "clear"


async def test_direktes_schliessen_laesst_den_latch_und_fremde_cover_zaehlen_nicht(hass, freezer, start):
    await _abends_zu(hass, freezer, start, _befehle())
    await hass.services.async_call("cover", "close_cover", {"entity_id": COVER}, blocking=True)
    await hass.services.async_call("cover", "open_cover", {"entity_id": "cover.anderes"}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 2))
    assert _latch(hass).state == "set" and not _pause(hass)


async def test_direkter_befehl_startet_die_pause_ohne_latch(hass, freezer, start):
    await start(_befehle())
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": COVER, "position": 40}, blocking=True)
    await _weiter(hass, freezer, _t(27, 14, 1))
    assert _pause(hass)


# --- Pause beenden gibt Zeit- und Schlummermodus wieder frei -------------------------------------


@pytest.mark.parametrize("weg", ["knopf", "schalter"])
async def test_pause_beenden_setzt_den_schlummermodus_wieder(hass, freezer, start, weg):
    schliessen, oeffnen = await _abends_zu(hass, freezer, start, _daten(zeit=True))
    _zu(hass)
    raum = _id(hass, "cover", "raum_cover")
    await _weiter(hass, freezer, _t(27, 20, 5))
    await hass.services.async_call("cover", "open_cover", {"entity_id": raum}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 10))
    assert _latch(hass).state == "clear" and not _pause(hass)
    _melde(hass, "open", 100)
    await _weiter(hass, freezer, _t(27, 20, 15))
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 50}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 16))
    assert _pause(hass)
    _melde(hass, "open", 50)
    await _weiter(hass, freezer, _t(27, 20, 20))
    schliessen.clear()
    oeffnen.clear()
    if weg == "knopf":
        await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "pause_beenden")}, blocking=True)
    else:
        await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_manuell")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 20) + timedelta(seconds=30))
    assert _latch(hass).state == "set"
    assert len(schliessen) == 1 and oeffnen == []
