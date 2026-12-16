"""Bedingungsbaustein: wiederverwendbare Bedingungen auf Entitaeten.

Vier Arten:
- ``binaer``: Entitaet im Zustand an/aus (z. B. Bewegungsmelder "aus").
- ``zahl``: Zahlenwert ueber/unter einer Schwelle, mit Hysterese (Freigabe-Schwelle).
- ``text``: Zustand ist einer aus einer Liste (z. B. Wetterlage).
- ``ereignis``: das letzte Ereignis einer Ereignis-Entitaet liegt mindestens N Minuten zurueck.

Zeitverhalten je Bedingung: ``mindestdauer_min`` (erst nach so langer ununterbrochener Erfuellung
gilt sie) und ``verzoegerung_aus_min`` (so lange wirkt sie nach dem Ende noch nach; Standard 0 = sofort).
Faellt die Entitaet aus, entscheidet ``bei_ausfall`` (Standard: nicht erfuellt).

Mehrere Bedingungen werden in einer Gruppe mit UND/ODER verknuepft. Reines Python.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .fenster import normalisiere
from .modell import _ID, _entity_fehler, _ist_zahl
from .sprache import tr

ARTEN = ("binaer", "zahl", "text", "ereignis")
AUSFALL = ("nicht_erfuellt", "erfuellt")


@dataclass
class Kondition:
    id: str
    entity_id: str
    art: str = "binaer"
    erwartet: str = "on"  # binaer: "on" | "off"
    richtung: str = "ueber"  # zahl: "ueber" | "unter"
    schwelle: float | None = None  # zahl
    freigabe: float | None = None  # zahl: Hysterese (None = gleiche Schwelle)
    zustaende: list[str] = field(default_factory=list)  # text
    mindestalter_min: float = 0  # ereignis
    mindestdauer_min: float = 0
    verzoegerung_aus_min: float = 0
    bei_ausfall: str = "nicht_erfuellt"

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Kondition:
        return cls(
            id=d.get("id", ""),
            entity_id=d.get("entity_id", ""),
            art=d.get("art", "binaer"),
            erwartet=d.get("erwartet", "on"),
            richtung=d.get("richtung", "ueber"),
            schwelle=d.get("schwelle"),
            freigabe=d.get("freigabe"),
            zustaende=list(d.get("zustaende", [])),
            mindestalter_min=d.get("mindestalter_min", 0),
            mindestdauer_min=d.get("mindestdauer_min", 0),
            verzoegerung_aus_min=d.get("verzoegerung_aus_min", 0),
            bei_ausfall=d.get("bei_ausfall", "nicht_erfuellt"),
        )

    def zu_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    def pruefe(self, feld: str | None = None) -> list[str]:
        feld = tr("Bedingung") if feld is None else feld
        f = _entity_fehler(self.entity_id, tr("{feld}: Entität", feld=feld))
        if not _ID.match(self.id or ""):
            f.append(tr("{feld}: ungültige ID", feld=feld))
        if self.art not in ARTEN:
            f.append(tr("{feld}: unbekannte Art „{art}“", feld=feld, art=self.art))
        if self.bei_ausfall not in AUSFALL:
            f.append(tr("{feld}: „bei Ausfall“ muss nicht_erfuellt oder erfuellt sein", feld=feld))
        if self.art == "binaer" and self.erwartet not in ("on", "off"):
            f.append(tr("{feld}: erwarteter Zustand muss on oder off sein", feld=feld))
        if self.art == "zahl":
            if self.richtung not in ("ueber", "unter"):
                f.append(tr("{feld}: Richtung muss ueber oder unter sein", feld=feld))
            if not _ist_zahl(self.schwelle, -1e9, 1e9):
                f.append(tr("{feld}: Schwelle fehlt", feld=feld))
            elif self.freigabe is not None:
                if not _ist_zahl(self.freigabe, -1e9, 1e9):
                    f.append(tr("{feld}: Freigabe-Schwelle ist keine Zahl", feld=feld))
                elif self.richtung == "ueber" and self.freigabe > self.schwelle:
                    f.append(tr("{feld}: Freigabe darf bei „über“ nicht größer als die Schwelle sein", feld=feld))
                elif self.richtung == "unter" and self.freigabe < self.schwelle:
                    f.append(tr("{feld}: Freigabe darf bei „unter“ nicht kleiner als die Schwelle sein", feld=feld))
        if self.art == "text" and (not self.zustaende or not all(isinstance(z, str) and z for z in self.zustaende)):
            f.append(tr("{feld}: mindestens ein Zustand nötig", feld=feld))
        for name, wert in (
            ("mindestalter_min", self.mindestalter_min),
            ("mindestdauer_min", self.mindestdauer_min),
            ("verzoegerung_aus_min", self.verzoegerung_aus_min),
        ):
            if not _ist_zahl(wert, 0, 100000):
                f.append(tr("{feld}: {name} muss zwischen 0 und 100000 liegen", feld=feld, name=name))
        return f


@dataclass
class KonditionsGruppe:
    verknuepfung: str = "und"  # "und" | "oder"
    konditionen: list[Kondition] = field(default_factory=list)

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> KonditionsGruppe | None:
        if not d:
            return None
        return cls(d.get("verknuepfung", "und"), [Kondition.aus_dict(k) for k in d.get("konditionen", [])])

    def zu_dict(self) -> dict[str, Any]:
        return {"verknuepfung": self.verknuepfung, "konditionen": [k.zu_dict() for k in self.konditionen]}

    def entity_ids(self) -> list[str]:
        return [k.entity_id for k in self.konditionen]

    def pruefe(self, feld: str | None = None) -> list[str]:
        feld = tr("Bedingungen") if feld is None else feld
        f: list[str] = []
        if self.verknuepfung not in ("und", "oder"):
            f.append(tr("{feld}: Verknüpfung muss und oder oder sein", feld=feld))
        if not self.konditionen:
            f.append(tr("{feld}: mindestens eine Bedingung nötig", feld=feld))
        ids: set[str] = set()
        for k in self.konditionen:
            if k.id in ids:
                f.append(tr("{feld}: Bedingungs-ID „{id}“ kommt mehrfach vor", feld=feld, id=k.id))
            ids.add(k.id)
            f += k.pruefe(tr("{feld}, „{id}“", feld=feld, id=k.id))
        return f


# --- Auswertung -------------------------------------------------------------------------


def ausgefallene(gruppe: KonditionsGruppe, zustaende: dict[str, str | None], jetzt: datetime) -> list[str]:
    """Entitäten, deren Ausfall dafür sorgt, dass ihre Bedingung als nicht erfüllt zählt."""
    return [
        k.entity_id for k in gruppe.konditionen
        if k.bei_ausfall != "erfuellt" and roh_erfuellt(k, zustaende.get(k.entity_id), jetzt) is None
    ]


def roh_erfuellt(
    k: Kondition, zustand: str | None, jetzt: datetime, vorher: bool | None = None
) -> bool | None:
    """Ist die Bedingung zu diesem Zustand erfuellt? ``None`` = nicht verfuegbar/nicht lesbar."""
    if zustand is None:
        return None
    text = str(zustand).strip()
    if k.art == "ereignis":
        if text.lower() == "unknown":
            return True  # noch nie ein Ereignis: laenger her als jedes Mindestalter
        if text.lower() in ("unavailable", ""):
            return None
        try:
            zeit = datetime.fromisoformat(text)
        except ValueError:
            return None
        if zeit.tzinfo is None:
            zeit = zeit.replace(tzinfo=jetzt.tzinfo)
        return jetzt - zeit >= timedelta(minutes=k.mindestalter_min)
    if text.lower() in ("unavailable", "unknown", "", "none"):
        return None
    if k.art == "binaer":
        wert = normalisiere("kontakt", text)
        if wert is None:
            return None
        return wert == ("offen" if k.erwartet == "on" else "zu")
    if k.art == "text":
        return text.lower() in {z.lower() for z in k.zustaende}
    # zahl
    try:
        zahl = float(text.replace(",", "."))
    except ValueError:
        return None
    schwelle = float(k.schwelle) if k.schwelle is not None else 0.0
    freigabe = float(k.freigabe) if k.freigabe is not None else schwelle
    if k.richtung == "ueber":
        if zahl > schwelle:
            return True
        if zahl < freigabe:
            return False
        return bool(vorher)  # zwischen Freigabe und Schwelle: Zustand halten
    if zahl < schwelle:
        return True
    if zahl > freigabe:
        return False
    return bool(vorher)


@dataclass
class KonditionsTracker:
    """Merkt sich Rohzustand und Zeiten einer einzelnen Bedingung."""

    kondition: Kondition
    roh: bool | None = None  # letzter bekannter Rohwert (None = noch nie bekannt)
    seit: datetime | None = None  # seit wann der Rohwert gilt
    wirksam: bool = False
    ignoriert: str | None = None  # Ereignis aus der Ignorierzeit: zählt auch danach nicht
    letzter: str | None = None  # zuletzt gewerteter Zustand
    _war_eingefroren: bool = False

    def aktualisiere(
        self,
        jetzt: datetime,
        zustand: str | None,
        ignorieren: bool = False,
        geaendert: datetime | None = None,
    ) -> bool:
        """Neuen Zustand einlesen.

        ``geaendert``: echter Zeitpunkt der letzten Aenderung der Entitaet (HA ``last_changed``). Damit zaehlt
        z. B. eine Ruhezeit ab dem wahren Beginn - auch nach einem Neustart oder einer verspaeteten Berechnung.
        """
        k = self.kondition
        eingefroren = ignorieren and self.roh is not None
        if self._war_eingefroren and not eingefroren:
            geaendert = None  # die Ruhezeit darf nicht in der eingefrorenen Zeit beginnen
        self._war_eingefroren = eingefroren
        if eingefroren:
            if k.art == "ereignis" and zustand != self.letzter:
                self.ignoriert = zustand
        else:
            if k.art == "ereignis" and zustand is not None and zustand == self.ignoriert:
                zustand, geaendert = self.letzter, None
            self.letzter = zustand
            neu = roh_erfuellt(k, zustand, jetzt, self.roh)
            if neu is None:
                neu = k.bei_ausfall == "erfuellt"
            if neu != self.roh:
                beginn = jetzt
                if geaendert is not None and geaendert <= jetzt and zustand is not None:
                    beginn = geaendert
                self.roh, self.seit = neu, beginn
        return self.pruefe_zeit(jetzt)

    def pruefe_zeit(self, jetzt: datetime) -> bool:
        k = self.kondition
        if self.roh is None or self.seit is None:
            self.wirksam = False
            return False
        dauer = jetzt - self.seit
        if self.roh:
            self.wirksam = dauer >= timedelta(minutes=k.mindestdauer_min)
        elif self.wirksam and dauer < timedelta(minutes=k.verzoegerung_aus_min):
            pass  # Nachlauf: bleibt noch wirksam
        else:
            self.wirksam = False
        return self.wirksam

    def naechster_wechsel(self) -> datetime | None:
        k = self.kondition
        if self.roh is None or self.seit is None:
            return None
        if self.roh and not self.wirksam:
            return self.seit + timedelta(minutes=k.mindestdauer_min)
        if not self.roh and self.wirksam:
            return self.seit + timedelta(minutes=k.verzoegerung_aus_min)
        return None

    def zu_dict(self) -> dict[str, Any]:
        return {"roh": self.roh, "seit": self.seit.isoformat() if self.seit else None, "wirksam": self.wirksam}

    def lade(self, d: dict[str, Any]) -> None:
        self.roh = d.get("roh")
        self.seit = datetime.fromisoformat(d["seit"]) if d.get("seit") else None
        self.wirksam = bool(d.get("wirksam", False))


class GruppenTracker:
    """Wertet eine ``KonditionsGruppe`` aus (UND/ODER) und haelt je Bedingung einen Tracker."""

    def __init__(self, gruppe: KonditionsGruppe) -> None:
        self.gruppe = gruppe
        self.tracker = {k.id: KonditionsTracker(k) for k in gruppe.konditionen}

    def aktualisiere(
        self,
        jetzt: datetime,
        zustaende: dict[str, str | None],
        ignorieren: bool = False,
        geaendert: dict[str, datetime] | None = None,
    ) -> bool:
        """``zustaende``: Entity-ID -> HA-Zustand, ``geaendert``: Entity-ID -> letzte Aenderung."""
        geaendert = geaendert or {}
        ergebnisse = [
            t.aktualisiere(
                jetzt, zustaende.get(t.kondition.entity_id), ignorieren, geaendert.get(t.kondition.entity_id)
            )
            for t in self.tracker.values()
        ]
        return self._verknuepfe(ergebnisse)

    def pruefe_zeit(self, jetzt: datetime) -> bool:
        return self._verknuepfe([t.pruefe_zeit(jetzt) for t in self.tracker.values()])

    def _verknuepfe(self, ergebnisse: list[bool]) -> bool:
        if not ergebnisse:
            return False
        return any(ergebnisse) if self.gruppe.verknuepfung == "oder" else all(ergebnisse)

    def naechster_wechsel(self) -> datetime | None:
        zeiten = [z for z in (t.naechster_wechsel() for t in self.tracker.values()) if z]
        return min(zeiten) if zeiten else None

    def zu_dict(self) -> dict[str, Any]:
        return {kid: t.zu_dict() for kid, t in self.tracker.items()}

    def lade(self, d: dict[str, Any]) -> None:
        for kid, daten in d.items():
            if kid in self.tracker:
                self.tracker[kid].lade(daten)
