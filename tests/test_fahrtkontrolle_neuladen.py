# ruff: noqa: F811
"""Die offene Fahrtkontrolle übersteht ein Neuladen (Speichern im Panel)."""
from .test_manuell import COVER, _daten, _id, _weiter, beobachte, start  # noqa: F401
from .test_schlummer_e2e import _t


def _melde(hass, position):
    hass.states.async_set(COVER, "open", {"current_position": position, "supported_features": 15})


async def _zufahren_ohne_wirkung(hass, freezer, start):
    eintrag = await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1
    _melde(hass, 88)  # der Antrieb bleibt oben
    await hass.async_block_till_done()
    return eintrag, schliessen


async def _neu_laden(hass, eintrag):
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()


async def test_nach_dem_neuladen_wird_der_befehl_wiederholt(hass, freezer, start):
    eintrag, schliessen = await _zufahren_ohne_wirkung(hass, freezer, start)
    await _neu_laden(hass, eintrag)
    await _weiter(hass, freezer, _t(27, 20, 4))
    assert len(schliessen) == 2


async def test_die_zahl_der_versuche_bleibt_erhalten(hass, freezer, start):
    eintrag, schliessen = await _zufahren_ohne_wirkung(hass, freezer, start)
    await _weiter(hass, freezer, _t(27, 20, 4))  # 1. Wiederholung
    await _neu_laden(hass, eintrag)
    for minute in (7, 10, 13, 16):
        await _weiter(hass, freezer, _t(27, 20, minute))
    assert len(schliessen) == 3  # Befehl + 2 Wiederholungen, nicht mehr


async def test_nach_bedienung_von_hand_bleibt_die_kontrolle_abgebrochen(hass, freezer, start):
    eintrag, schliessen = await _zufahren_ohne_wirkung(hass, freezer, start)
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 60}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 2))  # Handbedienung: Pause beginnt, die Kontrolle ist abgebrochen
    await _neu_laden(hass, eintrag)
    await _weiter(hass, freezer, _t(27, 20, 6))
    assert len(schliessen) == 1
