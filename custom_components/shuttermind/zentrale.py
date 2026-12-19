"""Gemeinsamer Zustand aller Rollläden: Hauptschalter und Fahrdienst.

- **Hauptschalter** (Entität an der Zentrale): aus = nirgends wird automatisch gefahren
  (berechnet wird weiter; ein Alarm ist ausgenommen).
- **Fahrdienst:** sendet alle Fahrbefehle hintereinander mit einem Mindestabstand über
  *alle* Rollläden. Funkempfänger (433 MHz, HmIP usw.) verschlucken gleichzeitige Befehle.
  Es wird gewartet, nichts wird verworfen.
"""
from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .benachrichtigung import benachrichtiger_fuer
from .const import DOMAIN, STORE_VERSION
from .gruppen import GruppenSteuerung
from .logic.gruppen import Staffel, lies_gruppen
from .logic.protokollbuch import aufbewahrung
from .logic.spruenge import (
    STANDARD_HINWEIS_TAGE,
    STANDARD_RUECKKEHR_S,
    STANDARD_SCHWELLE,
)
from .protokollbuch import Protokollbuch

_LOGGER = logging.getLogger(__name__)

STANDARD_ABSTAND_S = 1.0
ANLERNEN_SPERRE_S = 180.0  # Wandschalter ruhen höchstens so lange nach der letzten Aufnahme
STANDARD_ZUKLAPPEN_S = 60  # Karten: ausgeklappte Einstellungen nach so vielen Sekunden schließen
STANDARD_VERIFIKATION_S = 90.0
STANDARD_VERSUCHE = 2
STANDARD_FROST_GRENZE = 3.0
STANDARD_FROST_PAUSE_MIN = 30.0
STANDARD_FROST_VERSUCHE = 4
STANDARD_FROST_SCHNELL = 0  # bei Frost nicht gleich nachfahren
STANDARD_STOPP_PROBE = 5  # Prozent: Probe-Fahrt nach einem Stopp vor dem Ziel (0 = aus)
STANDARD_NACHLAUF_MELDUNG_S = 10.0  # so lange nach Fahrtende gehoeren weitere Meldungen zur eigenen Fahrt
STANDARD_SPAETE_MELDUNG_MIN = 30.0  # so lange zaehlt eine Korrektur der laufenden Fahrt als eigene
STANDARD_ANTRIEBSTEST_BEOBACHTEN_S = 120.0
STANDARD_ANTRIEBSTEST_FREMD_S = 90.0


class Fahrdienst:
    """Sendet Cover-Befehle nacheinander mit globalem Mindestabstand."""

    def __init__(self, hass: HomeAssistant, abstand: Callable[[], float]) -> None:
        self._hass = hass
        self._abstand = abstand
        self._lock = asyncio.Lock()
        self._letzter: float | None = None  # loop.time() des letzten Befehls
        self._eigene: deque[str] = deque(maxlen=200)  # Kontexte der eigenen Befehle

    def ist_eigener(self, kontext: Context) -> bool:
        return kontext.id in self._eigene

    async def sende(self, dienst: str, daten: dict[str, Any]) -> None:
        loop = asyncio.get_running_loop()
        async with self._lock:
            abstand = self._abstand()
            if self._letzter is not None and abstand > 0:
                warte = self._letzter + abstand - loop.time()
                if warte > 0:
                    await asyncio.sleep(warte)
            kontext = Context()
            self._eigene.append(kontext.id)
            await self._hass.services.async_call("cover", dienst, daten, blocking=False, context=kontext)
            self._letzter = loop.time()


