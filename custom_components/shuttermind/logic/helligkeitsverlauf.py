"""Helligkeitsverlauf eines Tages fuer die Grafik im Panel (Hitzeschutz, Reiter „Helligkeit“).

Reine Rechnung (keine Home-Assistant-Importe). Dieselben Pruefungen wie im echten Hitzeschutz
(``logic/hitzeschutz._bewerte``): Sonne ueber dem Horizont, scheint aufs Fenster und ist nicht verschattet,
Mindest-Sonnenhoehe morgens/abends, optionales Zeitfenster. Die Grafik kann also nicht von der Wirklichkeit
abweichen.

Ergebnis (einfache Datentypen fuer die Websocket-Antwort):

- ``punkte``: je ``SCHRITT_MIN`` Minuten ein Eintrag ``[Minute des Tages, Klarhimmel-Lux fuer diesen Sensor,
  aktiv (1/0), Sonnenhoehe]`` - nur, solange die Sonne ueber dem Horizont steht. Die Schwellen (Prozent der
  Klar-Kurve) rechnet das Panel selbst, damit sich die Grafik beim Tippen sofort bewegt.
- ``aktiv``: zusammenhaengende Zeitspannen ``["HH:MM", "HH:MM"]``, in denen der Hitzeschutz wirken darf.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .geometrie import pruefe_sonne
from .hitzeschutz import HitzeEingaben, HitzeschutzEinstellungen, HitzeZustand, bewerte
from .sonne import ereignis_zeiten, sonnenstand
from .zeitpunkt import loese_zeitpunkt

SCHRITT_MIN = 10


def _spannen(markiert: list[tuple[datetime, bool]]) -> list[list[str]]:
    spannen: list[list[str]] = []
    beginn: datetime | None = None
    letzte: datetime | None = None
    for zeit, wahr in markiert:
        if wahr:
            beginn = beginn or zeit
            letzte = zeit
        elif beginn is not None and letzte is not None:
            spannen.append([f"{beginn:%H:%M}", f"{letzte:%H:%M}"])
            beginn = letzte = None
    if beginn is not None and letzte is not None:
        spannen.append([f"{beginn:%H:%M}", f"{letzte:%H:%M}"])
    return spannen


def _zeitgrenzen(einst: HitzeschutzEinstellungen, tag: date, breite: float, laenge: float, zone: tzinfo, schluessel: str):
    ereignisse = ereignis_zeiten(tag, breite, laenge, zone)
    von = loese_zeitpunkt(einst.aktiv_von, tag, ereignisse, zone, schluessel) if einst.aktiv_von else None
    bis = loese_zeitpunkt(einst.aktiv_bis, tag, ereignisse, zone, schluessel) if einst.aktiv_bis else None
    return von, bis


def berechne(
    einst: HitzeschutzEinstellungen, breite: float, laenge: float, zone: tzinfo, jetzt: datetime, schluessel: str = "",
    tag: date | None = None,
) -> dict[str, Any]:
    """Klar-Kurve und aktive Zeiten eines Tages (Standard: heute)."""
    heute = jetzt.astimezone(zone).date()
    tag = tag or heute
    von, bis = _zeitgrenzen(einst, tag, breite, laenge, zone, schluessel)
    schritt = timedelta(minutes=SCHRITT_MIN)
    zeit = datetime(tag.year, tag.month, tag.day, tzinfo=zone)
    punkte: list[list[Any]] = []
    markiert: list[tuple[datetime, bool]] = []
    while zeit.date() == tag:
        hoehe, az = sonnenstand(zeit, breite, laenge)
        if hoehe > 0:
            p = pruefe_sonne(einst.geometrie, hoehe, az)
            mindestens = einst.min_hoehe_abends if az >= 180 else einst.min_hoehe_morgens
            aktiv = (
                p.einstrahlung is not False and not p.verschattet and hoehe >= mindestens
                and not (von is not None and zeit < von) and not (bis is not None and zeit > bis)
            )
            minute = zeit.hour * 60 + zeit.minute
            punkte.append([minute, round(einst.klar_lux(hoehe)), 1 if aktiv else 0, round(hoehe, 1)])
            markiert.append((zeit, aktiv))
        else:
            markiert.append((zeit, False))
        zeit += schritt
    return {"schritt": SCHRITT_MIN, "punkte": punkte, "aktiv": _spannen(markiert), "datum": tag.isoformat()}


Werte = list[tuple[datetime, float | None]]  # nach Zeit sortiert; None = nicht verfügbar (wie im echten Betrieb)


class Reihe:
    """Messreihe: zuletzt bekannter Wert zu einem Zeitpunkt (None, wenn es davor keinen gibt oder der Sensor ausfiel)."""

    def __init__(self, werte: Werte) -> None:
        self._zeiten = [w[0] for w in werte]
        self._werte = [w[1] for w in werte]

    def bei(self, zeit: datetime) -> float | None:
        i = bisect_right(self._zeiten, zeit)
        return self._werte[i - 1] if i else None


def mittel_je_zeitraum(werte: Werte, zone: tzinfo) -> list[list[float]]:
    """Mittelwerte je ``SCHRITT_MIN`` Minuten: ``[Minute des Tages, Wert]`` (nur Zeiträume mit Messwerten)."""
    summen: dict[int, list[float]] = {}
    for zeit, wert in werte:
        if wert is None:
            continue
        lokal = zeit.astimezone(zone)
        summen.setdefault((lokal.hour * 60 + lokal.minute) // SCHRITT_MIN * SCHRITT_MIN, []).append(wert)
    return [[m, round(sum(w) / len(w))] for m, w in sorted(summen.items())]


def simuliere(
    einst: HitzeschutzEinstellungen, lux: Werte, innen: Werte, aussen: Werte,
    breite: float, laenge: float, zone: tzinfo, tag: date, bis: datetime, schluessel: str = "",
) -> list[list[str]]:
    """Wann hätte der Hitzeschutz an diesem Tag zugefahren sein sollen? (Spielt den echten ``bewerte`` durch.)

    Nachgespielt wird im 5-Minuten-Takt von Mitternacht bis ``bis`` mit den damaligen Messwerten (zuletzt bekannter
    Wert; ausgefallene Sensoren zählen als „nicht verfügbar“ wie im echten Betrieb). Fehlen Temperaturen, fährt der
    Hitzeschutz nie zu – auch das wie im echten Betrieb. Nicht nachgespielt wird die Startphase nach einem Neustart.
    Rückgabe: Zeitspannen ``["HH:MM", "HH:MM"]`` mit zugefahrenem Hitzeschutz.
    """
    zeit_von, zeit_bis = _zeitgrenzen(einst, tag, breite, laenge, zone, schluessel)
    zustand = HitzeZustand()
    r_lux, r_innen, r_aussen = Reihe(lux), Reihe(innen), Reihe(aussen)
    schritt = timedelta(minutes=5)
    zeit = datetime(tag.year, tag.month, tag.day, tzinfo=zone)
    markiert: list[tuple[datetime, bool]] = []
    while zeit.date() == tag and zeit <= bis:
        hoehe, az = sonnenstand(zeit, breite, laenge)
        p = pruefe_sonne(einst.geometrie, hoehe, az) if hoehe > 0 else None
        ein = HitzeEingaben(
            lux=r_lux.bei(zeit), innen=r_innen.bei(zeit), aussen=r_aussen.bei(zeit),
            sonnenhoehe=hoehe, sonnenrichtung=az,
            einstrahlung=p.einstrahlung if p else None, verschattet=bool(p and p.verschattet),
            verschatter=p.verschatter if p else None, zeit_von=zeit_von, zeit_bis=zeit_bis,
        )
        markiert.append((zeit, bewerte(einst, zustand, zeit, ein).aktiv))
        zeit += schritt
    return _spannen(markiert)
