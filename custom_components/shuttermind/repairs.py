"""Reparaturen: fehlende oder deaktivierte Entität ersetzen, Plausibilitätshinweis ausblenden."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import DOMAIN
from .logic.sicherung import domains_zu
from .logic.sprache import tr
from .reparaturen import PRAEFIX_PLAUSIBEL, async_ersetze, plausibel_geaendert


class EntitaetErsetzen(RepairsFlow):
    def __init__(self, daten: dict[str, Any]) -> None:
        self._daten = daten

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_ersetzen()

    async def async_step_ersetzen(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        alt = self._daten["entity_id"]
        if user_input is not None:
            neu = user_input["neu"]
            entry = self.hass.config_entries.async_get_entry(self._daten["entry_id"])
            if entry is None:
                return self.async_abort(reason="zentrale_fehlt")
            if neu != alt:
                await async_ersetze(self.hass, entry, alt, neu, tr("Entität ersetzt (Reparatur)"))
            return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="ersetzen",
            data_schema=vol.Schema({vol.Required("neu"): EntitySelector(EntitySelectorConfig(domain=domains_zu(alt)))}),
            description_placeholders={"entity": alt, "orte": self._daten.get("orte", "")},
        )


class HinweisAusblenden(RepairsFlow):
    """Die Einstellung ist so gewollt: Hinweis ausblenden (wie im Panel), bis sich sein Text ändert."""

    def __init__(self, daten: dict[str, Any]) -> None:
        self._daten = daten

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_ausblenden()

    async def async_step_ausblenden(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            zentrale = self.hass.data.get(DOMAIN, {}).get(self._daten.get("entry_id"))
            if zentrale is None:
                return self.async_abort(reason="zentrale_fehlt")
            await zentrale.async_blende_aus(self._daten["rollladen_id"], self._daten["schluessel"], self._daten["text"])
            plausibel_geaendert(self.hass)
            return self.async_create_entry(data={})
        entry = self.hass.config_entries.async_get_entry(self._daten.get("entry_id", ""))
        sub = entry.subentries.get(self._daten.get("rollladen_id", "")) if entry is not None else None
        return self.async_show_form(
            step_id="ausblenden", data_schema=vol.Schema({}),
            description_placeholders={"rollladen": sub.title if sub else "", "text": self._daten.get("text", "")},
        )


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None) -> RepairsFlow:
    if issue_id.startswith(PRAEFIX_PLAUSIBEL):
        return HinweisAusblenden(dict(data or {}))
    return EntitaetErsetzen(dict(data or {}))
