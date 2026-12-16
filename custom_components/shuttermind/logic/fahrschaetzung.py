"""Geschätzte Position während einer Fahrt, aus Start, Ziel und Fahrzeit. Nur für die Anzeige. Reines Python."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

# so lange bleibt nach dem Fahrtende das Ziel stehen, bis der Antrieb seine Position nachliefert
NACHMELDE_S = 10.0


@dataclass(frozen=True)
class Fahrt:
    """Alle Positionen im Sinn des Antriebs (so wie er sie meldet)."""

    start: int  # angezeigte Position beim Losfahren
    gemeldet: int  # was der Antrieb beim Losfahren gemeldet hat
    ziel: int
    beginn: datetime
    dauer_s: float
    haelt: bool = False  # angehalten: bleibt stehen, bis der Antrieb Neues meldet


def schaetze(fahrt: Fahrt, gemeldet: int | None, jetzt: datetime) -> int | None:
    """``None`` = nichts schätzen: Der Antrieb meldet selbst Neues, gar nichts, oder die Fahrt ist vorbei."""
    if gemeldet is None or gemeldet != fahrt.gemeldet or fahrt.dauer_s <= 0:
        return None
    if not fahrt.haelt and jetzt >= fahrt.beginn + timedelta(seconds=fahrt.dauer_s + NACHMELDE_S):
        return None
    anteil = min(max((jetzt - fahrt.beginn).total_seconds() / fahrt.dauer_s, 0.0), 1.0)
    return round(fahrt.start + (fahrt.ziel - fahrt.start) * anteil)
