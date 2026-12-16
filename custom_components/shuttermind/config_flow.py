"""Config Flow: nur die Zentrale (ein Eintrag).

Rollläden sind Unter-Einträge, werden aber ausschließlich im Panel angelegt und geändert.
"""
from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class ShuttermindConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung der Zentrale (nur einmal)."""

    VERSION = 1
    MINOR_VERSION = 2  # 2: zentrale Werte (leer im Modus = zentral)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Shuttermind", data={})
        return self.async_show_form(step_id="user")
