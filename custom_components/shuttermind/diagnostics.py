"""Diagnose-Datei (Einstellungen → Geräte & Dienste → Shuttermind → Diagnose herunterladen).

Für Fehlermeldungen: Einstellungen, aktuelle Entscheidung, innerer Zustand und die beteiligten Entitäten
je Rollladen. Koordinaten, Benutzer und Benachrichtigungsempfänger werden geschwärzt.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN
from .logic.sicherung import finde_entitaeten
from .verwaltung import VERSION

SCHWAERZEN = {
    "latitude", "longitude", "elevation", "breite", "laenge", "user", "user_id", "benutzer",
    "empfaenger", "notify", "benachrichtigung_dienste", "token", "access_token", "entity_picture",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    zentrale = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    koordinatoren = getattr(entry, "runtime_data", None) or {}
    optionen = dict(entry.options or {})
    zentral_entitaeten = {}
    for eid, art in finde_entitaeten(optionen):
        z = hass.states.get(eid)
        zentral_entitaeten[eid] = {"verwendung": art, "zustand": z.state if z else None}
    daten = {
        "version": VERSION,
        "home_assistant": HA_VERSION,
        "zeitzone": str(hass.config.time_zone),
        "zentrale": {
            "optionen": optionen,
            "hauptschalter_an": getattr(zentrale, "hauptschalter_an", None),
            "entitaeten": zentral_entitaeten,
        },
        "rolllaeden": {
            subentry_id: k.diagnose() for subentry_id, k in koordinatoren.items()
        },
        "andere_eintraege": {
            s.subentry_id: {"art": s.subentry_type, "titel": s.title}
            for s in entry.subentries.values() if s.subentry_id not in koordinatoren
        },
    }
    return async_redact_data(daten, SCHWAERZEN)


async def async_get_device_diagnostics(hass: HomeAssistant, entry: ConfigEntry, device: DeviceEntry) -> dict[str, Any]:
    """Diagnose am Gerät: bei einem Rollladen nur dieser (mit den Einstellungen für alle Rollläden), sonst alles."""
    daten = await async_get_config_entry_diagnostics(hass, entry)
    sids = {kennung for domain, kennung in device.identifiers if domain == DOMAIN}
    rolllaeden = {sid: d for sid, d in daten.get("rolllaeden", {}).items() if sid in sids}
    if rolllaeden:
        daten["rolllaeden"] = rolllaeden
        daten.pop("andere_eintraege", None)
    return daten
