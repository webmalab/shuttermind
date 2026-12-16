# ruff: noqa: F811
"""Logbuch: Setzen und Aufheben des Schlummermodus-Latch erscheinen mit Grund."""
import pytest
from homeassistant.setup import async_setup_component

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logbook import async_describe_events

from .test_manuell import COVER, _id, _weiter, beobachte, start  # noqa: F401
from .test_schlummer_e2e import _daten, _t, _zu


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Der Recorder (für das Logbuch) muss vor Home Assistant eingerichtet werden."""
    yield


def _beschreiber(hass):
    gemerkt = {}
    async_describe_events(hass, lambda domain, ereignis, funktion: gemerkt.update({(domain, ereignis): funktion}))
    return gemerkt[(DOMAIN, f"{DOMAIN}_slumber_latch")]


async def test_setzen_und_aufheben_stehen_mit_grund_im_logbuch(hass, freezer, start):
    ereignisse = []
    hass.bus.async_listen(f"{DOMAIN}_slumber_latch", ereignisse.append)
    await start(_daten())
    beobachte(hass, "close_cover")
    beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(27, 20, 5))
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "open_cover", {"entity_id": raum}, blocking=True)
    await hass.async_block_till_done()

    beschreibe = _beschreiber(hass)
    eintraege = [beschreibe(e) for e in ereignisse]
    assert [e["message"] for e in eintraege] == [
        "Schlummermodus: gesetzt – Auslöser erreicht",
        "Schlummermodus: aufgehoben – Handbedienung per Raum-Cover oder Gruppe",
    ]
    assert {e["name"] for e in eintraege} == {"Büro OG"}
    assert {e["entity_id"] for e in eintraege} == {COVER}


async def test_home_assistant_findet_die_logbuch_beschreibung(hass, freezer, start):
    assert await async_setup_component(hass, "logbook", {})
    await start(_daten())
    await hass.async_block_till_done()
    assert f"{DOMAIN}_slumber_latch" in hass.data["logbook"].external_events
