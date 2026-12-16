"""Zeitpunkt auswerten: Sonnenereignis oder Uhrzeit -> konkreter Zeitpunkt an einem Tag.

Reihenfolge: Basis (Ereignis/Uhrzeit) -> Versatz (Minuten) -> Zufallsversatz
(Anwesenheitssimulation, pro Tag stabil) -> Grenzen "frühestens"/"spätestens".

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, time, timedelta, tzinfo

from .modell import Zeitpunkt


def _uhrzeit(text: str) -> time:
    stunde, minute = text.split(":")
    return time(int(stunde), int(minute))


def zufallsversatz_min(schluessel: str, tag: date, maximal_min: int) -> int:
    """Pro Tag und Schluessel stabiler Zufallsversatz in Minuten (-maximal .. +maximal).

    Stabil heisst: derselbe Aufruf liefert an einem Tag immer denselben Wert, damit sich
    der Zeitpunkt zwischen zwei Berechnungen nicht verschiebt.
    """
    if maximal_min <= 0:
        return 0
    digest = hashlib.sha256(f"{schluessel}|{tag.isoformat()}".encode()).digest()
    zahl = int.from_bytes(digest[:4], "big")
    return zahl % (2 * maximal_min + 1) - maximal_min


def loese_zeitpunkt(
    zeitpunkt: Zeitpunkt,
    tag: date,
    ereignisse: dict[str, datetime | None],
    zeitzone: tzinfo,
    schluessel: str = "",
) -> datetime | None:
    """Konkreter Zeitpunkt am ``tag`` oder ``None``, wenn er nicht bestimmbar ist.

    ``ereignisse``: Sonnenereignisse dieses Tages (``sonne.ereignis_zeiten``).
    ``schluessel``: stabiler Name fuer den Zufallsversatz (z. B. Rollladen-ID + Modus-ID).
    """
    if zeitpunkt.art == "helligkeit":
        return None  # steht nicht vorher fest, siehe logic/helligkeitszeit.py
    if zeitpunkt.art == "sonne":
        basis = ereignisse.get(zeitpunkt.wert)
        if basis is None:
            return None
    else:
        basis = datetime.combine(tag, _uhrzeit(zeitpunkt.wert), tzinfo=zeitzone)

    ergebnis = basis + timedelta(minutes=zeitpunkt.versatz_min)
    ergebnis += timedelta(minutes=zufallsversatz_min(schluessel, tag, zeitpunkt.zufall_min))

    if zeitpunkt.fruehestens:
        grenze = datetime.combine(tag, _uhrzeit(zeitpunkt.fruehestens), tzinfo=zeitzone)
        ergebnis = max(ergebnis, grenze)
    if zeitpunkt.spaetestens:
        grenze = datetime.combine(tag, _uhrzeit(zeitpunkt.spaetestens), tzinfo=zeitzone)
        ergebnis = min(ergebnis, grenze)
    return ergebnis
