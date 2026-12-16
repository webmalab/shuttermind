"""Sonderzeitraum: fester Zeitraum (z. B. ab 1. Advent) mit einem Zeitfenster und einer Position.

Entscheidungen:
- Start- und Endtag frei als Datum waehlbar oder als benannter Termin (1.-4. Advent, Heiligabend,
  Silvester, Ostern ...) bzw. als gesetzlicher Feiertag (Bibliothek ``holidays``, Bundesland zentral).
- Optional Versatz in Tagen (z. B. "Silvester -1").
- Freie Daten wiederholen sich jedes Jahr (Standard); "einmalig" schaltet den Modus nach dem
  Endtag selbst aus (``abgelaufen``).
- Genau ein Zeitfenster (von/bis, Uhrzeit oder Sonnenereignis) mit einer Position. Ein Fenster, das ueber
  Mitternacht geht (oder dessen "bis" vor dem "von" liegt), gehoert zu dem Tag, an dem es beginnt.
- Ausserhalb von Zeitraum/Zeitfenster ist der Modus inaktiv.

Reines Python (nur ``holidays`` fuer Feiertagsnamen), keine Home-Assistant-Importe.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .modell import MODUS_PRUEFER, Zeitpunkt, _ist_prozent
from .sprache import tr
from .zeit import ZeitErgebnis
from .zeitpunkt import loese_zeitpunkt

ARTEN = ("termin", "datum", "feiertag")
SUCHE_TAGE = 400


# --- Termine ------------------------------------------------------------------------------


def ostersonntag(jahr: int) -> date:
    """Ostersonntag (Gaußsche Osterformel, gregorianisch)."""
    a = jahr % 19
    b, c = divmod(jahr, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    monat, tag = divmod(h + ll - 7 * m + 114, 31)
    return date(jahr, monat, tag + 1)


def _vierter_advent(jahr: int) -> date:
    heiligabend = date(jahr, 12, 24)
    return heiligabend - timedelta(days=(heiligabend.weekday() + 1) % 7)


# Schluessel -> (Anzeigename, Berechnung)
TERMINE: dict[str, tuple[str, Callable[[int], date]]] = {
    "advent1": ("1. Advent", lambda j: _vierter_advent(j) - timedelta(days=21)),
    "advent2": ("2. Advent", lambda j: _vierter_advent(j) - timedelta(days=14)),
    "advent3": ("3. Advent", lambda j: _vierter_advent(j) - timedelta(days=7)),
    "advent4": ("4. Advent", _vierter_advent),
    "nikolaus": ("Nikolaus (6. Dezember)", lambda j: date(j, 12, 6)),
    "heiligabend": ("Heiligabend", lambda j: date(j, 12, 24)),
    "weihnachten1": ("1. Weihnachtstag", lambda j: date(j, 12, 25)),
    "weihnachten2": ("2. Weihnachtstag", lambda j: date(j, 12, 26)),
    "silvester": ("Silvester", lambda j: date(j, 12, 31)),
    "neujahr": ("Neujahr", lambda j: date(j, 1, 1)),
    "dreikoenige": ("Heilige Drei Könige", lambda j: date(j, 1, 6)),
    "rosenmontag": ("Rosenmontag", lambda j: ostersonntag(j) - timedelta(days=48)),
    "karfreitag": ("Karfreitag", lambda j: ostersonntag(j) - timedelta(days=2)),
    "ostersonntag": ("Ostersonntag", ostersonntag),
    "ostermontag": ("Ostermontag", lambda j: ostersonntag(j) + timedelta(days=1)),
    "himmelfahrt": ("Christi Himmelfahrt", lambda j: ostersonntag(j) + timedelta(days=39)),
    "pfingstsonntag": ("Pfingstsonntag", lambda j: ostersonntag(j) + timedelta(days=49)),
    "pfingstmontag": ("Pfingstmontag", lambda j: ostersonntag(j) + timedelta(days=50)),
}


def feiertage_des_jahres(jahr: int, land: str = "DE", bundesland: str | None = None) -> dict[str, date]:
    """Gesetzliche Feiertage (Name auf Deutsch -> Datum), je nach Land/Bundesland."""
    try:
        import holidays
    except ImportError:
        return {}  # Warnung gibt tagesart._feiertage; Sonderzeitraeume mit Feiertagen gelten dann nie

    for sprache in ("de", None):
        try:
            h = holidays.country_holidays(land, subdiv=bundesland or None, years=jahr, language=sprache)
            return {name: tag for tag, name in sorted(h.items())}
        except (NotImplementedError, KeyError, ValueError):
            continue
    return {}


# --- Datenmodell ----------------------------------------------------------------------------


@dataclass
class Tag:
    """Ein Tag im Jahr: Datum (Monat-Tag oder volles Datum), benannter Termin oder Feiertag."""

    art: str = "termin"  # "termin" | "datum" | "feiertag"
    wert: str = "advent1"  # Termin-Schluessel | "MM-DD" / "YYYY-MM-DD" | Feiertagsname
    versatz_tage: int = 0

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Tag:
        return cls(d.get("art", "termin"), d.get("wert", "advent1"), d.get("versatz_tage", 0))

    def zu_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    def pruefe(self, feld: str) -> list[str]:
        f: list[str] = []
        if self.art not in ARTEN:
            return [tr("{feld}: unbekannte Art „{art}“", feld=feld, art=self.art)]
        if self.art == "termin" and self.wert not in TERMINE:
            f.append(tr("{feld}: unbekannter Termin „{wert}“", feld=feld, wert=self.wert))
        if self.art == "datum" and not re.fullmatch(r"(\d{4}-)?\d{2}-\d{2}", str(self.wert)):
            f.append(tr("{feld}: Datum muss MM-TT oder JJJJ-MM-TT sein", feld=feld))
        elif self.art == "datum":
            try:
                self._datum(2024)
            except ValueError:
                f.append(tr("{feld}: ungültiges Datum", feld=feld))
        if self.art == "feiertag" and not str(self.wert).strip():
            f.append(tr("{feld}: Feiertag fehlt", feld=feld))
        if not isinstance(self.versatz_tage, int) or isinstance(self.versatz_tage, bool) or not -366 <= self.versatz_tage <= 366:
            f.append(tr("{feld}: Versatz muss eine ganze Zahl zwischen -366 und 366 Tagen sein", feld=feld))
        return f

    def _datum(self, jahr: int) -> date:
        teile = [int(t) for t in str(self.wert).split("-")]
        if len(teile) == 3:
            return date(teile[0], teile[1], teile[2])
        return date(jahr, teile[0], teile[1])

    def im_jahr(self, jahr: int, land: str = "DE", bundesland: str | None = None) -> date | None:
        """Der Tag im Kalenderjahr ``jahr`` (inkl. Versatz); ``None``, wenn er dort nicht existiert."""
        try:
            if self.art == "termin":
                basis = TERMINE[self.wert][1](jahr)
            elif self.art == "datum":
                basis = self._datum(jahr)
                if len(str(self.wert).split("-")) == 3 and basis.year != jahr:
                    return None  # volles Datum gilt nur in seinem Jahr
            else:
                basis = feiertage_des_jahres(jahr, land, bundesland).get(self.wert)
                if basis is None:
                    return None
        except (KeyError, ValueError):
            return None
        return basis + timedelta(days=self.versatz_tage)


@dataclass
class SonderzeitraumEinstellungen:
    start: Tag = field(default_factory=lambda: Tag("termin", "advent1"))
    ende: Tag = field(default_factory=lambda: Tag("termin", "dreikoenige"))
    jaehrlich: bool = True
    von: Zeitpunkt = field(default_factory=lambda: Zeitpunkt("uhrzeit", "16:00"))
    bis: Zeitpunkt = field(default_factory=lambda: Zeitpunkt("uhrzeit", "00:00"))
    position: int = 100
    lamellen: int | None = None  # nur Jalousie
    # Karten zeigen die Kachel dieses Modus nur, solange der Zeitraum (das Datum, nicht die Uhrzeit) gilt
    karte_nur_im_zeitraum: bool = True

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> SonderzeitraumEinstellungen:
        return cls(
            start=Tag.aus_dict(d.get("start", {})),
            ende=Tag.aus_dict(d.get("ende", {"art": "termin", "wert": "dreikoenige"})),
            jaehrlich=d.get("jaehrlich", True),
            von=Zeitpunkt.aus_dict(d.get("von", {"art": "uhrzeit", "wert": "16:00"})),
            bis=Zeitpunkt.aus_dict(d.get("bis", {"art": "uhrzeit", "wert": "00:00"})),
            position=d.get("position", 100),
            lamellen=d.get("lamellen"),
            karte_nur_im_zeitraum=bool(d.get("karte_nur_im_zeitraum", True)),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.zu_dict(),
            "ende": self.ende.zu_dict(),
            "jaehrlich": self.jaehrlich,
            "von": self.von.zu_dict(),
            "bis": self.bis.zu_dict(),
            "position": self.position,
            "lamellen": self.lamellen,
            "karte_nur_im_zeitraum": self.karte_nur_im_zeitraum,
        }

    def pruefe(self) -> list[str]:
        f = self.start.pruefe(tr("Start")) + self.ende.pruefe(tr("Ende"))
        f += self.von.pruefe(tr("Zeitfenster von")) + self.bis.pruefe(tr("Zeitfenster bis"))
        if self.lamellen is not None and not _ist_prozent(self.lamellen):
            f.append(tr("Lamellen müssen zwischen 0 und 100 liegen"))
        if not _ist_prozent(self.position):
            f.append(tr("Position muss zwischen 0 und 100 liegen"))
        if not self.jaehrlich:
            # einmalig: der Zeitraum muss in einem konkreten Jahr liegen und Start <= Ende sein
            jahr = date.today().year
            for j in (jahr - 1, jahr, jahr + 1):
                s, e = self.start.im_jahr(j), self.ende.im_jahr(j)
                if s and e and e >= s:
                    break
            else:
                f.append(tr("Einmalig: Ende liegt vor dem Start"))
        return f


MODUS_PRUEFER["sonderzeitraum"] = lambda einstellungen: SonderzeitraumEinstellungen.aus_dict(einstellungen).pruefe()


# --- Auswertung -----------------------------------------------------------------------------


@dataclass
class SonderErgebnis(ZeitErgebnis):
    abgelaufen: bool = False  # einmaliger Zeitraum ist vorbei -> Modus kann sich ausschalten


def _zeitraeume(
    einst: SonderzeitraumEinstellungen, jahre: list[int], land: str, bundesland: str | None
) -> list[tuple[date, date]]:
    """Alle (Start, Ende)-Zeitraeume, die in den gegebenen Startjahren beginnen."""
    ergebnis: list[tuple[date, date]] = []
    for jahr in jahre:
        start = einst.start.im_jahr(jahr, land, bundesland)
        if start is None:
            continue
        ende = einst.ende.im_jahr(jahr, land, bundesland)
        if ende is not None and ende < start:  # Ende im Folgejahr (z. B. 1. Advent bis 6. Januar)
            ende = einst.ende.im_jahr(jahr + 1, land, bundesland)
        if ende is None or ende < start:
            continue
        ergebnis.append((start, ende))
    return ergebnis


def ist_im_zeitraum(
    einst: SonderzeitraumEinstellungen, heute: date, land: str = "DE", bundesland: str | None = None
) -> bool:
    """Liegt ``heute`` im Zeitraum (nur das Datum; das Zeitfenster am Tag spielt keine Rolle)?"""
    jahre = [heute.year - 1, heute.year, heute.year + 1]
    return any(s <= heute <= e for s, e in _zeitraeume(einst, jahre, land, bundesland))


def _fenster(
    einst: SonderzeitraumEinstellungen,
    starttag: date,
    ereignisse: dict[str, datetime | None],
    zeitzone: tzinfo,
    schluessel: str,
) -> tuple[datetime, datetime] | None:
    von = loese_zeitpunkt(einst.von, starttag, ereignisse, zeitzone, f"{schluessel}|von")
    bis = loese_zeitpunkt(einst.bis, starttag, ereignisse, zeitzone, f"{schluessel}|bis")
    if von is None or bis is None:
        return None
    if bis <= von:
        bis += timedelta(days=1)  # Fenster geht ueber Mitternacht
    return von, bis


def werte_sonderzeitraum_aus(
    einst: SonderzeitraumEinstellungen,
    jetzt: datetime,
    ereignisse_fuer: Callable[[date], dict[str, datetime | None]],
    zeitzone: tzinfo,
    land: str = "DE",
    bundesland: str | None = None,
    schluessel: str = "",
) -> SonderErgebnis:
    """Meldung des Sonderzeitraums zum Zeitpunkt ``jetzt``."""
    heute = jetzt.astimezone(zeitzone).date()
    jahre = [heute.year - 1, heute.year, heute.year + 1]
    if not einst.jaehrlich:
        zeitraeume = [z for z in _zeitraeume(einst, jahre, land, bundesland)]
        # einmalig: nur der naechstliegende Zeitraum zaehlt; ist er vorbei, ist der Modus abgelaufen
        if zeitraeume:
            letzter_ende = max(e for _, e in zeitraeume)
            if heute > letzter_ende and not any(s > heute for s, _ in zeitraeume):
                return SonderErgebnis(False, None, tr("Einmaliger Zeitraum ist abgelaufen"), "keine", abgelaufen=True)
    else:
        zeitraeume = _zeitraeume(einst, jahre, land, bundesland)
    if not zeitraeume:
        return SonderErgebnis(False, None, tr("Zeitraum nicht bestimmbar"), "keine")

    # Aktiv, wenn jetzt in einem Fenster liegt, das an einem Tag im Zeitraum beginnt (heute oder gestern)
    for versatz in (0, 1):
        starttag = heute - timedelta(days=versatz)
        if not any(s <= starttag <= e for s, e in zeitraeume):
            continue
        fenster = _fenster(einst, starttag, ereignisse_fuer(starttag), zeitzone, schluessel)
        if fenster and fenster[0] <= jetzt < fenster[1]:
            return SonderErgebnis(
                True, int(einst.position),
                tr("Sonderzeitraum {von}–{bis}", von=f"{fenster[0].astimezone(zeitzone):%H:%M}", bis=f"{fenster[1].astimezone(zeitzone):%H:%M}"),
                "fenster", fenster[1], tr("Fenster endet"), lamellen=einst.lamellen,
            )

    # Naechste Aenderung: naechster Fensterbeginn an einem Tag im Zeitraum
    for versatz in range(SUCHE_TAGE):
        tag = heute + timedelta(days=versatz)
        if not any(s <= tag <= e for s, e in zeitraeume + _zeitraeume(einst, [tag.year, tag.year + 1], land, bundesland)):
            continue
        fenster = _fenster(einst, tag, ereignisse_fuer(tag), zeitzone, schluessel)
        if fenster and fenster[0] > jetzt:
            return SonderErgebnis(False, None, tr("außerhalb des Zeitfensters"), "keine", fenster[0], tr("Sonderzeitraum beginnt"))
    return SonderErgebnis(False, None, tr("außerhalb des Zeitraums"), "keine")
