# ruff: noqa: F811
"""Wandschalter-Aktionen zum Aufheben im simulierten Home Assistant: Schlummermodus, Hitzeschutz, alles."""
from .test_hitzeschutz_e2e import _daten as hitze_daten
from .test_hitzeschutz_e2e import _t as sommer
from .test_hitzeschutz_e2e import _weiter as hitze_weiter
from .test_hitzeschutz_e2e import start as hitze_start  # noqa: F401
from .test_manuell import _druck, _gelernt, _weiter, start  # noqa: F401
from .test_schlummer_e2e import _daten as schlummer_daten
from .test_schlummer_e2e import _latch, _protokoll, _t, _zu


def _schalter(aktion):
    return [{"id": "flur", "name": "Flur", "auf_entity": "event.auf", "zu_entity": "event.zu",
             "angelernt": {**_gelernt("auf", "event.auf"), **_gelernt("zu", "event.zu")},
             "aktionen": {"auf": {"kurz": aktion}}}]


def _unbetaetigt(hass):
    hass.states.async_set("event.auf", "unknown")
    hass.states.async_set("event.zu", "unknown")


def _manuell(daten, aktion):
    modus = next((m for m in daten["modi"] if m["id"] == "manuell"), None)
    if modus is None:
        modus = {"id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
                 "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
                 "einstellungen": {"ende_ereignisse": [], "max_stunden": 12}}
        daten["modi"].insert(0, modus)
    modus["einstellungen"]["wandschalter"] = _schalter(aktion)
    return daten


async def test_taste_hebt_den_schlummermodus_auf(hass, freezer, start):
    _unbetaetigt(hass)
    await start(_manuell(schlummer_daten(), "schlummer_aufheben"))
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    assert _latch(hass).state == "set"
    _druck(hass, "auf")
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _t(27, 20, 10))
    assert _latch(hass).state == "clear"  # und wird durch denselben Auslöser nicht neu gesetzt
    assert any(e["ereignis"] == "aufgehoben" and e.get("grund") == "Wandschalter" for e in _protokoll(hass))


async def _hitze(hass, freezer, hitze_start, aktion):
    _unbetaetigt(hass)
    eintrag = await hitze_start(_manuell(hitze_daten(), aktion))
    await hitze_weiter(hass, freezer, sommer(12, 5, 30))  # Hitzeschutz wirkt
    return eintrag.runtime_data["buero"]


async def test_taste_setzt_den_hitzeschutz_aus_und_wieder_ein(hass, freezer, hitze_start):
    koordinator = await _hitze(hass, freezer, hitze_start, "hitze_aussetzen")
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert koordinator.hitze_ausgesetzt
    await hitze_weiter(hass, freezer, sommer(12, 10))
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert not koordinator.hitze_ausgesetzt


async def test_alles_aufheben_nimmt_das_aussetzen_nicht_zurueck(hass, freezer, hitze_start):
    koordinator = await _hitze(hass, freezer, hitze_start, "alles_aufheben")
    for minute in (6, 10):
        await hitze_weiter(hass, freezer, sommer(12, minute))
        _druck(hass, "auf")
        await hass.async_block_till_done()
        assert koordinator.hitze_ausgesetzt
