"""Testwerkzeug je Rollladen: einen Modus fuer 30 Minuten festhalten (unabhaengig von Zeiten und Bedingungen)."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import TEST_DAUER_MIN
from .entitaet import RollladenEntitaet
from .logic.sprache import tr

# Werte der Auswahlen; die Anzeige übersetzt Home Assistant (translations/)
AUS = "off"
PAUSE_ARTEN = {"sonne": "sun_event", "naechste_fahrt": "next_move"}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, koordinator in entry.runtime_data.items():
        entitaeten: list[SelectEntity] = [TestModusAuswahl(koordinator)]
        if koordinator.hat_manuell:
            entitaeten.append(PauseEndeAuswahl(koordinator))
        async_add_entities(entitaeten, config_subentry_id=subentry_id)
    plattform = entity_platform.async_get_current_platform()
    plattform.async_register_entity_service(
        "test_mode",
        {vol.Optional("mode"): cv.string, vol.Optional("position"): vol.All(vol.Coerce(int), vol.Range(0, 100))},
        "async_dienst_test_modus",
    )
    plattform.async_register_entity_service(
        "test_set_latch",
        {vol.Optional("position"): vol.All(vol.Coerce(int), vol.Range(0, 100))},
        "async_dienst_latch_setzen",
    )


class PauseEndeAuswahl(RollladenEntitaet, SelectEntity):
    """„Manuelle Pause endet“: beim Sonnenereignis oder bei der nächsten Fahrt der Automatik."""

    _attr_icon = "mdi:timer-play-outline"
    @property
    def options(self) -> list[str]:
        return list(PAUSE_ARTEN.values())

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "pause_art")

    @property
    def current_option(self) -> str:
        return PAUSE_ARTEN.get(self.koordinator.pause_art, PAUSE_ARTEN["sonne"])

    async def async_select_option(self, option: str) -> None:
        art = next((a for a, text in PAUSE_ARTEN.items() if text == option), None)
        if art:
            await self.koordinator.async_setze_pause_art(art)


class TestModusAuswahl(RollladenEntitaet, SelectEntity):
    """„Test: Modus festhalten“ - der gewaehlte Modus gilt TEST_DAUER_MIN Minuten als aktiv."""

    _attr_icon = "mdi:flask-outline"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "test_modus")

    def _modi(self) -> list:
        return [m for m in self.koordinator.rollladen.modi if m.aktiv]

    @property
    def options(self) -> list[str]:
        return [AUS] + [m.name for m in self._modi()]

    @property
    def current_option(self) -> str:
        if self.koordinator.test_aktiv:
            name = self.koordinator._test_modus_name()
            if name in self.options:
                return name
        return AUS

    async def async_select_option(self, option: str) -> None:
        await self.async_dienst_test_modus(None if option == AUS else option)

    async def async_dienst_test_modus(self, mode: str | None = None, position: int | None = None) -> None:
        """Aktion ``shuttermind.test_mode``: Modus (Name oder ID) festhalten; ohne Modus beenden."""
        modus_id = None
        if mode:
            treffer = next((m for m in self._modi() if mode in (m.id, m.name)), None)
            modus_id = treffer.id if treffer else mode
        await self.koordinator.async_test_modus(modus_id, position)

    async def async_dienst_latch_setzen(self, position: int | None = None) -> None:
        """Aktion ``shuttermind.test_set_latch``."""
        await self.koordinator.async_schlummer_latch_setzen(position)

    def _zusatz(self) -> dict:
        k = self.koordinator
        aktiv = k.test_aktiv
        return {
            "test_bis": k.test_bis.isoformat() if aktiv else None,
            "hinweis": k.anzeige(
                tr("Testfunktion: Der gewählte Modus gilt unabhängig von Zeiten und Bedingungen und endet automatisch "
                   "nach {minuten} Minuten. Der Rollladen fährt dabei wirklich (außer im Probebetrieb).", minuten=TEST_DAUER_MIN)
            ),
        }
