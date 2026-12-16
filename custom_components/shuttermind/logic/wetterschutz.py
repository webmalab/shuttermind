"""Wetterschutz: fährt bei Sturm, Regen, Gewitter oder Hagel auf eine je Auslöser eingestellte Position.

Vier Auslöser, jeder einzeln einschaltbar; ihre Reihenfolge in der Liste bestimmt, wessen Position gilt, wenn
mehrere gleichzeitig anliegen:

- ``sturm``: Böen **über** „auslösen“ (km/h), Freigabe **unter** „freigeben“.
- ``regen``: Niederschlagsrate über „auslösen“ (mm/h), Freigabe unter „freigeben“.
- ``gewitter``: Blitz **näher** als „auslösen“ (km), Freigabe weiter weg als „freigeben“. Ein Blitz, der älter ist
  als ``blitz_max_alter_min``, zählt als vorbei (Wetterstationen behalten den letzten Wert).
- ``hagel``: eine aktive Warnung mit dem Stichwort (z. B. NINA) oder ein Binärsensor.

Sturm, Gewitter und Regen können zusätzlich auf eine Wetterwarnung hören (``bei_warnung``): Dann löst Sensor **oder**
Warnung aus, und freigegeben wird erst, wenn beide Ruhe geben. Ein nicht eingerichteter Sensor zählt dabei nicht mit.

Gegen Flattern: ausgelöst wird erst, wenn die Bedingung ``ausloesen_nach_min`` ununterbrochen anliegt;
freigegeben erst, wenn die Freigabe-Bedingung ``freigeben_nach_min`` ununterbrochen anliegt. Ist ein Sensor nicht
verfügbar, ändert sich nichts: ein laufender Wetteralarm **bleibt** bestehen, ein neuer wird nicht ausgelöst.
Ausnahme Markise (``WetterEingaben.ausgefallen``): Fehlt eine Quelle ``ausfall_nach_min`` lang, löst der
Auslöser aus, damit sie sicher einfährt.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .modell import MODUS_PRUEFER, _entity_fehler, _ist_zahl
from .sprache import tr

ARTEN = ("hagel", "sturm", "gewitter", "regen")  # Standard-Reihenfolge (Vorrang)
NAMEN = {"hagel": "Hagel", "sturm": "Sturm", "gewitter": "Gewitter", "regen": "Regen"}
EINHEIT = {"sturm": "km/h", "regen": "mm/h", "gewitter": "km"}
VORGABEN: dict[str, dict[str, Any]] = {
    "hagel": {"position": 0, "ausloesen": None, "freigeben": None, "ausloesen_nach_min": 0, "freigeben_nach_min": 15},
    "sturm": {"position": 100, "ausloesen": 50, "freigeben": 35, "ausloesen_nach_min": 0, "freigeben_nach_min": 15},
    "gewitter": {"position": 100, "ausloesen": 15, "freigeben": 20, "ausloesen_nach_min": 0, "freigeben_nach_min": 15},
    "regen": {"position": 0, "ausloesen": 1.0, "freigeben": 0.2, "ausloesen_nach_min": 2, "freigeben_nach_min": 15},
}
AUSFALL_NACH_MIN = 5  # kurze Aussetzer und der Neustart von Home Assistant sollen nichts bewegen
GRENZEN = {"sturm": (0, 300), "regen": (0, 500), "gewitter": (0, 1000)}
QUELLEN = ("boeen_entity", "regen_entity", "blitz_entity", "blitz_zeit_entity", "hagel_entity")


@dataclass
class Ausloeser:
    art: str
    aktiv: bool = False
    position: int = 100
    ausloesen: float | None = None
    freigeben: float | None = None
    ausloesen_nach_min: float = 0
    freigeben_nach_min: float = 15
    eigenes_paar: bool = True  # beide Schwellen stammen aus derselben Quelle und können verglichen werden
    bei_warnung: bool = False

    @classmethod
    def aus_dict(cls, art: str, d: dict[str, Any] | None) -> Ausloeser:
        d = d or {}
        werte = {**VORGABEN[art], **{k: v for k, v in d.items() if k in VORGABEN[art] and v is not None}}
        if d.get("aktiv") and "position" in d:
            werte["position"] = d["position"]  # leer bleibt leer, damit die Prüfung es meldet
        eigen = [d.get(k) is not None for k in ("ausloesen", "freigeben")]
        return cls(
            art=art, aktiv=bool(d.get("aktiv", False)), eigenes_paar=eigen[0] == eigen[1],
            bei_warnung=art != "hagel" and bool(d.get("bei_warnung", False)), **werte,
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "art": self.art, "aktiv": self.aktiv, "position": self.position, "ausloesen": self.ausloesen,
            "freigeben": self.freigeben, "ausloesen_nach_min": self.ausloesen_nach_min,
            "freigeben_nach_min": self.freigeben_nach_min, "bei_warnung": self.bei_warnung,
        }


@dataclass
class WetterschutzEinstellungen:
    ausloeser: list[Ausloeser] = field(default_factory=list)  # Reihenfolge = Vorrang
    stichwort: str = "Hagel"
    blitz_max_alter_min: float = 30
    # Sensoren dieses Rollladens: leer = zentrale Wetterstation
    boeen_entity: str | None = None
    regen_entity: str | None = None
    blitz_entity: str | None = None
    blitz_zeit_entity: str | None = None
    hagel_entity: str | None = None
    warn_entities: list[str] = field(default_factory=list)
    ausfall_nach_min: float | None = None  # nur Markise: so lange darf ein Sensor fehlen; leer = AUSFALL_NACH_MIN

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> WetterschutzEinstellungen:
        roh = [a for a in (d.get("ausloeser") or []) if isinstance(a, dict) and a.get("art") in ARTEN]
        liste: list[Ausloeser] = []
        for a in roh:
            if all(x.art != a["art"] for x in liste):
                liste.append(Ausloeser.aus_dict(a["art"], a))
        liste += [Ausloeser.aus_dict(art, None) for art in ARTEN if all(x.art != art for x in liste)]
        return cls(
            ausloeser=liste,
            stichwort=str(d.get("stichwort") if d.get("stichwort") is not None else "Hagel"),
            blitz_max_alter_min=30 if d.get("blitz_max_alter_min") is None else d["blitz_max_alter_min"],
            warn_entities=[str(e) for e in (d.get("warn_entities") or []) if e],
            ausfall_nach_min=d.get("ausfall_nach_min"),
            **{k: d.get(k) or None for k in QUELLEN},
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "ausloeser": [a.zu_dict() for a in self.ausloeser], "stichwort": self.stichwort,
            "blitz_max_alter_min": self.blitz_max_alter_min, "warn_entities": list(self.warn_entities),
            **{k: getattr(self, k) for k in QUELLEN},
            **({} if self.ausfall_nach_min is None else {"ausfall_nach_min": self.ausfall_nach_min}),
        }

    def pruefe(self) -> list[str]:
        f: list[str] = []
        for a in self.ausloeser:
            wer = tr("Wetterschutz {NAMEN}", NAMEN=tr(NAMEN[a.art]))
            if not _ist_zahl(a.position, 0, 100):
                f.append(tr("{wer}: Position muss zwischen 0 und 100 liegen", wer=wer))
            for name, wert in ((tr("Auslösen nach"), a.ausloesen_nach_min), (tr("Freigeben nach"), a.freigeben_nach_min)):
                if not _ist_zahl(wert, 0, 1440):
                    f.append(tr("{wer}: „{name}“ muss zwischen 0 und 1440 Minuten liegen", wer=wer, name=name))
            if a.art == "hagel":
                continue
            unten, oben = GRENZEN[a.art]
            if not (_ist_zahl(a.ausloesen, unten, oben) and _ist_zahl(a.freigeben, unten, oben)):
                f.append(tr("{wer}: Schwellen müssen zwischen {unten} und {oben} {EINHEIT} liegen", wer=wer, unten=unten, oben=oben, EINHEIT=tr(EINHEIT[a.art])))
            elif a.eigenes_paar and a.art == "gewitter" and a.freigeben < a.ausloesen:
                f.append(tr("{wer}: Freigabe-Entfernung muss mindestens so groß wie die Auslöse-Entfernung sein", wer=wer))
            elif a.eigenes_paar and a.art != "gewitter" and a.freigeben > a.ausloesen:
                f.append(tr("{wer}: Freigabe-Schwelle darf nicht über der Auslöse-Schwelle liegen", wer=wer))
        if not _ist_zahl(self.blitz_max_alter_min, 1, 1440):
            f.append(tr("Wetterschutz: „Blitz zählt höchstens“ muss zwischen 1 und 1440 Minuten liegen"))
        if self.ausfall_nach_min is not None and not _ist_zahl(self.ausfall_nach_min, 0, 1440):
            f.append(tr("Wetterschutz: „Sensorausfall: einfahren nach“ muss zwischen 0 und 1440 Minuten liegen"))
        for name in QUELLEN:
            wert = getattr(self, name)
            if wert is not None:
                f += _entity_fehler(wert, tr("Wetterschutz: Sensor"))
        for wert in self.warn_entities:
            f += _entity_fehler(wert, tr("Wetterschutz: Warnsensor"))
        return f


@dataclass
class AusloeserZustand:
    aktiv: bool = False
    ueber_seit: datetime | None = None
    frei_seit: datetime | None = None
    aufgehoben: bool = False  # von Hand: gilt bis zur Freigabe dieses Ereignisses


@dataclass
class WetterZustand:
    ausloeser: dict[str, AusloeserZustand] = field(default_factory=dict)

    def je(self, art: str) -> AusloeserZustand:
        return self.ausloeser.setdefault(art, AusloeserZustand())

    def vergiss_alles(self) -> None:
        self.ausloeser.clear()

    def hebe_auf(self) -> list[str]:
        """Hebt alle gerade wirkenden Auslöser auf; liefert ihre Arten."""
        arten = [art for art, z in self.ausloeser.items() if z.aktiv and not z.aufgehoben]
        for art in arten:
            self.ausloeser[art].aufgehoben = True  # eine laufende Freigabe läuft weiter
        return arten

    def zu_dict(self) -> dict[str, Any]:
        def iso(z: datetime | None) -> str | None:
            return z.isoformat() if z else None

        return {art: {"aktiv": z.aktiv, "ueber_seit": iso(z.ueber_seit), "frei_seit": iso(z.frei_seit), "aufgehoben": z.aufgehoben}
                for art, z in self.ausloeser.items()}

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> WetterZustand:
        zustand = cls()
        for art, z in (d or {}).items():
            if art not in ARTEN or not isinstance(z, dict):
                continue
            zustand.ausloeser[art] = AusloeserZustand(
                aktiv=bool(z.get("aktiv")),
                ueber_seit=datetime.fromisoformat(z["ueber_seit"]) if z.get("ueber_seit") else None,
                frei_seit=datetime.fromisoformat(z["frei_seit"]) if z.get("frei_seit") else None,
                aufgehoben=bool(z.get("aufgehoben")),
            )
        return zustand


@dataclass
class WetterEingaben:
    """Messwerte; ``None`` = nicht verfügbar bzw. nicht eingerichtet."""

    boeen: float | None = None
    regen: float | None = None
    blitz_km: float | None = None
    blitz_zeit: datetime | None = None
    hagel: bool | None = None
    hagel_text: str = ""
    # je Art: Überschrift der passenden Warnung, "" = keine, None = Warnsensoren nicht verfügbar; fehlt = keine eingerichtet
    warnungen: dict[str, str | None] = field(default_factory=dict)
    ohne_sensor: frozenset[str] = frozenset()  # Arten, für die gar kein Messsensor eingerichtet ist
    ausgefallen: frozenset[str] = frozenset()  # Arten, deren Quelle gerade ausfällt und die dann auslösen (Markise)


@dataclass
class WetterErgebnis:
    aktiv: bool
    position: int | None
    art: str | None
    grund: str
    naechster: datetime | None = None
    ereignisse: list[str] = field(default_factory=list)  # Texte fürs Protokoll (Auslösen/Freigeben)


def _bedingungen(a: Ausloeser, einst: WetterschutzEinstellungen, jetzt: datetime, ein: WetterEingaben) -> tuple[bool | None, bool | None, str]:
    """(Auslöse-Bedingung, Freigabe-Bedingung, Text); ``None`` = unbekannt (Sensor nicht verfügbar)."""
    if a.art == "hagel":
        if ein.hagel is None:
            return None, None, tr("keine Warnquelle verfügbar")
        return ein.hagel, not ein.hagel, ein.hagel_text or (tr("Hagelwarnung") if ein.hagel else tr("keine Hagelwarnung"))
    if a.art == "gewitter":
        if ein.blitz_km is None:
            return None, None, tr("Blitzentfernung nicht verfügbar")
        if ein.blitz_zeit is not None and jetzt - ein.blitz_zeit > timedelta(minutes=einst.blitz_max_alter_min):
            return False, True, tr("letzter Blitz älter als {blitz_max_alter_min} Min.", blitz_max_alter_min=f"{einst.blitz_max_alter_min:g}")
        return ein.blitz_km < a.ausloesen, ein.blitz_km > a.freigeben, tr("Blitz {blitz_km} km entfernt", blitz_km=f"{ein.blitz_km:g}")
    wert = ein.boeen if a.art == "sturm" else ein.regen
    if wert is None:
        return None, None, tr("Sensor nicht verfügbar")
    text = f"{tr('Böen') if a.art == 'sturm' else tr('Regen')} {wert:g} {EINHEIT[a.art]}"
    return wert > a.ausloesen, wert < a.freigeben, text


def _mit_warnung(a: Ausloeser, einst: WetterschutzEinstellungen, jetzt: datetime, ein: WetterEingaben) -> tuple[bool | None, bool | None, str]:
    """Wie ``_bedingungen``, bei ``bei_warnung`` zusammen mit der Wetterwarnung."""
    ueber, frei, text = _bedingungen(a, einst, jetzt, ein)
    if not a.bei_warnung or a.art not in ein.warnungen:
        return ueber, frei, text
    warnung = ein.warnungen[a.art]
    teile = [] if a.art in ein.ohne_sensor else [(ueber, frei)]
    teile.append((None, None) if warnung is None else (bool(warnung), not warnung))
    if warnung:
        text = tr("Warnung: {warnung}", warnung=warnung)
    elif a.art in ein.ohne_sensor:
        text = tr("Warnsensoren nicht verfügbar") if warnung is None else tr("keine Warnung")
    if any(u is True for u, _ in teile):
        return True, False, text
    unbekannt = all(u is None for u, _ in teile)
    return None if unbekannt else False, all(f is True for _, f in teile), text


def bewerte(einst: WetterschutzEinstellungen, zustand: WetterZustand, jetzt: datetime, ein: WetterEingaben) -> WetterErgebnis:
    """Aktualisiert ``zustand`` und liefert, ob und wohin der Wetterschutz fährt."""
    ereignisse: list[str] = []
    termine: list[datetime] = []
    texte: dict[str, str] = {}
    for a in einst.ausloeser:
        z = zustand.je(a.art)
        if not a.aktiv:
            zustand.ausloeser[a.art] = AusloeserZustand()
            continue
        ueber, frei, text = _mit_warnung(a, einst, jetzt, ein)
        warten_min = a.ausloesen_nach_min
        if a.art in ein.ausgefallen and ueber is not True:
            ueber, frei, text = True, False, tr("Sensor nicht verfügbar – zur Sicherheit")
            ausfall = einst.ausfall_nach_min if _ist_zahl(einst.ausfall_nach_min, 0, 1440) else AUSFALL_NACH_MIN
            warten_min = max(warten_min, ausfall)
        texte[a.art] = text
        if not z.aktiv:
            z.frei_seit = None
            if ueber:
                z.ueber_seit = z.ueber_seit or jetzt
                fertig = z.ueber_seit + timedelta(minutes=warten_min)
                if jetzt >= fertig:
                    z.aktiv, z.ueber_seit = True, None
                    ereignisse.append(tr("Wetterschutz {art} ausgelöst: {text}", art=tr(NAMEN[a.art]), text=text))
                else:
                    termine.append(fertig)
            else:
                z.ueber_seit = None
        else:
            z.ueber_seit = None
            if frei:
                z.frei_seit = z.frei_seit or jetzt
                fertig = z.frei_seit + timedelta(minutes=a.freigeben_nach_min)
                if jetzt >= fertig:
                    z.aktiv, z.frei_seit, z.aufgehoben = False, None, False
                    ereignisse.append(tr("Wetterschutz {art} vorbei: {text}", art=tr(NAMEN[a.art]), text=text))
                else:
                    termine.append(fertig)
            else:  # noch gefährlich, dazwischen oder Sensor weg: nichts ändert sich
                z.frei_seit = None
        if a.art == "gewitter" and z.aktiv and ein.blitz_zeit is not None:
            ende = ein.blitz_zeit + timedelta(minutes=einst.blitz_max_alter_min, seconds=1)
            if ende > jetzt:
                termine.append(ende)
    naechster = min(termine) if termine else None
    for a in einst.ausloeser:  # Reihenfolge = Vorrang
        z = zustand.je(a.art)
        if a.aktiv and z.aktiv and not z.aufgehoben:
            zusatz = ""
            if z.frei_seit:
                zusatz = tr(" – Freigabe läuft")
            return WetterErgebnis(
                True, int(a.position), a.art, f"{tr(NAMEN[a.art])}: {a.position} % ({texte.get(a.art, '')}){zusatz}",
                naechster, ereignisse,
            )
    aufgehoben = [tr(NAMEN[a.art]) for a in einst.ausloeser if a.aktiv and zustand.je(a.art).aufgehoben]
    if aufgehoben:
        text = tr("Von Hand aufgehoben bis zur Entwarnung: {join}", join=', '.join(aufgehoben))
        return WetterErgebnis(False, None, None, text, naechster, ereignisse)
    if not any(a.aktiv for a in einst.ausloeser):
        return WetterErgebnis(False, None, None, tr("Kein Auslöser eingeschaltet"), naechster, ereignisse)
    return WetterErgebnis(False, None, None, tr("Kein Unwetter"), naechster, ereignisse)


MODUS_PRUEFER["wetterschutz"] = lambda einstellungen: WetterschutzEinstellungen.aus_dict(einstellungen).pruefe()
