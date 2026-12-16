"""Fenstergeometrie und Verschattung für den Hitzeschutz.

Alles ist reine Rechnung (keine Home-Assistant-Importe). Richtungen werden wie beim Kompass
von Norden im Uhrzeigersinn gemessen (0 = Nord, 90 = Ost, 180 = Süd, 270 = West).

- **Einstrahlung:** Kosinus des Winkels zwischen Sonne und Fensternormale. Das Fenster gilt nur
  als angestrahlt, wenn er über der „Mindest-Einstrahlung“ liegt (Streiflicht zählt nicht).
- **Verschattung:** beliebig viele Modelle zugleich; verschattet ist das Fenster, sobald
  *eines* davon es verschattet.
  - ``einfach``: Vordachkante in Höhe/Tiefe über der Fenster-Unterkante.
  - ``dach``: Satteldach (First waagerecht von der Wand nach außen, Dachfläche fällt seitlich
    ab), geschlossen gelöst; das Fenster gilt nur als verschattet, wenn *alle* Punkte
    der Fensterbreite im Schatten liegen.
  - ``horizont``: Tabelle „Richtung von–bis → Höhe“ (Nachbarhäuser, Bäume): Liegt die Sonne in
    einem Bereich unter dessen Höhe, ist sie verdeckt. Hängt nicht von der Fensterrichtung ab.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .modell import _ist_zahl
from .sprache import tr

VERSCHATTUNG_TYPEN = ("einfach", "dach", "horizont")
RASTERPUNKTE = 41  # Prüfpunkte über die Fensterbreite beim Dach-Modell


def _rad(grad: float) -> float:
    return math.radians(grad)


def _zahl(wert: Any, standard: float | None = None) -> float | None:
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else standard


# --- Sonne und Fenster im gemeinsamen Koordinatensystem -----------------------------------------


@dataclass
class _Lage:
    """Sonnenrichtung in der Fensterebene: Anteil senkrecht zum Fenster, nach oben und seitlich."""

    normal: float
    hoch: float
    seitlich: float


def _lage(hoehe: float, azimut: float, fenster_azimut: float, neigung: float) -> _Lage:
    e, a, n, fa = _rad(hoehe), _rad(azimut), _rad(neigung), _rad(fenster_azimut)
    sonne = (math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e))
    normale = (math.sin(n) * math.sin(fa), math.sin(n) * math.cos(fa), math.cos(n))
    hoch = (-math.cos(n) * math.sin(fa), -math.cos(n) * math.cos(fa), math.sin(n))
    seitlich = (
        normale[1] * hoch[2] - normale[2] * hoch[1],
        normale[2] * hoch[0] - normale[0] * hoch[2],
        normale[0] * hoch[1] - normale[1] * hoch[0],
    )

    def punkt(u: tuple[float, float, float], v: tuple[float, float, float]) -> float:
        return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]

    return _Lage(punkt(sonne, normale), punkt(sonne, hoch), punkt(sonne, seitlich))


def einfallswinkel_cos(hoehe: float, azimut: float, fenster_azimut: float, neigung: float) -> float:
    """Kosinus des Einfallswinkels (1 = Sonne genau von vorne, ≤ 0 = Sonne hinter dem Fenster)."""
    return _lage(hoehe, azimut, fenster_azimut, neigung).normal


# --- Verschattungsmodelle ------------------------------------------------------------------------


def verschattet_einfach(lage: _Lage, hoehe_m: float, tiefe_m: float) -> bool:
    """Vordachkante in ``hoehe_m`` über der Fenster-Unterkante und ``tiefe_m`` vor der Wand."""
    if lage.normal <= 0:
        return False
    wirksam = math.atan2(lage.hoch, lage.normal)  # Winkel der Sonne in der Einfallsebene
    return wirksam > math.atan2(hoehe_m, tiefe_m)


def verschattet_dach(
    lage: _Lage, first_hoehe: float, ueberstand: float, dach_neigung: float,
    first_abstand: float, dach_breite: float, fensterbreite: float,
) -> bool:
    """Satteldach über dem Fenster; ``True`` nur, wenn das ganze Fenster im Schatten liegt."""
    if not 0 <= dach_neigung < 90 or lage.normal <= 0:
        return False
    k = math.tan(_rad(dach_neigung))
    halbe_breite = dach_breite / 2
    r = lage.hoch / lage.normal
    q = lage.seitlich / lage.normal

    def punkt_verschattet(s0: float) -> bool:
        # Strahl: Höhe r*d, seitlich s0 + q*d. Dachhöhe: first_hoehe - k*|seitlich - first_abstand|.
        # Der Betrag zerfällt in zwei lineare Äste; beide werden geprüft.
        u0 = s0 - first_abstand
        kandidaten: list[float] = []
        nenner = r + k * q
        if nenner != 0:
            d = (first_hoehe - k * u0) / nenner
            if u0 + q * d >= 0:
                kandidaten.append(d)
        nenner = r - k * q
        if nenner != 0:
            d = (first_hoehe + k * u0) / nenner
            if u0 + q * d <= 0:
                kandidaten.append(d)
        return any(
            d > 0 and d <= ueberstand and abs(s0 + q * d - first_abstand) <= halbe_breite for d in kandidaten
        )

    if fensterbreite <= 0:
        return punkt_verschattet(0.0)
    for i in range(RASTERPUNKTE):
        if not punkt_verschattet(-fensterbreite / 2 + fensterbreite * i / (RASTERPUNKTE - 1)):
            return False
    return True


def verschattet_horizont(azimut: float, hoehe: float, bereiche: list[Bereich]) -> Bereich | None:
    """Der Bereich, der die Sonne verdeckt (Sonne unter dessen Höhe), sonst ``None``."""
    for b in bereiche:
        if b.enthaelt(azimut) and hoehe < b.hoehe:
            return b
    return None


# --- Einstellungen --------------------------------------------------------------------------------


@dataclass
class Bereich:
    von: float = 0
    bis: float = 0
    hoehe: float = 0  # Sonne darunter ist verdeckt (Grad)

    def enthaelt(self, azimut: float) -> bool:
        """Richtung in [von, bis]; ``von > bis`` läuft über Nord (z. B. 330 → 20)."""
        a = azimut % 360
        if self.von <= self.bis:
            return self.von <= a <= self.bis
        return a >= self.von or a <= self.bis

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Bereich:
        return cls(von=_zahl(d.get("von"), 0), bis=_zahl(d.get("bis"), 0), hoehe=_zahl(d.get("hoehe"), 0))

    def zu_dict(self) -> dict[str, Any]:
        return {"von": self.von, "bis": self.bis, "hoehe": self.hoehe}


@dataclass
class Verschattung:
    typ: str = "einfach"
    name: str = ""  # frei wählbar, erscheint im Grund („Dachüberstand“, „Nachbarhaus“ …)
    # einfach
    hoehe: float | None = None
    tiefe: float | None = None
    # dach
    first_hoehe: float | None = None
    ueberstand: float | None = None
    dach_neigung: float | None = None
    first_abstand: float = 0
    dach_breite: float | None = None
    # horizont
    bereiche: list[Bereich] = field(default_factory=list)

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Verschattung:
        return cls(
            typ=d.get("typ") or "einfach",
            name=str(d.get("name") or ""),
            hoehe=_zahl(d.get("hoehe")), tiefe=_zahl(d.get("tiefe")),
            first_hoehe=_zahl(d.get("first_hoehe")), ueberstand=_zahl(d.get("ueberstand")),
            dach_neigung=_zahl(d.get("dach_neigung")), first_abstand=_zahl(d.get("first_abstand"), 0),
            dach_breite=_zahl(d.get("dach_breite")),
            bereiche=[Bereich.aus_dict(b) for b in d.get("bereiche") or [] if isinstance(b, dict)],
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "typ": self.typ, "name": self.name, "hoehe": self.hoehe, "tiefe": self.tiefe,
            "first_hoehe": self.first_hoehe, "ueberstand": self.ueberstand, "dach_neigung": self.dach_neigung,
            "first_abstand": self.first_abstand, "dach_breite": self.dach_breite,
            "bereiche": [b.zu_dict() for b in self.bereiche],
        }

    @property
    def anzeige_name(self) -> str:
        return self.name or tr({"einfach": "Vordach", "dach": "Dach", "horizont": "Horizont"}.get(self.typ, self.typ))

    def pruefe(self, nr: int) -> list[str]:
        titel = tr("Verschattung {nr}", nr=nr)
        if self.typ not in VERSCHATTUNG_TYPEN:
            return [tr("{titel}: unbekannte Art „{typ}“", titel=titel, typ=self.typ)]
        f: list[str] = []

        def positiv(name: str, wert: float | None, maximum: float = 100) -> None:
            if not _ist_zahl(wert, 0, maximum) or wert is None or wert <= 0:
                f.append(tr("{titel}: {name} muss eine Zahl größer 0 sein", titel=titel, name=name))

        if self.typ == "einfach":
            positiv(tr("Höhe"), self.hoehe)
            positiv(tr("Tiefe"), self.tiefe)
        elif self.typ == "dach":
            positiv(tr("First-Höhe"), self.first_hoehe)
            positiv(tr("Überstand"), self.ueberstand)
            positiv(tr("Dachbreite"), self.dach_breite)
            if not _ist_zahl(self.dach_neigung, 0, 89.9):
                f.append(tr("{titel}: Dachneigung muss zwischen 0 und 89,9 Grad liegen", titel=titel))
            if not _ist_zahl(self.first_abstand, -100, 100):
                f.append(tr("{titel}: Abstand des Firsts muss eine Zahl sein", titel=titel))
        else:
            if not self.bereiche:
                f.append(tr("{titel}: mindestens ein Bereich nötig", titel=titel))
            for j, b in enumerate(self.bereiche, start=1):
                if not _ist_zahl(b.von, 0, 360) or not _ist_zahl(b.bis, 0, 360):
                    f.append(tr("{titel}, Bereich {j}: Richtungen müssen zwischen 0 und 360 Grad liegen", titel=titel, j=j))
                if not _ist_zahl(b.hoehe, 0, 90):
                    f.append(tr("{titel}, Bereich {j}: Höhe muss zwischen 0 und 90 Grad liegen", titel=titel, j=j))
        return f


@dataclass
class Geometrie:
    """Das Fenster und alles, was ihm die Sonne nimmt. Ohne Ausrichtung wird nichts geprüft."""

    ausrichtung: float | None = None  # Richtung, in die das Fenster zeigt (leer = nicht geprüft)
    neigung: float = 90  # 90 = senkrechte Fassade, kleine Werte = flaches Dachfenster
    fensterbreite: float = 1.0
    min_einstrahlung: float = 0.1  # Kosinus-Schwelle
    verschattungen: list[Verschattung] = field(default_factory=list)

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> Geometrie:
        d = d or {}
        return cls(
            ausrichtung=_zahl(d.get("ausrichtung")),
            neigung=_zahl(d.get("neigung"), 90),
            fensterbreite=_zahl(d.get("fensterbreite"), 1.0),
            min_einstrahlung=_zahl(d.get("min_einstrahlung"), 0.1),
            verschattungen=[Verschattung.aus_dict(v) for v in d.get("verschattungen") or [] if isinstance(v, dict)],
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "ausrichtung": self.ausrichtung, "neigung": self.neigung, "fensterbreite": self.fensterbreite,
            "min_einstrahlung": self.min_einstrahlung,
            "verschattungen": [v.zu_dict() for v in self.verschattungen],
        }

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if self.ausrichtung is not None and not _ist_zahl(self.ausrichtung, 0, 360):
            f.append(tr("Fenster: Ausrichtung muss zwischen 0 und 360 Grad liegen"))
        if not _ist_zahl(self.neigung, 0, 90):
            f.append(tr("Fenster: Neigung muss zwischen 0 und 90 Grad liegen"))
        if not _ist_zahl(self.fensterbreite, 0, 20):
            f.append(tr("Fenster: Breite muss zwischen 0 und 20 Metern liegen"))
        if not _ist_zahl(self.min_einstrahlung, 0, 1):
            f.append(tr("Fenster: Mindest-Einstrahlung muss zwischen 0 und 1 liegen"))
        for nr, v in enumerate(self.verschattungen, start=1):
            f += v.pruefe(nr)
            if v.typ in ("einfach", "dach") and self.ausrichtung is None:
                f.append(tr("Verschattung {nr}: Dafür wird die Ausrichtung des Fensters gebraucht", nr=nr))
        return f


# --- Prüfung zu einem Sonnenstand -----------------------------------------------------------------


@dataclass
class SonnenPruefung:
    einstrahlung: bool | None  # None = nicht geprüft (keine Ausrichtung angegeben)
    cos: float | None
    verschattet: bool
    verschatter: str | None  # Name der Verschattung, die greift

    @property
    def text(self) -> str:
        if self.einstrahlung is False:
            return tr("Sonne scheint nicht aufs Fenster (Einfallswinkel-Kosinus {cos})", cos=f"{self.cos:.2f}")
        if self.verschattet:
            return tr("Sonne ist verschattet ({verschatter})", verschatter=self.verschatter)
        if self.einstrahlung:
            return tr("Sonne scheint aufs Fenster (Einfallswinkel-Kosinus {cos}, nicht verschattet)", cos=f"{self.cos:.2f}")
        return tr("Fenstergeometrie nicht angegeben – wird nicht geprüft")


def pruefe_sonne(geo: Geometrie, hoehe: float, azimut: float) -> SonnenPruefung:
    """Fällt die Sonne zu diesem Stand aufs Fenster, und wird sie verdeckt?"""
    lage = cos = None
    einstrahlung: bool | None = None
    if geo.ausrichtung is not None:
        lage = _lage(hoehe, azimut, geo.ausrichtung, geo.neigung)
        cos = lage.normal
        einstrahlung = hoehe > 0 and cos > geo.min_einstrahlung
        if not einstrahlung:
            return SonnenPruefung(False, cos, False, None)
    for v in geo.verschattungen:
        if v.typ == "horizont":
            treffer = verschattet_horizont(azimut, hoehe, v.bereiche)
            if treffer is not None:
                return SonnenPruefung(einstrahlung, cos, True, v.anzeige_name)
        elif lage is not None:
            if v.typ == "einfach" and v.hoehe and v.tiefe:
                schatten = verschattet_einfach(lage, v.hoehe, v.tiefe)
            elif v.typ == "dach" and None not in (v.first_hoehe, v.ueberstand, v.dach_neigung, v.dach_breite):
                schatten = verschattet_dach(
                    lage, v.first_hoehe, v.ueberstand, v.dach_neigung, v.first_abstand, v.dach_breite,
                    geo.fensterbreite,
                )
            else:
                schatten = False
            if schatten:
                return SonnenPruefung(einstrahlung, cos, True, v.anzeige_name)
    return SonnenPruefung(einstrahlung, cos, False, None)
