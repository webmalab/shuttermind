"""Positionssprünge ohne Befehl: Das Cover meldet eine andere Position und springt kurz darauf zurück.

Muster der Velux-Antriebe an der KLF200: Ein geschlossenes Cover meldet „offen,
100 %“ und nach 32–40 Sekunden wieder „zu“, ohne dass jemand gefahren hat. Bei „Wie wird dieser Rollladen bedient?: Auch am
Antrieb selbst“ gilt so ein Sprung als Handbedienung. Gezählt werden die Sprünge, damit ein
Plausibilitätshinweis die Einstellung „Nur über Home Assistant“ empfehlen kann.

Ein Sprung ist: eine Meldung, die um mindestens ``schwelle`` Prozent von der letzten ruhigen Position
abweicht, ohne Befehl von Shuttermind und ohne „öffnet/schließt“, gefolgt (binnen ``rueckkehr_s``) von
einer Meldung zurück auf die alte Position. Kommt dazwischen ein dritter Wert, war es eine echte Fahrt.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

STANDARD_SCHWELLE = 20.0
STANDARD_RUECKKEHR_S = 90.0
STANDARD_HINWEIS_ANZAHL = 2
STANDARD_HINWEIS_TAGE = 7
TOLERANZ = 3.0
AUFBEWAHREN_TAGE = 30


@dataclass
class Sprungwaechter:
    schwelle: float = STANDARD_SCHWELLE
    rueckkehr_s: float = STANDARD_RUECKKEHR_S
    letzte: float | None = None  # zuletzt ruhige Position
    offen: tuple[datetime, float, float] | None = None  # (seit, vorher, gemeldeter Sprungwert)

    def meldung(self, jetzt: datetime, zustand: str, position: Any, eigen: bool) -> tuple[float, float] | None:
        """Neue Meldung des Covers; liefert ``(vorher, sprungwert)``, wenn damit ein Sprung zurückgekehrt ist."""
        if zustand in ("unavailable", "unknown"):
            return None
        if not isinstance(position, (int, float)) or isinstance(position, bool):
            self.offen = None
            return None
        pos = float(position)
        if eigen or zustand in ("opening", "closing"):
            self.offen, self.letzte = None, pos
            return None
        if self.offen is not None:
            seit, vorher, wert = self.offen
            if jetzt - seit > timedelta(seconds=self.rueckkehr_s):
                self.offen, self.letzte = None, wert  # blieb dort: war eine echte Fahrt
            elif abs(pos - vorher) <= TOLERANZ:
                self.offen, self.letzte = None, pos
                return (vorher, wert)
            elif abs(pos - wert) <= TOLERANZ:
                return None  # meldet den Sprungwert noch einmal
            else:
                self.offen, self.letzte = None, pos  # dritter Wert: echte Fahrt
                return None
        if self.letzte is not None and abs(pos - self.letzte) >= self.schwelle:
            self.offen = (jetzt, self.letzte, pos)
            return None
        self.letzte = pos
        return None


def im_zeitraum(zeiten: list[datetime], jetzt: datetime, tage: float) -> list[datetime]:
    return [z for z in zeiten if jetzt - z <= timedelta(days=tage)]


def aufbewahren(zeiten: list[datetime], jetzt: datetime) -> list[datetime]:
    return im_zeitraum(zeiten, jetzt, AUFBEWAHREN_TAGE)[-50:]
