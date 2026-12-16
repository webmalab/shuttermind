"""Langes Protokoll aller Rollläden in ``config/shuttermind_protokoll/<Datum>.jsonl``.

Einträge werden gesammelt und alle paar Sekunden angehängt (beim Entladen sofort). Beim Start und beim
ersten Schreiben eines neuen Tages werden Tage gelöscht, die älter als die Frist aus der Zentrale sind
(Standard 30 Tage). Kein eigener Tages-Takt: ohne Einträge gibt es auch nichts Neues aufzuräumen.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .logic.protokollbuch import (
    dateiname,
    filtere,
    lies_zeilen,
    tage,
    zeile,
    zu_loeschen,
)

_LOGGER = logging.getLogger(__name__)
ORDNER = "shuttermind_protokoll"
SCHREIBEN_NACH_S = 10


def ordner_fuer(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(ORDNER))


class Protokollbuch:
    def __init__(self, hass: HomeAssistant, tage_aufbewahren: int) -> None:
        self.hass = hass
        self.ordner = ordner_fuer(hass)
        self.tage = tage_aufbewahren
        self._puffer: list[dict[str, Any]] = []
        self._timer: CALLBACK_TYPE | None = None
        self._aufgeraeumt: date | None = None  # Tag des letzten Aufräumens

    def _tag(self, zeit: str) -> date:
        try:
            return dt_util.as_local(datetime.fromisoformat(zeit)).date()
        except ValueError:
            return dt_util.now().date()

    @callback
    def starte(self) -> None:
        self.hass.async_create_background_task(self.async_aufraeumen(), "shuttermind_protokoll_aufraeumen")

    async def async_stop(self) -> None:
        await self.async_schreibe()

    @callback
    def merke(self, rollladen_id: str, name: str, eintrag: dict[str, Any]) -> None:
        self._puffer.append({**eintrag, "rollladen": rollladen_id, "name": name})
        if self._timer is None:
            self._timer = async_call_later(self.hass, SCHREIBEN_NACH_S, self._schreiben_takt)

    async def _schreiben_takt(self, _jetzt: datetime) -> None:
        self._timer = None
        await self.async_schreibe()

    async def async_schreibe(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None
        puffer, self._puffer = self._puffer, []
        if not puffer:
            return
        nach_tag: dict[date, list[str]] = {}
        for e in puffer:
            nach_tag.setdefault(self._tag(e["zeit"]), []).append(zeile(e))
        try:
            await self.hass.async_add_executor_job(self._haenge_an, nach_tag)
        except OSError as err:  # ein volles Laufwerk darf die Steuerung nicht stören
            _LOGGER.warning("Protokoll konnte nicht geschrieben werden: %s", err)
        if self._aufgeraeumt != dt_util.now().date():  # neuer Tag: alte Tage löschen
            await self.async_aufraeumen()

    def _haenge_an(self, nach_tag: dict[date, list[str]]) -> None:
        self.ordner.mkdir(parents=True, exist_ok=True)
        for tag, zeilen in nach_tag.items():
            with (self.ordner / dateiname(tag)).open("a", encoding="utf-8") as datei:
                datei.writelines(zeilen)

    async def async_aufraeumen(self) -> list[str]:
        self._aufgeraeumt = heute = dt_util.now().date()
        try:
            return await self.hass.async_add_executor_job(self._loesche_alte, heute)
        except OSError as err:
            _LOGGER.warning("Protokoll konnte nicht aufgeräumt werden: %s", err)
            return []

    def _loesche_alte(self, heute: date) -> list[str]:
        if not self.ordner.is_dir():
            return []
        alte = zu_loeschen((p.name for p in self.ordner.iterdir()), heute, self.tage)
        for name in alte:
            (self.ordner / name).unlink(missing_ok=True)
        return alte

    async def async_lies(
        self, von: date, bis: date, rolllaeden: set[str] | None, suche: str | None, maximal: int
    ) -> tuple[list[dict[str, Any]], bool]:
        """Neueste zuerst; ``True``, wenn mehr als ``maximal`` Einträge passten."""
        await self.async_schreibe()  # was noch im Puffer liegt, gehört dazu
        eintraege = await self.hass.async_add_executor_job(self._lies, von, bis)
        passend = filtere(eintraege, rolllaeden, suche)
        passend.sort(key=lambda e: e.get("zeit", ""), reverse=True)
        return passend[:maximal], len(passend) > maximal

    def _lies(self, von: date, bis: date) -> list[dict[str, Any]]:
        ergebnis: list[dict[str, Any]] = []
        for tag in tage(von, bis):
            pfad = self.ordner / dateiname(tag)
            if pfad.is_file():
                ergebnis += lies_zeilen(pfad.read_text(encoding="utf-8", errors="replace"))
        return ergebnis
