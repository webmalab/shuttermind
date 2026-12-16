"""Rauchtest: Zentrale lässt sich einrichten; Rollläden gibt es als Unter-Einträge, angelegt nur im Panel."""
from types import MappingProxyType

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN


async def test_zentrale_ueber_dialog_und_kein_rollladen_formular(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    zentrale = result["result"]
    await hass.async_block_till_done()
    assert zentrale.state == config_entries.ConfigEntryState.LOADED
    # Die Integrationsseite bietet weder „hinzufügen“ noch „ändern“ an
    assert zentrale.supported_subentry_types == {}

    # Ein Rollladen als Unter-Eintrag (wie vom Panel angelegt) läuft trotzdem samt Gerät
    unter = config_entries.ConfigSubentry(
        data=MappingProxyType({"name": "Büro OG", "cover": {"entity_id": "cover.buero"}, "standardposition": 100}),
        subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", unique_id="buero_og",
    )
    hass.config_entries.async_add_subentry(zentrale, unter)
    await hass.async_block_till_done()
    assert zentrale.state == config_entries.ConfigEntryState.LOADED
    assert any(g.name == "Büro OG" for g in dr.async_entries_for_config_entry(dr.async_get(hass), zentrale.entry_id))

    assert await hass.config_entries.async_remove(zentrale.entry_id)
    await hass.async_block_till_done()
