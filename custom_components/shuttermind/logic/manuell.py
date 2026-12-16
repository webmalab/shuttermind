"""Manueller Modus: pausiert die Automatik, nachdem jemand den Rollladen selbst bedient hat.

Wann die Pause endet, ist einstellbar:

- ``sonne`` (Standard): beim naechsten Zeitpunkt aus einer Liste von Sonnenereignissen (Standard:
  Sonnenaufgang Beginn und Sonnenuntergang Ende, also Tagesanfang / Tagesende);
- ``naechste_fahrt``: sobald ein Modus neu aktiv wird (oder seine Position aendert) und damit gewinnt
  (siehe ``neue_fahrt``).

In beiden Faellen spaetestens nach einer einstellbaren Zahl von Stunden. Optional endet sie auch, wenn der Automatik-Schalter
aus- und wieder eingeschaltet wird.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .modell import _ENTITY, MODUS_PRUEFER
from .sonne import EREIGNISSE
from .sprache import ist_englisch, tr

STANDARD_ENDE = ("sunriseStart", "sunsetEnd")
MAX_STUNDEN_VORGABE = 12.0
ENDE_ARTEN = ("sonne", "naechste_fahrt")
_NAMEN = {e.schluessel: e.name for e in EREIGNISSE}

# Wandschalter-Entitaeten: Domain -> Art des Ausloesens (wird aus der Entity-ID erkannt)
#   "ereignis": jede neue Meldung zaehlt (Zeitstempel als Zustand: event, button, input_button)
#   "ein":      Wechsel von aus auf an zaehlt (switch, input_boolean, binary_sensor)
WANDSCHALTER_ARTEN = {
    "event": "ereignis",
    "button": "ereignis",
    "input_button": "ereignis",
    "switch": "ein",
    "input_boolean": "ein",
    "binary_sensor": "ein",
}
_NICHT_VERFUEGBAR = ("unavailable",)


# Zwischenmeldungen eines Tastendrucks: Sie zaehlen nicht, wenn die Entitaet auch die abschliessende Meldung kennt.
# So wird jeder Druck genau einmal gewertet (Homematic, Hue/Matter, Shelly).
_ZWISCHENEREIGNISSE: dict[str, tuple[str, ...]] = {
    "press_long": ("press_long_release",),
    "press_long_start": ("press_long_release",),
    "press_cont": ("press_long_release",),
    "initial_press": ("short_release",),
    "long_press": ("long_release",),
    "repeat": ("long_release",),
    "multi_press_ongoing": ("short_release",),
    "multi_press_complete": ("short_release",),
    "btn_down": ("single_push",),
    "btn_up": ("single_push",),
}


def ist_zwischenereignis(event_type: object, event_types: object) -> bool:
    """Gehoert diese Meldung nur zu einem Druck, der gleich noch abschliessend gemeldet wird?"""
    if not isinstance(event_type, str) or not isinstance(event_types, (list, tuple)):
        return False
    return any(ende in event_types for ende in _ZWISCHENEREIGNISSE.get(event_type, ()))


# Aktionen je Taste und Druckart (kurz/lang). Vorgabe: die Richtung der Taste („auf“ bzw. „zu“).
# „weiter“ = manuelle Pause aufheben (Name aus 0.80, gespeicherte Einstellungen bleiben gültig)
AUFHEBEN_AKTIONEN = ("schlummer_aufheben", "hitze_aussetzen", "alles_aufheben", "weiter")
AKTIONEN_FEST = ("auf", "zu", "stopp", "nichts", "pause", *AUFHEBEN_AKTIONEN)
ROLLEN = ("kurz", "lang", "ignorieren")
BETRIEBSARTEN = ("ein", "aenderung", "fahren")  # Rast-/Stromstoßschalter: nur „an“ / jede Änderung / fährt solange „an“
DRUCKARTEN = ("kurz", "lang")
RICHTUNGEN = ("auf", "zu")
_ZUSTAND_TYPEN = ("dauer", "impuls", "rast", "wechsel")
MESSUNG_HOECHSTENS_S = 60.0  # ein älterer Beginn gilt als verpasstes Loslassen und wird nicht mehr gemessen


def zerlege_aktion(aktion: object) -> tuple[str, int | str | None] | None:
    """``"position:40"`` -> ``("position", 40)``, ``"modus:schlummer"`` -> ``("modus", "schlummer")``; ungültig: ``None``."""
    if not isinstance(aktion, str):
        return None
    if aktion in AKTIONEN_FEST:
        return aktion, None
    art, _, wert = aktion.partition(":")
    if art == "position":
        try:
            zahl = int(wert)
        except ValueError:
            return None
        return ("position", zahl) if 0 <= zahl <= 100 else None
    if art == "modus" and wert:
        return "modus", wert
    return None


def wandschalter_art(entity_id: str) -> str | None:
    """Art des Ausloesens einer Entitaet oder ``None``, wenn die Domain nicht unterstuetzt wird."""
    return WANDSCHALTER_ARTEN.get(str(entity_id).split(".", 1)[0])


def wandschalter_ausgeloest(entity_id: str, alt: str | None, neu: str | None) -> bool:
    """Wurde der Wandschalter gerade betaetigt? ``alt``/``neu`` sind die Zustandstexte."""
    art = wandschalter_art(entity_id)
    if art is None or neu is None or alt is None:
        return False
    if neu in ("unavailable", "unknown") or alt in _NICHT_VERFUEGBAR:
        return False
    if art == "ereignis":
        # Zustand = Zeitstempel der letzten Betaetigung; "unknown" davor = noch nie betaetigt
        return neu != alt
    return alt == "off" and neu == "on"


@dataclass
class Wandschalter:
    id: str
    name: str = ""
    auf_entity: str | None = None
    zu_entity: str | None = None
    # Ergebnis des Anlernens je Richtung (logic/anlernen.py); leer: eingebaute Regeln
    angelernt: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Einstellungen je Richtung („auf“/„zu“); leer: Vorgaben. Gelten nur, solange angelernt ist (oder eine eigene
    # Entität für „lang“ eingetragen ist).
    aktionen: dict[str, dict[str, str]] = field(default_factory=dict)  # {"auf": {"kurz": "auf", "lang": "stopp"}}
    rollen: dict[str, dict[str, str]] = field(default_factory=dict)  # {"auf": {"press_short": "kurz", ...}}
    betrieb: dict[str, str] = field(default_factory=dict)  # {"auf": "fahren"} (Rast-/Stromstoßschalter)
    auf_lang_entity: str | None = None  # eigene Entität für den langen Druck (ohne Anlernen)
    zu_lang_entity: str | None = None

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Wandschalter:
        def je_richtung(name: str, wert_ok) -> dict[str, Any]:
            roh = d.get(name)
            if not isinstance(roh, dict):
                return {}
            ergebnis = {}
            for r in RICHTUNGEN:
                if isinstance(roh.get(r), dict):
                    ergebnis[r] = {str(k): v for k, v in roh[r].items() if wert_ok(k, v)}
                elif name == "betrieb" and roh.get(r) in BETRIEBSARTEN:
                    ergebnis[r] = roh[r]
            return {r: w for r, w in ergebnis.items() if w}

        return cls(
            id=str(d.get("id", "")),
            name=str(d.get("name", "")),
            auf_entity=d.get("auf_entity") or None,
            zu_entity=d.get("zu_entity") or None,
            angelernt={r: dict(w) for r, w in d["angelernt"].items() if r in ("auf", "zu") and isinstance(w, dict)}
            if isinstance(d.get("angelernt"), dict) else {},
            aktionen=je_richtung("aktionen", lambda k, v: k in DRUCKARTEN and isinstance(v, str)),
            rollen=je_richtung("rollen", lambda k, v: isinstance(k, str) and v in ROLLEN),
            betrieb=je_richtung("betrieb", lambda k, v: False),
            auf_lang_entity=d.get("auf_lang_entity") or None,
            zu_lang_entity=d.get("zu_lang_entity") or None,
        )

    def zu_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"id": self.id, "name": self.name, "auf_entity": self.auf_entity, "zu_entity": self.zu_entity}
        if gelernt := {r: w for r in ("auf", "zu") if (w := self.gelernt(r))}:
            d["angelernt"] = gelernt
        for name in ("aktionen", "rollen", "betrieb"):
            if wert := getattr(self, name):
                d[name] = {r: dict(w) if isinstance(w, dict) else w for r, w in wert.items()}
        for name in ("auf_lang_entity", "zu_lang_entity"):
            if getattr(self, name):
                d[name] = getattr(self, name)
        return d

    def gelernt(self, richtung: str) -> dict[str, Any] | None:
        """Angelerntes dieser Richtung, sofern es noch zur eingetragenen Entitaet gehoert."""
        werte = self.angelernt.get(richtung)
        entity = self.auf_entity if richtung == "auf" else self.zu_entity
        return werte if werte and entity and werte.get("quell_entity") == entity else None

    def lang_entity(self, richtung: str) -> str | None:
        """Eigene Entität für den langen Druck: eingetragen oder angelernt."""
        eigene = self.auf_lang_entity if richtung == "auf" else self.zu_lang_entity
        return eigene or (self.gelernt(richtung) or {}).get("lang_entity") or None

    def entitaeten(self) -> list[tuple[str, str]]:
        """(Richtung, Entity-ID) der gesetzten Entitaeten, einschliesslich einer eigenen fuer „lang“."""
        ergebnis = [(r, e) for r, e in (("auf", self.auf_entity), ("zu", self.zu_entity)) if e]
        for richtung in RICHTUNGEN:
            if lang := self.lang_entity(richtung):
                ergebnis.append((richtung, lang))
        return ergebnis

    def aktion(self, richtung: str, art: str) -> str:
        """Aktion dieser Taste bei kurzem oder langem Druck; ohne Anlernen oder bei Ungültigem die Richtung."""
        if self.gelernt(richtung) is None and not self.lang_entity(richtung):
            return richtung
        wert = self.aktionen.get(richtung, {}).get(art)
        return wert if zerlege_aktion(wert) is not None else richtung

    def betriebsart(self, richtung: str) -> str:
        """Rast-/Stromstoßschalter: ``ein`` (nur „an“ zählt), ``aenderung`` (jede Änderung) oder ``fahren``."""
        typ = (self.gelernt(richtung) or {}).get("typ")
        vorgabe = "aenderung" if typ == "wechsel" else "ein"
        wert = self.betrieb.get(richtung)
        return wert if wert in BETRIEBSARTEN else vorgabe

    def druck(self, entity_id: str, alt: str | None, neu: str | None, event_type: object = None,
              event_types: object = None, jetzt: float = 0.0, merk: dict[str, Any] | None = None
              ) -> tuple[str, str] | None:
        """``(Richtung, Druckart)`` dieser Meldung: ``kurz``, ``lang`` oder ``los`` (Schalter wieder „aus“ im
        Betrieb „fährt solange an“); ``None``, wenn sie keinen Druck abschließt.

        ``merk`` hält Zwischenstände (Beginn eines Drucks) zwischen den Aufrufen, ``jetzt`` die Zeit in Sekunden.
        """
        merk = merk if merk is not None else {}
        for richtung in RICHTUNGEN:
            lang = self.lang_entity(richtung)
            if lang and lang == entity_id and wandschalter_ausgeloest(entity_id, alt, neu):
                return None if ist_zwischenereignis(event_type, event_types) else (richtung, "lang")
            if (self.auf_entity if richtung == "auf" else self.zu_entity) != entity_id:
                continue
            if (ergebnis := self._druck_haupt(richtung, entity_id, alt, neu, event_type, event_types, jetzt, merk)):
                return ergebnis
        return None

    def _druck_haupt(self, richtung: str, entity_id: str, alt: str | None, neu: str | None, event_type: object,
                     event_types: object, jetzt: float, merk: dict[str, Any]) -> tuple[str, str] | None:
        g = self.gelernt(richtung) or {}
        typ = g.get("typ")
        meldungen = {w for w in (g.get("kurz"), g.get("lang")) if w}
        zwei = bool(g.get("lang")) and g.get("lang") != g.get("kurz")
        if typ == "text":
            if neu in meldungen and neu != alt and alt not in (None, "unavailable"):
                return richtung, "lang" if zwei and neu == g.get("lang") else "kurz"
            return None
        if wandschalter_art(entity_id) == "ereignis":
            if not wandschalter_ausgeloest(entity_id, alt, neu):
                return None
            rollen = self.rollen.get(richtung)
            if rollen and typ in ("ereignis", "ereignis_zeit", "eine_art"):
                rolle = rollen.get(str(event_type))
                return (richtung, rolle) if rolle in DRUCKARTEN else None
            if typ == "ereignis_zeit" and meldungen:
                if event_type == g.get("beginn") and event_type != g.get("lang"):
                    merk[entity_id] = jetzt
                    return None
                if event_type not in meldungen:
                    return None
                start = merk.pop(entity_id, None)
                schwelle = g.get("schwelle_s")
                lang = (isinstance(start, (int, float)) and isinstance(schwelle, (int, float))
                        and schwelle <= jetzt - start <= MESSUNG_HOECHSTENS_S)
                return richtung, "lang" if lang else "kurz"
            if typ in ("ereignis", "zwei_entitaeten") and meldungen:
                if event_type in meldungen:  # nur die gemerkten, abschliessenden Meldungen
                    return richtung, "lang" if zwei and event_type == g.get("lang") else "kurz"
                return None
            return None if ist_zwischenereignis(event_type, event_types) else (richtung, "kurz")
        if typ not in _ZUSTAND_TYPEN:
            return (richtung, "kurz") if wandschalter_ausgeloest(entity_id, alt, neu) else None
        if neu in ("unavailable", "unknown") or alt in (None, "unavailable", "unknown") or alt == neu:
            return None
        an = neu == "on"
        if typ == "impuls":
            return (richtung, "kurz") if an else None
        if typ == "dauer":
            if an:
                if self.aktion(richtung, "kurz") == self.aktion(richtung, "lang"):
                    merk[entity_id] = "erledigt"  # gleiche Aktion: gleich beim Drücken, nicht erst beim Loslassen
                    return richtung, "kurz"
                merk[entity_id] = jetzt
                return None
            start = merk.pop(entity_id, None)
            if not isinstance(start, (int, float)):
                return None
            schwelle = g.get("schwelle_s")
            lang = isinstance(schwelle, (int, float)) and schwelle <= jetzt - start <= MESSUNG_HOECHSTENS_S
            return richtung, "lang" if lang else "kurz"
        modus = self.betriebsart(richtung)  # rast, wechsel
        if modus == "aenderung" or an:
            return richtung, "kurz"
        return (richtung, "los") if modus == "fahren" else None

    def ausgeloest(self, entity_id: str, alt: str | None, neu: str | None, event_type: object = None,
                   event_types: object = None) -> str | None:
        """Richtung, wenn diese Meldung ein abgeschlossener Druck ist, sonst ``None`` (ohne Zeitmessung, siehe ``druck``)."""
        ergebnis = self.druck(entity_id, alt, neu, event_type, event_types)
        return ergebnis[0] if ergebnis else None

    def pruefe(self, nr: int) -> list[str]:
        f: list[str] = []
        titel = tr("Wandschalter {nr} („{id}“)", nr=nr, id=self.name or self.id)
        if not self.entitaeten():
            f.append(tr("{titel}: mindestens eine Entität (Auf oder Zu) angeben", titel=titel))
        for richtung in RICHTUNGEN:
            for art, aktion in sorted(self.aktionen.get(richtung, {}).items()):
                if zerlege_aktion(aktion) is None:
                    f.append(tr("{titel}: Aktion „{aktion}“ ({richtung}, {art}) ist ungültig", titel=titel, aktion=aktion, richtung=richtung, art=art))
            nur_lang = [r for r, rolle in self.rollen.get(richtung, {}).items() if rolle == "lang"]
            if len(nur_lang) > 1:
                f.append(tr("{titel}: mehrere Meldungen stehen auf „lang“ ({richtung}); sonst löst ein langer Druck mehrfach aus", titel=titel, richtung=richtung))
        for richtung, entity in self.entitaeten():
            text = (self.gelernt(richtung) or {}).get("typ") == "text"
            if not isinstance(entity, str) or not _ENTITY.match(entity):
                f.append(tr("{titel}: „{entity}“ ist keine gültige Entität ({richtung})", titel=titel, entity=entity, richtung=richtung))
            elif wandschalter_art(entity) is None and not (text and entity.startswith("sensor.")):
                f.append(
                    tr("{titel}: Entität „{entity}“ ({richtung}) wird nicht unterstützt – erlaubt sind event, button, input_button, switch, input_boolean und binary_sensor", titel=titel, entity=entity, richtung=richtung)
                )
        return f


@dataclass
class Spielschutz:
    """Zu haeufiges Bedienen sperrt das Raum-Cover fuer eine Zeit (Kinderschutz)."""

    aktiv: bool = False
    anzahl: int = 5  # Betaetigungen ...
    zeitraum_s: float = 30  # ... innerhalb dieser Zeit fuehren zur Sperre
    sperre_min: float = 10  # Dauer der Sperre

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> Spielschutz:
        d = d or {}
        return cls(
            aktiv=bool(d.get("aktiv", False)),
            anzahl=int(d.get("anzahl", 5)),
            zeitraum_s=float(d.get("zeitraum_s", 30)),
            sperre_min=float(d.get("sperre_min", 10)),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "aktiv": self.aktiv, "anzahl": self.anzahl,
            "zeitraum_s": self.zeitraum_s, "sperre_min": self.sperre_min,
        }

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if not 2 <= self.anzahl <= 50:
            f.append(tr("Spielschutz: Anzahl der Betätigungen muss zwischen 2 und 50 liegen"))
        if not 5 <= self.zeitraum_s <= 3600:
            f.append(tr("Spielschutz: Zeitraum muss zwischen 5 und 3600 Sekunden liegen"))
        if not 1 <= self.sperre_min <= 1440:
            f.append(tr("Spielschutz: Sperrdauer muss zwischen 1 und 1440 Minuten liegen"))
        return f


@dataclass
class ManuellEinstellungen:
    ende_art: str = "sonne"  # "sonne" | "naechste_fahrt"
    ende_ereignisse: list[str] = field(default_factory=lambda: list(STANDARD_ENDE))
    max_stunden: float = MAX_STUNDEN_VORGABE
    ende_bei_automatik: bool = True
    wandschalter: list[Wandschalter] = field(default_factory=list)
    spielschutz: Spielschutz = field(default_factory=Spielschutz)
    # True: Shuttermind faehrt auf Tastendruck. False: Der Schalter haengt am Antrieb, Shuttermind merkt es sich nur.
    wandschalter_fahren: bool = True
    nach_latch_s: float = 60  # so lange nach dem Aufheben eines Latches startet ein Tastendruck keine Pause

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> ManuellEinstellungen:
        liste = d.get("ende_ereignisse", list(STANDARD_ENDE))
        if not isinstance(liste, list):
            raise TypeError(tr("ende_ereignisse muss eine Liste sein"))
        return cls(
            ende_art=str(d.get("ende_art") or "sonne"),
            ende_ereignisse=[str(x) for x in liste],
            max_stunden=float(d.get("max_stunden", MAX_STUNDEN_VORGABE)),
            ende_bei_automatik=bool(d.get("ende_bei_automatik", True)),
            wandschalter=[Wandschalter.aus_dict(w) for w in d.get("wandschalter", []) or []],
            spielschutz=Spielschutz.aus_dict(d.get("spielschutz")),
            wandschalter_fahren=d.get("wandschalter_fahren") is not False,
            nach_latch_s=float(60 if d.get("nach_latch_s") is None else d["nach_latch_s"]),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "ende_art": self.ende_art,
            "ende_ereignisse": list(self.ende_ereignisse),
            "max_stunden": self.max_stunden,
            "ende_bei_automatik": self.ende_bei_automatik,
            "wandschalter": [w.zu_dict() for w in self.wandschalter],
            "spielschutz": self.spielschutz.zu_dict(),
            "wandschalter_fahren": self.wandschalter_fahren,
            "nach_latch_s": self.nach_latch_s,
        }

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if self.ende_art not in ENDE_ARTEN:
            f.append(tr("Pause-Ende: unbekannte Art „{ende_art}“", ende_art=self.ende_art))
        for e in self.ende_ereignisse:
            if e not in _NAMEN:
                f.append(tr("Pause-Ende: unbekanntes Sonnenereignis „{e}“", e=e))
        if not 0.1 <= self.max_stunden <= 168:
            f.append(tr("Pause: „spätestens nach“ muss zwischen 0,1 und 168 Stunden liegen"))
        ids: set[str] = set()
        for nr, w in enumerate(self.wandschalter, start=1):
            if w.id in ids:
                f.append(tr("Wandschalter {nr}: ID „{id}“ kommt mehrfach vor", nr=nr, id=w.id))
            ids.add(w.id)
            f += w.pruefe(nr)
        f += self.spielschutz.pruefe()
        if not 0 <= self.nach_latch_s <= 3600:
            f.append(tr("Wandschalter: „keine Pause nach Aufheben des Schlummermodus“ muss zwischen 0 und 3600 Sekunden liegen"))
        return f


def neue_fahrt(gemerkt: dict[str, int | None], aktiv: dict[str, int | None], gewinner: str | None) -> bool:
    """Beendet die neue Lage eine Pause der Art „nächste Fahrt“?

    ``gemerkt``: beim Handeingriff aktive Modi mit ihrer Position (wird hier gepflegt: wer inzwischen inaktiv
    wurde, faellt heraus und zaehlt beim naechsten Mal wieder als neu). ``aktiv``: jetzt aktive Modi.
    ``gewinner``: der Modus, der ohne die Pause gewinnen wuerde (``None`` = nur Standardposition).

    Ja, wenn der Gewinner neu aktiv ist oder eine andere Position will als beim Handeingriff. Die
    Standardposition allein zaehlt nicht; ein schon beim Eingriff aktiver Modus fährt nicht erneut dazwischen.
    """
    for modus_id in [m for m in gemerkt if m not in aktiv]:
        del gemerkt[modus_id]
    if gewinner is None or gewinner not in aktiv:
        return False
    return gewinner not in gemerkt or gemerkt[gewinner] != aktiv[gewinner]


def ereignis_name(schluessel: str) -> str:
    return tr(_NAMEN.get(schluessel, schluessel))


def berechne_pause_ende(
    einstellungen: ManuellEinstellungen,
    jetzt: datetime,
    ereignisse_fuer: Callable[[date], dict[str, datetime | None]],
    zeitzone: tzinfo,
    art: str | None = None,
) -> tuple[datetime, str]:
    """Spaetestes Ende der Pause und Grund. ``art`` uebersteuert ``ende_art`` (Schalter am Geraet)."""
    spaetestens = jetzt + timedelta(hours=einstellungen.max_stunden)
    stunden = f"{einstellungen.max_stunden:g}"
    if not ist_englisch():
        stunden = stunden.replace(".", ",")
    bestes: tuple[datetime, str] = (spaetestens, tr("nach {stunden} Stunden", stunden=stunden))
    if (art or einstellungen.ende_art) == "naechste_fahrt":
        return spaetestens, tr("nächste Fahrt, spätestens nach {stunden} Stunden", stunden=stunden)
    heute = jetzt.astimezone(zeitzone).date()
    for versatz in (-1, 0, 1, 2):
        tag = heute + timedelta(days=versatz)
        zeiten = ereignisse_fuer(tag)
        for schluessel in einstellungen.ende_ereignisse:
            zeit = zeiten.get(schluessel)
            if zeit is not None and jetzt < zeit < bestes[0]:
                bestes = (zeit, ereignis_name(schluessel))
    return bestes


MODUS_PRUEFER["manuell"] = lambda einstellungen: ManuellEinstellungen.aus_dict(einstellungen).pruefe()
