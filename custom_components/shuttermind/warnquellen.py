"""Liest Warn-Entitäten aus Home Assistant (dünne Anbindung, die Auswertung steht in logic/warnungen.py).

NINA liefert die Texte nicht mehr als Attribute des Warn-Binärsensors, sondern als eigene Sensoren desselben
Gebiets: Zu „Warnung 1“ gehört „Überschrift 1“.
"""
from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .logic import warnungen

_NICHT_LESBAR = ("unavailable", "unknown")
_KEIN_WARNTEXT = {"friendly_name", "id", "icon", "device_class", "attribution", "unit_of_measurement", "state_class"}


@callback
def ueberschrift_id(hass: HomeAssistant, entity_id: str) -> str | None:
    """Der Überschrift-Sensor zu einem NINA-Warnsensor, sonst ``None``."""
    registry = er.async_get(hass)
    eintrag = registry.async_get(entity_id)
    if eintrag is None or eintrag.platform != "nina" or eintrag.domain != "binary_sensor":
        return None
    return registry.async_get_entity_id("sensor", "nina", f"{eintrag.unique_id}-headline")


@callback
def _warnsensor_zur_ueberschrift(hass: HomeAssistant, entity_id: str) -> str:
    """Wurde die NINA-Überschrift eingetragen, zählt ihr Warnsensor: Ohne Warnung ist die Überschrift „nicht verfügbar“."""
    registry = er.async_get(hass)
    eintrag = registry.async_get(entity_id)
    if eintrag is None or eintrag.platform != "nina" or eintrag.domain != "sensor" or not eintrag.unique_id.endswith("-headline"):
        return entity_id
    return registry.async_get_entity_id("binary_sensor", "nina", eintrag.unique_id.removesuffix("-headline")) or entity_id


@callback
def zuordnung(hass: HomeAssistant) -> dict[str, dict]:
    """Je NINA-Warnsensor sein Überschrift-Sensor, für die Anzeige im Panel."""
    registry = er.async_get(hass)
    ergebnis: dict[str, dict] = {}
    for eintrag in list(registry.entities.values()):
        if eintrag.platform != "nina" or eintrag.domain != "binary_sensor":
            continue
        if kopf := ueberschrift_id(hass, eintrag.entity_id):
            ergebnis[eintrag.entity_id] = {"ueberschrift": kopf, "deaktiviert": registry.async_get(kopf).disabled}
    return ergebnis


@callback
def ohne_ueberschrift(hass: HomeAssistant, entity_ids: list[str]) -> bool:
    """Meldet ein NINA-Warnsensor „unsicher“, dessen Überschrift fehlt? Dann ist die Art der Warnung unbekannt."""
    for entity_id in entity_ids:
        basis = _warnsensor_zur_ueberschrift(hass, entity_id)
        aktiv, texte = lies(hass, basis)
        if aktiv and not texte and ueberschrift_id(hass, basis):
            return True
    return False


@callback
def beobachtete(hass: HomeAssistant, entity_ids: list[str]) -> list[str]:
    """Alle Entitäten, deren Änderung eine Warnung ändern kann."""
    alle: list[str] = []
    for entity_id in entity_ids:
        basis = _warnsensor_zur_ueberschrift(hass, entity_id)
        alle += [entity_id, basis, ueberschrift_id(hass, basis)]
    return list(dict.fromkeys(e for e in alle if e))


@callback
def lies(hass: HomeAssistant, entity_id: str) -> tuple[bool | None, list[str]]:
    """(liegt eine Warnung an?, ihre Texte; die Überschrift zuerst). ``None`` = Entität nicht verfügbar.

    Binärsensor: ``on``. Textsensor: jeder Inhalt außer leer oder 0; „unbekannt“ heißt dort: keine Warnung.
    """
    entity_id = _warnsensor_zur_ueberschrift(hass, entity_id)
    ist_sensor = entity_id.startswith("sensor.")
    zustand = hass.states.get(entity_id)
    if zustand is not None and ist_sensor and zustand.state == "unknown":
        return False, []
    if zustand is None or zustand.state in _NICHT_LESBAR:
        return None, []
    aktiv = zustand.state.strip().lower() not in ("", "0", "none", "keine") if ist_sensor else zustand.state == "on"
    if not aktiv:
        return False, []
    texte = [zustand.state] if ist_sensor else []
    texte += [v for k, v in zustand.attributes.items() if k not in _KEIN_WARNTEXT and isinstance(v, str)]
    ueberschrift = zustand.attributes.get("headline")
    if (uid := ueberschrift_id(hass, entity_id)) and (z := hass.states.get(uid)) and z.state not in _NICHT_LESBAR:
        ueberschrift = z.state
    if isinstance(ueberschrift, str) and ueberschrift:
        texte.insert(0, ueberschrift)
    return True, texte


@callback
def passende(hass: HomeAssistant, entity_ids: list[str], stichwort: str) -> list[str] | None:
    """Überschriften aller aktiven Warnungen, die zu den Stichwörtern passen.

    ``None``: unbekannt – keine Quelle verfügbar, oder nichts passt, aber eine aktive Warnung hat keine Überschrift.
    """
    verfuegbar, gefunden = False, []
    for entity_id in entity_ids:
        aktiv, texte = lies(hass, entity_id)
        if aktiv is None:
            continue
        verfuegbar = True
        if aktiv and warnungen.treffer(texte, stichwort) and texte[0][:80] not in gefunden:
            gefunden.append(texte[0][:80])
    if gefunden:
        return gefunden
    return [] if verfuegbar and not ohne_ueberschrift(hass, entity_ids) else None
