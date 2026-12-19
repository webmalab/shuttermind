"""Stopp mitten in der Fahrt: von Hand angehalten oder Hindernis? Entscheidet eine kurze Probe-Fahrt.

Reine Funktionen ohne Home Assistant. Alle Positionen im Sinn des Antriebs (wie ``Fahrbefehl.ziel``).

Bleibt ein Rollladen mit Bedienung am Antrieb vor seinem Ziel stehen, fährt Shuttermind ein kleines Stück
weiter in dieselbe Richtung. Kommt er dorthin, war er nur angehalten (von Hand); kommt er nicht weiter,
hält ihn etwas fest (Hindernis, Frost).
"""

from __future__ import annotations

ZIEL_TOLERANZ = 5  # Prozent: so nah am Ziel gilt die Fahrt als erreicht (wie die Fahrtkontrolle)
GESCHAFFT_ANTEIL = 0.5  # Anteil der Probe-Strecke, der mindestens gefahren werden muss
ANDERS_AB = 1.5  # weiter als so viel Probe-Strecken: nicht mehr die Probe, jemand hat währenddessen bedient


def plane_probe(position: float, ziel: float, schritt: float, toleranz: float = ZIEL_TOLERANZ) -> int | None:
    """Zielposition der Probe-Fahrt, oder ``None``, wenn keine nötig oder möglich ist.

    Der Schritt geht vom Stopp in Richtung des Ziels und nie darüber hinaus (Grenzen und Sperren sind im
    Ziel schon berücksichtigt). Ist das Ziel schon nah oder der Schritt 0, gibt es keine Probe.
    """
    try:
        rest = float(ziel) - float(position)
        schritt = float(schritt)
    except (TypeError, ValueError):
        return None
    if schritt <= 0 or abs(rest) <= toleranz:
        return None
    strecke = min(schritt, abs(rest))
    probe = round(float(position) + (strecke if rest > 0 else -strecke))
    probe = max(0, min(100, probe))
    return probe if probe != round(float(position)) else None


def urteil_stopp(stopp: float, probe_ziel: float, position_nach: float, anteil: float = GESCHAFFT_ANTEIL) -> str:
    """Urteil nach der Probe-Fahrt.

    ``"hand"``: Der Rollladen ist der Probe gefolgt, war also nur angehalten. ``"hindernis"``: Er ist kaum
    oder gar nicht weitergekommen. ``"anders"``: Er ist deutlich über die Probe hinaus gefahren oder zurück;
    dann hat jemand anderes (von Hand) währenddessen bedient.
    """
    try:
        strecke = float(probe_ziel) - float(stopp)
        gefahren = float(position_nach) - float(stopp)
    except (TypeError, ValueError):
        return "hindernis"
    if strecke == 0:
        return "hindernis"
    richtung = 1 if strecke > 0 else -1
    gefahren *= richtung
    if abs(gefahren) > abs(strecke) * ANDERS_AB:  # weit vor oder weit zurück: jemand hat bedient
        return "anders"
    return "hand" if gefahren >= abs(strecke) * anteil else "hindernis"
