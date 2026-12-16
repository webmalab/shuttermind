"""Das Panel wird in der Seitenleiste angemeldet und die Datei wird ausgeliefert."""
import pytest
from homeassistant.components import frontend
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.verwaltung import PANEL_URL, STATIC_URL

pytest.importorskip("hass_frontend", reason="home-assistant-frontend nicht installiert")


async def test_panel_ist_angemeldet_und_datei_wird_ausgeliefert(hass: HomeAssistant, hass_client):
    assert await async_setup_component(hass, "frontend", {})
    assert await async_setup_component(hass, "panel_custom", {})
    eintrag = MockConfigEntry(domain=DOMAIN, title="Shuttermind", data={})
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()

    assert frontend.async_panel_exists(hass, PANEL_URL)
    panel = hass.data[frontend.DATA_PANELS][PANEL_URL]
    assert panel.require_admin is True
    assert panel.sidebar_title == "Shuttermind"

    client = await hass_client()
    antwort = await client.get(f"{STATIC_URL}/panel.js")
    assert antwort.status == 200
    text = await antwort.text()
    assert 'customElements.define("shuttermind-panel"' in text

    # Die Karten-Datei wird für ALLE Benutzer geladen (nicht nur für Administratoren) und ausgeliefert
    assert any("shuttermind-karten.js" in url for url in hass.data[frontend.DATA_EXTRA_MODULE_URL].urls)
    antwort = await client.get(f"{STATIC_URL}/shuttermind-karten.js")
    assert antwort.status == 200
    text = await antwort.text()
    assert 'definiere("shuttermind-card"' in text and 'definiere("shuttermind-admin-card"' in text and 'definiere("shuttermind-karte"' in text

    # Entfernen der Zentrale nimmt das Panel wieder weg
    assert await hass.config_entries.async_remove(eintrag.entry_id)
    await hass.async_block_till_done()
    assert not frontend.async_panel_exists(hass, PANEL_URL)
