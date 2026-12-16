"""Zeitgewichteter Mittelwert aus einer Werte-Historie (z. B. Aussentemperatur der letzten 7 Tage).

Jeder Wert gilt, bis der naechste kommt. Werte vor ``von`` zaehlen ab ``von`` (Startwert).
Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from datetime import datetime


def zeitgewichteter_mittelwert(
    punkte: list[tuple[datetime, float]],
    von: datetime,
    bis: datetime,
    mindest_abdeckung: float = 0.5,
) -> float | None:
    """Mittelwert ueber ``von``..``bis``; ``None``, wenn zu wenig Daten vorliegen.

    ``mindest_abdeckung``: Anteil des Zeitraums (0..1), der durch Werte belegt sein muss.
    """
    if bis <= von or not punkte:
        return None
    punkte = sorted(punkte, key=lambda p: p[0])
    summe = 0.0
    abgedeckt = 0.0
    for index, (zeit, wert) in enumerate(punkte):
        beginn = max(zeit, von)
        ende = punkte[index + 1][0] if index + 1 < len(punkte) else bis
        ende = min(ende, bis)
        if ende <= beginn:
            continue
        sekunden = (ende - beginn).total_seconds()
        summe += wert * sekunden
        abgedeckt += sekunden
    gesamt = (bis - von).total_seconds()
    if abgedeckt <= 0 or abgedeckt / gesamt < mindest_abdeckung:
        return None
    return summe / abgedeckt
