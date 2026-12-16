"""Benachrichtigungen aufs Handy über die gewählten ``notify``-Dienste (z. B. Mobile App, Pushover).

Meldungen werden 10 s gesammelt (so wird aus Sturm an fünf Rollläden eine Nachricht), gedrosselt (dieselbe
Meldung höchstens einmal je Abstand) und in der Ruhezeit aufgehoben: Sie kommen gesammelt, wenn sie endet.
Nur der Alarm kommt auch in der Ruhezeit sofort. Für Ausfälle lauscht er auf die eingetragenen Entitäten und
stellt nur für eine ausgefallene einen Timer (kein Dauer-Takt; nur, wenn der Anlass gewählt ist).

Der Benachrichtiger überlebt das Neuladen der Zentrale (nach jedem Speichern): Drosselung, Ruhezeit-Sammlung
und laufende Ausfälle gehen dabei nicht verloren.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .logic.benachrichtigung import (
    OHNE_RUHEZEIT,
    Drossel,
    Einstellungen,
    Meldung,
    zusammenfassen,
)
from .logic.sprache import tr

if TYPE_CHECKING:
    from collections.abc import Iterable

_LOGGER = logging.getLogger(__name__)

SAMMELN_S = 10
NICHT_VERFUEGBAR = "unavailable"
_DATEN = f"{DOMAIN}_benachrichtiger"


def benachrichtiger_fuer(hass: HomeAssistant, entry: ConfigEntry) -> Benachrichtiger:
    """Der Benachrichtiger der Zentrale (bleibt über das Neuladen hinweg derselbe)."""
    alle = hass.data.setdefault(_DATEN, {})
    if entry.entry_id not in alle:
        alle[entry.entry_id] = Benachrichtiger(hass, entry)
    return alle[entry.entry_id]


@callback
def entferne_benachrichtiger(hass: HomeAssistant, entry_id: str) -> None:
    """Beim Löschen der Zentrale: wartende Nachrichten verwerfen."""
    if (b := hass.data.get(_DATEN, {}).pop(entry_id, None)) is not None:
        b.verwerfen()


def notify_dienste(hass: HomeAssistant) -> list[str]:
    """Alle ``notify``-Dienste, die es gerade gibt (für die Auswahl im Panel)."""
    return sorted(hass.services.async_services_for_domain("notify"))


class Benachrichtiger:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._puffer: list[Meldung] = []
        self._ruhe: list[Meldung] = []
        self._drossel = Drossel()
        self._sammel_timer: CALLBACK_TYPE | None = None
        self._ruhe_timer: CALLBACK_TYPE | None = None
        self._ausfall_seit: dict[str, datetime] = {}
        self._ausfall_gemeldet: set[str] = set()
        self._ausfall_timer: dict[str, CALLBACK_TYPE] = {}
        self._verwendungen: Callable[[], dict[str, list[str]]] = dict
        self._hinweise_bekannt: set[str] | None = None  # beim ersten Prüfen nur merken, nicht melden

    @property
    def einstellungen(self) -> Einstellungen:
        return Einstellungen.aus_optionen(dict(self.entry.options or {}))

    # --- Melden ---------------------------------------------------------------------------

    @callback
    def melde(self, anlass: str, rollladen: str, text: str) -> None:
        einst = self.einstellungen
        if not einst.will(anlass):
            return
        jetzt = dt_util.utcnow()
        meldung = Meldung(anlass, rollladen, text)
        if not self._drossel.darf(meldung, jetzt, einst.abstand_min):
            return
        lokal = jetzt.astimezone(ZoneInfo(self.hass.config.time_zone))
        if anlass not in OHNE_RUHEZEIT and (ende := einst.ruhezeit_ende(lokal)) is not None:
            self._ruhe.append(meldung)
            if self._ruhe_timer is None:
                self._ruhe_timer = async_track_point_in_utc_time(self.hass, self._nach_ruhezeit, dt_util.as_utc(ende))
            return
        self._puffer.append(meldung)
        if self._sammel_timer is None:
            self._sammel_timer = async_call_later(self.hass, SAMMELN_S, self._sende_puffer)

    async def _sende_puffer(self, _jetzt: datetime | None = None) -> None:
        self._sammel_timer = None
        meldungen, self._puffer = self._puffer, []
        if (nachricht := zusammenfassen(meldungen)) is not None:
            await self.async_sende(*nachricht)

    async def _nach_ruhezeit(self, _jetzt: datetime | None = None) -> None:
        self._ruhe_timer = None
        meldungen, self._ruhe = self._ruhe, []
        if (nachricht := zusammenfassen(meldungen, nach_ruhezeit=True)) is not None:
            await self.async_sende(*nachricht)

    async def async_sende(self, titel: str, text: str, dienste: Iterable[str] | None = None) -> list[str]:
        """Schickt an alle (oder die genannten) Dienste; liefert die Fehler je Dienst."""
        fehler: list[str] = []
        for dienst in list(dienste if dienste is not None else self.einstellungen.dienste):
            if not self.hass.services.has_service("notify", dienst):
                fehler.append(tr("notify.{dienst} gibt es nicht", dienst=dienst))
                _LOGGER.warning("Benachrichtigung: notify.%s gibt es nicht", dienst)
                continue
            try:
                await self.hass.services.async_call("notify", dienst, {"title": titel, "message": text}, blocking=True)
            except Exception as err:  # noqa: BLE001 - ein Dienst darf die anderen nicht aufhalten
                fehler.append(f"notify.{dienst}: {err}")
                _LOGGER.warning("Benachrichtigung über notify.%s fehlgeschlagen: %s", dienst, err)
        return fehler

    # --- Ausgefallene Entitäten ------------------------------------------------------------

    def _ist_ausgefallen(self, eid: str) -> bool:
        zustand = self.hass.states.get(eid)
        return zustand is None or zustand.state == NICHT_VERFUEGBAR

    @callback
    def _ausfall_pruefen(self, eid: str) -> None:
        """Zustand einer Entität neu bewerten: ausgefallen -> Timer stellen, wieder da -> alles vergessen."""
        if not self._ist_ausgefallen(eid):
            if (timer := self._ausfall_timer.pop(eid, None)) is not None:
                timer()
            self._ausfall_seit.pop(eid, None)
            self._ausfall_gemeldet.discard(eid)
            return
        if eid in self._ausfall_timer or eid in self._ausfall_gemeldet:
            return
        seit = self._ausfall_seit.setdefault(eid, dt_util.utcnow())
        rest = seit + timedelta(minutes=self.einstellungen.ausfall_min) - dt_util.utcnow()
        self._ausfall_timer[eid] = async_call_later(
            self.hass, max(rest.total_seconds(), 0), partial(self._ausfall_faellig, eid)
        )

    @callback
    def _ausfall_faellig(self, eid: str, _jetzt: datetime | None = None) -> None:
        self._ausfall_timer.pop(eid, None)
        if not self._ist_ausgefallen(eid) or eid in self._ausfall_gemeldet:
            return
        self._ausfall_gemeldet.add(eid)
        orte = self._verwendungen().get(eid, [])
        seit = self._ausfall_seit.get(eid, dt_util.utcnow())
        minuten = round((dt_util.utcnow() - seit).total_seconds() / 60)
        was = tr("fehlt") if self.hass.states.get(eid) is None else tr("ist seit {minuten} Min. nicht verfügbar", minuten=minuten)
        self.melde("ausfall", "", f"{eid} {was}" + (tr(" (verwendet bei: {join})", join='; '.join(orte)) if orte else ""))

    # --- Plausibilitätshinweise ----------------------------------------------------------

    @callback
    def neue_hinweise(self, hinweise: dict[str, tuple[str, str]]) -> None:
        """``hinweise``: Kennung -> (Rollladen, Text). Gemeldet wird nur, was seit der letzten Prüfung neu ist."""
        bekannt, self._hinweise_bekannt = self._hinweise_bekannt, set(hinweise)
        if bekannt is None:
            return
        for kennung, (rollladen, text) in hinweise.items():
            if kennung not in bekannt:
                self.melde("plausibel", rollladen, text)

    # --- Start und Ende ------------------------------------------------------------------

    @callback
    def starte(self, verwendungen: Callable[[], dict[str, list[str]]]) -> CALLBACK_TYPE:
        """Bei jedem Einrichten der Zentrale; ``verwendungen`` liefert die eingetragenen Entitäten mit Fundstellen.

        Rückgabe: zum Abmelden beim Entladen. Hinweise, die durch das Speichern im Panel entstehen, werden nicht
        gemeldet (man sieht sie dort ja). Laufende Ausfälle zählen über das Neuladen hinweg weiter.
        """
        self._hinweise_bekannt = None
        self._verwendungen = verwendungen
        eids = list(verwendungen()) if self.einstellungen.will("ausfall") else []
        for eid in [e for e in self._ausfall_seit if e not in eids]:
            self._ausfall_seit.pop(eid, None)
            self._ausfall_gemeldet.discard(eid)
        for eid in eids:
            self._ausfall_pruefen(eid)

        @callback
        def geaendert(event: Event[EventStateChangedData]) -> None:
            self._ausfall_pruefen(event.data["entity_id"])

        abmelden = async_track_state_change_event(self.hass, eids, geaendert) if eids else None

        @callback
        def stop() -> None:
            if abmelden is not None:
                abmelden()
            for timer in self._ausfall_timer.values():
                timer()
            self._ausfall_timer.clear()

        return stop

    @callback
    def verwerfen(self) -> None:
        for timer in (self._sammel_timer, self._ruhe_timer):
            if timer is not None:
                timer()
        self._sammel_timer = self._ruhe_timer = None
        self._puffer.clear()
        self._ruhe.clear()
