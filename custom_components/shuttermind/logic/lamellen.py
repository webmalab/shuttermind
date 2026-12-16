"""Lamellen der Jalousie bzw. des Raffstores (reine Logik).

Winkel wie in Home Assistant: 0 % = geschlossen, 100 % = offen. Die Höhe zählt wie beim Rollladen (100 % = oben).
"""

from __future__ import annotations

from .modell import LAMELLEN_LEER, _ist_prozent

TOLERANZ = 3  # so nah am Ziel wird nicht nachgestellt


def lamellen_ziel(wert, standard, leer: str, hoehe: int | None) -> int | None:
    """Welcher Lamellenwinkel zur entschiedenen Höhe gehört (``None`` = Lamellen nicht anfassen).

    ``wert`` ist die Angabe des gewinnenden Modus (``None`` = Feld leer). Dann gilt die Einstellung des Geräts:
    Standardwert nehmen oder die Lamellen so lassen. Ganz oben gibt es nichts zu stellen.
    """
    if hoehe is None or hoehe >= 100:
        return None
    if _ist_prozent(wert):
        return int(wert)
    if leer not in LAMELLEN_LEER:
        leer = LAMELLEN_LEER[0]
    if leer == "belassen":
        return None
    return int(standard) if _ist_prozent(standard) else 0


def lamellen_fertig(aktuell, ziel: int) -> bool:
    """Stehen die Lamellen schon (ungefähr) richtig? Unbekannter Stand zählt als „nein“."""
    return isinstance(aktuell, (int, float)) and abs(aktuell - ziel) <= TOLERANZ
