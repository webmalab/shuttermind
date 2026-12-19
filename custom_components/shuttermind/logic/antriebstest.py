"""Messfahrt: eine Testfahrt, aus der Shuttermind die Einstellungen des Antriebs vorschlägt.

Ablauf:
1. **Vorbereitung:** steht der Rollladen nicht ganz offen, fährt er zuerst ganz auf.
2. **Zu, Auf:** je eine ganze Fahrt; jede Meldung des Covers wird mit Zeit aufgezeichnet.
3. **Stopp** (nur wenn Home Assistant „Stopp“ anbietet): zufahren, unterwegs anhalten; bleibt er
   zwischen den Endlagen stehen, kann der Antrieb stoppen.
   **Position** (nur wenn der Antrieb Positionen anbietet): auf 50 % (30 %, wenn er schon nah an 50 steht),
   danach wieder ganz auf.
4. **Von Hand** (wenn gewählt): der Nutzer fährt den Rollladen von Hand und drückt „Fertig“.
5. **Beobachten:** eine Weile ohne Befehl; jede Meldung ist ein Sprung ohne Befehl.
6. **Anderes Cover** (wenn gewählt): ein anderes Cover fährt hin und zurück; meldet dieses hier dabei
   etwas, ist das ebenfalls ein Sprung (Muster der Velux-Antriebe an der KLF200).

**Umfang**: „komplett“ wie oben; „fahrzeit“ nur zu/auf in mehreren Durchläufen mit Pause (wahlweise
mit Stoppuhr: der Nutzer bestätigt die Ankunft); „faehigkeiten“ zu/auf,
Stopp und Position; „hand“ nur die Handbedienung; „spruenge“ nur Beobachten (und anderes Cover). Vorgeschlagen
wird nur, was der gewählte Umfang misst. Weitere Durchläufe heißen „pause2“, „zu2“, „auf2“ …

Daraus: meldet „öffnet/schließt“, Abstand der Meldungen (Verzögerung der Rückmeldung), Fahrzeiten
(aus Zwischenwerten hochgerechnet, wenn der Fahrstatus fehlt), Position anfahrbar, Endlagen,
Handbedienung erkennbar, Sprünge. Ergebnis sind **Vorschläge**; übernommen wird nur, was der Nutzer wählt.

Reiner Ablauf ohne Home-Assistant-Importe: Die Methoden liefern Aktionen (Befehl senden, anderes Cover
fahren, Timer, Ende), die der Koordinator ausführt. Positionen in Cover-Sicht (wie gemeldet).
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .sprache import tr

ANLAUF_S = 90  # so lange darf es bis zur ersten Meldung dauern (abgefragte Antriebe melden spät)
MAX_FAHRT_S = 300
RUHE_S = 5  # nach der Ankunft: so lange gehören weitere Meldungen noch zur Fahrt
HAND_MAX_S = 300
TOLERANZ = 3  # Prozent: so nah an der Endlage gilt „angekommen“
POSITION_TOLERANZ = 5
TEST_POSITION = 50
STANDARD_BEOBACHTEN_S = 120.0
STANDARD_FREMD_S = 90.0
MIN_ABSTAND_S = 10  # kürzere Abstände zwischen Meldungen brauchen keine Verzögerung
ABWEICHUNG_FAHRZEIT = 0.15  # so viel darf eine gespeicherte Fahrzeit abweichen, ohne dass ein Vorschlag kommt
MIN_FAHRT_S = 2  # Stoppuhr: kürzer = hat sich nicht bewegt
MIN_GANZE_FAHRT_S = 8  # schneller fährt kein Rollladen ganz zu (Plausibilität beim Stopp-Test)
PUFFER_PROZENT = 10
PUFFER_MIN_S = 2
STANDARD_PAUSE_S = 120.0
STANDARD_DURCHLAEUFE_FAHRZEIT = 3
UMFAENGE = ("komplett", "fahrzeit", "faehigkeiten", "hand", "spruenge")
# Felder, die der Umfang vorschlagen darf (None = alle), und Themen der Hinweise
_FELDER: dict[str, set[str] | None] = {
    "komplett": None, "fahrzeit": {"fahrzeit_zu_s", "fahrzeit_auf_s"}, "faehigkeiten": {"position", "stopp"},
    "hand": {"handbedienung"}, "spruenge": {"handbedienung"},
}
_THEMEN: dict[str, set[str] | None] = {
    "komplett": None, "fahrzeit": {"fahrzeit", "endlagen"}, "faehigkeiten": {"position", "stopp", "endlagen"},
    "hand": {"hand"}, "spruenge": set(),
}

_FAHREND = ("opening", "closing")
_FAHRTEN = ("vorbereitung", "zu", "auf", "position", "zurueck")
_TEXT = {
    "vorbereitung": "Vorbereitung: Der Rollladen fährt ganz auf.",
    "zu": "Der Rollladen fährt ganz zu.",
    "auf": "Der Rollladen fährt ganz auf.",
    "stopp": "Stopp-Test: Der Rollladen fährt zu und wird unterwegs angehalten.",
    "zurueck": "Der Rollladen fährt wieder ganz auf.",
    "hand": "Jetzt bitte den Rollladen von Hand fahren (Wandschalter, Fernbedienung oder App des Herstellers). "
            "Warte, bis er steht, und drücke erst dann „Fertig“. Geht das nicht, „Überspringen“.",
    "ausrollen": "Warte auf die letzten Meldungen der Handbedienung … (solange noch Meldungen kommen, wartet der Test weiter)",
    "beobachten": "Beobachten: Der Rollladen steht; jede Meldung jetzt wäre ein Sprung ohne Befehl.",
    "fremd_hin": "Das andere Cover fährt; beobachtet wird, ob dieser Rollladen dabei etwas meldet.",
    "fremd_zurueck": "Das andere Cover fährt zurück.",
}


def mit_puffer(maximum: float) -> int:
    """Längste Zeit plus Puffer (10 %, mindestens 2 Sekunden), aufgerundet auf ganze Sekunden."""
    return math.ceil(maximum + max(PUFFER_MIN_S, maximum * PUFFER_PROZENT / 100))


def _art(phase: str) -> str:
    """Art eines Schritts ohne die Nummer des Durchlaufs („zu2“ -> „zu“)."""
    return re.sub(r"\d+$", "", phase)


def _durchlauf(phase: str) -> int:
    m = re.search(r"(\d+)$", phase)
    return int(m.group(1)) if m else 1


@dataclass
class Aktion:
    art: str  # "sende" (wert = Cover-Dienst, daten) | "fremd" (wert = "hin"/"zurueck") | "timer" | "ende"
    wert: Any = None
    daten: dict[str, Any] | None = None


@dataclass
class Meldung:
    t: float  # Sekunden seit Beginn des Abschnitts
    zustand: str
    position: float | None


@dataclass
class Abschnitt:
    name: str
    ziel: int | None = None  # Cover-Sicht; None = keine Fahrt
    start_position: float | None = None
    meldungen: list[Meldung] = field(default_factory=list)
    angekommen_s: float | None = None


def _zahl(wert: Any) -> float | None:
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None


@dataclass
class Antriebstest:
    invertiert: bool = False
    position_testen: bool = False  # der Antrieb bietet „Position setzen“ an und meldet eine Position
    stopp_testen: bool = False  # Home Assistant bietet „Stopp“ an
    ha_position: bool = True  # Home Assistant bietet „Position setzen“ an (sonst Vorschlag „nein“)
    hand: bool = False
    keine_bedienung: bool = False  # am Rollladen gibt es keine eigene Bedienung (nur über Home Assistant)
    fremd: str | None = None
    beobachten_s: float = STANDARD_BEOBACHTEN_S
    fremd_s: float = STANDARD_FREMD_S
    einstellung: dict[str, Any] = field(default_factory=dict)  # Cover-Einstellungen beim Start (für Vorschläge)
    umfang: str = "komplett"  # siehe UMFAENGE
    durchlaeufe: int = 1  # ganze Fahrten zu/auf (mehr = genauere Fahrzeit)
    pause_s: float = STANDARD_PAUSE_S  # zwischen den Durchläufen, damit der Motor nicht überhitzt
    stoppuhr: bool = False  # nur „fahrzeit“: der Nutzer bestätigt die Ankunft

    status: str = "bereit"  # bereit | laeuft | fertig | fehler | abgebrochen
    phase: str = ""
    ruhe: bool = False  # angekommen, die Ruhezeit läuft
    meldung: str = ""
    ergebnis: dict[str, Any] | None = None
    abschnitte: dict[str, Abschnitt] = field(default_factory=dict)
    spruenge: list[dict[str, Any]] = field(default_factory=list)
    hand_meldungen: int = 0
    hand_ergebnis: bool | None = None  # None = nicht getestet
    stopp_ergebnis: bool | None = None  # None = nicht getestet oder nicht prüfbar
    test_position: int = TEST_POSITION
    _stopp_gesendet: bool = False
    _stopp_s: float | None = None  # Sekunden nach Beginn des Stopp-Schritts, als angehalten wurde
    _stopp_grund: str = ""  # warum der Stopp nicht prüfbar war (Hinweis)
    _fahrzeit_obergrenze: bool = False  # Fahrzeit nur als Obergrenze bekannt (eine Meldung je Fahrt)
    _plan: list[str] = field(default_factory=list)
    _t0: datetime | None = None
    _letzte: tuple[str, float | None] | None = None
    _fremd_unterwegs: bool = False

    # --- Steuerung -----------------------------------------------------------------------------

    @property
    def laeuft(self) -> bool:
        return self.status == "laeuft"

    @property
    def wartet_auf_hand(self) -> bool:
        return self.laeuft and self.phase == "hand"

    @property
    def wartet_auf_ankunft(self) -> bool:
        """Stoppuhr: Der Rollladen fährt, der Nutzer drückt „Angekommen“."""
        return self.laeuft and self.stoppuhr and _art(self.phase) in _FAHRTEN

    def _offen(self) -> int:
        return 0 if self.invertiert else 100

    def _zu(self) -> int:
        return 100 if self.invertiert else 0

    def starten(self, jetzt: datetime, zustand: str, position: Any) -> list[Aktion]:
        self.status = "laeuft"
        self._letzte = (zustand, _zahl(position))
        pos = _zahl(position)
        u = self.umfang if self.umfang in UMFAENGE else "komplett"
        self.umfang = u
        if u != "fahrzeit":
            self.stoppuhr = False
        # ohne Position heißt „open“ nur „nicht zu“: mit Stoppuhr deshalb immer erst ganz auf (sonst zu kurz gemessen);
        # ohne Stoppuhr ginge das nicht – ein schon offener Antrieb meldet dann nichts und der Test bräche ab
        ganz_offen = (abs(pos - self._offen()) <= TOLERANZ) if pos is not None else (
            zustand == "open" and not self.stoppuhr)
        plan: list[str] = []
        if u in ("komplett", "fahrzeit", "faehigkeiten"):
            plan += ["zu", "auf"]
            for n in range(2, max(1, self.durchlaeufe) + 1 if u != "faehigkeiten" else 2):
                plan += [f"pause{n}", f"zu{n}", f"auf{n}"]
        if u in ("komplett", "faehigkeiten"):
            if self.stopp_testen:
                plan.append("stopp")
            if self.position_testen:
                plan.append("position")
            if self.stopp_testen or self.position_testen:
                plan.append("zurueck")
        if u in ("komplett", "hand") and self.hand:
            plan += ["hand", "ausrollen"]
        if u in ("komplett", "hand", "spruenge"):
            plan.append("beobachten")
        if u in ("komplett", "spruenge") and self.fremd:
            plan += ["fremd_hin", "fremd_zurueck"]
        self._plan = ["vorbereitung", *plan] if "zu" in plan and not ganz_offen else plan
        return self._naechste(jetzt)

    def angekommen(self, jetzt: datetime) -> list[Aktion]:
        """Stoppuhr: Der Nutzer bestätigt, dass der Rollladen angekommen ist."""
        if not self.wartet_auf_ankunft:
            return []
        a = self.abschnitte[self.phase]
        t = round(self._seit(jetzt), 1)
        if self.phase != "vorbereitung" and t < MIN_FAHRT_S:
            return self._fehler(tr("Die Fahrt dauerte nur {t} Sekunden – hat sich der Rollladen bewegt? Test abgebrochen.", t=f"{t:g}"))
        a.angekommen_s = t
        return self._naechste(jetzt)

    def cover(self, jetzt: datetime, zustand: str, position: Any) -> list[Aktion]:
        """Das Cover hat etwas gemeldet."""
        if not self.laeuft or zustand in ("unavailable", "unknown"):
            return []
        pos = _zahl(position)
        vorher, self._letzte = self._letzte, (zustand, pos)
        geaendert = vorher is None or vorher[0] != zustand or (
            pos is not None and (vorher[1] is None or abs(pos - vorher[1]) >= 1)
        )
        a = self.abschnitte.get(self.phase)
        t = self._seit(jetzt)
        if a is not None:
            a.meldungen.append(Meldung(round(t, 1), zustand, pos))
        if _art(self.phase) in _FAHRTEN:
            assert a is not None
            if self.stoppuhr:
                return []  # die Ankunft bestätigt der Nutzer
            if self.ruhe:
                if zustand in _FAHREND:
                    self.ruhe = False  # fährt doch noch
                    return [Aktion("timer", max(1.0, MAX_FAHRT_S - t))]
                return []
            if self._angekommen(a, zustand, pos):
                a.angekommen_s = round(t, 1)
                self.ruhe = True
                return [Aktion("timer", RUHE_S)]
            return []
        if self.phase in ("hand", "ausrollen") and geaendert:
            self.hand_meldungen += 1
            if self.phase == "ausrollen" and t < HAND_MAX_S:
                # fährt noch (z. B. „Fertig“ zu früh gedrückt): weiter warten, sonst wären es Sprünge beim Beobachten
                return [Aktion("timer", self._abstand_oder_einstellung() + 15)]
        elif self.phase in ("beobachten", "fremd_hin", "fremd_zurueck") and geaendert:
            self.spruenge.append({
                "phase": self.phase, "t": round(t, 1), "zustand": zustand, "position": pos,
                "vorher": None if vorher is None else {"zustand": vorher[0], "position": vorher[1]},
            })
        return []

    def zeit(self, jetzt: datetime) -> list[Aktion]:
        """Der gesetzte Timer ist abgelaufen."""
        if not self.laeuft:
            return []
        t = self._seit(jetzt)
        if _art(self.phase) in _FAHRTEN:
            a = self.abschnitte[self.phase]
            if self.ruhe:
                return self._naechste(jetzt)
            if self.stoppuhr:
                if t >= MAX_FAHRT_S:
                    return self._fehler(tr("Nach {MAX_FAHRT_S} Sekunden wurde keine Ankunft bestätigt – Test abgebrochen.", MAX_FAHRT_S=MAX_FAHRT_S))
                return [Aktion("timer", max(1.0, MAX_FAHRT_S - t))]
            if self.phase == "position" and t >= self._position_frist():
                return self._naechste(jetzt)  # steht woanders: das wertet die Auswertung aus
            if not a.meldungen and t >= ANLAUF_S:
                return self._fehler(
                    tr("Das Cover hat {ANLAUF_S} Sekunden nach dem Befehl nichts gemeldet. Fährt es überhaupt? Ohne Rückmeldung bitte „Nur Fahrzeiten“ mit Stoppuhr wählen.", ANLAUF_S=ANLAUF_S)
                )
            if t >= MAX_FAHRT_S:
                return self._fehler(tr("Nach {MAX_FAHRT_S} Sekunden ist der Rollladen nicht angekommen – Test abgebrochen.", MAX_FAHRT_S=MAX_FAHRT_S))
            frist = ANLAUF_S if not a.meldungen else MAX_FAHRT_S
            if self.phase == "position":
                frist = min(frist, self._position_frist())
            return [Aktion("timer", max(1.0, frist - t))]
        if self.phase == "stopp":
            return self._stopp_zeit(jetzt)
        return self._naechste(jetzt)

    def weiter(self, jetzt: datetime, gefahren: bool = True) -> list[Aktion]:
        """Der Nutzer ist mit der Handbedienung fertig (``gefahren=False``: übersprungen)."""
        if not self.wartet_auf_hand:
            return []
        if not gefahren:
            self.hand_ergebnis = None
            self.hand_meldungen = 0
            self._plan = [p for p in self._plan if p != "ausrollen"]
        return self._naechste(jetzt)

    def abbrechen(self, text: str | None = None) -> list[Aktion]:
        if not self.laeuft:
            return []
        self.status, self.meldung = "abgebrochen", tr("Von Hand abgebrochen.") if text is None else text
        return self._aufraeumen()

    # --- intern ---------------------------------------------------------------------------------

    def _seit(self, jetzt: datetime) -> float:
        return (jetzt - self._t0).total_seconds() if self._t0 is not None else 0.0

    def _angekommen(self, a: Abschnitt, zustand: str, pos: float | None) -> bool:
        if zustand in _FAHREND or a.ziel is None:
            return False
        if a.name == "position":
            return pos is not None and abs(pos - a.ziel) <= POSITION_TOLERANZ
        if pos is not None:
            return abs(pos - a.ziel) <= TOLERANZ
        return zustand == ("open" if a.ziel == self._offen() else "closed")

    def _an_zu(self) -> bool:
        if self._letzte is None:
            return False
        zustand, pos = self._letzte
        return abs(pos - self._zu()) <= TOLERANZ if pos is not None else zustand == "closed"

    def _fahrzeit_zu(self) -> float:
        zu = self.abschnitte.get("zu")
        return (zu.angekommen_s if zu and zu.angekommen_s else None) or _zahl(self.einstellung.get("fahrzeit_zu_s")) or 30.0

    def _zu_nur_eine_meldung(self) -> bool:
        """Zufahrt ohne Fahrstatus mit nur einer Meldung: Die echte Fahrzeit kann viel kürzer sein (Abfrage)."""
        zu = self.abschnitte.get("zu")
        return zu is not None and len(zu.meldungen) <= 1 and not self._fahrstatus()

    def _stopp_nach(self) -> float:
        basis = self._fahrzeit_zu()
        if self._zu_nur_eine_meldung():
            # die Ankunft kam erst mit der Abfrage: der Rollladen kann schon nach (Ankunft − Abstand) unten sein
            basis = max(0.0, basis - (self._abstand() or 0))
        return round(max(3.0, 0.35 * basis), 1)

    def _stopp_bewertung(self) -> bool | None:
        """Hat der Stopp gewirkt? None = nicht sicher prüfbar (Grund in ``_stopp_grund``)."""
        zustand, pos = self._letzte or ("", None)
        if zustand in _FAHREND:
            self._stopp_grund = tr("nach dem Anhalten meldete er noch eine Fahrt")
            return None
        unten = abs(pos - self._zu()) <= TOLERANZ if pos is not None else zustand == "closed"
        if unten:
            if self._zu_nur_eine_meldung() and (self._stopp_s or 0) >= MIN_GANZE_FAHRT_S:
                self._stopp_grund = (tr("er meldet je Fahrt nur einmal und kann schon unten gewesen sein, bevor angehalten wurde"))
                return None
            return False
        if pos is not None:
            if abs(pos - self._offen()) <= TOLERANZ:
                self._stopp_grund = tr("er ist gar nicht losgefahren")
                return None
            return True
        a = self.abschnitte.get("stopp")
        if zustand == "open" and a is not None and any(m.zustand == "closing" for m in a.meldungen):
            return True  # ohne Position: hat „schließt“ gemeldet und steht danach „offen“
        self._stopp_grund = tr("ohne Position und ohne Fahrmeldung ist nicht zu sehen, wo er steht")
        return None

    def _stopp_zeit(self, jetzt: datetime) -> list[Aktion]:
        if not self._stopp_gesendet:
            self._stopp_gesendet = True
            if self._an_zu():
                self._stopp_grund = tr("er war schon unten, bevor angehalten wurde")
                return self._naechste(jetzt)  # nicht prüfbar
            self._stopp_s = round(self._seit(jetzt), 1)
            rest = max(0.0, self._fahrzeit_zu() - self._stopp_nach())
            # ohne Fahrstatus kommt die Ankunft erst mit der nächsten Abfrage: deren Abstand dazu
            abstand = 0 if self._fahrstatus() else (self._abstand() or 0)
            return [Aktion("sende", "stop_cover"), Aktion("timer", round(rest + abstand + 10, 1))]
        self.stopp_ergebnis = self._stopp_bewertung()
        return self._naechste(jetzt)

    def _position_frist(self) -> float:
        dauern = [a.angekommen_s for n, a in self.abschnitte.items() if n in ("zu", "auf") and a.angekommen_s]
        return (max(dauern) if dauern else 60.0) + (self._abstand() or 0) + 20

    def _naechste(self, jetzt: datetime) -> list[Aktion]:
        self.ruhe = False
        if self.phase == "ausrollen":
            self.hand_ergebnis = self.hand_meldungen > 0
        if self.phase == "fremd_hin":
            self._fremd_unterwegs = True
        if self.phase == "fremd_zurueck":
            self._fremd_unterwegs = False
        if not self._plan:
            return self._fertig()
        self.phase = self._plan.pop(0)
        self._t0 = jetzt
        letzte = self._letzte[1] if self._letzte else None
        if self.phase == "position":
            # nicht dorthin schicken, wo er schon steht (etwa nach dem Stopp-Test)
            self.test_position = 30 if letzte is not None and abs(letzte - TEST_POSITION) < 15 else TEST_POSITION
        ziel = {
            "vorbereitung": self._offen(), "zu": self._zu(), "auf": self._offen(), "stopp": self._zu(),
            "position": self.test_position, "zurueck": self._offen(),
        }.get(_art(self.phase))
        self.abschnitte[self.phase] = Abschnitt(self.phase, ziel, letzte)
        if _art(self.phase) in _FAHRTEN:
            if self.phase == "position":
                aktion = Aktion("sende", "set_cover_position", {"position": self.test_position})
            else:
                aktion = Aktion("sende", "open_cover" if ziel == self._offen() else "close_cover")
            frist = min(ANLAUF_S, self._position_frist()) if self.phase == "position" else ANLAUF_S
            return [aktion, Aktion("timer", MAX_FAHRT_S if self.stoppuhr else frist)]
        if self.phase == "stopp":
            self._stopp_gesendet = False
            return [Aktion("sende", "close_cover"), Aktion("timer", self._stopp_nach())]
        if self.phase == "hand":
            return [Aktion("timer", HAND_MAX_S)]
        if self.phase == "ausrollen":
            return [Aktion("timer", self._abstand_oder_einstellung() + 15)]
        if _art(self.phase) == "pause":
            return [Aktion("timer", self.pause_s)]
        if self.phase == "beobachten":
            return [Aktion("timer", self.beobachten_s)]
        if self.phase == "fremd_hin":
            return [Aktion("fremd", "hin"), Aktion("timer", self.fremd_s)]
        return [Aktion("fremd", "zurueck"), Aktion("timer", self.fremd_s)]

    def _aufraeumen(self) -> list[Aktion]:
        aktionen: list[Aktion] = []
        if _art(self.phase) in (*_FAHRTEN, "stopp"):
            aktionen.append(Aktion("sende", "stop_cover"))
        if self._fremd_unterwegs or self.phase == "fremd_hin":
            aktionen.append(Aktion("fremd", "zurueck"))  # das andere Cover nicht woanders stehen lassen
            self._fremd_unterwegs = False
        return [*aktionen, Aktion("ende")]

    def _fehler(self, text: str) -> list[Aktion]:
        self.status, self.meldung = "fehler", text
        return self._aufraeumen()

    def _fertig(self) -> list[Aktion]:
        self.status, self.phase = "fertig", ""
        self.ergebnis = self.auswerten()
        return [Aktion("ende")]

    # --- Auswertung -------------------------------------------------------------------------------

    def _runden(self, art: str) -> list[Abschnitt]:
        """Alle Durchläufe einer Richtung („zu“, „zu2“ …)."""
        return [a for n, a in self.abschnitte.items() if _art(n) == art]

    def _fahrstatus(self) -> bool:
        return any(m.zustand in _FAHREND for a in self.abschnitte.values() if _art(a.name) in _FAHRTEN for m in a.meldungen)

    def _abstand_oder_einstellung(self) -> float:
        """Für Wartezeiten: gemessener Abstand der Meldungen, sonst die eingestellte Verzögerung."""
        return self._abstand() or _zahl(self.einstellung.get("meldeverzoegerung_s")) or 0.0

    def _abstand(self) -> float | None:
        """Größter Abstand zwischen zwei Meldungen während der Fahrten (Abfrage-Intervall).

        Alle Fahrten zählen (auch Stopp, Position, zurück): Ein abgefragter Antrieb, der schneller fährt als
        abgefragt wird, meldet bei ganzen Fahrten nur einmal (FRITZ!Box). Gibt es gar keine zwei
        Meldungen, gilt die längste Zeit vom Befehl bis zur einzigen Meldung.
        """
        abschnitte = [a for n, a in self.abschnitte.items() if _art(n) in ("zu", "auf", "stopp", "position", "zurueck")]
        luecken = [
            b.t - a.t
            for f in abschnitte
            for a, b in zip(f.meldungen, f.meldungen[1:], strict=False)
            if f.angekommen_s is None or b.t <= f.angekommen_s
        ]
        if luecken:
            return round(max(luecken), 1)
        erste = [f.meldungen[0].t for f in [*self._runden("zu"), *self._runden("auf")] if len(f.meldungen) == 1]
        return round(max(erste), 1) if erste else None

    def _fahrzeit_aus_stopp(self) -> float | None:
        """Ganzer Weg aus dem Stopp-Test: so weit kam er bis zum Anhalten (für Antriebe ohne Zwischenmeldung)."""
        a = self.abschnitte.get("stopp")
        if not self.stopp_ergebnis or a is None or self._stopp_s is None or a.start_position is None:
            return None
        nachher = [m.position for m in a.meldungen if m.position is not None and m.t >= self._stopp_s]
        if not nachher:
            return None
        weg = abs(nachher[-1] - a.start_position)
        if weg < 5:
            return None
        return round(self._stopp_s * 100 / weg, 1)

    def _fahrzeit(self, f: Abschnitt, fahrstatus: bool) -> float | None:
        """Fahrzeit für den ganzen Weg: mit Fahrstatus bis zur Ankunft, sonst aus dem weitesten Zwischenwert."""
        if f.angekommen_s is None:
            return None
        if fahrstatus or f.start_position is None or f.ziel is None:
            return f.angekommen_s if fahrstatus else None
        weg = abs(f.ziel - f.start_position)
        bester: tuple[float, float] | None = None
        for m in f.meldungen:
            if m.position is None or m.t <= 0 or (f.angekommen_s is not None and m.t > f.angekommen_s):
                continue
            geschafft = abs(m.position - f.start_position)
            if 5 <= geschafft <= weg - TOLERANZ and (bester is None or geschafft > bester[0]):
                bester = (geschafft, m.t)
        if bester is None:
            return None
        return round(min(f.angekommen_s, bester[1] * 100 / bester[0]), 1)

    def auswerten(self) -> dict[str, Any]:
        e = self.einstellung
        fahrstatus = self._fahrstatus()
        abstand = self._abstand()
        zu, auf = self.abschnitte.get("zu"), self.abschnitte.get("auf")
        felder, themen = _FELDER.get(self.umfang), _THEMEN.get(self.umfang)

        def gemessen(art: str) -> float | None:
            if self.stoppuhr:
                werte = [f.angekommen_s for f in self._runden(art)]
            else:
                werte = [self._fahrzeit(f, fahrstatus) for f in self._runden(art)]
            werte = [w for w in werte if w is not None]
            return max(werte) if werte else None

        fz_zu, fz_auf = gemessen("zu"), gemessen("auf")
        vorschlaege: list[dict[str, Any]] = []
        hinweise: list[str] = []

        def vorschlag(feld: str, wert: Any, grund: str) -> None:
            if e.get(feld) != wert and (felder is None or feld in felder):
                vorschlaege.append({"feld": feld, "wert": wert, "aktuell": e.get(feld), "grund": grund})

        def hinweis(thema: str, text: str) -> None:
            if themen is None or thema in themen:
                hinweise.append(text)

        # Fahrstatus (immer ja/nein, leer = noch offen)
        vorschlag("fahrstatus", "ja" if fahrstatus else "nein",
                  tr("Der Antrieb hat „öffnet/schließt“ gemeldet.") if fahrstatus
                  else tr("Der Antrieb hat bei keiner Fahrt „öffnet/schließt“ gemeldet."))
        # Verzögerung der Rückmeldung (ohne Fahrstatus Pflicht, 0 erlaubt)
        if not fahrstatus:
            if abstand is not None:
                wert = max(MIN_ABSTAND_S, int(round(abstand / 5) * 5)) if abstand >= MIN_ABSTAND_S else 0
                if _zahl(e.get("meldeverzoegerung_s")) != wert:
                    vorschlag("meldeverzoegerung_s", wert,
                              tr("Der Antrieb meldet die Position nur etwa alle {abstand} Sekunden.", abstand=f"{abstand:g}") if wert
                              else tr("Der Antrieb meldet zügig (höchstens alle {abstand} Sekunden).", abstand=f"{abstand:g}"))
            else:
                hinweis("fahrstatus", tr("Der Antrieb hat je Fahrt nur einmal gemeldet; wie spät die Rückmeldung kommt, lässt sich daraus nicht ablesen. Bitte die Verzögerung der Rückmeldung selbst eintragen (0, wenn sie sofort kommt)."))
        # Fahrzeiten
        art_standard = (tr("mit Stoppuhr gemessen") if self.stoppuhr else "gemessen" if fahrstatus
                        else tr("aus den Zwischenmeldungen hochgerechnet"))
        arten = {"fahrzeit_zu_s": art_standard, "fahrzeit_auf_s": art_standard}
        if not fahrstatus and not self.stoppuhr:
            # nur eine Meldung je Fahrt: aus dem Stopp-Test schätzen, sonst gilt die Ankunftsmeldung als Obergrenze
            stopp_fz = self._fahrzeit_aus_stopp()
            for feld, art in (("fahrzeit_zu_s", "zu"), ("fahrzeit_auf_s", "auf")):
                ankunft = [f.angekommen_s for f in self._runden(art) if f.angekommen_s]
                if (fz_zu if feld == "fahrzeit_zu_s" else fz_auf) is not None or not ankunft:
                    continue
                if stopp_fz is not None:
                    wert, arten[feld] = min(stopp_fz, max(ankunft)), tr("aus dem Stopp-Test geschätzt")
                else:
                    wert, arten[feld] = max(ankunft), tr("höchstens (nur eine Meldung je Fahrt)")
                    self._fahrzeit_obergrenze = True
                if feld == "fahrzeit_zu_s":
                    fz_zu = wert
                else:
                    fz_auf = wert
        for feld, wert, name in (("fahrzeit_zu_s", fz_zu, tr("Zufahren").capitalize()), ("fahrzeit_auf_s", fz_auf, tr("Auffahren").capitalize())):
            if wert is None:
                continue
            neu = mit_puffer(wert)
            alt = _zahl(e.get(feld))
            n = len(self._runden("zu" if feld == "fahrzeit_zu_s" else "auf"))
            laengste = tr("längste von {n} Fahrten ", n=n) if n > 1 else ""
            if alt is None or abs(alt - neu) > alt * ABWEICHUNG_FAHRZEIT:
                vorschlag(feld, neu, tr("{name}: {laengste}{wert} s {arten}, mit Puffer {neu} s.", name=name, laengste=laengste, wert=f"{wert:g}", arten=arten[feld], neu=neu))
        if not fahrstatus and fz_zu is None and fz_auf is None and zu and zu.angekommen_s is not None:
            hinweis("fahrzeit", tr("Ohne Zwischenmeldungen lässt sich die Fahrzeit nicht ablesen: bitte die Messfahrt „Nur Fahrzeiten“ mit Stoppuhr durchführen."))
        elif self._fahrzeit_obergrenze:
            hinweis("fahrzeit", tr("Der Antrieb meldet je Fahrt nur einmal: Die Fahrzeit ist eine Obergrenze. Genauer geht es mit „Nur Fahrzeiten“ und Stoppuhr."))
        # Endlagen
        for f, name in ((zu, tr("ganz zu")), (auf, tr("ganz auf"))):
            if self.stoppuhr or f is None or f.ziel is None or not f.meldungen:
                continue
            letzte = f.meldungen[-1].position
            if letzte is not None and 0 < abs(letzte - f.ziel) <= TOLERANZ:
                hinweis("endlagen", tr("Meldet {name} als {letzte} % (statt {ziel} %); das gleicht Shuttermind aus.", name=name, letzte=f"{letzte:g}", ziel=f.ziel))
            elif letzte is not None and abs(letzte - f.ziel) > TOLERANZ:
                hinweis("endlagen", tr("Hat „{name}“ nicht ganz erreicht: zuletzt {letzte} %.", name=name, letzte=f"{letzte:g}"))
        # Position
        position = None
        p = self.abschnitte.get("position")
        if not self.ha_position:
            vorschlag("position", "nein", tr("Home Assistant bietet für dieses Cover „Position setzen“ nicht an."))
        elif not self.position_testen:
            vorschlag("position", "nein", tr("Der Antrieb meldet keine Position."))
        elif p is not None and p.meldungen and p.meldungen[-1].position is not None:
            position = p.meldungen[-1].position
            soll = self.test_position
            kann = abs(position - soll) <= POSITION_TOLERANZ or 2 * TOLERANZ < position < 100 - 2 * TOLERANZ
            if kann:
                vorschlag("position", "ja", tr("Auf {soll} % geschickt, steht er auf {position} %.", soll=soll, position=f"{position:g}"))
            else:
                vorschlag("position", "nein",
                          tr("Auf {soll} % geschickt, steht er auf {position} %: der Antrieb fährt nur ganz auf oder zu.", soll=soll, position=f"{position:g}"))
            if kann and abs(position - soll) > POSITION_TOLERANZ:
                hinweis("position", tr("Auf {soll} % geschickt, steht er auf {position} % (ungenau).", soll=soll, position=f"{position:g}"))
        elif p is not None:
            hinweis("position", tr("Nach dem Befehl „Position setzen“ kam keine Position zurück; „Position anfahrbar“ bitte selbst einstellen."))
        # Stopp
        if not self.stopp_testen:
            vorschlag("stopp", "nein", tr("Home Assistant bietet für dieses Cover „Stopp“ nicht an."))
        elif self.stopp_ergebnis is True:
            vorschlag("stopp", "ja", tr("Beim Zufahren angehalten, ist er zwischen den Endlagen stehen geblieben."))
        elif self.stopp_ergebnis is False:
            vorschlag("stopp", "nein", tr("Beim Zufahren angehalten, ist er trotzdem bis ganz zu weitergefahren."))
        elif "stopp" in self.abschnitte:
            hinweis("stopp", tr("Der Stopp ließ sich nicht prüfen: {stopp_grund_or_unklar}. „Stopp möglich“ bitte selbst einstellen oder den Test wiederholen.", stopp_grund_or_unklar=self._stopp_grund or tr('unklar')))
        # Handbedienung
        if self.spruenge:
            vorschlag("handbedienung", "befehle",
                      tr("Der Antrieb hat {len}-mal ohne Befehl etwas gemeldet; als Handbedienung gelten deshalb besser nur Befehle in Home Assistant.", len=len(self.spruenge)))
        elif self.keine_bedienung:
            vorschlag("handbedienung", "befehle",
                      tr("Am Rollladen gibt es keine eigene Bedienung: Bewegungen ohne Befehl aus Home Assistant können nur falsche Meldungen sein. Wandschalter und Karten in Home Assistant zählen weiter als Handbedienung."))
        elif self.hand_ergebnis is True:
            vorschlag("handbedienung", "rueckmeldung", tr("Die Bedienung von Hand wurde gemeldet."))
        elif self.hand_ergebnis is False:
            vorschlag("handbedienung", "befehle",
                      tr("Die Bedienung von Hand wurde nicht gemeldet; Shuttermind erkennt sie nur an Befehlen in Home Assistant."))
        elif e.get("handbedienung") is None and self.umfang == "komplett":
            hinweis("hand", tr("Die Handbedienung wurde nicht getestet: „Wie wird dieser Rollladen bedient?“ bitte selbst einstellen oder den Test mit „von Hand fahren“ bzw. „keine Bedienung am Rollladen“ wiederholen."))
        return {
            "fahrstatus": fahrstatus,
            "meldeabstand_s": abstand,
            "fahrzeit_zu_s": fz_zu,
            "fahrzeit_auf_s": fz_auf,
            "endlage_zu": zu.meldungen[-1].position if zu and zu.meldungen else None,
            "endlage_auf": auf.meldungen[-1].position if auf and auf.meldungen else None,
            "position": position,
            "stopp": self.stopp_ergebnis,
            "hand_gemeldet": self.hand_ergebnis,
            "spruenge": len(self.spruenge),
            "umfang": self.umfang, "stoppuhr": self.stoppuhr,
            "messwerte": self._messwerte(),
            "vorschlaege": vorschlaege,
            "hinweise": hinweise,
        }

    def _messwerte(self) -> dict[str, list[float]]:
        """Zeiten bis zur Ankunft je Durchlauf (für die Anzeige)."""
        return {art: [f.angekommen_s for f in self._runden(art) if f.angekommen_s is not None] for art in ("zu", "auf")}

    # --- Anzeige ----------------------------------------------------------------------------------

    @property
    def text(self) -> str:
        if self.status == "fertig" and self.ergebnis is not None:
            n = len(self.ergebnis["vorschlaege"])
            if not n:
                return tr("Fertig: Die Einstellungen passen.")
            return tr("Fertig: 1 Vorschlag.") if n == 1 else tr("Fertig: {n} Vorschläge.", n=n)
        if self.status in ("fehler", "abgebrochen"):
            return self.meldung
        if self.phase == "position":
            return tr("Der Rollladen fährt auf {test_position} %.", test_position=self.test_position)
        art, n = _art(self.phase), _durchlauf(self.phase)
        if art == "pause":
            return tr("Pause, damit der Motor nicht überhitzt; danach Durchlauf {n} von {durchlaeufe}.", n=n, durchlaeufe=self.durchlaeufe)
        text = tr(_TEXT.get(art, ""))
        if art in ("zu", "auf") and self.durchlaeufe > 1 and self.umfang in ("komplett", "fahrzeit"):
            text = tr("Durchlauf {n} von {durchlaeufe}: {text}", n=n, durchlaeufe=self.durchlaeufe, text=text)
        if self.wartet_auf_ankunft:
            text = text.rstrip(".") + tr(" – „Angekommen“ drücken, sobald er steht.")
        return text

    def _phase_dauer(self) -> float | None:
        """Feste Dauer der laufenden Phase (für den Countdown in der Anzeige), sonst None."""
        if self.phase == "beobachten":
            return self.beobachten_s
        if _art(self.phase) == "pause":
            return self.pause_s
        if self.phase in ("fremd_hin", "fremd_zurueck"):
            return self.fremd_s
        return None

    def anzeige(self) -> dict[str, Any]:
        laeuft = self.laeuft and self._t0 is not None
        return {
            "status": self.status, "phase": self.phase, "text": self.text,
            "phase_seit": self._t0.isoformat() if laeuft else None,
            "phase_dauer_s": self._phase_dauer() if laeuft else None,
            "erledigt": [n for n in self.abschnitte if n != self.phase] if self.laeuft else [],
            "wartet_auf_hand": self.wartet_auf_hand, "wartet_auf_ankunft": self.wartet_auf_ankunft, "fremd": self.fremd,
            "umfang": self.umfang, "stoppuhr": self.stoppuhr, "durchlaeufe": self.durchlaeufe,
            "messwerte": self._messwerte(),
            "schritte": [*([self.phase] if self.phase else []), *self._plan] if self.laeuft else [],
            "ergebnis": self.ergebnis, "spruenge": list(self.spruenge),
            "verlauf": {n: [asdict(m) for m in a.meldungen] for n, a in self.abschnitte.items()},
        }
