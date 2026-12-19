"""Je Warnart ein Sensor an der Zentrale („Warnung Sturm“, „Warnung Frost“ ...), gespeist aus den zentralen Warnsensoren.

Gedacht als Bedingung für Grenze/Sperre und für eigene Automationen. Ohne zentrale Warnsensoren gibt es sie nicht.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from . import warnquellen
from .const import DOMAIN
from .logic.bezeichner import attribute
from .logic.warnungen import ARTEN, stichwort_fuer


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    quellen = list((entry.options or {}).get("wetter_warn_entities") or [])
    if not quellen:  # keine Warnsensoren mehr: auch keine verwaisten Entitäten zurücklassen
        registry = er.async_get(hass)
        for art in ARTEN:
            if alt := registry.async_get_entity_id("binary_sensor", DOMAIN, f"{entry.entry_id}_warnung_{art}"):
                registry.async_remove(alt)
        return
    async_add_entities(WarnungSensor(entry, art, quellen) for art in ARTEN)


class WarnungSensor(BinarySensorEntity):
    """An, solange eine aktive Warnung eines der Stichwörter dieser Art nennt."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, art: str, quellen: list[str]) -> None:
        _, _, symbol = ARTEN[art]
        self._art = art
        self._quellen = quellen
        self._stichwort = stichwort_fuer(art, entry.options or {})
        self._attr_translation_key = f"warnung_{art}"
        self._attr_icon = symbol
        self._attr_unique_id = f"{entry.entry_id}_warnung_{art}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Shuttermind", manufacturer="Shuttermind"
        )

    async def async_added_to_hass(self) -> None:
        @callback
        def _geaendert(_ereignis) -> None:
            self.async_write_ha_state()

        self.async_on_remove(
            async_track_state_change_event(self.hass, warnquellen.beobachtete(self.hass, self._quellen), _geaendert)
        )

    @property
    def available(self) -> bool:
        return warnquellen.passende(self.hass, self._quellen, self._stichwort) is not None

    @property
    def is_on(self) -> bool:
        return bool(warnquellen.passende(self.hass, self._quellen, self._stichwort))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return attribute({
            "shuttermind_rolle": "warnung", "art": self._art, "stichwort": self._stichwort,
            "meldungen": warnquellen.passende(self.hass, self._quellen, self._stichwort) or [],
        })
