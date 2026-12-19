"""Fehlende oder deaktivierte Entitäten und Plausibilitätshinweise unter „Reparaturen“ melden,
Umbenennungen selbst nachziehen.

Die Prüfung läuft nach dem Start von Home Assistant (mit Wartezeit, bis alles geladen ist), nach jedem
Neuladen, bei Änderungen im Entitäten-Register und sonst alle 30 Minuten; die Plausibilitätshinweise
zusätzlich, wenn der Probebetrieb umgeschaltet oder ein Hinweis aus- bzw. eingeblendet wird.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.start import async_at_started

from .const import DOMAIN, SIGNAL_PLAUSIBEL, SUBENTRY_ROLLLADEN, UMBENANNT
from .logic.entitaeten_pruefung import DEAKTIVIERT, probleme, verwendungen
from .logic.gruppen import lies_gruppen, mit_gruppenregeln
from .logic.markise import jalousie_text, markise_text
from .logic.plausibel import Hinweis, sichtbar
from .logic.plausibel import pruefe as pruefe_plausibel
from .logic.sicherung import ersetze_entitaeten
from .logic.sprache import ist_englisch, tr
from .sicherung import _schreibe

_LOGGER = logging.getLogger(__name__)
PRAEFIX = "entitaet_"
PRAEFIX_PLAUSIBEL = "plausibel_"

NACH_START_S = 120
NACH_NEULADEN_S = 5
TAKT = timedelta(minutes=30)


def _rolllaeden(entry: ConfigEntry) -> list[tuple[str, dict[str, Any]]]:
    return [(s.title, dict(s.data)) for s in entry.subentries.values() if s.subentry_type == SUBENTRY_ROLLLADEN]


def entitaeten_verwendungen(entry: ConfigEntry) -> dict[str, list[str]]:
    return verwendungen(dict(entry.options or {}), _rolllaeden(entry))


def _issue_id(entry: ConfigEntry, entity_id: str) -> str:
    return f"{PRAEFIX}{entry.entry_id}_{entity_id}"


@callback
def pruefe_entitaeten(hass: HomeAssistant, entry: ConfigEntry) -> None:
    benutzt = entitaeten_verwendungen(entry)
    register = er.async_get(hass)
    registriert = {
        eid: eintrag.disabled_by is not None for eid in benutzt if (eintrag := register.async_get(eid)) is not None
    }
    mit_zustand = {eid for eid in benutzt if hass.states.get(eid) is not None}
    gefunden = probleme(benutzt, registriert, mit_zustand)
    aktuell = set()
    for eid, grund in gefunden.items():
        iid = _issue_id(entry, eid)
        aktuell.add(iid)
        orte = "\n".join(f"- {o}" for o in benutzt[eid])
        ir.async_create_issue(
            hass, DOMAIN, iid,
            is_fixable=True, is_persistent=False, severity=ir.IssueSeverity.WARNING,
            translation_key="entitaet_deaktiviert" if grund == DEAKTIVIERT else "entitaet_fehlt",
            translation_placeholders={"entity": eid, "orte": orte},
            data={"entry_id": entry.entry_id, "entity_id": eid, "orte": orte},
        )
    praefix = f"{PRAEFIX}{entry.entry_id}_"
    for domain, iid in list(ir.async_get(hass).issues):
        if domain == DOMAIN and iid.startswith(praefix) and iid not in aktuell:
            ir.async_delete_issue(hass, DOMAIN, iid)


# --- Plausibilitätshinweise ------------------------------------------------------------


def hinweise_fuer(hass: HomeAssistant, entry: ConfigEntry, sid: str, daten: dict[str, Any] | None = None) -> list[Hinweis]:
    """Alle Plausibilitätshinweise eines Rollladens (``daten``: Entwurf aus dem Panel, sonst der gespeicherte Stand)."""
    if daten is None:
        sub = entry.subentries.get(sid)
        daten = dict(sub.data) if sub is not None else {}
    # wie im Betrieb: samt den Modi aus Gruppen (Zeit, Schlummer, Grenze/Sperre)
    daten = mit_gruppenregeln(daten, lies_gruppen((entry.options or {}).get("gruppen")), sid)
    k = (getattr(entry, "runtime_data", None) or {}).get(sid)
    return pruefe_plausibel(
        daten, dict(entry.options or {}),
        testbetrieb=k.testbetrieb if k is not None else None,
        hat_position=k.kann_position if k is not None else None,
        meldet_fahrstatus=k.meldet_fahrstatus if k is not None else None,
        spruenge=k.spruenge_anzahl if k is not None else None,
    )


def ausgeblendet(hass: HomeAssistant, entry: ConfigEntry, sid: str) -> dict[str, str]:
    zentrale = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    return dict(zentrale.ausgeblendet.get(sid, {})) if zentrale is not None else {}


def sichtbare_hinweise(hass: HomeAssistant, entry: ConfigEntry, sid: str) -> list[Hinweis]:
    return sichtbar(hinweise_fuer(hass, entry, sid), ausgeblendet(hass, entry, sid))


def _plausibel_id(entry: ConfigEntry, sid: str, schluessel: str) -> str:
    return f"{PRAEFIX_PLAUSIBEL}{entry.entry_id}_{sid}_{schluessel.replace(':', '_')}"


@callback
def pruefe_plausibilitaet(hass: HomeAssistant, entry: ConfigEntry) -> None:
    aktuell = set()
    neu: dict[str, tuple[str, str]] = {}
    for sid, sub in entry.subentries.items():
        if sub.subentry_type != SUBENTRY_ROLLLADEN:
            continue
        for h in sichtbare_hinweise(hass, entry, sid):
            iid = _plausibel_id(entry, sid, h.schluessel)
            aktuell.add(iid)
            text = h.text
            behang = None if ist_englisch() else sub.data.get("behangtyp")  # die Wortersetzung ist deutsch
            if behang == "jalousie":
                text = jalousie_text(text, [sub.title, *(m.get("name") for m in sub.data.get("modi") or [])])
            if behang == "markise":
                text = markise_text(text, [sub.title, *(m.get("name") for m in sub.data.get("modi") or [])])
            neu[iid] = (sub.title, text)
            ir.async_create_issue(
                hass, DOMAIN, iid,
                is_fixable=True, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                translation_key="plausibel",
                translation_placeholders={"rollladen": sub.title, "text": text},
                data={"entry_id": entry.entry_id, "rollladen_id": sid, "schluessel": h.schluessel, "text": h.text},
            )
    praefix = f"{PRAEFIX_PLAUSIBEL}{entry.entry_id}_"
    for domain, iid in list(ir.async_get(hass).issues):
        if domain == DOMAIN and iid.startswith(praefix) and iid not in aktuell:
            ir.async_delete_issue(hass, DOMAIN, iid)
    if (zentrale := hass.data.get(DOMAIN, {}).get(entry.entry_id)) is not None:
        zentrale.benachrichtiger.neue_hinweise(neu)


@callback
def plausibel_geaendert(hass: HomeAssistant) -> None:
    """Probebetrieb umgeschaltet, Hinweis aus- oder eingeblendet: die Reparaturhinweise gleich nachziehen."""
    async_dispatcher_send(hass, SIGNAL_PLAUSIBEL)


@callback
def entferne_hinweise(hass: HomeAssistant, entry_id: str) -> None:
    """Beim Löschen der Zentrale: ihre Hinweise mitnehmen."""
    praefixe = (f"{PRAEFIX}{entry_id}_", f"{PRAEFIX_PLAUSIBEL}{entry_id}_")
    for domain, iid in list(ir.async_get(hass).issues):
        if domain == DOMAIN and iid.startswith(praefixe):
            ir.async_delete_issue(hass, DOMAIN, iid)


async def async_ersetze(hass: HomeAssistant, entry: ConfigEntry, alt: str, neu: str, grund: str) -> bool:
    """Ersetzt ``alt`` überall (Zentrale und Rollläden) durch ``neu`` und lädt einmal neu."""
    zuordnung = {alt: neu}
    betroffen = [
        s.subentry_id for s in entry.subentries.values()
        if s.subentry_type == SUBENTRY_ROLLLADEN and ersetze_entitaeten(dict(s.data), zuordnung) != dict(s.data)
    ]
    optionen = dict(entry.options or {})
    neue_optionen = ersetze_entitaeten(optionen, zuordnung)
    if not betroffen and neue_optionen == optionen:
        return False
    hass.data.setdefault(UMBENANNT, {})[alt] = neu

    def aendern() -> None:
        if neue_optionen != optionen:
            hass.config_entries.async_update_entry(entry, options=neue_optionen)
        for sid in betroffen:
            s = entry.subentries[sid]
            hass.config_entries.async_update_subentry(entry, s, data=ersetze_entitaeten(dict(s.data), zuordnung))

    _LOGGER.info("%s: %s → %s", grund, alt, neu)
    await _schreibe(hass, entry, aendern)
    for sid in betroffen:  # nach dem Neuladen: im Protokoll des Rollladens festhalten
        if (k := (getattr(entry, "runtime_data", None) or {}).get(sid)) is not None:
            k.protokolliere(f"{grund}: {alt} → {neu}")
    return True


@callback
def richte_ein(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Prüfung planen und Umbenennungen verfolgen (wird beim Entladen der Zentrale aufgehoben)."""
    geplant: list = []

    @callback
    def pruefen(_jetzt=None) -> None:
        geplant.clear()
        pruefe_entitaeten(hass, entry)
        pruefe_plausibilitaet(hass, entry)

    @callback
    def spaeter(sekunden: float) -> None:
        if not geplant:
            geplant.append(async_call_later(hass, sekunden, pruefen))

    @callback
    def bei_register(event: Event) -> None:
        daten = event.data
        alt = daten.get("old_entity_id")
        if daten.get("action") == "update" and alt and alt in entitaeten_verwendungen(entry):
            # nicht an die Zentrale gebunden: das Neuladen beendet ihre Aufgaben, diese hier soll es überleben
            hass.async_create_background_task(
                async_ersetze(hass, entry, alt, daten["entity_id"], tr("Entität umbenannt")), f"{DOMAIN}_umbenennen"
            )
            return
        spaeter(NACH_NEULADEN_S)

    @callback
    def aufraeumen() -> None:
        for abbrechen in geplant:
            abbrechen()
        geplant.clear()

    entry.async_on_unload(hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, bei_register))
    entry.async_on_unload(async_track_time_interval(hass, pruefen, TAKT))
    @callback
    def plausibel_neu() -> None:
        pruefe_plausibilitaet(hass, entry)

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_PLAUSIBEL, plausibel_neu))
    entry.async_on_unload(aufraeumen)
    if hass.is_running:
        spaeter(NACH_NEULADEN_S)
    else:
        entry.async_on_unload(async_at_started(hass, lambda _hass: spaeter(NACH_START_S)))
