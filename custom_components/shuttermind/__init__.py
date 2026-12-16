"""Shuttermind - Home Assistant Integration.

Eine Zentrale (Config Entry) mit einem Unter-Eintrag je Rollladen.
"""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .benachrichtigung import entferne_benachrichtiger
from .const import DOMAIN, MANUELL_PLATTFORMEN, PLATTFORMEN, SUBENTRY_ROLLLADEN
from .dienste import async_registriere_dienste
from .koordinator import RollladenKoordinator
from .logic.sprache import setze_sprache
from .logic.zentralwerte import entferne_vorgaben
from .reparaturen import entferne_hinweise, entitaeten_verwendungen, richte_ein
from .sicherung import SPERRE_NEULADEN, registriere_sicherung
from .verwaltung import async_registriere_panel, entferne_panel, registriere_websocket
from .zentrale import Zentrale


def _umgestellt(modus):
    """Ein kaputter Modus bleibt, wie er ist: die Umstellung darf nie die ganze Einrichtung verhindern."""
    try:
        if not modus.get("einstellungen"):
            return modus
        return {**modus, "einstellungen": entferne_vorgaben(modus.get("typ"), modus["einstellungen"])}
    except (AttributeError, KeyError, TypeError, ValueError):
        _LOGGER.exception("Umstellung eines Modus fehlgeschlagen, er bleibt unverändert")
        return modus


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.2: zentrale Werte aus den Modi entfernen, sofern sie der Vorgabe entsprechen."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        for subentry in list(entry.subentries.values()):
            if subentry.subentry_type != SUBENTRY_ROLLLADEN:
                continue
            modi = [_umgestellt(m) for m in subentry.data.get("modi", [])]
            hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, "modi": modi})
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


_LOGGER = logging.getLogger(__name__)
GRUPPENFAHRTEN = f"{DOMAIN}_gruppenfahrten"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Zentrale einrichten: je Rollladen einen Koordinator starten."""
    setze_sprache(hass.config.language)  # Texte aus der Steuerung folgen der Systemsprache
    zentrale = Zentrale(hass, entry)
    await zentrale.async_laden()
    koordinatoren: dict[str, RollladenKoordinator] = {}
    for subentry_id, subentry in entry.subentries.items():
        if subentry.subentry_type != SUBENTRY_ROLLLADEN:
            continue
        koordinator = RollladenKoordinator(hass, entry, subentry, zentrale)
        koordinatoren[subentry_id] = koordinator
    zentrale.koordinatoren = koordinatoren
    entry.runtime_data = koordinatoren
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = zentrale
    await async_registriere_dienste(hass)

    if registriere_websocket(hass):
        registriere_sicherung(hass)
    await async_registriere_panel(hass)

    _raeume_gruppen_auf(hass, entry, zentrale)
    await hass.config_entries.async_forward_entry_setups(entry, _plattformen(koordinatoren))
    for koordinator in koordinatoren.values():
        await koordinator.async_start()
    _setze_gruppenfahrten_fort(hass, zentrale)
    richte_ein(hass, entry)  # fehlende Entitäten melden, Umbenennungen nachziehen
    entry.async_on_unload(zentrale.benachrichtiger.starte(lambda: entitaeten_verwendungen(entry)))
    zentrale.protokollbuch.starte()

    # Aenderungen an Unter-Eintraegen (z. B. aus dem Panel) laden die Zentrale neu
    entry.async_on_unload(entry.add_update_listener(_bei_aenderung))
    return True


def _raeume_gruppen_auf(hass: HomeAssistant, entry: ConfigEntry, zentrale: Zentrale) -> None:
    """Geräte gelöschter Gruppen samt ihren Entitäten entfernen."""
    registry = dr.async_get(hass)
    for geraet in dr.async_entries_for_config_entry(registry, entry.entry_id):
        for domain, kennung in geraet.identifiers:
            if domain == DOMAIN and kennung.startswith("gruppe_") and kennung[7:] not in zentrale.gruppen_steuerung:
                registry.async_remove_device(geraet.id)


def _plattformen(koordinatoren: dict[str, RollladenKoordinator]) -> list[str]:
    plattformen = list(PLATTFORMEN)
    if any(k.hat_manuell for k in koordinatoren.values()):
        plattformen += MANUELL_PLATTFORMEN
    return plattformen


async def _bei_aenderung(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if hass.data.get(SPERRE_NEULADEN):
        return  # beim Wiederherstellen wird am Ende einmal neu geladen
    await hass.config_entries.async_reload(entry.entry_id)


def _setze_gruppenfahrten_fort(hass: HomeAssistant, zentrale: Zentrale) -> None:
    for gid, (stand, ziel, ids) in hass.data.pop(GRUPPENFAHRTEN, {}).items():
        steuerung = zentrale.gruppen_steuerung.get(gid)
        if steuerung is not None and hass.loop.time() - stand < 60:  # nicht Stunden später losfahren
            steuerung.setze_fort(ziel, ids)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    entferne_hinweise(hass, entry.entry_id)
    entferne_benachrichtiger(hass, entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Zentrale entladen."""
    ok = await hass.config_entries.async_unload_platforms(entry, _plattformen(entry.runtime_data))
    if ok:
        for gid, steuerung in hass.data[DOMAIN][entry.entry_id].gruppen_steuerung.items():
            if (rest := steuerung.rest()) is not None:  # beim Neuladen (Speichern) weiterfahren
                hass.data.setdefault(GRUPPENFAHRTEN, {})[gid] = (hass.loop.time(), *rest)
            steuerung.abbrechen()
        for koordinator in entry.runtime_data.values():
            await koordinator.async_stop()
        await hass.data[DOMAIN][entry.entry_id].protokollbuch.async_stop()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        entferne_panel(hass)
    return ok
