"""Datenmodell der Rollladen-Konfiguration.

Reines Python. Jede Klasse kann aus einem Dict gelesen (``aus_dict``) und wieder
als Dict gespeichert (``zu_dict``) werden; ``pruefe`` liefert deutsche Fehlermeldungen
(leere Liste = gueltig). Modus-spezifische Einstellungen werden in den jeweiligen
Ausbaustufen ergaenzt; bis dahin werden sie unveraendert durchgereicht.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from .sonne import EREIGNIS_SCHLUESSEL
from .sprache import tr
from .symbole import pruefe_auswahl

SCHEMA_VERSION = 1

# Die Zahlen sind immer die von Home Assistant. Rollladen: 100 % = offen. Markise: 100 % = ganz ausgefahren.
BEHANGTYPEN = ("rollladen", "markise", "jalousie")
MONTAGE = ("aussen", "innen")  # Jalousie: außen (Raffstore, dem Wetter ausgesetzt) oder innen
LAMELLEN_LEER = ("standard", "belassen")  # Lamellen-Feld leer: Standardwert nehmen oder nicht anfassen
BEHANG_FEST = "Der Behang (Rollladen oder Markise) lässt sich nachträglich nicht ändern. Bitte neu anlegen."
MODUS_TYPEN = (
    "manuell", "zeit", "sonderzeitraum", "schlummer", "schlaf", "hitzeschutz", "begrenzer", "wetterschutz",
)
KONTAKT_TYPEN = ("kontakt", "griff")
KONTAKT_ZUSTAENDE = {"kontakt": ("zu", "offen"), "griff": ("zu", "gekippt", "offen")}
# "standard" = wie im Reiter „Fenster“ eingestellt (Feste Position oder Mindestposition)
FENSTER_AKTIONEN = ("standard", "ignorieren", "min_position", "pausieren", "position")
# Aktionen im Reiter „Fenster“ selbst (ohne „Standard“ und „Modus pausieren“)
FENSTER_STANDARD_AKTIONEN = ("position", "min_position", "ignorieren")
GESCHLOSSEN = "geschlossen"
# Ohne eigene Fensterzustaende: irgendein Kontakt ist offen oder gekippt
GEOEFFNET = "geoeffnet"
# Fähigkeiten des Antriebs: „ja“/„nein“, ``None`` = noch offen (wird mit dem Antriebstest ermittelt).
# Das frühere „auto“ gibt es nicht mehr; gespeichertes „auto“ gilt als offen.
FAEHIGKEIT_WERTE = ("ja", "nein")
HANDBEDIENUNG_WERTE = ("rueckmeldung", "befehle")
# Namen der Felder des Fahrverhaltens (für Meldungen)
FAHRVERHALTEN_NAMEN = {
    "fahrstatus": "Meldet „öffnet/schließt“", "position": "Position anfahrbar", "stopp": "Stopp möglich",
    "handbedienung": "Handbedienung erkennen an",
}

# Modus-Typ -> Pruefung seiner Einstellungen (jeder Modus meldet sich beim Import selbst an)
MODUS_PRUEFER: dict[str, Callable[[dict[str, Any]], list[str]]] = {}

_ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
_UHRZEIT = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ID = re.compile(r"^[a-z0-9_]+$")


def _ist_prozent(wert: Any) -> bool:
    return isinstance(wert, (int, float)) and not isinstance(wert, bool) and 0 <= wert <= 100


def _ist_zahl(wert: Any, minimum: float, maximum: float) -> bool:
    return (
        isinstance(wert, (int, float))
        and not isinstance(wert, bool)
        and minimum <= wert <= maximum
    )


def _entity_fehler(wert: Any, feld: str, domain: str | None = None) -> list[str]:
    if not isinstance(wert, str) or not _ENTITY.match(wert):
        return [tr("{feld}: ungültige Entität „{wert}“", feld=feld, wert=wert)]
    if domain and not wert.startswith(domain + "."):
        return [tr("{feld}: muss eine Entität vom Typ „{domain}“ sein", feld=feld, domain=domain)]
    return []


# --- Zeitpunkt -----------------------------------------------------------------


@dataclass
class Zeitpunkt:
    """Sonnenereignis oder feste Uhrzeit, mit Versatz und frueh/spaet-Grenze."""

    art: str = "uhrzeit"  # "sonne" | "uhrzeit" | "helligkeit" (nur Zeit-Modus)
    wert: str = "00:00"  # Ereignis-Schluessel, "HH:MM" oder Lux-Schwelle
    versatz_min: int = 0
    fruehestens: str | None = None
    spaetestens: str | None = None
    zufall_min: int = 0  # Anwesenheitssimulation: zufaelliger Versatz +/- Minuten, pro Tag stabil

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Zeitpunkt:
        return cls(
            art=d.get("art", "uhrzeit"),
            wert=d.get("wert", "00:00"),
            versatz_min=d.get("versatz_min", 0),
            fruehestens=d.get("fruehestens"),
            spaetestens=d.get("spaetestens"),
            zufall_min=d.get("zufall_min", 0),
        )

    def zu_dict(self) -> dict[str, Any]:
        return asdict(self)

    def pruefe(self, feld: str | None = None, helligkeit: bool = False) -> list[str]:
        feld = tr("Zeitpunkt") if feld is None else feld
        fehler: list[str] = []
        if self.art == "helligkeit" and helligkeit:
            try:
                lux = float(self.wert)
            except (TypeError, ValueError):
                lux = -1.0
            if not 0 <= lux <= 200000:
                fehler.append(tr("{feld}: Helligkeit muss zwischen 0 und 200000 Lux liegen", feld=feld))
        elif self.art == "sonne":
            if self.wert not in EREIGNIS_SCHLUESSEL:
                fehler.append(tr("{feld}: unbekanntes Sonnenereignis „{wert}“", feld=feld, wert=self.wert))
        elif self.art == "uhrzeit":
            if not isinstance(self.wert, str) or not _UHRZEIT.match(self.wert):
                fehler.append(tr("{feld}: Uhrzeit muss im Format HH:MM sein", feld=feld))
        else:
            fehler.append(tr("{feld}: Art muss „sonne“ oder „uhrzeit“ sein", feld=feld))
        if not _ist_zahl(self.versatz_min, -720, 720) or int(self.versatz_min) != self.versatz_min:
            fehler.append(tr("{feld}: Versatz muss eine ganze Zahl zwischen -720 und 720 Minuten sein", feld=feld))
        if not _ist_zahl(self.zufall_min, 0, 120) or int(self.zufall_min) != self.zufall_min:
            fehler.append(tr("{feld}: Zufallsversatz muss eine ganze Zahl zwischen 0 und 120 Minuten sein", feld=feld))
        for name in ("fruehestens", "spaetestens"):
            wert = getattr(self, name)
            if wert is not None and not _UHRZEIT.match(str(wert)):
                fehler.append(tr("{feld}: {name} muss im Format HH:MM sein", feld=feld, name=name))
        return fehler


# --- Kontakte und Fensterzustaende ---------------------------------------------


@dataclass
class Kontakt:
    id: str
    name: str
    entity_id: str
    typ: str = "kontakt"  # "kontakt" | "griff"

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Kontakt:
        return cls(d.get("id", ""), d.get("name", ""), d.get("entity_id", ""), d.get("typ", "kontakt"))

    def zu_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Bedingung:
    kontakt_id: str
    ist: str  # "zu" | "offen" | "gekippt"

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Bedingung:
        return cls(d.get("kontakt_id", ""), d.get("ist", ""))


@dataclass
class Fensterzustand:
    id: str
    name: str
    verknuepfung: str = "und"  # "und" | "oder"
    bedingungen: list[Bedingung] = field(default_factory=list)
    # Was bei diesem Zustand gilt: Feste Position oder Mindestposition. Modi mit „Standard“
    # uebernehmen das; ohne Angabe (None) aendert dieser Zustand nichts.
    verhalten: FensterAktion | None = None

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Fensterzustand:
        verhalten = d.get("verhalten")
        return cls(
            d.get("id", ""),
            d.get("name", ""),
            d.get("verknuepfung", "und"),
            [Bedingung.aus_dict(b) for b in d.get("bedingungen", [])],
            FensterAktion.aus_dict(verhalten) if isinstance(verhalten, dict) else None,
        )

    def zu_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- Fenster-Verhalten pro Modus ----------------------------------------------


@dataclass
class FensterAktion:
    aktion: str = "ignorieren"  # siehe FENSTER_AKTIONEN
    wert: int | None = None  # fuer min_position / position
    lamellen: int | None = None  # Jalousie, nur bei „position“

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> FensterAktion:
        return cls(d.get("aktion", "ignorieren"), d.get("wert"), d.get("lamellen"))

    def pruefe(self, feld: str) -> list[str]:
        if self.aktion not in FENSTER_AKTIONEN:
            return [tr("{feld}: unbekannte Aktion „{aktion}“", feld=feld, aktion=self.aktion)]
        if self.aktion in ("min_position", "position") and not _ist_prozent(self.wert):
            return [tr("{feld}: Position muss zwischen 0 und 100 liegen", feld=feld)]
        if self.lamellen is not None and not _ist_prozent(self.lamellen):
            return [tr("{feld}: Lamellen müssen zwischen 0 und 100 liegen", feld=feld)]
        return []


@dataclass
class FensterVerhalten:
    standard: FensterAktion = field(default_factory=FensterAktion)
    pro_zustand: dict[str, FensterAktion] = field(default_factory=dict)

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> FensterVerhalten:
        d = d or {}
        return cls(
            FensterAktion.aus_dict(d.get("standard", {})),
            {k: FensterAktion.aus_dict(v) for k, v in d.get("pro_zustand", {}).items()},
        )

    def zu_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- Modus ----------------------------------------------------------------------


KARTE_BESTAETIGEN = ("nein", "aus", "ein", "immer")
KARTE_BESTAETIGEN_ART = ("tippen", "dialog", "beides")


@dataclass
class Modus:
    id: str
    typ: str
    name: str
    aktiv: bool = True
    automatik_gesteuert: bool = True
    # Mindestabstand zwischen automatischen Fahrbefehlen, wenn DIESER Modus faehrt;
    # None = Standard des Rollladens (``Rollladen.mindest_abstand_s``)
    mindest_abstand_s: float | None = None
    fenster_verhalten: FensterVerhalten = field(default_factory=FensterVerhalten)
    einstellungen: dict[str, Any] = field(default_factory=dict)
    # Symbol und Farbe fuer Schalter und Karten; frei waehlbar nur bei Begrenzer und Sonderzeitraum
    symbol: str | None = None
    farbe: str | None = None
    # Stellung des Modus-Schalters beim ersten Mal; danach zaehlt immer der Schalter selbst
    start_an: bool = True
    # Kachel steht in den Karten immer da (sonst hinter dem Zahnrad)
    karte_immer: bool = False
    # Kachel in der Karte erst beim zweiten Tippen schalten: "nein" | "aus" | "ein" | "immer"
    karte_bestaetigen: str = "nein"
    karte_bestaetigen_art: str = "tippen"  # "tippen" (zweimal) | "dialog" | "beides"

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Modus:
        return cls(
            id=d.get("id", ""),
            typ=d.get("typ", ""),
            name=d.get("name", ""),
            aktiv=d.get("aktiv", True),
            automatik_gesteuert=d.get("automatik_gesteuert", True),
            mindest_abstand_s=d.get("mindest_abstand_s"),
            fenster_verhalten=FensterVerhalten.aus_dict(d.get("fenster_verhalten")),
            einstellungen=dict(d.get("einstellungen", {})),
            symbol=d.get("symbol") or None,
            farbe=d.get("farbe") or None,
            start_an=d.get("start_an", True) is not False,
            karte_immer=d.get("karte_immer", False) is True,
            karte_bestaetigen=d.get("karte_bestaetigen") if d.get("karte_bestaetigen") in KARTE_BESTAETIGEN else "nein",
            karte_bestaetigen_art=(
                d.get("karte_bestaetigen_art") if d.get("karte_bestaetigen_art") in KARTE_BESTAETIGEN_ART else "tippen"
            ),
        )

    def zu_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- Rollladen -------------------------------------------------------------------


def _faehigkeit(wert: Any) -> str | None:
    """„ja“/„nein“ bleiben; „auto“ und leer werden zu ``None`` (offen); anderes bleibt (Prüfung meldet es)."""
    if wert in (None, "", "auto"):
        return None
    return wert


@dataclass
class CoverEinstellung:
    entity_id: str = ""
    # ``None`` = noch offen (Antriebstest); bis dahin verhält sich Shuttermind wie früher bei „auto“
    position: str | None = None
    stopp: str | None = None
    fahrstatus: str | None = None
    fahrzeit_auf_s: float | None = None
    fahrzeit_zu_s: float | None = None
    invertiert: bool = False
    # Woran Handbedienung erkannt wird: "rueckmeldung" (Meldungen des Antriebs) oder "befehle" (nur Befehle in HA);
    # ``None`` = noch offen, verhält sich wie "rueckmeldung"
    handbedienung: str | None = None
    # So viel später als die echte Bewegung kommt die Rückmeldung an (Antriebe, die nur abgefragt werden,
    # z. B. FRITZ!Box alle 30 s); verlängert das Fenster der eigenen Fahrt und die Wartezeit der Fahrtkontrolle
    meldeverzoegerung_s: float | None = None  # ``None`` = nicht eingetragen (wirkt wie 0)

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> CoverEinstellung:
        return cls(
            entity_id=d.get("entity_id", ""),
            position=_faehigkeit(d.get("position")),
            stopp=_faehigkeit(d.get("stopp")),
            fahrstatus=_faehigkeit(d.get("fahrstatus")),
            fahrzeit_auf_s=d.get("fahrzeit_auf_s"),
            fahrzeit_zu_s=d.get("fahrzeit_zu_s"),
            invertiert=d.get("invertiert", False),
            handbedienung=d.get("handbedienung") or None,
            meldeverzoegerung_s=d.get("meldeverzoegerung_s"),
        )


@dataclass
class Rollladen:
    name: str
    cover: CoverEinstellung
    anzeigename: str = ""  # nur für die Karten; leer = name
    bereich: str | None = None
    behangtyp: str = "rollladen"
    standardposition: int = 100
    lamellen_standard: int = 0  # nur Jalousie: 0 % = geschlossen, 100 % = offen
    lamellen_leer: str = "standard"
    montage: str | None = None  # nur Jalousie, siehe MONTAGE (None = noch nicht angegeben)
    testbetrieb: bool = True
    gruppen_regeln: dict = field(default_factory=dict)  # Abweichungen von Gruppenregeln (logic/gruppen.py)
    start_wartezeit_s: int = 60
    mindest_aenderung_prozent: int = 2
    mindest_abstand_s: int = 5
    motorschutz_min: float = 10  # höchstens so viel Fahrzeit je Stunde für die Automatik (0 = aus)
    # Positionskorrektur nach Neustart: weicht das Cover um mehr als so viele Prozent von der zuletzt gefahrenen
    # Position ab, wird neu angefahren (100 = aus)
    neustart_korrektur_prozent: int = 8
    reset_umfang: list[str] = field(default_factory=list)
    sperr_entity: str | None = None  # solange "on": nicht automatisch fahren
    kontakte: list[Kontakt] = field(default_factory=list)
    fensterzustaende: list[Fensterzustand] = field(default_factory=list)
    fenster_entprellung_offen_s: int = 0
    fenster_entprellung_zu_s: int = 0
    # Gilt bei „geoeffnet“ (solange keine eigenen Fensterzustaende angelegt sind)
    fenster_standard: FensterAktion = field(default_factory=lambda: FensterAktion("position", 100))
    # Fenster-Einstellung auch bei ausgeschalteter Automatik wirksam (Sicherheit)
    fenster_bei_automatik_aus: bool = True
    modi: list[Modus] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Rollladen:
        zustaende = [Fensterzustand.aus_dict(z) for z in d.get("fensterzustaende", [])]
        # Alte Einstellungen: der „Fenster-Modus“ (Position je Zustand) wandert in den Zustand selbst
        for z in zustaende:
            alt = (d.get("fenster_modus") or {}).get(z.id)
            if z.verhalten is None and isinstance(alt, (int, float)) and not isinstance(alt, bool):
                z.verhalten = FensterAktion("position", int(alt))
        standard = d.get("fenster_standard")
        return cls(
            name=d.get("name", ""),
            cover=CoverEinstellung.aus_dict(d.get("cover", {})),
            anzeigename=str(d.get("anzeigename") or "").strip(),
            bereich=d.get("bereich"),
            behangtyp=d.get("behangtyp", "rollladen"),
            standardposition=d.get("standardposition", 0 if d.get("behangtyp") == "markise" else 100),
            lamellen_standard=d.get("lamellen_standard", 0),
            lamellen_leer=d.get("lamellen_leer") or "standard",
            montage=d.get("montage") or None,
            testbetrieb=d.get("testbetrieb", True),
            gruppen_regeln=dict(d["gruppen_regeln"]) if isinstance(d.get("gruppen_regeln"), dict) else {},
            start_wartezeit_s=d.get("start_wartezeit_s", 60),
            mindest_aenderung_prozent=d.get("mindest_aenderung_prozent", 2),
            mindest_abstand_s=d.get("mindest_abstand_s", 5),
            motorschutz_min=d.get("motorschutz_min", 10),
            neustart_korrektur_prozent=d.get("neustart_korrektur_prozent", 8),
            reset_umfang=list(d.get("reset_umfang", [])),
            sperr_entity=d.get("sperr_entity") or None,
            kontakte=[Kontakt.aus_dict(k) for k in d.get("kontakte", [])],
            fensterzustaende=zustaende,
            fenster_entprellung_offen_s=d.get("fenster_entprellung_offen_s", 0),
            fenster_entprellung_zu_s=d.get("fenster_entprellung_zu_s", 0),
            fenster_standard=FensterAktion.aus_dict(standard) if isinstance(standard, dict) else FensterAktion("position", 100),
            fenster_bei_automatik_aus=bool(d.get("fenster_bei_automatik_aus", True)),
            modi=[Modus.aus_dict(m) for m in d.get("modi", [])],
            schema_version=d.get("schema_version", SCHEMA_VERSION),
        )

    def zu_dict(self) -> dict[str, Any]:
        return asdict(self)

    def fenster_aktion(self, zustand: str) -> FensterAktion | None:
        """Was im Reiter „Fenster“ fuer diesen Zustand eingestellt ist (``None`` = nichts)."""
        if zustand == GESCHLOSSEN:
            return None
        if zustand == GEOEFFNET:
            return self.fenster_standard
        return next((z.verhalten for z in self.fensterzustaende if z.id == zustand), None)

    def zustands_ids(self) -> list[str]:
        """Alle Fensterzustaende inkl. des impliziten Zustands „geschlossen“."""
        return [z.id for z in self.fensterzustaende] + ["geschlossen"]

    def fahrverhalten_offen(self) -> list[str]:
        """Felder des Fahrverhaltens, die noch nicht ausgefüllt sind (Namen für Meldungen)."""
        c = self.cover
        return [tr(FAHRVERHALTEN_NAMEN[n]) for n in ("fahrstatus", "position", "stopp", "handbedienung") if getattr(c, n) is None]

    def _fahrverhalten_pflichten(self) -> list[str]:
        """Abhängigkeiten im Fahrverhalten (Fehler beim Speichern)."""
        f: list[str] = []
        c = self.cover
        if c.fahrstatus == "nein":
            if not c.fahrzeit_auf_s or not c.fahrzeit_zu_s:
                f.append(tr("Rollladen: Ohne „öffnet/schließt“ müssen „Fahrzeit auf“ und „Fahrzeit zu“ eingetragen sein (Antriebstest, z. B. „Nur Fahrzeiten“)"))
            if c.meldeverzoegerung_s is None:
                f.append(tr("Rollladen: Ohne „öffnet/schließt“ muss die „Verzögerung der Rückmeldung“ eingetragen sein (0 = meldet sofort)"))
        if c.position == "nein":
            from .plausibel import (
                zwischenwerte,  # spät: plausibel importiert dieses Modul
            )

            if zwischen := zwischenwerte(self):
                f.append(tr("Rollladen: Der Antrieb kann keine Position anfahren (nur ganz auf oder zu), diese Werte liegen dazwischen: {join}", join=', '.join(zwischen)))
        return f

    def lockere_fahrverhalten(self) -> list[str]:
        """Pflichtverstöße im Fahrverhalten auf „offen“ setzen statt abzulehnen (ältere Sicherungen).

        Gibt die betroffenen Felder zurück. Offenes Fahrverhalten hält den Testbetrieb an, bis der Antriebstest
        gelaufen ist.
        """
        c = self.cover
        geaendert: list[str] = []
        if c.fahrstatus == "nein" and (not c.fahrzeit_auf_s or not c.fahrzeit_zu_s or c.meldeverzoegerung_s is None):
            c.fahrstatus = None
            geaendert.append(tr(FAHRVERHALTEN_NAMEN["fahrstatus"]))
        if c.position == "nein":
            from .plausibel import (
                zwischenwerte,  # spät: plausibel importiert dieses Modul
            )

            if zwischenwerte(self):
                c.position = None
                geaendert.append(tr(FAHRVERHALTEN_NAMEN["position"]))
        return geaendert

    def _markise_fehler(self) -> list[str]:
        """Was bei einer Markise schaden würde: Vorgaben, die für Rollläden gedacht sind."""
        f: list[str] = []
        for m in self.modi:
            e = m.einstellungen or {}
            if m.typ == "hitzeschutz" and e.get("nie_auffahren"):
                f.append(tr("{name}: „Nie weiter auffahren“ gibt es bei der Markise nicht", name=m.name))
        return f

    def wetter_ziel(self) -> int | None:
        """Wohin dieser Behang bei Unwetter muss; dann geht der Wetterschutz allem vor (``None`` = kein Vorrang).

        Markise: eingefahren (0). Außen hängende Jalousie: ganz oben (100). Ohne Angabe zählt sie als außen.
        """
        if self.behangtyp == "markise":
            return 0
        if self.behangtyp == "jalousie" and self.montage != "innen":
            return 100
        return None

    def _wetter_fehler(self) -> list[str]:
        """Bei Wettervorrang darf kein Auslöser woanders hin führen."""
        ziel = self.wetter_ziel()
        if ziel is None:
            return []
        wer = (tr("Bei der Markise muss jeder Auslöser auf 0 % (eingefahren) stehen, sonst führe sie bei Unwetter aus")
               if ziel == 0 else
               tr("Außen muss jeder Auslöser auf 100 % (ganz oben) stehen, sonst führe der Raffstore bei Unwetter herunter"))
        return [
            f"{m.name}: {wer}" for m in self.modi
            if m.typ == "wetterschutz" and any(
                isinstance(a, dict) and a.get("aktiv") and a.get("position") != ziel
                for a in (m.einstellungen or {}).get("ausloeser") or [])
        ]

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if not str(self.name).strip():
            f.append(tr("Name: darf nicht leer sein"))
        if self.behangtyp not in BEHANGTYPEN:
            f.append(tr("Behangtyp: „{behangtyp}“ wird nicht unterstützt", behangtyp=self.behangtyp))
        if not _ist_prozent(self.standardposition):
            f.append(tr("Standardposition: muss zwischen 0 und 100 liegen"))
        if self.behangtyp == "markise":
            f += self._markise_fehler()
        f += self._wetter_fehler()
        if self.behangtyp == "jalousie":
            if self.montage not in MONTAGE:
                f.append(tr("Jalousie: Bitte angeben, ob sie außen oder innen hängt"))
            if not _ist_prozent(self.lamellen_standard):
                f.append(tr("Lamellen-Standard: muss zwischen 0 und 100 liegen"))
            if self.lamellen_leer not in LAMELLEN_LEER:
                f.append(tr("Leeres Lamellen-Feld: muss standard oder belassen sein"))
        f += _entity_fehler(self.cover.entity_id, tr("Rollladen-Entität"), "cover")
        if self.sperr_entity:
            f += _entity_fehler(self.sperr_entity, tr("Sperr-Entität"))
        for name in ("position", "stopp", "fahrstatus"):
            if getattr(self.cover, name) not in (None, *FAEHIGKEIT_WERTE):
                f.append(tr("Rollladen: „{FAHRVERHALTEN_NAMEN}“ muss ja oder nein sein", FAHRVERHALTEN_NAMEN=tr(FAHRVERHALTEN_NAMEN[name])))
        if self.cover.handbedienung not in (None, *HANDBEDIENUNG_WERTE):
            f.append(tr("Rollladen: „Handbedienung erkennen an“ muss rueckmeldung oder befehle sein"))
        for name in ("fahrzeit_auf_s", "fahrzeit_zu_s"):
            wert = getattr(self.cover, name)
            if wert is not None and not _ist_zahl(wert, 1, 600):
                f.append(tr("Rollladen: {name} muss zwischen 1 und 600 Sekunden liegen", name=name))
        if self.cover.meldeverzoegerung_s is not None and not _ist_zahl(self.cover.meldeverzoegerung_s, 0, 300):
            f.append(tr("Rollladen: Verzögerung der Rückmeldung muss zwischen 0 und 300 Sekunden liegen"))
        f += self._fahrverhalten_pflichten()
        for name, minimum, maximum in (
            ("start_wartezeit_s", 0, 3600),
            ("mindest_aenderung_prozent", 0, 100),
            ("mindest_abstand_s", 0, 3600),
            ("motorschutz_min", 0, 60),
            ("neustart_korrektur_prozent", 0, 100),
            ("fenster_entprellung_offen_s", 0, 3600),
            ("fenster_entprellung_zu_s", 0, 3600),
        ):
            if not _ist_zahl(getattr(self, name), minimum, maximum):
                f.append(tr("{name}: muss zwischen {minimum} und {maximum} liegen", name=name, minimum=minimum, maximum=maximum))
        f += self._pruefe_kontakte()
        f += self._pruefe_modi()
        return f

    def _pruefe_kontakte(self) -> list[str]:
        f: list[str] = []
        kontakt_ids: set[str] = set()
        for k in self.kontakte:
            if not _ID.match(k.id or ""):
                f.append(tr("Kontakt „{id}“: ungültige ID", id=k.name or k.id))
            elif k.id in kontakt_ids:
                f.append(tr("Kontakt-ID „{id}“ kommt mehrfach vor", id=k.id))
            kontakt_ids.add(k.id)
            if k.typ not in KONTAKT_TYPEN:
                f.append(tr("Kontakt „{name}“: Typ muss kontakt oder griff sein", name=k.name))
            f += _entity_fehler(k.entity_id, tr("Kontakt „{name}“", name=k.name))
        zustand_ids: set[str] = set()
        for z in self.fensterzustaende:
            if not _ID.match(z.id or "") or z.id == "geschlossen":
                f.append(tr("Fensterzustand „{id}“: ungültige oder reservierte ID", id=z.name or z.id))
            elif z.id in zustand_ids:
                f.append(tr("Fensterzustand-ID „{id}“ kommt mehrfach vor", id=z.id))
            zustand_ids.add(z.id)
            if z.verknuepfung not in ("und", "oder"):
                f.append(tr("Fensterzustand „{name}“: Verknüpfung muss und oder oder sein", name=z.name))
            if not z.bedingungen:
                f.append(tr("Fensterzustand „{name}“: braucht mindestens eine Bedingung", name=z.name))
            kontakte = {k.id: k for k in self.kontakte}
            for b in z.bedingungen:
                kontakt = kontakte.get(b.kontakt_id)
                if kontakt is None:
                    f.append(tr("Fensterzustand „{name}“: Kontakt „{kontakt_id}“ existiert nicht", name=z.name, kontakt_id=b.kontakt_id))
                elif b.ist not in KONTAKT_ZUSTAENDE.get(kontakt.typ, ()):
                    f.append(
                        tr("Fensterzustand „{name}“: „{ist}“ ist für Kontakt „{name2}“ nicht möglich", name=z.name, ist=b.ist, name2=kontakt.name)
                    )
        # „Bei offenem Fenster“ wirkt nur mit Sensor und ohne eigene Fensterzustände
        std = self.fenster_standard
        wirkt = bool(self.kontakte) and not self.fensterzustaende
        if wirkt or std.wert is not None or std.aktion not in FENSTER_STANDARD_AKTIONEN:
            f += self._pruefe_fenster_aktion(self.fenster_standard, tr("Fenster: Bei offenem Fenster"))
        for z in self.fensterzustaende:
            if z.verhalten is not None:
                f += self._pruefe_fenster_aktion(z.verhalten, tr("Fensterzustand „{name}“", name=z.name))
        return f

    @staticmethod
    def _pruefe_fenster_aktion(aktion: FensterAktion, feld: str) -> list[str]:
        if aktion.aktion not in FENSTER_STANDARD_AKTIONEN:
            return [tr("{feld}: hier sind nur „Feste Position“, „Mindestposition“ und „Nichts ändern“ möglich", feld=feld)]
        return aktion.pruefe(feld)

    def _pruefe_modi(self) -> list[str]:
        f: list[str] = []
        gueltig = set(self.zustands_ids())
        ids: set[str] = set()
        alle_ids = {m.id for m in self.modi}
        for m in self.modi:
            if not _ID.match(m.id or ""):
                f.append(tr("Modus „{id}“: ungültige ID", id=m.name or m.id))
            elif m.id in ids:
                f.append(tr("Modus-ID „{id}“ kommt mehrfach vor", id=m.id))
            ids.add(m.id)
            if m.typ not in MODUS_TYPEN:
                f.append(tr("Modus „{name}“: unbekannter Typ „{typ}“", name=m.name, typ=m.typ))
            if not str(m.name).strip():
                f.append(tr("Modus „{id}“: Name darf nicht leer sein", id=m.id))
            f += [tr("Modus „{name}“: {text}", name=m.name, text=text) for text in pruefe_auswahl(m.typ, m.symbol, m.farbe)]
            if m.mindest_abstand_s is not None and not _ist_zahl(m.mindest_abstand_s, 0, 3600):
                f.append(tr("Modus „{name}“: Mindestabstand muss zwischen 0 und 3600 Sekunden liegen", name=m.name))
            pruefer = MODUS_PRUEFER.get(m.typ)
            if pruefer is not None:
                try:
                    f += [tr("Modus „{name}“: {text}", name=m.name, text=text) for text in pruefer(m.einstellungen)]
                except (AttributeError, KeyError, TypeError, ValueError) as err:
                    f.append(tr("Modus „{name}“: Einstellungen nicht lesbar ({err})", name=m.name, err=err))
            if m.typ == "manuell" and isinstance(m.einstellungen, dict):
                for w in m.einstellungen.get("wandschalter") or []:
                    for richtung, arten in (w.get("aktionen") or {}).items() if isinstance(w, dict) else []:
                        for art, aktion in (arten.items() if isinstance(arten, dict) else []):
                            if isinstance(aktion, str) and aktion.startswith("modus:") and aktion[6:] not in alle_ids \
                                    and not aktion[6:].startswith("g_"):  # Gruppenmodus: gilt erst zur Laufzeit
                                f.append(
                                    tr("Modus „{name}“: Wandschalter „{get}“ ({richtung}, {art}) schaltet einen Modus, den es nicht gibt", name=m.name, get=w.get('name') or w.get('id'), richtung=richtung, art=art)
                                )
            f += m.fenster_verhalten.standard.pruefe(tr("Modus „{name}“, Fenster-Standard", name=m.name))
            for zid, aktion in m.fenster_verhalten.pro_zustand.items():
                if zid not in gueltig:
                    f.append(tr("Modus „{name}“: unbekannter Fensterzustand „{zid}“", name=m.name, zid=zid))
                f += aktion.pruefe(tr("Modus „{name}“, Fensterzustand „{zid}“", name=m.name, zid=zid))
            if m.typ == "zeit":
                plaene = m.einstellungen.get("plaene") if isinstance(m.einstellungen, dict) else None
                for pname, plan in (plaene.items() if isinstance(plaene, dict) else []):
                    for feld in ("fenster_verhalten", "fenster_verhalten_alternativ"):
                        fv = plan.get(feld) if isinstance(plan, dict) else None
                        pro = fv.get("pro_zustand") if isinstance(fv, dict) else None
                        for zid in (pro if isinstance(pro, dict) else {}):
                            if zid not in gueltig:
                                f.append(tr("Modus „{name}“, Plan {pname}: unbekannter Fensterzustand „{zid}“", name=m.name, pname=pname, zid=zid))
        return f
