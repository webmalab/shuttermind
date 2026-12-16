"""Zeitpunkt „Helligkeit“ im Zeit-Modus: auffahren, wenn es hell genug ist, zufahren, wenn es dunkel genug ist.

Anders als Uhrzeit und Sonnenstand steht der Zeitpunkt nicht vorher fest. Er entsteht, sobald der
Lux-Wert die Schwelle lange genug über- bzw. unterschreitet, und wird dann je Tag gemerkt:

- Auffahren zählt nur vor dem Sonnenhöchststand, Zufahren nur danach.
- „frühestens“ / „spätestens“ sind optional; bei „spätestens“ wird in jedem Fall gefahren.
- Ist der Sensor ausgefallen oder gibt es eine Lücke in der Beobachtung (Home Assistant lief nicht,
  Modus aus, gerade erst eingestellt), gelten Sonnenaufgang bzw. Sonnenuntergang.
- Wurde der Sensor ab dieser Zeit durchgehend gesehen und die Schwelle nie erreicht, passiert nichts.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

from .modell import Zeitpunkt
from .sprache import tr

ART = "helligkeit"
HALTEN_STANDARD_MIN = 5
ERSATZ_EREIGNIS = {"auf": "sunriseStart", "zu": "sunsetEnd"}
_AUFHEBEN_TAGE = 10
# so lange darf zwischen zwei Messungen nichts kommen, ohne dass der Tag als lueckenhaft gilt
LUECKE = timedelta(minutes=15)
_MERKEN_ALLE = timedelta(minutes=5)  # Beobachtung nur grob fortschreiben (sonst staendiges Speichern)


@dataclass
class HelligkeitsZustand:
    """Gemerktes je Zeit-Modus. Schlüssel: Richtung („auf“/„zu“) und Tag."""

    ausloeser: dict[str, datetime] = field(default_factory=dict)  # "auf|2026-12-05" -> Zeitpunkt
    gesehen_bis: dict[str, datetime] = field(default_factory=dict)  # lueckenlos beobachtet bis
    seit: dict[str, datetime] = field(default_factory=dict)  # Schwelle erfüllt seit (nicht gespeichert)
    fehlt_seit: datetime | None = None  # Sensor ohne Wert seit (nicht gespeichert)
    stand: datetime | None = None  # nur fuer Vorschauen: danach ist nichts bekannt (nicht gespeichert)

    def zu_dict(self) -> dict[str, Any]:
        return {
            "ausloeser": {k: v.isoformat() for k, v in self.ausloeser.items()},
            "gesehen_bis": {k: v.isoformat() for k, v in self.gesehen_bis.items()},
        }

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> HelligkeitsZustand:
        return cls(
            ausloeser={k: datetime.fromisoformat(v) for k, v in (d.get("ausloeser") or {}).items()},
            gesehen_bis={k: datetime.fromisoformat(v) for k, v in (d.get("gesehen_bis") or {}).items()},
        )

    def raeume_auf(self, heute: date) -> None:
        grenze = (heute - timedelta(days=_AUFHEBEN_TAGE)).isoformat()
        self.ausloeser = {k: v for k, v in self.ausloeser.items() if k.split("|")[1] >= grenze}
        self.gesehen_bis = {k: v for k, v in self.gesehen_bis.items() if k.split("|")[1] >= grenze}


def schluessel(art: str, tag: date) -> str:
    return f"{art}|{tag.isoformat()}"


def bedingung_text(zp: Zeitpunkt, art: str) -> str:
    return tr("bei über {lux} Lux" if art == "auf" else "bei unter {lux} Lux", lux=f"{float(zp.wert):g}")


def _uhr(text: str, tag: date, zone: tzinfo) -> datetime:
    stunde, minute = text.split(":")
    return datetime.combine(tag, time(int(stunde), int(minute)), tzinfo=zone)


def _mittag(tag: date, ereignisse: dict[str, datetime | None], zone: tzinfo) -> datetime:
    return ereignisse.get("solarNoon") or datetime.combine(tag, time(12), tzinfo=zone)


def fenster_ende(art: str, tag: date, ereignisse: dict[str, datetime | None], zone: tzinfo) -> datetime:
    """Bis wann die Helligkeit an diesem Tag zählt."""
    if art == "auf":
        return _mittag(tag, ereignisse, zone)
    return datetime.combine(tag + timedelta(days=1), time(0), tzinfo=zone)


def _ersatz(zp: Zeitpunkt, art: str, tag: date, ereignisse: dict[str, datetime | None], zone: tzinfo) -> datetime | None:
    zeit = ereignisse.get(ERSATZ_EREIGNIS[art])
    if zeit is not None and zp.fruehestens:
        zeit = max(zeit, _uhr(zp.fruehestens, tag, zone))
    return zeit


def loese_helligkeit(
    zp: Zeitpunkt,
    art: str,
    tag: date,
    jetzt: datetime,
    ereignisse: dict[str, datetime | None],
    zone: tzinfo,
    zustand: HelligkeitsZustand | None,
) -> datetime | None:
    """Zeitpunkt an ``tag`` aus Sicht von ``jetzt`` oder ``None`` (steht nicht fest bzw. entfällt)."""
    key = schluessel(art, tag)
    spaet = _uhr(zp.spaetestens, tag, zone) if zp.spaetestens else None
    if zustand is not None and key in zustand.ausloeser:
        ausgeloest = zustand.ausloeser[key]
        return min(ausgeloest, spaet) if spaet else ausgeloest
    if spaet is not None:
        return spaet
    ersatz = _ersatz(zp, art, tag, ereignisse, zone)
    if ersatz is None:
        return None
    grenze = min(jetzt, fenster_ende(art, tag, ereignisse, zone))
    if zustand is not None and zustand.stand is not None:
        grenze = min(grenze, zustand.stand)  # Vorschau: Kuenftiges nicht vorhersagen
    if grenze <= ersatz + LUECKE:
        return None  # noch nichts verpasst
    bis = zustand.gesehen_bis.get(key) if zustand is not None else None
    if bis is not None and bis + LUECKE >= grenze:
        return None  # durchgehend beobachtet: es wurde wirklich nicht hell/dunkel genug
    return ersatz


def _merke_beobachtung(zustand: HelligkeitsZustand, key: str, jetzt: datetime, ersatz: datetime | None) -> None:
    """Beobachtung fortschreiben, solange ab der Ersatzzeit keine Luecke entstanden ist."""
    bis = zustand.gesehen_bis.get(key)
    if ersatz is not None:
        anschluss = ersatz if bis is None else max(bis, ersatz)
        if jetzt > anschluss + LUECKE:
            return
    if bis is None or jetzt - bis >= _MERKEN_ALLE:
        zustand.gesehen_bis[key] = jetzt


def beobachte(
    zp: Zeitpunkt,
    art: str,
    jetzt: datetime,
    lux: float | None,
    ereignisse: dict[str, datetime | None],
    zone: tzinfo,
    zustand: HelligkeitsZustand,
    halten_min: float = HALTEN_STANDARD_MIN,
) -> datetime | None:
    """Aktuellen Lux-Wert verarbeiten. Rückgabe: wann erneut geprüft werden muss (oder ``None``)."""
    tag = jetzt.astimezone(zone).date()
    key = schluessel(art, tag)
    if key in zustand.ausloeser:
        zustand.seit.pop(art, None)
        return None
    mittag = _mittag(tag, ereignisse, zone)
    if (art == "auf") != (jetzt < mittag):  # falsche Tageshälfte
        zustand.seit.pop(art, None)
        return mittag if art == "zu" else None
    spaet = _uhr(zp.spaetestens, tag, zone) if zp.spaetestens else None
    if spaet is not None and jetzt >= spaet:
        return None  # „spätestens“ ist erreicht, mehr ändert sich heute nicht
    halten = timedelta(minutes=halten_min)

    if lux is None:
        zustand.seit.pop(art, None)
        zustand.fehlt_seit = zustand.fehlt_seit or jetzt
        ersatz = _ersatz(zp, art, tag, ereignisse, zone)
        if spaet is not None or ersatz is None:
            return spaet
        # ein kurzer Aussetzer (Neustart, Funkloch) soll noch nichts auslösen
        faellig = max(ersatz, zustand.fehlt_seit + halten)
        if jetzt < faellig:
            return faellig
        zustand.ausloeser[key] = faellig
        return None

    zustand.fehlt_seit = None
    _merke_beobachtung(zustand, key, jetzt, _ersatz(zp, art, tag, ereignisse, zone))
    erfuellt = lux > float(zp.wert) if art == "auf" else lux < float(zp.wert)
    if not erfuellt:
        zustand.seit.pop(art, None)
        return spaet
    faellig = zustand.seit.setdefault(art, jetzt) + halten
    if zp.fruehestens:
        faellig = max(faellig, _uhr(zp.fruehestens, tag, zone))
    if jetzt < faellig:
        return faellig
    zustand.ausloeser[key] = jetzt
    zustand.seit.pop(art, None)
    return None