class Zentrale:
    """Laufzeitzustand der Zentrale (ein Eintrag je Installation)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.hauptschalter_an = True
        self.fahrdienst = Fahrdienst(hass, self._abstand)
        self.koordinatoren: dict[str, Any] = {}
        self.gruppen = lies_gruppen((entry.options or {}).get("gruppen"))
        self.gruppen_steuerung = {g.id: GruppenSteuerung(self, g) for g in self.gruppen}
        self.staffel = Staffel()
        self.anlernen_bis: datetime | None = None  # solange wirken die Wandschalter nicht
        self._store: Store = Store(hass, STORE_VERSION, f"{DOMAIN}_zentrale")
        self._zuhoerer: list[Callable[[], None]] = []
        self.benachrichtiger = benachrichtiger_fuer(hass, entry)
        self.protokollbuch = Protokollbuch(hass, aufbewahrung((entry.options or {}).get("protokoll_tage")))
        # ausgeblendete Plausibilitätshinweise: Rollladen-ID -> {Schlüssel: Text beim Ausblenden}
        self.ausgeblendet: dict[str, dict[str, str]] = {}

    # --- Einstellungen aus der Zentrale --------------------------------------------------

    def anlernen(self, an: bool) -> None:
        self.anlernen_bis = dt_util.utcnow() + timedelta(seconds=ANLERNEN_SPERRE_S) if an else None

    def anlernt_gerade(self) -> bool:
        return self.anlernen_bis is not None and dt_util.utcnow() < self.anlernen_bis

    def _abstand(self) -> float:
        wert = (self.entry.options or {}).get("mindestabstand_global_s", STANDARD_ABSTAND_S)
        return float(wert) if isinstance(wert, (int, float)) else STANDARD_ABSTAND_S

    @property
    def verifikation_s(self) -> float:
        wert = (self.entry.options or {}).get("verifikation_s", STANDARD_VERIFIKATION_S)
        return float(wert) if isinstance(wert, (int, float)) else STANDARD_VERIFIKATION_S

    @property
    def verifikation_versuche(self) -> int:
        wert = (self.entry.options or {}).get("verifikation_versuche", STANDARD_VERSUCHE)
        return int(wert) if isinstance(wert, (int, float)) else STANDARD_VERSUCHE

    def _zahl(self, schluessel: str, standard: float) -> float:
        wert = (self.entry.options or {}).get(schluessel, standard)
        return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else standard

    @property
    def frost_grenze(self) -> float:
        """Bis zu dieser Außentemperatur (°C) gilt „Frost“ (Rollläden können festfrieren)."""
        return self._zahl("frost_grenze", STANDARD_FROST_GRENZE)

    @property
    def frost_pause_min(self) -> float:
        """Wartezeit vor dem ersten Nachversuch bei Frost; sie verdoppelt sich je Fehlschlag."""
        return self._zahl("frost_pause_min", STANDARD_FROST_PAUSE_MIN)

    @property
    def frost_versuche(self) -> int:
        """Anzahl der verzögerten Nachversuche bei Frost (nach dem einen schnellen Nachversuch)."""
        return int(self._zahl("frost_versuche", STANDARD_FROST_VERSUCHE))

    @property
    def frost_schnell(self) -> int:
        """Schnelle Wiederholungen bei Frost, bevor die verzögerten Versuche beginnen (Standard 0)."""
        return int(self._zahl("frost_schnell", STANDARD_FROST_SCHNELL))

    @property
    def stopp_probe_prozent(self) -> float:
        """So weit (in %) fährt Shuttermind nach einem Stopp vor dem Ziel probeweise weiter, um Hand und Hindernis zu unterscheiden."""
        return max(0.0, self._zahl("stopp_probe_prozent", STANDARD_STOPP_PROBE))

    @property
    def nachlauf_meldung_s(self) -> float:
        return self._zahl("nachlauf_meldung_s", STANDARD_NACHLAUF_MELDUNG_S)

    @property
    def spaete_meldung_min(self) -> float:
        return self._zahl("spaete_meldung_min", STANDARD_SPAETE_MELDUNG_MIN)

    @property
    def sprung_schwelle(self) -> float:
        """Ab so vielen Prozent zählt eine Meldung ohne Befehl als möglicher Sprung."""
        return self._zahl("sprung_schwelle_prozent", STANDARD_SCHWELLE)

    @property
    def sprung_rueckkehr_s(self) -> float:
        """Springt die Position binnen dieser Zeit zurück, war es ein Sprung (falsche Rückmeldung)."""
        return self._zahl("sprung_rueckkehr_s", STANDARD_RUECKKEHR_S)

    @property
    def sprung_hinweis_tage(self) -> float:
        return self._zahl("sprung_hinweis_tage", STANDARD_HINWEIS_TAGE)

    @property
    def antriebstest_beobachten_s(self) -> float:
        return self._zahl("antriebstest_beobachten_s", STANDARD_ANTRIEBSTEST_BEOBACHTEN_S)

    @property
    def antriebstest_fremd_s(self) -> float:
        return self._zahl("antriebstest_fremd_s", STANDARD_ANTRIEBSTEST_FREMD_S)

    # --- Speicher ------------------------------------------------------------------------

    async def async_laden(self) -> None:
        gespeichert = await self._store.async_load() or {}
        self.hauptschalter_an = bool(gespeichert.get("hauptschalter_an", True))
        roh = gespeichert.get("ausgeblendet")
        self.ausgeblendet = {
            str(sid): {str(k): str(v) for k, v in werte.items()}
            for sid, werte in (roh.items() if isinstance(roh, dict) else ()) if isinstance(werte, dict)
        }

    async def _speichern(self) -> None:
        await self._store.async_save({"hauptschalter_an": self.hauptschalter_an, "ausgeblendet": self.ausgeblendet})

    async def async_blende_aus(self, rollladen_id: str, schluessel: str, text: str | None) -> None:
        """Hinweis ausblenden (``text``) oder wieder zeigen (``None``)."""
        eigene = self.ausgeblendet.setdefault(rollladen_id, {})
        if text is None:
            eigene.pop(schluessel, None)
        else:
            eigene[schluessel] = text
        if not eigene:
            self.ausgeblendet.pop(rollladen_id, None)
        await self._speichern()

    async def async_reset_alle(self) -> None:
        """Admin-Reset fuer alle Rollllaeden."""
        for koordinator in list(self.koordinatoren.values()):
            await koordinator.async_reset()

    async def async_setze_hauptschalter(self, an: bool) -> None:
        self.hauptschalter_an = an
        await self._speichern()
        for koordinator in self.koordinatoren.values():
            koordinator.anfordern()
        for zuhoerer in list(self._zuhoerer):
            zuhoerer()

    @callback
    def registriere_zuhoerer(self, zuhoerer: Callable[[], None]) -> Callable[[], None]:
        self._zuhoerer.append(zuhoerer)

        def entfernen() -> None:
            if zuhoerer in self._zuhoerer:
                self._zuhoerer.remove(zuhoerer)

        return entfernen
