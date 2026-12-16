"""Raum-Cover: der Rollladen als Bedienelement von Shuttermind.

Das Raum-Cover spiegelt das echte Cover und gibt Bedienung an es weiter. Alles, was darueber
laeuft, gilt eindeutig als manuell (die Automatik pausiert) - ohne Raten, wer den Befehl gab.
Es gibt es nur bei Rollladen mit aktivem manuellen Modus.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .entitaet import RollladenEntitaet


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, koordinator in entry.runtime_data.items():
        if koordinator.hat_manuell:
            async_add_entities([RaumCover(koordinator)], config_subentry_id=subentry_id)


class RaumCover(RollladenEntitaet, CoverEntity):
    """Der Rollladen als Cover von Shuttermind (heisst wie das Geraet)."""

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "raum_cover", None)

    # --- Zustand des echten Covers ---------------------------------------------------

    @property
    def _original(self):
        return self.hass.states.get(self.koordinator.rollladen.cover.entity_id)

    @property
    def _invertiert(self) -> bool:
        return bool(self.koordinator.rollladen.cover.invertiert)

    @property
    def available(self) -> bool:
        z = self._original
        return z is not None and z.state not in ("unavailable",)

    @property
    def device_class(self):
        if self.koordinator.rollladen.behangtyp == "markise":
            return CoverDeviceClass.AWNING  # was in Shuttermind eingestellt ist, gilt
        if self.koordinator.rollladen.behangtyp == "jalousie":
            return CoverDeviceClass.BLIND
        z = self._original
        klasse = z.attributes.get("device_class") if z is not None else None
        try:
            return CoverDeviceClass(klasse) if klasse else CoverDeviceClass.SHUTTER
        except ValueError:
            return CoverDeviceClass.SHUTTER

    @property
    def supported_features(self) -> CoverEntityFeature:
        z = self._original
        funktionen = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
        if self.koordinator._hat_stopp():
            funktionen |= CoverEntityFeature.STOP
        if z is not None and self.koordinator._hat_position():
            funktionen |= CoverEntityFeature.SET_POSITION
        if self.koordinator.hat_lamellen:
            funktionen |= (CoverEntityFeature.OPEN_TILT | CoverEntityFeature.CLOSE_TILT
                           | CoverEntityFeature.SET_TILT_POSITION)
        return funktionen

    @property
    def current_cover_tilt_position(self) -> int | None:
        z = self._original
        wert = z.attributes.get("current_tilt_position") if z is not None and self.koordinator.hat_lamellen else None
        return int(wert) if isinstance(wert, (int, float)) else None

    async def async_set_cover_tilt_position(self, **kwargs: Any) -> None:
        await self.koordinator.async_lamellen(int(kwargs["tilt_position"]))

    async def async_open_cover_tilt(self, **kwargs: Any) -> None:
        await self.koordinator.async_lamellen(100)

    async def async_close_cover_tilt(self, **kwargs: Any) -> None:
        await self.koordinator.async_lamellen(0)

    @property
    def current_cover_position(self) -> int | None:
        pos = self.koordinator.geschaetzte_position
        if pos is None:
            pos = self.koordinator._aktuelle_position()
        if pos is None:
            return None
        return 100 - pos if self._invertiert else pos

    @property
    def is_closed(self) -> bool | None:
        pos = self.current_cover_position
        if pos is not None:
            return pos == 0
        z = self._original
        if z is None or z.state in ("unknown", "unavailable"):
            return None
        zu = z.state == "closed"
        return (not zu) if self._invertiert else zu

    @property
    def is_opening(self) -> bool:
        z = self._original
        zustand = z.state if z is not None else None
        if zustand in ("opening", "closing"):
            return zustand == ("closing" if self._invertiert else "opening")
        return self.koordinator.simulierte_fahrt == "opening"  # ohne Fahrstatus: nach Fahrzeit

    @property
    def is_closing(self) -> bool:
        z = self._original
        zustand = z.state if z is not None else None
        if zustand in ("opening", "closing"):
            return zustand == ("opening" if self._invertiert else "closing")
        return self.koordinator.simulierte_fahrt == "closing"

    def _zusatz(self) -> dict[str, Any]:
        k = self.koordinator
        return {
            "original": k.rollladen.cover.entity_id,
            "manuell_bis": k.manuell_bis.isoformat() if k.manuell_bis else None,
            "gesperrt_bis": k.gesperrt_bis.isoformat() if k.gesperrt_bis else None,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self.koordinator.rollladen.cover.entity_id], self._original_geaendert
            )
        )

    @callback
    def _original_geaendert(self, _ereignis) -> None:
        self.async_write_ha_state()

    # --- Bedienung (gilt als manuell) ---------------------------------------------------

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.koordinator.async_bediene("close_cover" if self._invertiert else "open_cover", ziel=100)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.koordinator.async_bediene("open_cover" if self._invertiert else "close_cover", ziel=0)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        await self.koordinator.async_bediene("stop_cover")

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        position = int(kwargs["position"])
        echt = 100 - position if self._invertiert else position
        await self.koordinator.async_bediene("set_cover_position", {"position": echt}, ziel=position)
