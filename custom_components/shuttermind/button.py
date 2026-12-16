"""Knoepfe je Rollladen: manuelle Pause beenden."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entitaet import RollladenEntitaet
from .gruppen import GruppenEntitaet, entferne_verwaiste
from .logic.bezeichner import attribute

# (Rolle, Name, Symbol, Aktion)
GRUPPEN_KNOEPFE = (
    ("auf", "mdi:window-shutter-open", lambda s: s.async_fahre(100)),
    ("zu", "mdi:window-shutter", lambda s: s.async_fahre(0)),
    ("stopp", "mdi:stop", lambda s: s.async_stopp()),
    ("pause_beenden", "mdi:hand-back-right-off", lambda s: s.async_beende_pause()),
    ("reset", "mdi:restore", lambda s: s.async_reset()),
)
# Gruppe aus Markisen: Rolle -> Symbol (Name: „gruppe_<rolle>_markisen“ in translations/)
MARKISEN_KNOEPFE = {
    "auf": "mdi:arrow-expand-vertical",
    "zu": "mdi:arrow-collapse-vertical",
}
GRUPPEN_LATCH = ("latch_aufheben", "mdi:lock-open-variant-outline",
                 lambda s: s.async_schlummer_latch_aufheben())
GRUPPEN_WETTER = ("wetterschutz_aufheben", "mdi:weather-windy-variant",
                  lambda s: s.async_wetterschutz_aufheben())
GRUPPEN_SPERRE = ("sperre_aufheben", "mdi:lock-open-variant",
                  lambda s: s.async_hebe_sperre_auf())


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    zentrale = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([AlleZuruecksetzenKnopf(entry, zentrale)])
    for steuerung in zentrale.gruppen_steuerung.values():
        arten = list(GRUPPEN_KNOEPFE)
        if steuerung.mitglieder and all(k.rollladen.behangtyp == "markise" for k in steuerung.mitglieder):
            arten = [(rolle, MARKISEN_KNOEPFE.get(rolle, symbol), aktion,
                      f"gruppe_{rolle}_markisen" if rolle in MARKISEN_KNOEPFE else None) for rolle, symbol, aktion in arten]
        if any(k.hat_schlummer for k in steuerung.mitglieder):
            arten.append(GRUPPEN_LATCH)
        if any(k.hat_spielschutz for k in steuerung.mitglieder):
            arten.append(GRUPPEN_SPERRE)
        if any(k.hat_wetterschutz for k in steuerung.mitglieder):
            arten.append(GRUPPEN_WETTER)
        knoepfe = [GruppenKnopf(steuerung, *art) for art in arten]
        entferne_verwaiste(hass, entry.entry_id, "button", steuerung.gruppe.id, knoepfe)
        async_add_entities(knoepfe)
    for subentry_id, koordinator in entry.runtime_data.items():
        knoepfe = [ZuruecksetzenKnopf(koordinator)]
        if koordinator.hat_schlummer:
            knoepfe.append(LatchAufhebenKnopf(koordinator))
            knoepfe.append(LatchSetzenKnopf(koordinator))
        if koordinator.hat_wetterschutz:
            knoepfe.append(WetterschutzAufhebenKnopf(koordinator))
        if koordinator.hat_manuell:
            knoepfe.append(PauseBeendenKnopf(koordinator))
            if koordinator.hat_spielschutz:
                knoepfe.append(SperreAufhebenKnopf(koordinator))
        async_add_entities(knoepfe, config_subentry_id=subentry_id)


class GruppenKnopf(GruppenEntitaet, ButtonEntity):
    """Taste einer Gruppe."""

    def __init__(self, steuerung, rolle: str, icon: str, aktion, schluessel: str | None = None) -> None:
        super().__init__(steuerung, rolle, schluessel=schluessel)
        self._attr_icon = icon
        self._aktion = aktion

    async def async_press(self) -> None:
        await self._aktion(self.steuerung)


class PauseBeendenKnopf(RollladenEntitaet, ButtonEntity):
    """Beendet die manuelle Pause sofort; die Automatik uebernimmt wieder."""

    _attr_icon = "mdi:hand-back-right-off"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "pause_beenden")

    async def async_press(self) -> None:
        await self.koordinator.async_beende_pause()


class SperreAufhebenKnopf(RollladenEntitaet, ButtonEntity):
    """Hebt die Bediensperre des Spielschutzes sofort auf."""

    _attr_icon = "mdi:lock-open-variant"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "sperre_aufheben")

    async def async_press(self) -> None:
        await self.koordinator.async_hebe_sperre_auf()


class WetterschutzAufhebenKnopf(RollladenEntitaet, ButtonEntity):
    """Hebt den gerade wirkenden Wetterschutz bis zur Entwarnung auf."""

    _attr_icon = "mdi:weather-windy-variant"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "wetterschutz_aufheben")

    async def async_press(self) -> None:
        await self.koordinator.async_wetterschutz_aufheben()


class ZuruecksetzenKnopf(RollladenEntitaet, ButtonEntity):
    """Admin-Reset dieses Rollladens: vergisst alles Gemerkte, Einstellungen und Schalter bleiben."""

    _attr_icon = "mdi:restore"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "reset")

    async def async_press(self) -> None:
        await self.koordinator.async_reset()


class AlleZuruecksetzenKnopf(ButtonEntity):
    """Admin-Reset fuer alle Rollllaeden."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "reset_alle"
    _attr_icon = "mdi:restore-alert"

    def __init__(self, entry, zentrale) -> None:
        self._zentrale = zentrale
        markisen = [k.rollladen.behangtyp == "markise" for k in entry.runtime_data.values()]
        if any(markisen):
            self._attr_translation_key = "reset_alle_markisen" if all(markisen) else "reset_alle_gemischt"
        self._attr_unique_id = f"{entry.entry_id}_reset_alle"
        self._attr_extra_state_attributes = attribute({"shuttermind_rolle": "reset_alle"})
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Shuttermind", manufacturer="Shuttermind"
        )

    async def async_press(self) -> None:
        await self._zentrale.async_reset_alle()


class LatchAufhebenKnopf(RollladenEntitaet, ButtonEntity):
    """Hebt den Schlummermodus-Latch auf; der Rollladen wird danach neu entschieden."""

    _attr_icon = "mdi:lock-open-variant-outline"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "latch_aufheben")

    async def async_press(self) -> None:
        await self.koordinator.async_schlummer_latch_aufheben()


class LatchSetzenKnopf(RollladenEntitaet, ButtonEntity):
    """Testwerkzeug: setzt den Schlummermodus-Latch sofort (zum Ausprobieren des Aufhebens)."""

    _attr_icon = "mdi:lock-plus-outline"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "latch_setzen")

    async def async_press(self) -> None:
        await self.koordinator.async_schlummer_latch_setzen()
