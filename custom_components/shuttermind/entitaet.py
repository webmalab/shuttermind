"""Gemeinsame Basis der Entitaeten eines Rollladens."""
from __future__ import annotations

from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME_AUS_UEBERSETZUNG
from .koordinator import RollladenKoordinator
from .logic.bezeichner import attribute
from .logic.sprache import tr


class RollladenEntitaet(Entity):
    """Entitaet, die an das Geraet eines Rollladens gehaengt wird."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, koordinator: RollladenKoordinator, schluessel: str, name: Any = NAME_AUS_UEBERSETZUNG) -> None:
        self.koordinator = koordinator
        subentry_id = koordinator.subentry.subentry_id
        self._attr_unique_id = f"{subentry_id}_{schluessel}"
        self._rolle = schluessel
        if name is NAME_AUS_UEBERSETZUNG:
            self._attr_translation_key = schluessel
        else:
            self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subentry_id)},
            name=koordinator.rollladen.name,
            manufacturer="Shuttermind",
            model={"markise": tr("Markise"), "jalousie": tr("Jalousie")}.get(koordinator.rollladen.behangtyp, tr("Rollladen")),
        )

    @property
    def extra_state_attributes(self) -> dict:
        """Rolle und Rollladen: damit finden die Shuttermind-Karten ihre Entitaeten."""
        return attribute({"shuttermind_rollladen": self.koordinator.subentry.subentry_id,
                          "shuttermind_rolle": self._rolle, **(self._zusatz() or {})})

    def _zusatz(self) -> dict | None:
        """Weitere Attribute der konkreten Entitaet."""
        return None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.koordinator.registriere_zuhoerer(self._aktualisiert))

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()
