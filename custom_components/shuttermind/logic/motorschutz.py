"""Motorschutz: höchstens so viel Fahrzeit je Stunde. Reines Python.

Gezählt wird je Fahrbefehl aus Strecke und Fahrzeit – nicht danach, wie lange ein Antrieb „fährt“ meldet
(manche melden das minutenlang, obwohl der Motor steht).
"""
from __future__ import annotations

from datetime import datetime, timedelta

FENSTER = timedelta(hours=1)
STANDARD_FAHRZEIT_S = 45.0  # ganzer Weg, wenn keine Fahrzeit gemessen ist


def fahrdauer_s(
    position: float | None, ziel: float, fahrzeit_auf_s: float | None, fahrzeit_zu_s: float | None
) -> float:
    """Voraussichtliche Laufzeit des Motors (Positionen aus Sicht des Antriebs, 100 = auf)."""
    ganz = (fahrzeit_auf_s if (position is None and ziel > 50) or (position is not None and ziel > position)
            else fahrzeit_zu_s) or STANDARD_FAHRZEIT_S
    strecke = 1.0 if position is None else min(1.0, abs(ziel - position) / 100)
    return float(ganz) * strecke


def im_fenster(fahrten: list[tuple[datetime, float]], jetzt: datetime) -> list[tuple[datetime, float]]:
    return [(um, dauer) for um, dauer in fahrten if jetzt - um < FENSTER]


def gesperrt_bis(
    fahrten: list[tuple[datetime, float]], jetzt: datetime, grenze_min: float, neu_s: float
) -> datetime | None:
    """Ab wann passt eine Fahrt von ``neu_s`` Sekunden wieder? ``None`` = sofort (auch bei Grenze 0 = aus).

    Ohne frühere Fahrten wird nie gesperrt, auch wenn eine einzelne Fahrt länger als die Grenze dauert.
    """
    if grenze_min <= 0:
        return None
    rest = sorted(im_fenster(fahrten, jetzt))
    verbraucht = sum(dauer for _, dauer in rest)
    bis = None
    for um, dauer in rest:
        if verbraucht + neu_s <= grenze_min * 60:
            break
        verbraucht -= dauer
        bis = um + FENSTER
    return bis
