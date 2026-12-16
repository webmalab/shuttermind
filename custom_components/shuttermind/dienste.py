"""Dienste für Automationen: move, pause, resume, set_mode_temporarily.

Ziele wie bei Home Assistant üblich (Entität, Gerät, Bereich). Eine beliebige Entität eines Rollladens wählt den
Rollladen, eine Entität oder das Gerät einer Gruppe die Gruppe. Die Fachlogik steckt im Koordinator bzw. der
Gruppensteuerung; hier wird nur aufgelöst und weitergereicht.
"""
from __future__ import annotations

from datetime import datetime, time
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_platform import async_get_platforms
from homeassistant.helpers.service import async_extract_entities
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .logic.dienste import ende_aus
from .logic.sprache import tr


def _zeitpunkt(wert: Any) -> time | datetime:
    """„18:00“ (nächstes Mal) oder ein Datum mit Uhrzeit."""
    try:
        return cv.time(wert)
    except vol.Invalid:
        return cv.datetime(wert)


_ZIEL = cv.make_entity_service_schema
_ENDE = {vol.Optional("duration"): cv.positive_time_period, vol.Optional("until"): _zeitpunkt}
_GRUND = {vol.Optional("reason", default=""): vol.All(cv.string, vol.Length(max=100))}

SCHEMA_FAHREN = _ZIEL({
    vol.Required("position"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
    vol.Optional("pause", default="configured"): vol.In(["configured", "none"]),
    **_ENDE, **_GRUND,
})
SCHEMA_PAUSE = _ZIEL({**_ENDE, **_GRUND})
SCHEMA_FORTSETZEN = _ZIEL({})
SCHEMA_MODUS = _ZIEL({vol.Required("enabled"): cv.boolean, **_ENDE})


def _ende(hass: HomeAssistant, daten: dict[str, Any]) -> datetime | None:
    zone = dt_util.get_time_zone(hass.config.time_zone) or dt_util.get_default_time_zone()
    try:
        return ende_aus(dt_util.utcnow(), zone, daten.get("duration"), daten.get("until"))
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err


async def _entitaeten(hass: HomeAssistant, call: ServiceCall) -> list:
    alle = [e for plattform in async_get_platforms(hass, DOMAIN) for e in plattform.entities.values()]
    return await async_extract_entities(alle, call)


async def _rolllaeden_und_gruppen(hass: HomeAssistant, call: ServiceCall) -> tuple[list, list]:
    """Koordinatoren und Gruppensteuerungen der Ziele; Mitglieder einer gewählten Gruppe fahren mit ihr."""
    koordinatoren: dict[int, Any] = {}
    gruppen: dict[int, Any] = {}
    for e in await _entitaeten(hass, call):
        if (k := getattr(e, "koordinator", None)) is not None:
            koordinatoren[id(k)] = k
        elif (g := getattr(e, "steuerung", None)) is not None and hasattr(g, "mitglieder"):
            gruppen[id(g)] = g
    in_gruppen = {id(k) for g in gruppen.values() for k in g.mitglieder}
    einzeln = [k for kid, k in koordinatoren.items() if kid not in in_gruppen]
    if not einzeln and not gruppen:
        raise ServiceValidationError(tr("Kein Shuttermind-Rollladen (oder Markise) und keine Gruppe als Ziel gefunden."))
    return einzeln, list(gruppen.values())


async def _alle(aufrufe: list) -> None:
    """Jeder Rollladen für sich: Ein gesperrter hält die anderen nicht auf; Fehler werden gesammelt gemeldet."""
    fehler = []
    for aufruf in aufrufe:
        try:
            await aufruf
        except HomeAssistantError as err:
            fehler.append(str(err))
    if fehler:
        raise ServiceValidationError("; ".join(fehler))


async def async_registriere_dienste(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "move"):
        return

    async def fahren(call: ServiceCall) -> None:
        d = call.data
        pause = d["pause"] != "none"
        if not pause and ("duration" in d or "until" in d):
            raise ServiceValidationError(tr("„Keine Pause“ verträgt sich nicht mit einer Dauer oder einem Ende."))
        ende = _ende(hass, d)
        einzeln, gruppen = await _rolllaeden_und_gruppen(hass, call)
        await _alle([g.async_dienst_fahren(d["position"], pause, ende, d["reason"]) for g in gruppen]
                    + [k.async_dienst_fahren(d["position"], pause, ende, d["reason"]) for k in einzeln])

    async def pause(call: ServiceCall) -> None:
        ende = _ende(hass, call.data)
        einzeln, gruppen = await _rolllaeden_und_gruppen(hass, call)
        await _alle([g.async_dienst_pause(ende, call.data["reason"]) for g in gruppen]
                    + [k.async_dienst_pause(ende, call.data["reason"]) for k in einzeln])

    async def fortsetzen(call: ServiceCall) -> None:
        einzeln, gruppen = await _rolllaeden_und_gruppen(hass, call)
        await _alle([g.async_dienst_fortsetzen() for g in gruppen] + [k.async_dienst_fortsetzen() for k in einzeln])

    async def modus_zeitweise(call: ServiceCall) -> None:
        ende = _ende(hass, call.data)
        if ende is None:
            raise ServiceValidationError(tr("Bitte eine Dauer oder ein Ende angeben."))
        schalter = [e for e in await _entitaeten(hass, call) if hasattr(e, "async_modus_frist")]
        if not schalter:
            raise ServiceValidationError(tr("Kein Modus-Schalter von Shuttermind als Ziel gefunden."))
        await _alle([e.async_modus_frist(call.data["enabled"], ende) for e in schalter])

    hass.services.async_register(DOMAIN, "move", fahren, schema=SCHEMA_FAHREN)
    hass.services.async_register(DOMAIN, "pause", pause, schema=SCHEMA_PAUSE)
    hass.services.async_register(DOMAIN, "resume", fortsetzen, schema=SCHEMA_FORTSETZEN)
    hass.services.async_register(DOMAIN, "set_mode_temporarily", modus_zeitweise, schema=SCHEMA_MODUS)

