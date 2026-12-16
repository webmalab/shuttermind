"""Sonnenverlauf fuer die Grafik im Panel (Hitzeschutz).

Reine Rechnung (keine Home-Assistant-Importe) auf Basis von ``sonne.sonnenstand`` und
``geometrie.pruefe_sonne`` - dieselbe Pruefung wie im echten Hitzeschutz, die Grafik kann also nicht von
der Wirklichkeit abweichen.

Ergebnis (alles einfache Datentypen fuer die Websocket-Antwort):

- ``gitter``: Zeilen von unten (Hoehe 0 Grad) nach oben, je Zeichen ein Himmelsfeld
  (Richtung 0..360 Grad in ``GITTER_SCHRITT``-Schritten) mit ``0`` = ohne Bedeutung, ``1`` = verschattet,
  ``2`` = Sonne scheint aufs Fenster und ist frei. Ohne Fensterausrichtung gibt es nur ``0`` und ``1``
  (Horizontprofil).
- ``bahnen``: Sonnenbahnen (heute, Sonnenwenden, Tag-und-Nachtgleiche) mit den Punkten
  ``[Richtung, Hoehe, "HH:MM"]`` (nur ueber dem Horizont) und den Zeitspannen, in denen die Sonne aufs
  Fenster faellt (``scheint``) bzw. dabei nicht verschattet ist (``frei``).
- ``jetzt``: Sonne zum Abfragezeitpunkt.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .geometrie import Geometrie, pruefe_sonne
from .sonne import sonnenstand
from .sprache import tr

GITTER_SCHRITT = 3  # Grad in Richtung und Hoehe
BAHN_SCHRITT_MIN = 10  # Abstand der Rechenpunkte je Bahn
PUNKT_SCHRITT = 3  # jeder wievielte Rechenpunkt in die Kurve geht (alle 30 Min.)


def _gitter(geo: Geometrie) -> list[str]:
    zeilen: list[str] = []
    spalten = range(0, 360, GITTER_SCHRITT)
    for hoehe in range(0, 90, GITTER_SCHRITT):
        h = hoehe + GITTER_SCHRITT / 2  # Mitte des Feldes
        zeile = []
        for az in spalten:
            p = pruefe_sonne(geo, h, az + GITTER_SCHRITT / 2)
            if p.einstrahlung is False:
                zeile.append("0")
            elif p.verschattet:
                zeile.append("1")
            else:
                zeile.append("2" if p.einstrahlung else "0")
        zeilen.append("".join(zeile))
    return zeilen


def _spannen(markiert: list[tuple[datetime, bool]], schritt: timedelta) -> list[list[str]]:
    """Zusammenhaengende Zeitspannen, in denen der Zustand wahr ist (Anfang des ersten bis Ende des letzten Schritts)."""
    spannen: list[list[str]] = []
    beginn: datetime | None = None
    letzte: datetime | None = None
    for zeit, wahr in markiert:
        if wahr:
            if beginn is None:
                beginn = zeit
            letzte = zeit
        elif beginn is not None and letzte is not None:
            spannen.append([f"{beginn:%H:%M}", f"{letzte:%H:%M}"])
            beginn = letzte = None
    if beginn is not None and letzte is not None:
        spannen.append([f"{beginn:%H:%M}", f"{letzte:%H:%M}"])
    return spannen


def _bahn(name: str, tag: date, geo: Geometrie, breite: float, laenge: float, zone: tzinfo) -> dict[str, Any]:
    schritt = timedelta(minutes=BAHN_SCHRITT_MIN)
    start = datetime(tag.year, tag.month, tag.day, tzinfo=zone)
    punkte: list[list[Any]] = []
    scheint: list[tuple[datetime, bool]] = []
    frei: list[tuple[datetime, bool]] = []
    zeit = start
    nr = 0
    while zeit.date() == tag:
        hoehe, az = sonnenstand(zeit, breite, laenge)
        if hoehe > 0:
            p = pruefe_sonne(geo, hoehe, az)
            ueber = hoehe > 0 and p.einstrahlung is not False  # ohne Ausrichtung: Sonne ueber dem Horizont
            scheint.append((zeit, ueber))
            frei.append((zeit, ueber and not p.verschattet))
            if nr % PUNKT_SCHRITT == 0:
                punkte.append([round(az, 1), round(hoehe, 1), f"{zeit:%H:%M}"])
        else:
            scheint.append((zeit, False))
            frei.append((zeit, False))
        zeit += schritt
        nr += 1
    return {
        "name": name, "datum": tag.isoformat(), "punkte": punkte,
        "scheint": _spannen(scheint, schritt), "frei": _spannen(frei, schritt),
    }


def berechne(
    geo: Geometrie, breite: float, laenge: float, zone: tzinfo, jetzt: datetime
) -> dict[str, Any]:
    """Alle Daten der Grafik fuer die eingegebene Geometrie."""
    heute = jetzt.astimezone(zone).date()
    jahr = heute.year
    tage = [
        (tr("Heute"), heute),
        (tr("Sonnenwende Sommer"), date(jahr, 6, 21)),
        (tr("Tag-und-Nachtgleiche"), date(jahr, 3, 20)),
        (tr("Sonnenwende Winter"), date(jahr, 12, 21)),
    ]
    hoehe, az = sonnenstand(jetzt, breite, laenge)
    return {
        "schritt": GITTER_SCHRITT,
        "ausrichtung": geo.ausrichtung,
        "gitter": _gitter(geo),
        "bahnen": [_bahn(name, tag, geo, breite, laenge, zone) for name, tag in tage],
        "jetzt": {"richtung": round(az, 1), "hoehe": round(hoehe, 1)},
    }
