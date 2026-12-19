"""Koordinator: verbindet Home Assistant mit der Fachlogik fuer EINEN Rollladen.

Ablauf: Aenderung eines beobachteten Entities (oder 5-Minuten-Takt) -> Neuberechnung
(gebuendelt) -> Arbiter -> Fahrplan -> Cover-Dienst (ausser im Probebetrieb).
"""
from __future__ import annotations

import asyncio
import logging
import math
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import CALLBACK_TYPE, CoreState, Event, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import warnquellen
from .const import (
    BUENDELUNG_S,
    DOMAIN,
    PROTOKOLL_MAX,
    SIGNAL_PLAUSIBEL,
    STORE_VERSION,
    TAKT_MINUTEN,
    TEST_DAUER_MIN,
    UMBENANNT,
)
from .logic import warnungen
from .logic.alarm import AlarmEingang, aktiver_alarm
from .logic.antriebstest import (
    STANDARD_DURCHLAEUFE_FAHRZEIT,
    STANDARD_PAUSE_S,
    UMFAENGE,
    Antriebstest,
)
from .logic.arbiter import (
    AlarmWirkung,
    ArbiterEingang,
    Entscheidung,
    ModusMeldung,
    Sperre,
    blockierende_sperren,
    entscheide,
)
from .logic.ausgabe import Fahrbefehl, Fahrplan, antriebs_ziel, plane_fahrbefehl
from .logic.begrenzer import BegrenzerEinstellungen
from .logic.bezeichner import EREIGNISSE, ereignisdaten
from .logic.fahrschaetzung import Fahrt, schaetze
from .logic.fenster import GESCHLOSSEN, FensterTracker
from .logic.geometrie import pruefe_sonne
from .logic.gruppen import mit_gruppenregeln, sicheres_ziel
from .logic.helligkeitszeit import HALTEN_STANDARD_MIN, HelligkeitsZustand, beobachte
from .logic.hitzeschutz import (
    HitzeEingaben,
    HitzeErgebnis,
    HitzeschutzEinstellungen,
    HitzeZustand,
    bewerte,
)
from .logic.jahreszeit import bestimme_jahreszeit
from .logic.kondition import GruppenTracker, ausgefallene
from .logic.lamellen import TOLERANZ as LAMELLEN_TOLERANZ
from .logic.lamellen import lamellen_fertig, lamellen_ziel
from .logic.manuell import (
    AUFHEBEN_AKTIONEN,
    ENDE_ARTEN,
    ManuellEinstellungen,
    berechne_pause_ende,
    neue_fahrt,
    zerlege_aktion,
)
from .logic.markise import jalousie_text, markise_text
from .logic.mittelwert import zeitgewichteter_mittelwert
from .logic.modell import Rollladen
from .logic.motorschutz import (
    STANDARD_FAHRZEIT_S,
    fahrdauer_s,
    gesperrt_bis,
    im_fenster,
)
from .logic.schlummer import (
    SchlummerEinstellungen,
    SchlummerZustand,
    ausloeser_gueltig,
    ende_zeitpunkt,
    letzter_ausloeser,
    naechster_ausloeser,
)
from .logic.sicherung import finde_entitaeten
from .logic.sonderzeitraum import (
    SonderzeitraumEinstellungen,
    ist_im_zeitraum,
    werte_sonderzeitraum_aus,
)
from .logic.sonne import ereignis_zeiten, sonnenstand
from .logic.sprache import ereignis_wort, tr
from .logic.spruenge import Sprungwaechter, aufbewahren, im_zeitraum
from .logic.stopp_probe import plane_probe, urteil_stopp
from .logic.symbole import SYMBOLE
from .logic.tagesart import tagesart
from .logic.wetterschutz import NAMEN as WETTER_NAMEN
from .logic.wetterschutz import WetterEingaben, WetterschutzEinstellungen, WetterZustand
from .logic.wetterschutz import bewerte as bewerte_wetter
from .logic.zeit import ZeitEinstellungen, werte_zeit_aus, zeitpunkte_des_tages
from .logic.zeitpunkt import loese_zeitpunkt
from .logic.zentralwerte import hitze_mit_zentrale, wetter_mit_zentrale
from .zentrale import Zentrale

_LOGGER = logging.getLogger(__name__)
SCHAETZ_TAKT = timedelta(seconds=2)  # geschaetzte Position (jede Meldung landet im Verlauf)

LAMELLEN_FAEHIG = 128  # CoverEntityFeature.SET_TILT_POSITION
NACHLAUF_EIGENE_FAHRT_S = 15  # so lange gehoert Nachlauf nach „Ziel erreicht“ noch zur eigenen Fahrt


def _hat_sich_bewegt(alt, neu) -> bool:
    """Zwei gültige Zustände des Covers, zwischen denen es sich bewegt hat (Position oder offen/zu)."""
    if alt is None or neu is None or "unavailable" in (alt.state, neu.state) or "unknown" in (alt.state, neu.state):
        return False
    if neu.state in ("opening", "closing") or alt.state in ("opening", "closing"):
        return True
    pos_alt, pos_neu = alt.attributes.get("current_position"), neu.attributes.get("current_position")
    if isinstance(pos_alt, (int, float)) and isinstance(pos_neu, (int, float)):
        return abs(pos_neu - pos_alt) >= 1
    return alt.state != neu.state
COVER_DIENSTE = ("open_cover", "close_cover", "set_cover_position", "stop_cover", "toggle")
# Lamellen von Hand (nur Jalousie); kein Fahrbefehl für die Höhe
LAMELLEN_DIENSTE = ("set_cover_tilt_position", "open_cover_tilt", "close_cover_tilt", "stop_cover_tilt", "toggle_cover_tilt")
NACHFAHRTEN_MAX = 3  # Markise bei Unwetter: so oft wird erneut eingefahren, wenn sie nicht ankommt (z. B. blockiert)
NEUSTART_KORREKTUR_VERSUCHE = 10  # so oft wird nach dem Neustart auf ein nicht verfügbares Cover gewartet
NEUSTART_KORREKTUR_WARTEN_S = 30
SET_POSITION = 4  # CoverEntityFeature.SET_POSITION
STOP = 8  # CoverEntityFeature.STOP
BLOCKADEN_MAX = 50  # so viele Blockaden bleiben gespeichert (Panel zeigt die neuesten)


class RollladenKoordinator:
    """Steuert einen Rollladen (ein Unter-Eintrag der Zentrale)."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, subentry: ConfigSubentry, zentrale: Zentrale
    ) -> None:
        self.hass = hass
        self.zentrale = zentrale
        self.entry = entry
        self.subentry = subentry
        self.rollladen = Rollladen.aus_dict(mit_gruppenregeln(dict(subentry.data), zentrale.gruppen, subentry.subentry_id))
        self.tracker = FensterTracker(
            kontakte=self.rollladen.kontakte,
            zustaende=self.rollladen.fensterzustaende,
            offen_s=self.rollladen.fenster_entprellung_offen_s,
            zu_s=self.rollladen.fenster_entprellung_zu_s,
        )
        self.automatik_an = True
        self.testbetrieb = self.rollladen.testbetrieb
        self.entscheidung: Entscheidung | None = None
        self.fahrplan: Fahrplan | None = None
        self.sperre_blockiert: str | None = None  # Text, wenn gerade eine Fahrt wegen einer Sperre ausfällt
        self.sperre_art: str | None = None  # "motorschutz": daran erkennt die Karte den Grund, nicht am Wortlaut
        self.letztes_ziel: int | None = None
        # Jalousie: zuletzt gestellt als (Höhe, Lamellen) - nicht noch einmal senden, sonst gegen die Hand
        self._lamellen_gestellt: list[int] | None = None
        self._lamellen_pruefung: tuple[datetime, int] | None = None  # (wann nachsehen, wie oft wiederholt)
        self.lamellen_hinweis: str | None = None
        self.letzter_befehl: datetime | None = None
        self._korrektur_offen = False  # Positionskorrektur nach Neustart steht noch aus
        self._alarm_id: str | None = None  # gerade geltender Alarm (Kennung)
        self._alarm_frisch = False  # der Alarm hat noch keinen Fahrbefehl ausgelöst (dann ohne Drosselung)
        self._korrektur_versuche = 0
        self._nachfahrten = 0  # erneute Einfahr-Versuche der Markise bei Unwetter
        self.gestartet_um: datetime | None = None
        # bis dahin wird nicht gefahren: nur beim Start von Home Assistant gesetzt, nicht beim Neuladen
        self._fahrt_frei_ab: datetime | None = None
        self.modus_an: dict[str, bool] = {m.id: m.start_an for m in self.rollladen.modi if m.aktiv}
        self.naechste_aenderung: datetime | None = None
        self.naechste_aenderung_text: str = ""
        # nur Anzeige: die geplante Fahrt, die eine Pause der Art „nächste Fahrt“ beenden würde
        self.geplante_fahrt: tuple[datetime, str] | None = None
        self._geplante_fahrt_stand: tuple[Any, datetime] | None = None
        self._geplante_fahrt_wert: tuple[datetime, str, int] | None = None
        self.jahreszeit = None  # Sommer/Winter mit Grund; None ohne Zeit- oder Schlummermodus
        self.temp7: float | None = None
        self._ereignis_cache: dict[date, dict[str, datetime | None]] = {}
        self.konditionen: dict[str, GruppenTracker] = {}
        for m in self.rollladen.modi:
            if m.aktiv and m.typ in ("zeit", "begrenzer"):
                try:
                    if m.typ == "zeit":
                        bedingung = ZeitEinstellungen.aus_dict(m.einstellungen).alternative_bedingung
                    else:
                        bedingung = BegrenzerEinstellungen.aus_dict(m.einstellungen).bedingung
                except (AttributeError, KeyError, TypeError, ValueError):
                    bedingung = None
                if bedingung is not None:
                    self.konditionen[m.id] = GruppenTracker(bedingung)
        # Schlummermodus: Latch, verbrauchter Ausloeser und Protokoll je Schlummermodus (persistent)
        self.schlummer: dict[str, SchlummerZustand] = {
            m.id: SchlummerZustand() for m in self.rollladen.modi if m.aktiv and m.typ == "schlummer"
        }
        self._schlummer_kandidat: dict[str, tuple[datetime, int]] = {}
        # Hitzeschutz: Zustand (Timer, zugefahren, Protokoll) je Hitzeschutz-Modus (persistent)
        self.hitze: dict[str, HitzeZustand] = {
            m.id: HitzeZustand() for m in self.rollladen.modi if m.aktiv and m.typ == "hitzeschutz"
        }
        self.hitze_info: dict[str, tuple[HitzeEingaben, HitzeErgebnis]] = {}
        self.hitze_ausgesetzt_bis: datetime | None = None  # „für heute aussetzen“ (persistent)
        self._wetter_grund: dict[str, str] = {}
        self.wetter: dict[str, WetterZustand] = {
            m.id: WetterZustand() for m in self.rollladen.modi if m.aktiv and m.typ == "wetterschutz"
        }
        self.sonder_im_zeitraum: dict[str, bool] = {}  # Sonderzeitraum-Modus -> gilt heute?
        # Welche Grenze/Sperre gerade wirken (und beim letzten Mal wirkten): Endet einer, wird der Latch neu bewertet
        self._begrenzer_wirkt: set[str] = set()
        self._begrenzer_wirkte: set[str] = set()
        # fuer die Wandtaster: Name der Grenze/Sperre, die sie sperrt, und kleinste wirkende Hoechstposition
        self._taster_gesperrt_durch: str | None = None
        self._begrenzer_max: int | None = None
        self._taster_min: int | None = None  # Grenzen, die auch die Wandtaster einhalten
        self._druck_merk: dict[str, dict[str, Any]] = {}  # je Wandschalter: Beginn eines Drucks (Zeitmessung)
        self._taster_schloss = asyncio.Lock()  # Tastendrücke werden nacheinander ausgeführt (an, dann aus)
        self._halten_fahrt = False  # „fährt, solange an“ hat gerade eine Fahrt gestartet
        self._taster_befehle = 0  # Zähler der von Wandschaltern gesendeten Fahrbefehle (ohne Stopp)
        self._taster_max: int | None = None
        self._schutz_min: int | None = None  # Mindestposition mit Vorrang: gilt auch für Karten und Raum-Cover
        self._von_taster = False  # letzte Handbedienung kam vom Wandtaster
        self._latch_aufgehoben_um: datetime | None = None
        # Zeit-Modi pausieren nach einer Latch-Aufhebung von Hand bis zu ihrem naechsten Zeitpunkt
        self.zeit_pause_bis: dict[str, datetime] = {}
        # Pausen, die auf einen Zeitpunkt „Helligkeit“ warten: Phase beim Beginn. Sie enden erst mit einem
        # Phasenwechsel, nicht nach Uhr.
        self.zeit_pause_hell: dict[str, str] = {}
        # ... und zusaetzlich, wenn danach ein Zeitpunkt des Modus vergangen ist (auch bei gleicher Richtung,
        # z. B. das Zufahren am Abend eines truebem Tages): Zeitpunkt des letzten Ereignisses beim Beginn
        self.zeit_pause_ab: dict[str, datetime] = {}
        # Zeitpunkte „Helligkeit“: ausgeloeste Fahrten je Zeit-Modus (persistent)
        self.helligkeit: dict[str, HelligkeitsZustand] = {
            m.id: HelligkeitsZustand() for m in self.rollladen.modi if m.aktiv and m.typ == "zeit"
        }
        # Testwerkzeug: ein Modus wird TEST_DAUER_MIN Minuten festgehalten (unabhaengig von Zeiten/Bedingungen)
        self.test_modus_id: str | None = None
        self._alt_zuletzt: dict[str, bool] = {}  # letztes Ergebnis der Bedingungen (fuer die Vorschau)
        self.test_bis: datetime | None = None
        self.test_position: int | None = None
        self._store: Store = Store(hass, STORE_VERSION, f"{DOMAIN}_{subentry.subentry_id}")
        self._entfernen: list[CALLBACK_TYPE] = []
        self._geplant: CALLBACK_TYPE | None = None
        self._wiederholen: CALLBACK_TYPE | None = None
        self._wiederholen_um: datetime | None = None
        self._zuhoerer: list[Callable[[], None]] = []
        self._letzter_befehl_obj: Fahrbefehl | None = None
        self._verifikation: CALLBACK_TYPE | None = None
        # wann die offene Fahrtkontrolle fällig ist und was sie dann tut (wird gespeichert: übersteht ein Neuladen)
        self._pruefung_um: datetime | None = None
        self._pruefung_frost = False
        self._versuche = 0
        self._frost_runde = 0
        # Motorschutz: (Zeitpunkt, voraussichtliche Laufzeit) der Fahrten der letzten Stunde
        self._fahrten: list[tuple[datetime, float]] = []
        self._motor_gemeldet: datetime | None = None
        # bis dahin gehören Bewegungen zu einem schon gezählten Befehl (nicht noch einmal als Handbedienung zählen)
        self._gezaehlt_bis: datetime | None = None
        # Manueller Modus: Pause nach Handbedienung
        self.manuell_bis: datetime | None = None
        # „Pause endet“: Wahl am Geraet (ueberlebt Neustart; aendert sich die Einstellung, gilt wieder diese)
        self._pause_art: str | None = None
        self._pause_merk: dict[str, int | None] = {}  # beim Handeingriff aktive Modi (für „nächste Fahrt“)
        self._modus_stand: dict[str, int | None] = {}  # zuletzt aktive Modi mit Position
        self.manuell_grund: str = ""
        self._eigene_fahrt_bis: datetime | None = None  # bis dahin zaehlen Positionsaenderungen als eigene Fahrt
        # Das Cover hat unsere Fahrt als „faehrt“ gemeldet: bis es damit fertig ist (hoechstens bis hierhin),
        # gehoert jede Aenderung zu dieser Fahrt - auch wenn sie laenger dauert als das Zeitfenster oben
        self._eigene_fahrt_gesehen_bis: datetime | None = None
        self._eigene_um: datetime | None = None  # letzter eigener Fahrbefehl
        self._eigene_richtung: str | None = None  # „opening“/„closing“, wie das Cover unsere Fahrt meldet
        self._nachlauf_bis: datetime | None = None  # Nachmeldungen direkt nach dem Fahrtende
        self._staffel_wartet: int | None = None  # Ziel (Cover-Sicht), dessen Befehl auf das versetzte Fahren wartet
        self._staffel_gemeldet: tuple[int, datetime] | None = None  # zuletzt protokollierte Wartezeit
        self._trotzdem_senden = False  # das Cover meldete das Ziel schon vor dem Befehl: trotzdem schicken
        self._aufschub_gemeldet: datetime | None = None  # Mindestabstand: je Aufschub nur ein Protokolleintrag
        # Handbedienung: Mindestabstand (verzoegern, letzter gewinnt) und Spielschutz
        self._handbefehl_letzter: datetime | None = None
        self._handbefehl_wartet: tuple[str, dict[str, Any] | None, int | None, str] | None = None
        self._handbefehl_timer: CALLBACK_TYPE | None = None
        self.spielschutz_bis: datetime | None = None
        self._betaetigungen: list[datetime] = []
        self._sperre_ende: CALLBACK_TYPE | None = None
        # Modus auf Zeit (Dienst „set_mode_temporarily“): Modus-ID -> (Ende, Zustand davor)
        self.modus_frist: dict[str, tuple[datetime, bool]] = {}
        self._frist_timer: CALLBACK_TYPE | None = None
        self._pause_fest = False  # Ende der Pause per Dienst vorgegeben: „nächste Fahrt“ beendet sie nicht früher
        # Rollladen ohne Fahrstatus: Fahrt nach Fahrzeit simulieren (fuer Anzeige und Stopp)
        self._fahrstatus_gesehen = False
        self._bewegung_gesehen = False  # hat sich das Cover schon einmal bewegt (für den Plausibilitätshinweis)?
        self._sim_fahrt: tuple[str, datetime] | None = None
        self._sim_timer: CALLBACK_TYPE | None = None
        self._schaetzung: Fahrt | None = None  # geschätzte Position während der Fahrt (nur Anzeige)
        self._schaetz_takt: CALLBACK_TYPE | None = None
        self._fahrt_bis: datetime | None = None  # voraussichtliches Ende der letzten eigenen Fahrt
        # Fahrzeit-Messung: laufender Ablauf, sein Timer und das letzte Ergebnis (bleibt gespeichert)
        self._gestoppt = False
        self._messung_timer: CALLBACK_TYPE | None = None
        # Messfahrt: laufender Ablauf und das letzte Ergebnis (bleibt gespeichert); das andere Cover vorher
        self.antriebstest: Antriebstest | None = None
        self.antriebstest_letzter: dict[str, Any] | None = None
        self._fremd_vorher: tuple[str, str, Any, int] | None = None
        # Positionssprünge ohne Befehl (falsche Rückmeldungen): Zeitpunkte, bleiben gespeichert
        self._spruenge: list[datetime] = []
        self._sprungwaechter = Sprungwaechter()
        self._befehl_um: datetime | None = None  # letzter Befehl ans Cover (eigener oder fremder, auch Stopp)
        # Blockaden: Fahrten, die ihr Ziel nicht erreicht haben, mit Außentemperatur (bleiben gespeichert)
        self._blockaden: list[dict[str, Any]] = []
        self._stopp_probe: dict[str, Any] | None = None  # laufende Probe-Fahrt nach einem Stopp vor dem Ziel
        self._probe_fuer: Fahrbefehl | None = None  # für diesen Befehl lief die Probe schon (nur einmal je Befehl)
        # Protokoll: die letzten Ereignisse dieses Rollladens (Panel, Reiter „Testen“; bleibt gespeichert)
        self.protokoll: deque[dict[str, str]] = deque(maxlen=PROTOKOLL_MAX)
        self.protokoll_anzahl = 0

    # --- Lebenszyklus -----------------------------------------------------------

    async def async_start(self) -> None:
        gespeichert = await self._store.async_load() or {}
        alt = gespeichert.get("cover", self.rollladen.cover.entity_id)
        if self.hass.data.get(UMBENANNT, {}).get(alt) == self.rollladen.cover.entity_id:
            alt = self.rollladen.cover.entity_id  # nur umbenannt: derselbe Antrieb
        if alt != self.rollladen.cover.entity_id:
            # anderer Antrieb als beim Speichern: was am alten gemessen oder gefahren wurde, gilt hier nicht
            for schluessel in ("letztes_ziel", "letzter_befehl", "fahrstatus_gesehen", "bewegung_gesehen", "kontrolle", "fahrten",
                               "eigene", "spruenge", "antriebstest", "blockaden", "lamellen"):
                gespeichert.pop(schluessel, None)
        self.automatik_an = gespeichert.get("automatik_an", True)
        self.testbetrieb = gespeichert.get("testbetrieb", self.rollladen.testbetrieb)
        self.tracker.lade(gespeichert.get("fenster", {}))
        for modus_id, an in gespeichert.get("modus_an", {}).items():
            if modus_id in self.modus_an:
                self.modus_an[modus_id] = bool(an)
        self._lade_fristen(gespeichert.get("modus_frist"))
        self.letztes_ziel = gespeichert.get("letztes_ziel")
        self._lamellen_gestellt = gespeichert.get("lamellen")
        self._von_taster = bool(gespeichert.get("von_taster", False))
        # nur nach einem Start von Home Assistant: Neuladen (z. B. Speichern) fährt nicht gegen die Hand zurück
        self._korrektur_offen = self.letztes_ziel is not None and self.hass.state is not CoreState.running
        self._korrektur_versuche = 0
        self._fahrstatus_gesehen = bool(gespeichert.get("fahrstatus_gesehen", False))
        self._bewegung_gesehen = bool(gespeichert.get("bewegung_gesehen", False))
        self.antriebstest_letzter = gespeichert.get("antriebstest")
        self._sprungwaechter = Sprungwaechter(self.zentrale.sprung_schwelle, self.zentrale.sprung_rueckkehr_s)
        try:
            self._spruenge = [datetime.fromisoformat(z) for z in gespeichert.get("spruenge", [])]
        except (TypeError, ValueError):
            self._spruenge = []
        blockaden = gespeichert.get("blockaden")
        self._blockaden = [
            b for b in blockaden
            # früher in Sicht des Antriebs gespeichert: bei invertierten Antrieben stünden sie falsch herum
            if isinstance(b, dict) and (b.get("anzeige") or not self.rollladen.cover.invertiert)
        ][-BLOCKADEN_MAX:] if isinstance(blockaden, list) else []
        self._lade_eigene_fahrt(gespeichert.get("eigene"))
        self._lade_kontrolle(gespeichert.get("kontrolle"))
        try:
            self._fahrten = [(datetime.fromisoformat(um), float(dauer)) for um, dauer in gespeichert.get("fahrten", [])]
        except (TypeError, ValueError):
            self._fahrten = []
        for eintrag in gespeichert.get("protokoll", []):
            if isinstance(eintrag, dict) and "zeit" in eintrag and "text" in eintrag:
                self.protokoll.append(eintrag)
        if gespeichert.get("test_bis") and gespeichert.get("test_modus") in {m.id for m in self.rollladen.modi if m.aktiv}:
            bis = datetime.fromisoformat(gespeichert["test_bis"])
            if bis > dt_util.utcnow():
                self.test_modus_id, self.test_bis = gespeichert["test_modus"], bis
                self.test_position = gespeichert.get("test_position")
        hell = gespeichert.get("zeit_pause_hell")
        zeit_modi = {m.id for m in self.rollladen.modi if m.aktiv and m.typ == "zeit"}
        self.zeit_pause_hell = (
            {k: v for k, v in hell.items() if k in zeit_modi and isinstance(v, str)} if isinstance(hell, dict) else {}
        )
        self._begrenzer_wirkte = set(gespeichert.get("begrenzer_wirkte") or [])
        ab = gespeichert.get("zeit_pause_ab")
        for modus_id, wert in (ab.items() if isinstance(ab, dict) else ()):
            try:
                if modus_id in self.zeit_pause_hell:
                    self.zeit_pause_ab[modus_id] = datetime.fromisoformat(wert)
            except (TypeError, ValueError):
                continue
        for modus_id, bis in gespeichert.get("zeit_pause", {}).items():
            gueltig = datetime.fromisoformat(bis)
            if gueltig > dt_util.utcnow() or modus_id in self.zeit_pause_hell:
                self.zeit_pause_bis[modus_id] = gueltig
        if gespeichert.get("hitze_ausgesetzt_bis"):
            self.hitze_ausgesetzt_bis = datetime.fromisoformat(gespeichert["hitze_ausgesetzt_bis"])
        for modus_id, daten in gespeichert.get("helligkeit", {}).items():
            if modus_id in self.helligkeit:
                self.helligkeit[modus_id] = HelligkeitsZustand.aus_dict(daten)
        for modus_id, daten in gespeichert.get("hitze", {}).items():
            if modus_id in self.hitze:
                self.hitze[modus_id] = HitzeZustand.aus_dict(daten)
        for modus_id, daten in gespeichert.get("wetter", {}).items():
            if modus_id in self.wetter:
                self.wetter[modus_id] = WetterZustand.aus_dict(daten)
                if self.rollladen.wetter_ziel() is not None:  # eine Ausfall-Frist von vor dem Neustart gilt nicht weiter
                    for zustand in self.wetter[modus_id].ausloeser.values():
                        zustand.ueber_seit = None
        for modus_id, daten in gespeichert.get("schlummer", {}).items():
            if modus_id in self.schlummer:
                self.schlummer[modus_id] = SchlummerZustand.aus_dict(daten)
        if gespeichert.get("spielschutz_bis"):
            bis = datetime.fromisoformat(gespeichert["spielschutz_bis"])
            if bis > dt_util.utcnow():
                self.spielschutz_bis = bis
                self._plane_sperre_ende(bis)
        einst_manuell = self._manuell_einstellungen()
        if einst_manuell is not None and gespeichert.get("pause_art_basis") == einst_manuell.ende_art:
            self._pause_art = gespeichert.get("pause_art")
        self._pause_merk = dict(gespeichert.get("pause_merk") or {})
        self._modus_stand = dict(gespeichert.get("modus_stand") or {})
        if gespeichert.get("manuell_bis"):
            bis = datetime.fromisoformat(gespeichert["manuell_bis"])
            if bis > dt_util.utcnow():
                self.manuell_bis = bis
                self.manuell_grund = gespeichert.get("manuell_grund", "")
                self._pause_fest = bool(gespeichert.get("pause_fest", False))
        if gespeichert.get("letzter_befehl"):
            self.letzter_befehl = datetime.fromisoformat(gespeichert["letzter_befehl"])
        self.gestartet_um = dt_util.utcnow()
        if self.hass.state is not CoreState.running and self.rollladen.start_wartezeit_s > 0:
            self._fahrt_frei_ab = self.gestartet_um + timedelta(seconds=self.rollladen.start_wartezeit_s)
            self._protokoll(tr("Home Assistant startet: Automatik und Wandschalter reagieren ab %s"),
                            self._uhrzeit(self._fahrt_frei_ab))

        entitaeten = [self.rollladen.cover.entity_id] + [k.entity_id for k in self.rollladen.kontakte]
        einst = self._manuell_einstellungen()
        if einst is not None:
            entitaeten += [e for w in einst.wandschalter for _r, e in w.entitaeten()]
        entitaeten += self._helligkeits_entitaeten()
        for m in self._hitze_modi():
            entitaeten += self._hitze_entitaeten(self._hitze_einstellungen(m))
        for m in self._wetter_modi():
            entitaeten += self._wetter_entitaeten(self._wetter_einstellungen(m))
        if self.rollladen.sperr_entity:
            entitaeten.append(self.rollladen.sperr_entity)
        entitaeten += [a.entity_id for a in self._alarme() if a.betrifft(self.subentry.subentry_id)]
        for gruppe in self.konditionen.values():
            entitaeten += gruppe.gruppe.entity_ids()
        for modus_id, daten in gespeichert.get("konditionen", {}).items():
            if modus_id in self.konditionen:
                self.konditionen[modus_id].lade(daten)
        self._entfernen.append(
            async_track_state_change_event(self.hass, entitaeten, self._bei_aenderung)
        )
        self._entfernen.append(self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._bei_dienstaufruf))
        self._entfernen.append(
            async_track_time_interval(
                self.hass, self._bei_takt, timedelta(minutes=TAKT_MINUTEN)
            )
        )
        self._entfernen.append(
            async_track_time_interval(self.hass, self._bei_temp_takt, timedelta(hours=1))
        )
        self.hass.async_create_task(self.async_aktualisiere_temp7())
        self._melde_entitaeten()  # Schalter zeigen sofort den geladenen Stand, nicht erst nach der ersten Rechnung
        self.anfordern()

    async def async_stop(self) -> None:
        if self.antriebstest_laeuft:
            # Neustart oder Neuladen (z. B. Speichern): Rollladen anhalten, das andere Cover zurückfahren, vermerken
            self._protokoll(tr("Messfahrt abgebrochen: Shuttermind wird beendet oder neu geladen"))
            try:
                await self._test_ausfuehren(self.antriebstest.abbrechen(
                    tr("Abgebrochen: Home Assistant wurde neu gestartet oder Shuttermind neu geladen.")))
            except Exception as err:  # noqa: BLE001 - das Beenden darf daran nicht scheitern
                _LOGGER.warning("Messfahrt ließ sich beim Beenden nicht sauber abbrechen: %s", err)
        self._gestoppt = True  # ein schon angelaufener Timer darf nicht mehr rechnen oder neue Timer anlegen
        for entfernen in self._entfernen:
            entfernen()
        self._entfernen.clear()
        for handle in (
            self._geplant, self._wiederholen, self._verifikation, self._handbefehl_timer, self._sperre_ende,
            self._sim_timer, self._messung_timer, self._schaetz_takt, self._frist_timer,
        ):
            if handle:
                handle()
        self._geplant = self._wiederholen = self._verifikation = self._frist_timer = None
        self._handbefehl_timer = self._sperre_ende = self._sim_timer = self._messung_timer = self._schaetz_takt = None
        await self._speichern()

    # --- Zuhoerer (Entitaeten) -------------------------------------------------

    @callback
    def registriere_zuhoerer(self, zuhoerer: Callable[[], None]) -> Callable[[], None]:
        self._zuhoerer.append(zuhoerer)

        def entfernen() -> None:
            if zuhoerer in self._zuhoerer:
                self._zuhoerer.remove(zuhoerer)

        return entfernen

    # --- Bedienung durch Entitaeten -------------------------------------------

    async def async_setze_automatik(self, an: bool) -> None:
        if an != self.automatik_an and self.manuell_bis is not None:
            einst = self._manuell_einstellungen()
            if einst is not None and einst.ende_bei_automatik:
                self._beende_pause(tr("Automatik-Schalter betätigt"))
        self.automatik_an = an
        await self._speichern()
        self.anfordern()

    async def async_setze_modus(self, modus_id: str, an: bool, frist_behalten: bool = False) -> None:
        if modus_id in self.modus_an:
            if not frist_behalten and self.modus_frist.pop(modus_id, None) is not None:
                self._protokoll(tr("Modus „%s“: Frist entfällt (von Hand geschaltet)"), self._modus_name(modus_id))
                self._plane_frist()
            self.modus_an[modus_id] = an
            modus = self._manuell_modus()
            if not an and modus is not None and modus.id == modus_id:
                self._gib_automatik_frei()
                self._beende_pause(tr("Modus ausgeschaltet"))
            if not an and modus_id in self.schlummer:
                self._schlummer_aufheben_einzeln(modus_id, tr("Schlummermodus-Schalter aus"))
            if not an and modus_id in self.hitze:
                self.hitze[modus_id].vergiss_alles(dt_util.utcnow(), tr("Hitzeschutz-Schalter aus"))
            if not an and modus_id in self.wetter:
                self.wetter[modus_id].vergiss_alles()
            if not an:
                self._beende_zeit_pause(modus_id)
            await self._speichern()
            self.anfordern()

    async def async_setze_testbetrieb(self, an: bool) -> None:
        if not an and self.testbetrieb and (offen := self.rollladen.fahrverhalten_offen()):
            raise ServiceValidationError(
                tr("Der Probebetrieb bleibt an, solange die Antriebswerte offen sind ({join}). Bitte im Panel unter „Testen“ die Messfahrt durchführen und die Vorschläge übernehmen.", join=', '.join(offen))
            )
        self.testbetrieb = an
        await self._speichern()
        self.anfordern()
        async_dispatcher_send(self.hass, SIGNAL_PLAUSIBEL)

    # --- Ausloeser -------------------------------------------------------------

    @callback
    def _bei_aenderung(self, ereignis: Event) -> None:
        entity_id = ereignis.data.get("entity_id")
        if entity_id == self.rollladen.cover.entity_id:
            neu = ereignis.data.get("new_state")
            alt = ereignis.data.get("old_state")
            vorher = self.meldet_fahrstatus
            if neu is not None and neu.state in ("opening", "closing"):
                self._fahrstatus_gesehen = True  # das Cover meldet Fahrten selbst
            if not self._bewegung_gesehen and _hat_sich_bewegt(alt, neu):
                self._bewegung_gesehen = True
            if self.meldet_fahrstatus != vorher:
                async_dispatcher_send(self.hass, SIGNAL_PLAUSIBEL)
            self._protokolliere_cover(alt, neu)
            if self.antriebstest_laeuft:
                if alt is not None and neu is not None and self.antriebstest.phase in ("hand", "ausrollen"):
                    # die Fahrt von Hand ist echt: auch im Test für den Motorschutz zählen
                    self._zaehle_bewegung_ohne_befehl(alt, neu, dt_util.utcnow(), fenster=False)
                if neu is not None:
                    aktionen = self.antriebstest.cover(dt_util.utcnow(), neu.state, neu.attributes.get("current_position"))
                    if aktionen:
                        self.hass.async_create_task(self._test_ausfuehren(aktionen))
            else:
                self._beobachte_spruenge(alt, neu)
                self._pruefe_handbedienung(alt, neu)
        else:
            self._pruefe_wandschalter(entity_id, ereignis.data.get("old_state"), ereignis.data.get("new_state"))
        self.anfordern()

    def anzeige(self, wert: Any, hitze: bool = False) -> Any:
        """Texte, die der Nutzer sieht: bei einer Markise „ein-/ausfahren“. Listen werden mit umgestellt."""
        if self.rollladen.behangtyp not in ("markise", "jalousie"):
            return wert
        if isinstance(wert, list):
            return [self.anzeige(w, hitze) for w in wert]
        if isinstance(wert, dict):
            # „ereignis“ ist ein Wert, auf den man reagiert, keine Beschriftung
            return {k: v if k == "ereignis" else self.anzeige(v, hitze) for k, v in wert.items()}
        if not isinstance(wert, str):
            return wert
        namen = [self.rollladen.name, self.rollladen.anzeigename, *(m.name for m in self.rollladen.modi)]
        namen = [*namen, *(a.name for a in self._alarme()), *(a.anzeigename for a in self._alarme())]
        if self.rollladen.behangtyp == "jalousie":
            return jalousie_text(wert, namen)
        return markise_text(wert, namen, hitze)

    def _melde(self, anlass: str, text: str) -> None:
        self.zentrale.benachrichtiger.melde(anlass, self.rollladen.name, self.anzeige(text))

    def protokolliere(self, text: str) -> None:
        """Eintrag von außen (z. B. Reparaturen: Entität umbenannt)."""
        self._protokoll("%s", text)
        self._benachrichtige()

    def _protokoll(self, text: str, *args: Any, stufe: int = logging.INFO) -> None:
        """Schreibt ins Home-Assistant-Log und ins Protokoll dieses Rollladens (Panel)."""
        if args:
            text = text % args
        text = self.anzeige(text)
        _LOGGER.log(stufe, "%s: %s", self.rollladen.name, text)
        eintrag = {"zeit": dt_util.utcnow().isoformat(timespec="seconds"), "text": text, "stufe": logging.getLevelName(stufe).lower()}
        self.protokoll.append(eintrag)
        self.zentrale.protokollbuch.merke(self.subentry.subentry_id, self.rollladen.name, eintrag)
        self.protokoll_anzahl += 1
        self._melde_entitaeten()

    def _uhrzeit(self, zeitpunkt: datetime) -> str:
        return f"{zeitpunkt.astimezone(self._zeitzone()):%H:%M:%S}"

    def _datum_zeit(self, zeitpunkt: datetime) -> str:
        return f"{zeitpunkt.astimezone(self._zeitzone()):%d.%m. %H:%M}"

    def _protokolliere_cover(self, alt, neu) -> None:
        """Zustand und Position des Covers bei jedem Wechsel (Positionsmeldungen waehrend der Fahrt nicht)."""
        if alt is None or neu is None:
            return
        pos_alt, pos_neu = alt.attributes.get("current_position"), neu.attributes.get("current_position")
        if alt.state == neu.state and (neu.state in ("opening", "closing") or pos_alt == pos_neu):
            return
        self._protokoll(
            tr("Cover: %s (%s %%) -> %s (%s %%)"), alt.state, pos_alt if pos_alt is not None else "?",
            neu.state, pos_neu if pos_neu is not None else "?",
        )

    @callback
    def _bei_takt(self, _jetzt: datetime) -> None:
        self.anfordern()

    @callback
    def anfordern(self) -> None:
        """Berechnung anfordern; mehrere Anforderungen werden gebuendelt."""
        if self._geplant is not None or self._gestoppt:
            return
        self._geplant = async_call_later(self.hass, BUENDELUNG_S, self._lauf)

    async def _lauf(self, _zeit: datetime) -> None:
        self._geplant = None
        await self.async_berechne()

    # --- Manueller Modus: Handbedienung und Pause ----------------------------------------

    def _manuell_modus(self):
        """Der (erste) aktive Modus vom Typ manuell oder ``None``."""
        return next((m for m in self.rollladen.modi if m.aktiv and m.typ == "manuell"), None)

    @property
    def hat_manuell(self) -> bool:
        return self._manuell_modus() is not None

    def _manuell_einstellungen(self) -> ManuellEinstellungen | None:
        modus = self._manuell_modus()
        if modus is None:
            return None
        try:
            return ManuellEinstellungen.aus_dict(modus.einstellungen)
        except (AttributeError, KeyError, TypeError, ValueError):
            return ManuellEinstellungen()

    def _meldeverzoegerung_s(self) -> float:
        """Wie viel später die Rückmeldung des Antriebs kommt (eingestellt, sonst 0)."""
        try:
            return max(0.0, float(self.rollladen.cover.meldeverzoegerung_s or 0))
        except (TypeError, ValueError):
            return 0.0

    def _fahrzeit_s(self, ziel: int | None = None) -> float:
        cover = self.rollladen.cover
        if ziel is None:
            fahrzeit = max(cover.fahrzeit_auf_s or 0, cover.fahrzeit_zu_s or 0)
        else:
            fahrzeit = (cover.fahrzeit_zu_s if ziel <= 50 else cover.fahrzeit_auf_s) or 0
        return fahrzeit or 45

    def _eigene_fahrt_dauer_s(self, ziel: int | None = None) -> float:
        """So lange gehören Meldungen des Antriebs zur eigenen Fahrt (Fahrzeit + Puffer + Meldeverzögerung)."""
        return self._fahrzeit_s(ziel) + 15 + self._meldeverzoegerung_s()

    def _markiere_eigene_fahrt(self, ziel: int | None = None) -> None:
        self._eigene_um, self._eigene_richtung, self._nachlauf_bis = dt_util.utcnow(), None, None
        self._fahrt_bis = dt_util.utcnow() + timedelta(seconds=self._fahrzeit_s(ziel))
        self._eigene_fahrt_bis = dt_util.utcnow() + timedelta(seconds=self._eigene_fahrt_dauer_s(ziel))

    def _passt_zum_wartenden_befehl(self, alt, neu) -> bool:
        """Meldet das Cover genau das, wohin Shuttermind es gerade schicken will (wartet nur auf das versetzte Fahren)?"""
        ziel = self._staffel_wartet
        if ziel is None or alt is None or neu is None:
            return False
        if alt.state in ("unavailable", "unknown") or neu.state in ("unavailable", "unknown"):
            return False
        pos_alt, pos_neu = alt.attributes.get("current_position"), neu.attributes.get("current_position")
        if alt.state == neu.state and pos_alt == pos_neu:
            return False
        zahl = isinstance(pos_neu, (int, float))
        if neu.state in ("opening", "closing"):
            return zahl and not self.rollladen.cover.invertiert and (neu.state == "opening") == (ziel > pos_neu)
        if zahl:
            return abs(pos_neu - ziel) <= 3
        return ziel in (0, 100) and neu.state == ("open" if ziel == 100 else "closed")

    @callback
    def _pruefe_handbedienung(self, alt, neu) -> None:
        """Erkennt Bedienung am echten Cover (Wandschalter, App, Fernbedienung)."""
        if alt is None or neu is None:
            return
        if self._passt_zum_wartenden_befehl(alt, neu):
            if not self._trotzdem_senden:
                self._protokoll(tr("Cover meldet schon das anstehende Ziel (%s %%) – keine Handbedienung, Befehl folgt"),
                                self._staffel_wartet)
            self._trotzdem_senden = True  # die Meldung kann falsch sein: der Befehl geht trotzdem raus
            return
        if self.rollladen.cover.handbedienung == "befehle":
            return  # Meldungen des Antriebs zaehlen nicht, siehe _bei_dienstaufruf
        manuell = self._manuell_modus()
        manuell_aktiv = manuell is not None and self.modus_an.get(manuell.id, True)
        fenster_bis = self._eigene_fahrt_bis
        if alt.state in ("unavailable", "unknown") or neu.state in ("unavailable", "unknown"):
            return
        jetzt = dt_util.utcnow()
        if self._in_startphase(jetzt):
            return
        pos_alt, pos_neu = alt.attributes.get("current_position"), neu.attributes.get("current_position")
        zahlen = isinstance(pos_alt, (int, float)) and isinstance(pos_neu, (int, float))
        bewegt = (neu.state in ("opening", "closing") and alt.state != neu.state) or (
            zahlen and abs(pos_neu - pos_alt) >= 1
        )
        if not bewegt and not self._hat_fahrstatus() and not zahlen:
            # Cover ohne Fahrstatus und ohne Position: nur der Wechsel offen <-> zu verraet die Bedienung
            bewegt = {alt.state, neu.state} == {"open", "closed"}
        kipp_alt, kipp_neu = alt.attributes.get("current_tilt_position"), neu.attributes.get("current_tilt_position")
        jalousie = self.rollladen.behangtyp == "jalousie"
        gekippt = (jalousie and isinstance(kipp_alt, (int, float)) and isinstance(kipp_neu, (int, float))
                   and abs(kipp_neu - kipp_alt) > LAMELLEN_TOLERANZ)
        bewegt = bewegt or gekippt
        # Ohne Änderung der Höhe nur Wenden, auch wenn der Antrieb dabei „öffnet“ meldet: hebt keinen Latch auf
        nur_lamellen = jalousie and bewegt and zahlen and abs(pos_neu - pos_alt) < 1
        unterwegs_neu = neu.state in ("opening", "closing")
        if self._nachlauf_bis is not None:
            if jetzt < self._nachlauf_bis:
                return  # manche Antriebe melden direkt nach dem Fahrtende noch einmal (andere) Werte
            self._nachlauf_bis = None
        if (
            unterwegs_neu and alt.state == neu.state == self._eigene_richtung and self._eigene_um is not None
            and jetzt - self._eigene_um < timedelta(minutes=self.zentrale.spaete_meldung_min)
        ):
            # Das Cover hat nie „steht“ gemeldet und korrigiert nur die Position: noch unsere Fahrt, auch wenn spaet
            self._eigene_fahrt_gesehen_bis = jetzt + timedelta(minutes=10)
            return
        if self._eigene_fahrt_bis is not None and jetzt < self._eigene_fahrt_bis and unterwegs_neu:
            # Das Cover meldet unsere Fahrt als laufend (manche melden die Position erst am Ende)
            self._eigene_fahrt_gesehen_bis = jetzt + timedelta(minutes=10)
            self._eigene_richtung = self._eigene_richtung or neu.state
        if self._eigene_fahrt_gesehen_bis is not None:
            if jetzt >= self._eigene_fahrt_gesehen_bis:
                self._eigene_fahrt_gesehen_bis = None
            elif unterwegs_neu:
                return  # laeuft noch
            elif alt.state in ("opening", "closing"):
                # Ende unserer Fahrt: die Position springt womoeglich erst jetzt - keine Handbedienung
                self._eigene_fahrt_gesehen_bis = None
                self._eigene_fahrt_bis = None
                self._nachlauf_bis = jetzt + timedelta(seconds=self.zentrale.nachlauf_meldung_s)
                return
        if self._eigene_fahrt_bis is not None:
            if jetzt < self._eigene_fahrt_bis:
                # Ziel erreicht und Ruhe: das Fenster der eigenen Fahrt endet frueher
                if (
                    self.letztes_ziel is not None
                    and zahlen
                    and neu.state not in ("opening", "closing")
                    and abs(pos_neu - self.letztes_ziel) <= 3
                ):
                    # Nicht sofort beenden: manche Cover melden erst die Zielposition („zu, 0 %“) und danach
                    # die eigentliche Fahrt („schliesst, 100 %“) - das gehoert noch zu unserer Fahrt
                    self._eigene_fahrt_bis = min(self._eigene_fahrt_bis, jetzt + timedelta(seconds=NACHLAUF_EIGENE_FAHRT_S))
                return
            self._eigene_fahrt_bis = None
        self._zaehle_bewegung_ohne_befehl(alt, neu, jetzt)
        if bewegt:
            self._gegen_die_hand()
            self._lamellen_pruefung = None  # auch ohne Modus „Manuell“ nicht gegen die Hand nachstellen
        if bewegt and not manuell_aktiv and not self._schlummer_latch_aktiv():
            if self._pruefung_um is not None:
                self._protokoll(tr("Bewegung ohne Befehl von Shuttermind: Fahrtkontrolle beendet"))
                self._verwerfe_fahrtkontrolle()
            return
        if bewegt:
            self._protokoll(
                tr("Handbedienung erkannt: %s (%s %%) -> %s (%s %%); letztes Ziel %s, Fenster der eigenen Fahrt %s"),
                alt.state, pos_alt, neu.state, pos_neu, self.letztes_ziel,
                tr("keins") if fenster_bis is None else tr("bis {isoformat}", isoformat=fenster_bis.isoformat(timespec='seconds')),
            )
            if neu.state in ("opening", "closing") and alt.state != neu.state:
                oeffnet = neu.state == "opening"
            elif zahlen and pos_neu != pos_alt:
                oeffnet = pos_neu > pos_alt
            else:
                oeffnet = neu.state == "open"
            if nur_lamellen:  # Lamellen verstellen hebt keinen Schlummermodus-Latch auf
                self._handbedienung("extern", oeffnet=False)
                return
            self._handbedienung("extern", oeffnet=oeffnet != bool(self.rollladen.cover.invertiert))

    def _betrifft_raum_cover(self, daten: dict[str, Any]) -> bool:
        """Trifft der Aufruf auch das Raum-Cover von Shuttermind (z. B. über Bereich oder „all“)?"""
        eintrag_id = er.async_get(self.hass).async_get_entity_id("cover", DOMAIN, f"{self.subentry.subentry_id}_raum_cover")
        return eintrag_id is not None and self._betrifft_cover(daten, eintrag_id)

    def _betrifft_cover(self, daten: dict[str, Any], entity_id: str | None = None) -> bool:
        """Zielt ein Dienstaufruf (Entitaet, Geraet, Bereich, Etage, Label) auf das Original-Cover?"""
        def liste(schluessel: str) -> set[str]:
            wert = daten.get(schluessel)
            werte = wert.split(",") if isinstance(wert, str) else list(wert or [])
            return {str(w).strip() for w in werte}

        entity_id = entity_id or self.rollladen.cover.entity_id
        entitaeten = liste("entity_id")
        if entity_id in entitaeten or "all" in entitaeten:
            return True
        eintrag = er.async_get(self.hass).async_get(entity_id)
        if eintrag is None:
            return False
        geraet = dr.async_get(self.hass).async_get(eintrag.device_id) if eintrag.device_id else None
        if eintrag.id in entitaeten or (eintrag.device_id and eintrag.device_id in liste("device_id")):
            return True
        bereich_id = eintrag.area_id or (geraet.area_id if geraet else None)
        bereich = ar.async_get(self.hass).async_get_area(bereich_id) if bereich_id else None
        if bereich is not None and (bereich.id in liste("area_id") or (bereich.floor_id and bereich.floor_id in liste("floor_id"))):
            return True
        labels = set(eintrag.labels)
        labels |= set(geraet.labels) if geraet else set()
        labels |= set(bereich.labels) if bereich else set()
        return bool(labels & liste("label_id"))

    @callback
    def _bei_dienstaufruf(self, ereignis: Event) -> None:
        """Jemand steuert das Original-Cover direkt (Dashboard, Sprache, Automation): zählt für den Motorschutz,
        bei Handbedienung „an Befehlen“ ist es zugleich die Handbedienung."""
        dienst = ereignis.data.get("service")
        lamellen = dienst in LAMELLEN_DIENSTE and self.rollladen.behangtyp == "jalousie"
        if ereignis.data.get("domain") != "cover" or not (dienst in COVER_DIENSTE or lamellen):
            return
        daten = ereignis.data.get("service_data") or {}
        if not self._betrifft_cover(daten):
            return
        # auch eigene Befehle und Stopp: Velux meldet nach einer unterbrochenen Fahrt kurz „offen 100 %“
        self._befehl_um = dt_util.utcnow()
        if self.zentrale.fahrdienst.ist_eigener(ereignis.context):
            return
        jetzt = dt_util.utcnow()
        if lamellen:  # zählt nicht für den Motorschutz und ist kein Stopp der Höhe
            if self.rollladen.cover.handbedienung == "befehle" and not self._in_startphase(jetzt) and not self.messung_laeuft:
                self._protokoll(tr("Handbedienung erkannt (Lamellen direkt ans Cover: %s)"), dienst)
                self._handbedienung("extern", oeffnet=False)
                self.anfordern()
            return
        invertiert = bool(self.rollladen.cover.invertiert)
        art = dienst
        if art == "toggle":
            zustand = self._cover_zustand()
            art = "close_cover" if zustand is not None and zustand.state in ("open", "opening") else "open_cover"
        ziel: int | None = None  # Cover-Sicht; None = Stopp
        if art == "open_cover":
            ziel = 100
        elif art == "close_cover":
            ziel = 0
        elif art == "set_cover_position":
            try:
                ziel = int(float(daten.get("position")))
            except (TypeError, ValueError):
                return
        if ziel is not None and not self._betrifft_raum_cover(daten):
            self._zaehle_fahrt(ziel)  # Motorschutz; das Raum-Cover zählt seine Befehle selbst
        if self.rollladen.cover.handbedienung != "befehle":
            return  # erkannt wird hier an den Rückmeldungen
        if self._in_startphase(jetzt):
            return
        if self.messung_laeuft:
            self.hass.async_create_task(self._messung_abbrechen(tr("direkt ans Cover"), stoppen=False))
            return
        self._protokoll(tr("Handbedienung erkannt (direkt ans Cover: %s)"), dienst)
        if ziel is not None and invertiert:
            ziel = 100 - ziel
        # der alte Befehl darf nicht gegen die Hand nachgeschickt oder wiederholt werden
        self._verwerfe_wartenden()
        self._verwerfe_fahrtkontrolle()
        self._staffel_wartet, self._trotzdem_senden = None, False
        self._von_taster = False
        self._handbedienung("extern", oeffnet=self._ist_oeffnen(ziel))
        self.anfordern()

    @callback
    def _pruefe_wandschalter(self, entity_id: str, alt, neu) -> None:
        """Betaetigung eines Wandschalters (Auf-/Zu-Entitaet): Shuttermind faehrt (Standard) oder merkt es sich nur.

        Haengt der Schalter am Antrieb, startet die Betaetigung nur die manuelle Pause; bei ausgeschaltetem Modus
        „Manuell“ zaehlt sie dann nur noch, um einen Schlummermodus-Latch aufzuheben.
        """
        modus = self._manuell_modus()
        einst = self._manuell_einstellungen()
        if modus is None or einst is None:
            return
        manuell_an = self.modus_an.get(modus.id, True)
        if alt is None or neu is None:
            return
        ereignis_art, arten = neu.attributes.get("event_type"), neu.attributes.get("event_types")
        jetzt = dt_util.utcnow().timestamp()
        treffer = None
        for w in einst.wandschalter:
            if (druck := w.druck(entity_id, alt.state, neu.state, ereignis_art, arten, jetzt,
                                 self._druck_merk.setdefault(w.id, {}))):
                treffer = (w, *druck)
                break
        if treffer is None:
            return
        if self.zentrale.anlernt_gerade():
            self._protokoll(tr("Wandschalter „%s“ ohne Wirkung: Anlernen läuft"), treffer[0].name or treffer[0].id)
            return
        wandschalter, richtung, art = treffer
        zusatz = {"wandschalter": wandschalter.name or wandschalter.id, "richtung": richtung}
        if self._in_startphase(dt_util.utcnow()):
            self._protokoll(tr("Wandschalter „%s“ ohne Wirkung: Home Assistant startet noch (bis %s)"),
                            zusatz["wandschalter"], self._uhrzeit(self._fahrt_frei_ab))
            return
        if einst.wandschalter_fahren:
            if art == "los" and (zerlege_aktion(wandschalter.aktion(richtung, "kurz")) or ("", None))[0] not in (
                "auf", "zu", "position"
            ):
                return  # nur wer mit „an“ fährt, wird beim Ausschalten angehalten
            aktion = "stopp" if art == "los" else wandschalter.aktion(richtung, art)
            typ = (wandschalter.gelernt(richtung) or {}).get("typ")
            halten = art == "kurz" and typ in ("rast", "wechsel") and wandschalter.betriebsart(richtung) == "fahren"
            self.hass.async_create_task(self._taster_aktion(zusatz, einst.nach_latch_s, aktion, art, halten))
            return
        if art == "los":  # der Schalter am Antrieb stoppt selbst
            return
        invertiert = bool(self.rollladen.cover.invertiert)
        self._zaehle_fahrt(100 if (richtung == "auf") != invertiert else 0)
        if not manuell_an and not self._schlummer_latch_aktiv():
            return
        self._aus_gruppenfahrt()
        if self.messung_laeuft:  # ohne Stopp: der Schalter bewegt den Antrieb selbst
            self.hass.async_create_task(self._messung_abbrechen(zusatz["wandschalter"], stoppen=False))
        self._handbedienung("wandschalter", zusatz, oeffnet=richtung == "auf")
        if manuell_an:
            self._zaehle_betaetigung("wandschalter")

    @staticmethod
    def _taste_name(zusatz: dict[str, Any]) -> str:
        return tr("Wandschalter „{name}“ {richtung}", name=zusatz["wandschalter"], richtung=tr("Auf") if zusatz["richtung"] == "auf" else tr("Zu"))

    def _taster_pause(self, nach_latch_s: float) -> bool:
        """Startet dieser Tastendruck die manuelle Pause? Nicht kurz nach dem Aufheben eines Schlummermodus-Latches."""
        return self._latch_aufgehoben_um is None or dt_util.utcnow() - self._latch_aufgehoben_um >= timedelta(
            seconds=nach_latch_s
        )

    async def _taster_aktion(self, zusatz: dict[str, Any], nach_latch_s: float, aktion: str, art: str,
                             halten: bool) -> None:
        """Führt die für diesen Druck gewählte Aktion aus (Einstellung je Taste)."""
        gewaehlt = zerlege_aktion(aktion) or (zusatz["richtung"], None)
        taste = f"{self._taste_name(zusatz)}{tr(' (lang)') if art == 'lang' else ''}"
        art_aktion, wert = gewaehlt
        async with self._taster_schloss:
            await self._taster_ausfuehren(zusatz, nach_latch_s, art, halten, taste, art_aktion, wert)

    async def _taster_ausfuehren(self, zusatz: dict[str, Any], nach_latch_s: float, art: str, halten: bool,
                                 taste: str, art_aktion: str, wert: int | str | None) -> None:
        if art == "los":
            erzwingen, self._halten_fahrt = self._halten_fahrt, False
            await self._taster_stopp(zusatz, taste, nach_latch_s, erzwingen=erzwingen)
            return
        if art_aktion in ("modus", "pause", *AUFHEBEN_AKTIONEN):
            if self.gesperrt_bis is not None:
                self._protokoll(tr("%s ohne Wirkung: Bedienung gesperrt (Spielschutz)"), taste)
                return
            manuell = self._manuell_modus()
            if manuell is not None and self.modus_an.get(manuell.id, True):
                self._zaehle_betaetigung("wandschalter")
        if art_aktion in ("auf", "zu"):
            gesendet, position = self._taster_befehle, self._logische_position()
            await self._taster_gedrueckt(zusatz, nach_latch_s, halten=halten, richtung=art_aktion)
            am_anschlag = position is not None and position >= 100 if art_aktion == "auf" else (
                position is not None and position <= 0
            )
            self._halten_fahrt = halten and self._taster_befehle > gesendet and not am_anschlag
        elif art_aktion == "position":
            aktuell = self._logische_position()
            richtung = "auf" if aktuell is None or int(wert) >= aktuell else "zu"
            gesendet = self._taster_befehle
            await self._taster_gedrueckt(zusatz, nach_latch_s, ziel_position=int(wert), richtung=richtung)
            self._halten_fahrt = halten and self._taster_befehle > gesendet
        elif art_aktion == "stopp":
            await self._taster_stopp(zusatz, taste, nach_latch_s)
        elif art_aktion == "modus":
            if wert not in self.modus_an:
                self._protokoll(tr("%s ohne Wirkung: Modus „%s“ gibt es nicht"), taste, wert)
                return
            an = not self.modus_an[wert]
            self._protokoll(tr("%s: Modus „%s“ %s"), taste, self._modus_name(str(wert)), tr("eingeschaltet") if an else tr("ausgeschaltet"))
            await self.async_setze_modus(str(wert), an)
        elif art_aktion == "pause":
            manuell = self._manuell_modus()
            if manuell is None or not self.modus_an.get(manuell.id, True):
                self._protokoll(tr("%s ohne Wirkung: Der Modus „Manuell“ ist aus"), taste)
                return
            self._protokoll(tr("%s: Automatik pausiert"), taste)
            self._starte_pause("wandschalter", zusatz)
            self.anfordern()
        elif art_aktion == "weiter":
            if self.manuell_bis is None:
                self._protokoll(tr("%s ohne Wirkung: Es läuft keine Pause"), taste)
                return
            self._protokoll(tr("%s: Automatik wieder frei"), taste)
            await self.async_beende_pause()
        elif art_aktion in ("schlummer_aufheben", "hitze_aussetzen", "alles_aufheben"):
            await self._taster_aufheben(taste, art_aktion)
        else:  # "nichts"
            self._protokoll(tr("%s: keine Aktion eingestellt"), taste)

    async def _taster_aufheben(self, taste: str, art_aktion: str) -> None:
        """Hebt die aktuelle Wirkung auf, ohne selbst zu fahren; die Modi bleiben eingeschaltet."""
        alles = art_aktion == "alles_aufheben"
        erledigt: list[str] = []
        # Erst die Pause: Ihr Ende gibt aufgehobene Schlummermodi frei, danach hielte der Latch wieder.
        if alles and self.manuell_bis is not None:
            await self.async_beende_pause()
            erledigt.append(tr("manuelle Pause beendet"))
        if alles or art_aktion == "schlummer_aufheben":
            aufgehoben = [self._schlummer_aufheben_einzeln(m.id, tr("Wandschalter"), verbrauchen=True) for m in self._schlummer_modi()]
            if any(aufgehoben):
                await self._speichern()
                erledigt.append(tr("Schlummermodus aufgehoben"))
        # Derselbe Druck nimmt das Aussetzen zurück – nur bei „Alles aufheben“ nicht.
        if art_aktion == "hitze_aussetzen" and self.hitze_ausgesetzt:
            await self.async_setze_hitze_aussetzen(False)
            erledigt.append(tr("Hitzeschutz wieder aktiv"))
        elif (alles or art_aktion == "hitze_aussetzen") and not self.hitze_ausgesetzt and self.hitze_aussetzbar:
            await self.async_setze_hitze_aussetzen(True)
            erledigt.append(tr("Hitzeschutz für heute ausgesetzt"))
        if erledigt:
            self._protokoll("%s: %s", taste, ", ".join(erledigt))
        else:
            self._protokoll(tr("%s ohne Wirkung: Es gibt nichts aufzuheben"), taste)

    async def _taster_stopp(self, zusatz: dict[str, Any], taste: str, nach_latch_s: float,
                            erzwingen: bool = False) -> None:
        """Nur anhalten. Meldet das Cover „öffnet/schließt“, kommt der Stopp nur, solange es fährt."""
        if self.messung_laeuft:
            await self._messung_abbrechen(taste)
            return
        if self.rollladen.wetter_ziel() is not None:  # von jetzt, nicht von der letzten Berechnung
            await self.async_berechne(fahren=False)
            self.anfordern()
        if self._wetter_zwingend():
            self._protokoll(tr("%s ohne Wirkung: %s geht vor"), taste, self._zwingend_wer())
            return
        zustand = self._cover_zustand()
        faehrt = (zustand is not None and zustand.state in ("opening", "closing")) or self.simulierte_fahrt is not None
        if self.meldet_fahrstatus is True and not faehrt and not erzwingen:
            self._protokoll(tr("%s ohne Wirkung: Der Rollladen steht"), taste)
            return
        if not self._hat_stopp():
            self._protokoll(tr("%s ohne Wirkung: Das Cover kann nicht anhalten"), taste)
            return
        pause = self._taster_pause(nach_latch_s)
        if faehrt and not pause:
            self._verwerfe_automatikfahrt()
        self._protokoll(tr("%s: Stopp"), taste)
        await self._taster_befehl("stop_cover", None, None, zusatz, pause)

    async def _taster_gedrueckt(self, zusatz: dict[str, Any], nach_latch_s: float, halten: bool = False,
                                ziel_position: int | None = None, richtung: str | None = None) -> None:
        """Wandtaster steuert den Rollladen.

        ``halten``: „fährt, solange an“ – der Druck fährt, auch wenn der Rollladen gerade fährt, statt anzuhalten.
        ``ziel_position``: statt ganz auf/zu auf diese Position fahren (innerhalb der Grenzen).
        ``richtung``: Richtung der gewählten Aktion; Protokoll und Ereignis nennen weiter die gedrückte Taste.
        """
        auf = (richtung or zusatz["richtung"]) == "auf"
        taste = self._taste_name(zusatz)
        if self.messung_laeuft:
            await self._messung_abbrechen(taste)
            return
        # erst neu rechnen (Alarm, Sperren, Grenzen von jetzt), ohne dabei selbst zu fahren
        await self.async_berechne(fahren=False)
        self.anfordern()
        if self.entscheidung is not None and self.entscheidung.gesperrt:
            self._protokoll(tr("%s ohne Wirkung: Alarm"), taste)
            return
        if self._taster_gesperrt_durch is not None:
            self._protokoll(tr("%s ohne Wirkung: %s ist aktiv"), taste, self._taster_gesperrt_durch)
            return
        if self._wetter_zwingend():
            zustand = self._cover_zustand()
            faehrt = (zustand is not None and zustand.state in ("opening", "closing")) or self.simulierte_fahrt is not None
            if ziel_position is not None:
                dagegen = self._gegen_das_unwetter(ziel_position)
            else:  # Markise: nicht ausfahren; Raffstore außen: nicht herunter
                dagegen = not auf if self.rollladen.wetter_ziel() == 100 else auf
            if dagegen or faehrt:  # auch kein Stopp: er ließe den Behang halb draußen stehen
                self._protokoll(tr("%s ohne Wirkung: %s geht vor"), taste, self._zwingend_wer())
            else:
                wohin = tr("hoch") if self.rollladen.wetter_ziel() == 100 else tr("ein")
                self._protokoll(tr("%s: Wetterschutz fährt erneut %s"), taste, wohin)
                self.letztes_ziel, self._nachfahrten = None, 0
                self.anfordern()
            return
        pause = self._taster_pause(nach_latch_s)
        manuell = self._manuell_modus()
        zaehlen = manuell is not None and self.modus_an.get(manuell.id, True)
        zustand = self._cover_zustand()
        faehrt = (zustand is not None and zustand.state in ("opening", "closing")) or self.simulierte_fahrt is not None
        if faehrt and self._hat_stopp() and not halten:  # Stopp geht immer, auch bei gesperrter Bedienung
            if not pause:
                self._verwerfe_automatikfahrt()
            self._protokoll(tr("%s: Stopp"), taste)
            await self._taster_befehl("stop_cover", None, None, zusatz, pause)
        elif self.gesperrt_bis is not None:
            self._protokoll(tr("%s ohne Wirkung: Bedienung gesperrt (Spielschutz)"), taste)
            return
        elif self._schlummer_latch_aktiv():
            obere = 100 if self._taster_max is None else self._taster_max
            if not auf or ziel_position is not None:
                self._protokoll(tr("%s ohne Wirkung: Der Schlummermodus hält den Rollladen"), taste)
            else:
                self._protokoll(tr("%s: Schlummermodus wird aufgehoben"), taste)
                self._aus_gruppenfahrt()
                self._handbedienung("wandschalter", zusatz, oeffnet=True)
                if not self.automatik_an or self._sperrgrund() is not None:  # sonst faehrt die Automatik
                    await self._taster_fahre(obere, taste, zusatz, pause=False)
        else:
            if not pause:
                self._verwerfe_automatikfahrt()
            obere = 100 if self._taster_max is None else self._taster_max
            boden = sicheres_ziel(0, self.rollladen.fenster_aktion(self.fenster_zustand))
            if self._begrenzer_max is not None and self._begrenzer_max < boden:
                boden = 0  # die Hoechstposition gewinnt ueber die Fenster-Mindestoeffnung (z. B. Katzenschutz)
            if ziel_position is not None:
                ziel, am_ende = min(max(ziel_position, boden, self._taster_min or 0), obere), ziel_position
            elif auf:
                ziel, am_ende = obere, 100
            else:
                ziel, am_ende = min(max(boden, self._taster_min or 0), obere), 0
            position = self._logische_position()
            schon_dort = position is not None and (position >= ziel if auf else position <= ziel)
            if ziel_position is not None and (not self._hat_position() or position == ziel):
                self._verwerfe_wartenden()
                self._aus_gruppenfahrt()
                grund = tr("Das Cover kennt keine Position") if not self._hat_position() else tr("Der Rollladen steht schon bei {ziel} %", ziel=ziel)
                self._protokoll(tr("%s ohne Wirkung: %s"), taste, grund)
            # an einer Grenze: „Auf“ schliesst nie, „Zu“ oeffnet nie
            elif ziel_position is None and ziel != am_ende and (
                schon_dort or not self._hat_position() or (position is None and not auf)
            ):
                self._verwerfe_wartenden()
                self._aus_gruppenfahrt()
                self._protokoll(tr("%s ohne Wirkung: Grenze bei %s %% (Fenster oder Grenze/Sperre)"), taste, ziel)
            else:
                await self._taster_fahre(ziel, taste, zusatz, pause)
        if zaehlen:
            self._zaehle_betaetigung("wandschalter")

    async def _taster_fahre(self, ziel: int, taste: str, zusatz: dict[str, Any], pause: bool) -> None:
        invertiert = bool(self.rollladen.cover.invertiert)
        self._protokoll(tr("%s: fahren auf %s %%"), taste, ziel)
        if ziel in (0, 100):
            oeffnen = (ziel == 100) != invertiert
            await self._taster_befehl("open_cover" if oeffnen else "close_cover", None, ziel, zusatz, pause)
        else:
            echt = 100 - ziel if invertiert else ziel
            await self._taster_befehl("set_cover_position", {"position": echt}, ziel, zusatz, pause)

    async def _taster_befehl(
        self, dienst: str, daten: dict[str, Any] | None, ziel: int | None, zusatz: dict[str, Any], pause: bool
    ) -> None:
        self._von_taster = True
        if dienst != "stop_cover":
            self._taster_befehle += 1
        if self.testbetrieb:  # nichts senden, die Wirkung auf Pause und Latch bleibt
            self._aus_gruppenfahrt()
            self._protokoll(tr("Probebetrieb: würde %s senden"), dienst)
            if pause:
                self._handbedienung("wandschalter", zusatz, oeffnet=self._ist_oeffnen(ziel))
            return
        await self.async_bediene(
            dienst, daten, ziel=ziel, zaehlt=False, quelle="wandschalter", zusatz=zusatz, pause=pause
        )

    def _verwerfe_automatikfahrt(self) -> None:
        """Eine Fahrt der Automatik, die noch wartet (Mindestabstand, versetztes Fahren), verfällt: Die Hand hatte das
        letzte Wort. Die Automatik fährt erst wieder, wenn sich ihr Ziel ändert."""
        if self.entscheidung is None or self.entscheidung.position is None:
            return
        self.letztes_ziel = antriebs_ziel(
            self.entscheidung.position, bool(self.rollladen.cover.invertiert), self._hat_position()
        )
        self._staffel_wartet, self._trotzdem_senden = None, False
        self._verwerfe_fahrtkontrolle()

    def _aus_gruppenfahrt(self) -> None:
        """Wer einzeln bedient wird, fährt in einer laufenden Gruppenfahrt nicht mehr mit."""
        for steuerung in self.zentrale.gruppen_steuerung.values():
            steuerung.entferne(self)

    async def _messung_abbrechen(self, ausloeser: str, stoppen: bool = True) -> None:
        """Jede Handbedienung bricht die Messfahrt ab (wie „Abbrechen“); erst die nächste wirkt normal."""
        if not self.antriebstest_laeuft:
            return
        self._protokoll(tr("%s: Messfahrt wird abgebrochen"), ausloeser)
        aktionen = self.antriebstest.abbrechen(tr("Abgebrochen: {ausloeser}.", ausloeser=ausloeser))
        await self._test_ausfuehren([a for a in aktionen if stoppen or a.wert != "stop_cover"])

    def _in_startphase(self, jetzt: datetime) -> bool:
        return self._fahrt_frei_ab is not None and jetzt < self._fahrt_frei_ab

    def _verwerfe_fahrtkontrolle(self) -> None:
        """Nach Handbedienung darf die Positionskontrolle den alten Befehl nicht mehr wiederholen."""
        if self._verifikation is not None:
            self._verifikation()
            self._verifikation = None
        self._letzter_befehl_obj = None
        self._stopp_probe = None
        self._pruefung_um = None
        self._lamellen_pruefung = None

    @callback
    def _feuere(self, art: str, daten: dict[str, Any]) -> None:
        """Ereignis ``shuttermind_…`` mit englischen Feldern und Werten."""
        self.hass.bus.async_fire(f"{DOMAIN}_{EREIGNISSE[art]}", ereignisdaten(daten))

    @callback
    def _starte_pause(
        self, quelle: str, zusatz: dict[str, Any] | None = None, vorgabe: tuple[datetime | None, str] | None = None
    ) -> None:
        """``vorgabe`` (Dienste): (Ende oder ``None`` = wie eingestellt, Grund) ersetzt bzw. ergänzt das berechnete Ende."""
        einst = self._manuell_einstellungen()
        if einst is None:
            return
        self._verwerfe_fahrtkontrolle()
        self._lamellen_gestellt = None  # nach der Pause auch die Lamellen wieder stellen
        jetzt = dt_util.utcnow()
        bis, grund = berechne_pause_ende(einst, jetzt, self._ereignisse, self._zeitzone(), self.pause_art)
        self._pause_fest = False
        if vorgabe is not None:
            ende, text = vorgabe
            if ende is not None:
                bis, grund, self._pause_fest = ende, text or "Automation", True
            elif text:
                grund = f"{text} · {grund}"
        self._pause_merk = dict(self._modus_stand)  # Stand vor der Handbedienung
        neu_gestartet = self.manuell_bis is None
        self.manuell_bis, self.manuell_grund = bis, grund
        self.letztes_ziel = None  # nach der Pause neu entscheiden, auch bei gleichem Ziel
        self._staffel_wartet, self._trotzdem_senden = None, False
        self._plane_nachlauf(bis)
        if neu_gestartet:
            self._feuere(
                "manual_override",
                {
                    "entity_id": self.rollladen.cover.entity_id,
                    "rollladen": self.rollladen.name,
                    "quelle": quelle,
                    "bis": bis.isoformat(),
                    "ende_grund": grund,
                    **(zusatz or {}),
                },
            )
            woher = {"raum_cover": tr("Raum-Cover oder Gruppe"), "wandschalter": tr("Wandschalter"),
                     "extern": tr("am Rollladen"), "dienst": tr("Automation")}.get(quelle, quelle)
            self._protokoll(tr("manuelle Pause (%s) bis %s (%s)"), woher, self._datum_zeit(bis), grund)
        self.anfordern()

    # --- Wann endet die manuelle Pause? ---------------------------------------------------

    @property
    def pause_art(self) -> str:
        einst = self._manuell_einstellungen()
        return self._pause_art or (einst.ende_art if einst is not None else "sonne")

    async def async_setze_pause_art(self, art: str) -> None:
        """Schalter am Gerät bzw. in der Karte. Eine laufende Pause wird nach der neuen Art neu berechnet."""
        einst = self._manuell_einstellungen()
        if einst is None or art not in ENDE_ARTEN:
            return
        self._pause_art = art
        self._pause_fest = False
        if self.manuell_bis is not None:
            jetzt = dt_util.utcnow()
            self.manuell_bis, self.manuell_grund = berechne_pause_ende(
                einst, jetzt, self._ereignisse, self._zeitzone(), art
            )
            self._pause_merk = dict(self._modus_stand)
            self._plane_nachlauf(self.manuell_bis)
        await self._speichern()
        self.anfordern()

    def _pruefe_pause_bei_neuer_fahrt(self, meldungen: list[ModusMeldung], fenster_zustand: str) -> bool:
        """Pause der Art „nächste Fahrt“ beenden, wenn ein Modus neu aktiv wird. Merkt außerdem den Modus-Stand.

        ``True``: die Pause wurde beendet (die Meldungen müssen neu geholt werden).
        """
        manuell = self._manuell_modus()
        andere = [m for m in meldungen if manuell is None or m.modus_id != manuell.id]
        aktiv = {m.modus_id: m.position for m in andere if m.aktiv and m.position is not None}
        self._gleiche_nie_auffahren_an(aktiv)
        self._modus_stand = aktiv
        if self.manuell_bis is None or self.pause_art != "naechste_fahrt" or self._pause_fest:
            return False
        ohne_pause = entscheide(
            ArbiterEingang(
                meldungen=andere, fenster_zustand=fenster_zustand,
                fenster_aktion=self.rollladen.fenster_aktion(fenster_zustand),
                fenster_bei_automatik_aus=self.rollladen.fenster_bei_automatik_aus,
                automatik_an=self.automatik_an, standardposition=self.rollladen.standardposition,
            )
        )
        if not neue_fahrt(self._pause_merk, aktiv, ohne_pause.gewinner):
            return False
        self._beende_pause(tr("nächste Fahrt der Automatik"))
        return True

    def _gleiche_nie_auffahren_an(self, aktiv: dict[str, int]) -> None:
        """„Nie weiter auffahren“ meldet die gehaltene Position; als „neue Fahrt“ zählt nur eine geänderte Einstellung."""
        for modus in self._hitze_modi():
            einst = self._hitze_einstellungen(modus)
            if einst.nie_auffahren and modus.id in aktiv:
                aktiv[modus.id] = int(einst.position)

    def _zeige_geplante_fahrt(self, jetzt: datetime, meldungen: list[ModusMeldung], fenster_zustand: str) -> None:
        """Bei „nächste Fahrt“ steht als nächste Änderung die geplante Fahrt, die die Pause beendet.

        Die Modi unter „Manuell“ gelten sonst als überdeckt; gerade ihre nächste Fahrt hebt die Pause aber auf.
        """
        self.geplante_fahrt = None
        if self.manuell_bis is None or self.pause_art != "naechste_fahrt" or self._pause_fest:
            return
        schluessel = (
            self.manuell_bis, tuple(sorted(self._pause_merk.items())), tuple(sorted(self.modus_an.items())),
            self.automatik_an, fenster_zustand, tuple(sorted(self.zeit_pause_bis.items())),
            tuple(sorted((k, v.latch is not None) for k, v in self.schlummer.items())),
            tuple(sorted(self._alt_zuletzt.items())),
        )
        stand = self._geplante_fahrt_stand
        if stand is None or stand[0] != schluessel or jetzt - stand[1] >= timedelta(minutes=5):
            try:
                self._geplante_fahrt_wert = self._suche_geplante_fahrt(jetzt, meldungen, fenster_zustand)
            except Exception:
                _LOGGER.exception("%s: nächste geplante Fahrt nicht berechenbar", self.rollladen.name)
                self._geplante_fahrt_wert = None
            self._geplante_fahrt_stand = (schluessel, jetzt)
        fund = self._geplante_fahrt_wert
        if fund is None or fund[0] <= jetzt:
            return
        zeit, modus_id, position = fund
        name = next((m.name for m in self.rollladen.modi if m.id == modus_id), modus_id)
        self.geplante_fahrt = (zeit, name)
        wartet_auf_helligkeit = self.naechste_aenderung is None and bool(self.naechste_aenderung_text)
        if not wartet_auf_helligkeit and (self.naechste_aenderung is None or zeit <= self.naechste_aenderung):
            self.naechste_aenderung = zeit
            self.naechste_aenderung_text = tr("Fahrt auf {position} % ({name}), beendet die Pause", position=position, name=name)
        self._plane_nachlauf(zeit)  # sonst würde zu diesem Zeitpunkt womöglich nicht gerechnet

    def _suche_geplante_fahrt(
        self, jetzt: datetime, meldungen: list[ModusMeldung], fenster_zustand: str
    ) -> tuple[datetime, str, int] | None:
        """Erster Zeitpunkt vor dem Pausenende, an dem eine zeitgesteuerte Fahrt die Pause beenden würde.

        Sensorabhängige Modi (Hitze-, Wetterschutz) bleiben auf dem jetzigen Stand, sie sind nicht vorhersehbar.
        """
        manuell = self._manuell_modus()
        jetzige = {m.modus_id: m for m in meldungen}

        def lage(t: datetime) -> tuple[dict[str, int], str | None, dict[str, int]]:
            """(Vergleichswerte, Gewinner, tatsächlich gemeldete Positionen)"""
            andere: list[ModusMeldung] = []
            for m in self.rollladen.modi:
                if not m.aktiv or (manuell is not None and m.id == manuell.id):
                    continue
                if m.typ in ("hitzeschutz", "wetterschutz"):
                    if m.id in jetzige:
                        andere.append(jetzige[m.id])
                    continue
                meldung = ModusMeldung(
                    modus_id=m.id, name=m.name, aktiv=False,
                    automatik_gesteuert=m.automatik_gesteuert, fenster_verhalten=m.fenster_verhalten,
                )
                if self.modus_an.get(m.id, True):
                    self._vorschau_modus(m, meldung, t, {}, {})
                andere.append(meldung)
            ergebnis = entscheide(
                ArbiterEingang(
                    meldungen=andere, fenster_zustand=fenster_zustand,
                    fenster_aktion=self.rollladen.fenster_aktion(fenster_zustand),
                    fenster_bei_automatik_aus=self.rollladen.fenster_bei_automatik_aus,
                    automatik_an=self.automatik_an, standardposition=self.rollladen.standardposition,
                )
            )
            aktiv = {m.modus_id: m.position for m in andere if m.aktiv and m.position is not None}
            gemeldet = dict(aktiv)
            self._gleiche_nie_auffahren_an(aktiv)
            return aktiv, ergebnis.gewinner, gemeldet

        merk = dict(self._pause_merk)
        vorher = jetzt
        t = jetzt.replace(second=0, microsecond=0) + timedelta(minutes=1)
        while t < self.manuell_bis:
            davor = dict(merk)
            aktiv, gewinner, gemeldet = lage(t)
            if neue_fahrt(merk, aktiv, gewinner):
                unten, oben = vorher, t  # auf die Sekunde eingrenzen (Sonnenzeiten sind nicht minutengenau)
                while oben - unten > timedelta(seconds=1):
                    mitte = unten + (oben - unten) / 2
                    a, g, roh = lage(mitte)
                    if neue_fahrt(dict(davor), a, g):
                        oben, gewinner, gemeldet = mitte, g, roh
                    else:
                        unten = mitte
                return oben.replace(microsecond=0), gewinner, gemeldet[gewinner]
            vorher, t = t, t + timedelta(minutes=1)
        return None

    @callback
    def _beende_pause(self, grund: str) -> None:
        if self.manuell_bis is None:
            return
        self._protokoll(tr("manuelle Pause beendet (%s)"), grund)
        self._von_taster = False
        self.manuell_bis = None
        self.manuell_grund = ""
        self._pause_fest = False
        self.letztes_ziel = None
        self.anfordern()

    def _gib_automatik_frei(self) -> None:
        """Pause bewusst beendet: Zeit- und Schlummermodus duerfen wieder, auch wenn der Latch aufgehoben worden war."""
        if self.manuell_bis is None:
            return
        jetzt = dt_util.utcnow()
        frei = bool(self.zeit_pause_bis)
        for modus_id in list(self.zeit_pause_bis):
            self._beende_zeit_pause(modus_id)
        for zust in self.schlummer.values():
            if zust.verbraucht_ab is not None:
                frei |= jetzt - zust.verbraucht_ab < timedelta(hours=24)
                zust.verbraucht_ab = None
        if frei:
            self._protokoll(tr("Zeit- und Schlummermodus wieder freigegeben"))

    async def async_reset(self) -> None:
        """Admin-Reset: vergisst alles Gemerkte dieses Rollladens und bewertet sofort neu.

        Schalter (Automatik, Probebetrieb, Modi) und Einstellungen bleiben erhalten.
        """
        self.manuell_bis = None
        self.manuell_grund = ""
        self._hebe_sperre_auf("Reset")
        self._betaetigungen = []
        self._verwerfe_wartenden()
        self._beende_simulation()
        if self._verifikation is not None:
            self._verifikation()
            self._verifikation = None
        self.letztes_ziel = None
        self.letzter_befehl = None
        self._letzter_befehl_obj = None
        self._pruefung_um = None
        self._eigene_fahrt_bis = None
        self._eigene_fahrt_gesehen_bis = None
        self._eigene_um = self._eigene_richtung = self._nachlauf_bis = None
        self._handbefehl_letzter = None
        self._versuche = 0
        self._frost_runde = 0
        self._fahrten, self._motor_gemeldet = [], None
        self.tracker = FensterTracker(
            kontakte=self.rollladen.kontakte,
            zustaende=self.rollladen.fensterzustaende,
            offen_s=self.rollladen.fenster_entprellung_offen_s,
            zu_s=self.rollladen.fenster_entprellung_zu_s,
        )
        self.konditionen = {mid: GruppenTracker(g.gruppe) for mid, g in self.konditionen.items()}
        self.zeit_pause_bis.clear()
        self.zeit_pause_hell.clear()
        self.zeit_pause_ab.clear()
        self._begrenzer_wirkte = set()
        # erreichte Helligkeits-Zeitpunkte bleiben: Sie sind geschehen, ohne sie fuehre der Rollladen falsch
        self._beende_test()
        for zust_wetter in self.wetter.values():
            zust_wetter.vergiss_alles()
        self.hitze_ausgesetzt_bis = None
        for zust_hitze in self.hitze.values():
            zust_hitze.vergiss_alles(dt_util.utcnow(), "Reset")
        for m in self._schlummer_modi():
            zust = self.schlummer[m.id]
            hatte = zust.latch is not None
            zust.vergiss_alles(dt_util.utcnow(), "Reset")
            if hatte:
                self._schlummer_melde(m, zust)
        self._feuere(
            "reset", {"rollladen": self.rollladen.name, "entity_id": self.rollladen.cover.entity_id}
        )
        self._protokoll("Reset")
        await self._speichern()
        self._benachrichtige()
        self.anfordern()

    async def async_abweichung(self) -> dict[str, Any] | None:
        """Abfrage nach dem Speichern: Steht der Rollladen woanders, als die Automatik ihn will, ohne dass sie
        von selbst dorthin fährt (manuelle Pause, Ziel unverändert)? ``None`` = nichts zu fragen."""
        await self.async_berechne()  # was die Automatik ohnehin fährt, ist damit unterwegs
        jetzt = dt_util.utcnow()
        e, zustand = self.entscheidung, self._cover_zustand()
        if (
            e is None or e.gesperrt or self.testbetrieb or self.messung_laeuft or self._sperrgrund() is not None
            or zustand is None or zustand.state in ("opening", "closing", "unavailable", "unknown")
            or (self._fahrt_bis is not None and jetzt < self._fahrt_bis)
            or (self.fahrplan is not None and self.fahrplan.wiederholen_um is not None)
            or self._staffel_wartet is not None
        ):
            return None
        manuell = self._manuell_modus()
        meldungen = [m for m in self._modus_meldungen(jetzt) if manuell is None or m.modus_id != manuell.id]
        for m in meldungen:
            m.grenzen_nur_ziel = False  # nach dem Ende der Pause gelten die Grenzen wieder ganz
        ohne_pause = entscheide(
            ArbiterEingang(
                meldungen=meldungen, fenster_zustand=self.fenster_zustand,
                fenster_aktion=self.rollladen.fenster_aktion(self.fenster_zustand),
                fenster_bei_automatik_aus=self.rollladen.fenster_bei_automatik_aus,
                automatik_an=self.automatik_an, standardposition=self.rollladen.standardposition,
                aktuelle_position=self._logische_position(),
            )
        )
        position = self._logische_position()
        if ohne_pause.position is None or position is None:
            return None
        invertiert = bool(self.rollladen.cover.invertiert)
        ziel = antriebs_ziel(ohne_pause.position, invertiert, self._hat_position())
        ziel = 100 - ziel if invertiert else ziel
        if abs(position - ziel) < max(self.rollladen.mindest_aenderung_prozent, 3):
            return None
        return {"position": position, "ziel": ziel, "pause": self.manuell_bis is not None}

    # --- Dienste für Automationen ----------------------------------------------------

    def _modus_name(self, modus_id: str) -> str:
        return next((m.name for m in self.rollladen.modi if m.id == modus_id), modus_id)

    async def async_dienst_fahren(
        self, ziel: int, pause: bool = True, ende: datetime | None = None, grund: str = "", einzeln: bool = True
    ) -> None:
        """Dienst „fahren“: wie eine Handbedienung (Vorrang, Sperre, Fenster, Motorschutz), zählt aber nicht für den
        Spielschutz. ``pause=False``: keine Pause, die Automatik übernimmt beim nächsten Ereignis wieder."""
        invertiert = bool(self.rollladen.cover.invertiert)
        zusatz = {"grund": grund} if grund else None
        vorgabe = (ende, grund) if (ende is not None or grund) else None
        if grund:
            self._protokoll(tr("Automation: fahren auf %s %% (%s)"), ziel, grund)
        if ziel in (0, 100):
            auf = (ziel == 100) != invertiert
            await self.async_bediene("open_cover" if auf else "close_cover", ziel=ziel, zaehlt=False, quelle="dienst",
                                     zusatz=zusatz, pause=pause, einzeln=einzeln, vorgabe=vorgabe)
        elif self._hat_position():
            echt = 100 - ziel if invertiert else ziel
            await self.async_bediene("set_cover_position", {"position": echt}, ziel=ziel, zaehlt=False, quelle="dienst",
                                     zusatz=zusatz, pause=pause, einzeln=einzeln, vorgabe=vorgabe)
        else:
            raise ServiceValidationError(self.anzeige(tr("{name}: kann nur ganz auf oder zu fahren (keine Position)", name=self.rollladen.name)))

    async def async_dienst_pause(self, ende: datetime | None = None, grund: str = "") -> None:
        """Dienst „pause“: Automatik anhalten, ohne zu fahren."""
        manuell = self._manuell_modus()
        if manuell is None or not self.modus_an.get(manuell.id, True):
            raise ServiceValidationError(tr("{name}: kein eingeschalteter Modus „Manuell“ – keine Pause möglich", name=self.rollladen.name))
        self._starte_pause("dienst", {"grund": grund} if grund else None, (ende, grund))
        await self._speichern()

    async def async_dienst_fortsetzen(self) -> None:
        """Dienst „fortsetzen“: Pause beenden und sofort die berechnete Position anfahren."""
        self._protokoll(tr("Automation: Automatik fortsetzen"))
        self._gib_automatik_frei()
        self._beende_pause(tr("Automation: fortsetzen"))
        self._verwerfe_wartenden()
        self._von_taster = False
        self.letztes_ziel = None
        self.letzter_befehl = None
        await self._speichern()
        await self.async_berechne()

    async def async_modus_frist(self, modus_id: str, an: bool, bis: datetime) -> None:
        """Dienst „set_mode_temporarily“: Modus bis ``bis`` ein- oder ausschalten, danach gilt wieder der Zustand davor."""
        if modus_id not in self.modus_an:
            raise ServiceValidationError(tr("{name}: Modus nicht gefunden", name=self.rollladen.name))
        vorher = self.modus_frist[modus_id][1] if modus_id in self.modus_frist else self.modus_an[modus_id]
        await self.async_setze_modus(modus_id, an, frist_behalten=True)
        self.modus_frist[modus_id] = (bis, vorher)
        self._protokoll(tr("Modus „%s“ %s bis %s (danach wieder %s)"), self._modus_name(modus_id), tr("ein") if an else tr("aus"),
                        self._uhrzeit(bis), tr("ein") if vorher else tr("aus"))
        self._plane_frist()
        await self._speichern()
        self._benachrichtige()

    def _lade_fristen(self, daten: Any) -> None:
        self.modus_frist = {}
        if not isinstance(daten, dict):
            return
        jetzt = dt_util.utcnow()
        for mid, wert in daten.items():
            try:
                bis, vorher = datetime.fromisoformat(wert[0]), bool(wert[1])
            except (TypeError, ValueError, IndexError):
                continue
            if mid not in self.modus_an:
                continue
            if bis <= jetzt:  # während des Neustarts abgelaufen: gleich zurück
                self.modus_an[mid] = vorher
                self._protokoll(tr("Modus „%s“: Frist abgelaufen, wieder %s"), self._modus_name(mid), tr("ein") if vorher else tr("aus"))
            else:
                self.modus_frist[mid] = (bis, vorher)
        self._plane_frist()

    @callback
    def _plane_frist(self) -> None:
        if self._frist_timer is not None:
            self._frist_timer()
            self._frist_timer = None
        if not self.modus_frist or self._gestoppt:
            return
        naechste = min(bis for bis, _ in self.modus_frist.values())
        verzoegerung = max((naechste - dt_util.utcnow()).total_seconds(), 0) + 0.1
        self._frist_timer = async_call_later(self.hass, verzoegerung, self._bei_frist)

    async def _bei_frist(self, _zeit: datetime) -> None:
        self._frist_timer = None
        if self._gestoppt:
            return
        jetzt = dt_util.utcnow()
        for mid, (bis, vorher) in list(self.modus_frist.items()):
            if bis <= jetzt:
                del self.modus_frist[mid]
                self._protokoll(tr("Modus „%s“: Frist abgelaufen, wieder %s"), self._modus_name(mid), tr("ein") if vorher else tr("aus"))
                await self.async_setze_modus(mid, vorher, frist_behalten=True)
        self._plane_frist()
        await self._speichern()
        self._benachrichtige()

    async def async_fahre_berechnet(self) -> None:
        """Antwort „Ja“ auf die Abfrage: Pause beenden und das berechnete Ziel anfahren. Schlummermodus-Latch,
        Sperren und Alarm bleiben, wie sie sind."""
        self._protokoll(tr("Nach dem Speichern bestätigt: berechnete Position anfahren"))
        self._beende_pause(tr("nach dem Speichern bestätigt"))
        self._verwerfe_wartenden()
        self._von_taster = False
        self.letztes_ziel = None
        self.letzter_befehl = None
        await self.async_berechne()

    async def async_beende_pause(self) -> None:
        """Knopf „Pause beenden“."""
        self._gib_automatik_frei()
        self._beende_pause(tr("von Hand beendet"))
        await self._speichern()

    @callback
    def _benachrichtige(self) -> None:
        for zuhoerer in list(self._zuhoerer):
            zuhoerer()

    @property
    def hat_spielschutz(self) -> bool:
        einst = self._manuell_einstellungen()
        return einst is not None and einst.spielschutz.aktiv

    @property
    def gesperrt_bis(self) -> datetime | None:
        """Ende der Bediensperre (Spielschutz) oder ``None``, wenn nicht gesperrt."""
        if self.spielschutz_bis is not None and self.spielschutz_bis > dt_util.utcnow():
            return self.spielschutz_bis
        return None

    @callback
    def _plane_sperre_ende(self, bis: datetime) -> None:
        if self._sperre_ende is not None:
            self._sperre_ende()
        verzoegerung = max((bis - dt_util.utcnow()).total_seconds(), 0) + 0.1
        self._sperre_ende = async_call_later(self.hass, verzoegerung, self._bei_sperre_ende)

    @callback
    def _bei_sperre_ende(self, _zeit: datetime) -> None:
        self._sperre_ende = None
        if self.spielschutz_bis is not None and self.spielschutz_bis <= dt_util.utcnow():
            self._hebe_sperre_auf(tr("Sperrzeit abgelaufen"))

    @callback
    def _hebe_sperre_auf(self, grund: str) -> None:
        if self.spielschutz_bis is None:
            return
        self.spielschutz_bis = None
        self._betaetigungen = []
        if self._sperre_ende is not None:
            self._sperre_ende()
            self._sperre_ende = None
        self._feuere(
            "spielschutz",
            {"rollladen": self.rollladen.name, "entity_id": self.rollladen.cover.entity_id, "zustand": "frei", "grund": self.anzeige(grund)},
        )
        self._protokoll(tr("Bediensperre aufgehoben (%s)"), grund)
        self._benachrichtige()
        self.anfordern()

    async def async_hebe_sperre_auf(self) -> None:
        """Knopf „Bedienungssperre aufheben“."""
        self._hebe_sperre_auf(tr("von Hand aufgehoben"))
        await self._speichern()

    @callback
    def _zaehle_betaetigung(self, quelle: str) -> None:
        """Zaehlt eine Betaetigung; zu viele in kurzer Zeit sperren das Raum-Cover (Spielschutz)."""
        einst = self._manuell_einstellungen()
        if einst is None or not einst.spielschutz.aktiv or self.gesperrt_bis is not None:
            return
        sp = einst.spielschutz
        jetzt = dt_util.utcnow()
        fenster = timedelta(seconds=sp.zeitraum_s)
        self._betaetigungen = [t for t in self._betaetigungen if jetzt - t <= fenster] + [jetzt]
        if len(self._betaetigungen) < sp.anzahl:
            return
        self._betaetigungen = []
        self.spielschutz_bis = jetzt + timedelta(minutes=sp.sperre_min)
        self._plane_sperre_ende(self.spielschutz_bis)
        self._feuere(
            "spielschutz",
            {
                "rollladen": self.rollladen.name, "entity_id": self.rollladen.cover.entity_id,
                "zustand": "gesperrt", "bis": self.spielschutz_bis.isoformat(), "quelle": quelle,
            },
        )
        self._protokoll(tr("Spielschutz – Bedienung gesperrt bis %s"), self._datum_zeit(self.spielschutz_bis))
        self._benachrichtige()
        self.anfordern()

    async def async_bediene(
        self, dienst: str, daten: dict[str, Any] | None = None, ziel: int | None = None, zaehlt: bool = True,
        quelle: str = "raum_cover", zusatz: dict[str, Any] | None = None, pause: bool = True, einzeln: bool = True,
        vorgabe: tuple[datetime | None, str] | None = None,
    ) -> None:
        """Bedienung ueber das Raum-Cover: gilt als manuell, die Automatik pausiert.

        Stopp wird nie gebremst und nie gesperrt. Alle anderen Befehle unterliegen dem Spielschutz
        und dem Mindestabstand des manuellen Modus (zu fruehe Befehle werden verzoegert, der letzte gewinnt).
        Gruppentasten (``zaehlt=False``) zaehlen nicht fuer den Spielschutz, eine Sperre gilt aber auch fuer sie.
        """
        stopp = dienst == "stop_cover"
        if self.messung_laeuft:
            await self._messung_abbrechen(tr("Karte, Raum-Cover oder Gruppe"))
            return
        if not stopp and (vorrang := self._vorrang_vor_hand(ziel)) is not None:
            self._protokoll(tr("Handbefehl %s entfällt: %s"), dienst, vorrang)
            raise ServiceValidationError(self.anzeige(vorrang))
        self._von_taster = quelle == "wandschalter"
        modus = self._manuell_modus()
        manuell = modus is not None and self.modus_an.get(modus.id, True)
        if stopp:
            self._verwerfe_wartenden()
        else:
            bis = self.gesperrt_bis
            if bis is not None:
                lokal = bis.astimezone(self._zeitzone())
                raise ServiceValidationError(tr("Bedienung gesperrt bis {lokal} Uhr (Spielschutz)", lokal=f"{lokal:%H:%M}"))
            if zaehlt:
                self._zaehle_betaetigung("raum_cover")
        if einzeln:
            self._aus_gruppenfahrt()
        if not pause:
            self._verwerfe_fahrtkontrolle()
        elif manuell or self._schlummer_latch_aktiv():
            self._handbedienung(quelle, zusatz, oeffnet=self._ist_oeffnen(ziel), vorgabe=vorgabe)
        abstand = float(modus.mindest_abstand_s or 0) if manuell and modus is not None else 0.0
        jetzt = dt_util.utcnow()
        if not stopp and abstand > 0 and self._handbefehl_letzter is not None:
            frei = self._handbefehl_letzter + timedelta(seconds=abstand)
            if jetzt < frei:
                self._handbefehl_wartet = (dienst, daten, ziel, quelle)
                self._protokoll(tr("Handbefehl %s aufgeschoben: Mindestabstand bis %s"), dienst, self._uhrzeit(frei))
                if self._handbefehl_timer is None:
                    self._handbefehl_timer = async_call_later(
                        self.hass, (frei - jetzt).total_seconds() + 0.05, self._sende_wartenden
                    )
                self.anfordern()
                return
        await self._sende_handbefehl(dienst, daten, ziel, quelle)

    @property
    def hand_vorrang(self) -> str | None:
        """Für die Karte: Warum ein Handbefehl gerade nicht fahren würde (sonst ``None``)."""
        return self._vorrang_vor_hand()

    def _vorrang_vor_hand(self, ziel: int | None = None) -> str | None:
        """Hält ein Modus oberhalb von „Manuell“ gerade eine feste Position, bliebe ein Handbefehl wirkungslos:
        Die Automatik führe sofort zurück. Dann wird gar nicht erst gefahren (Rückgabe: Begründung).

        Ausgenommen: Alarm, Fenster, gesperrte Automatik (Hauptschalter, Sperr-Entität), Probebetrieb und ein
        Schlummermodus, dessen Latch die Hand aufheben darf.
        """
        e, manuell = self.entscheidung, self._manuell_modus()
        if e is None or e.position is None or self.testbetrieb or self.automatik_gesperrt_durch:
            return None
        if e.zwingend:  # Markise bei Unwetter oder Alarm: nur Befehle, die sie nicht weiter ausfahren
            if ziel is not None and not self._gegen_das_unwetter(ziel):
                return None
            return tr("{zwingend_wer} geht vor – der Rollladen bleibt auf {position} %", zwingend_wer=self._zwingend_wer(), position=e.position)
        if e.gesperrt or manuell is None:
            return None
        ids = [m.id for m in self.rollladen.modi]
        if e.gewinner not in ids or ids.index(e.gewinner) >= ids.index(manuell.id):
            return None
        modus = self.rollladen.modi[ids.index(e.gewinner)]
        if modus.typ == "schlummer" and self._schlummer_latch_aktiv():
            return None
        return tr("{name} geht vor – der Rollladen bleibt auf {position} %", name=modus.name, position=e.position)

    def _verwerfe_wartenden(self) -> None:
        self._handbefehl_wartet = None
        if self._handbefehl_timer is not None:
            self._handbefehl_timer()
            self._handbefehl_timer = None

    async def _sende_wartenden(self, _zeit: datetime) -> None:
        self._handbefehl_timer = None
        wartet, self._handbefehl_wartet = self._handbefehl_wartet, None
        if wartet is not None and wartet[0] != "stop_cover" and (vorrang := self._vorrang_vor_hand(wartet[2])) is not None:
            self._protokoll(tr("Aufgeschobener Handbefehl %s entfällt: %s"), wartet[0], vorrang)
            return
        if wartet is not None:
            await self._sende_handbefehl(*wartet)

    async def _sende_handbefehl(
        self, dienst: str, daten: dict[str, Any] | None, ziel: int | None, quelle: str = "raum_cover"
    ) -> None:
        if dienst != "stop_cover" and self._schutz_min is not None and self._hat_position():
            invertiert = bool(self.rollladen.cover.invertiert)
            echt = (daten or {}).get("position", 100 if dienst == "open_cover" else 0)
            logisch = 100 - echt if invertiert else echt
            if logisch < self._schutz_min:
                self._protokoll(tr("Handbefehl auf %s %% begrenzt: Mindestposition %s %% geht vor"), self._schutz_min, self._schutz_min)
                echt = 100 - self._schutz_min if invertiert else self._schutz_min
                dienst, daten, ziel = "set_cover_position", {"position": echt}, self._schutz_min
        position = (daten or {}).get("position")
        woher = {"wandschalter": tr("Wandschalter"), "dienst": tr("Automation")}.get(quelle, tr("Karte, Raum-Cover oder Gruppe"))
        self._protokoll(tr("Handbefehl (%s): %s%s"), woher, dienst,
                        "" if position is None else f" {position} %")
        self._markiere_eigene_fahrt(ziel)
        if dienst != "stop_cover":
            antrieb = (daten or {}).get("position", 100 if dienst == "open_cover" else 0)
            self._zaehle_fahrt(antrieb)
        if dienst == "stop_cover":
            self._fahrt_bis = dt_util.utcnow()
        if dienst != "stop_cover":
            self._handbefehl_letzter = dt_util.utcnow()
        self._starte_simulation(dienst, daten)
        await self.zentrale.fahrdienst.sende(dienst, {"entity_id": self.rollladen.cover.entity_id, **(daten or {})})
        self.anfordern()

    # --- Schlummermodus: Latch --------------------------------------------------------------

    def _schlummer_modi(self) -> list:
        return [m for m in self.rollladen.modi if m.aktiv and m.typ == "schlummer" and m.id in self.schlummer]

    def _schlummer_einstellungen(self, modus) -> SchlummerEinstellungen:
        try:
            return SchlummerEinstellungen.aus_dict(modus.einstellungen)
        except (AttributeError, KeyError, TypeError, ValueError):
            return SchlummerEinstellungen()

    def schlummer_nach_pause(self) -> dict[str, Any] | None:
        """Während einer manuellen Pause bei gesetztem Latch: Was macht der Schlummermodus danach?

        ``faehrt``: ``True`` = wieder auf seine Position, ``False`` = Auslöser dann verfallen,
        ``None`` = hängt davon ab, wann die Pause endet. ``um``: Zeitpunkt, falls er feststeht.
        """
        manuell, e, modi = self._manuell_modus(), self.entscheidung, self._schlummer_modi()
        if manuell is None or self.manuell_bis is None or e is None or e.gewinner != manuell.id or not modi:
            return None
        m, zust = modi[0], self.schlummer[modi[0].id]
        if zust.latch is None or not self.modus_an.get(m.id, True) or (m.automatik_gesteuert and not self.automatik_an):
            return None
        gilt = ausloeser_gueltig(
            zust.latch.ausloeser, self.manuell_bis, self._schlummer_einstellungen(m), self._ereignisse, self._zeitzone()
        )
        offen = self.pause_art == "naechste_fahrt" and not self._pause_fest  # die Pause kann schon früher enden
        return {
            "faehrt": True if gilt else None if offen else False,
            "um": self.manuell_bis.isoformat() if gilt and not offen else None,
            "position": zust.latch.position,
        }

    def schlummer_zustand(self) -> SchlummerZustand | None:
        """Zustand des (ersten) Schlummermodus fuer Sensor und Anzeige."""
        modi = self._schlummer_modi()
        return self.schlummer[modi[0].id] if modi else None

    @property
    def hat_schlummer(self) -> bool:
        return bool(self._schlummer_modi())

    def _schlummer_latch_aktiv(self) -> bool:
        """Gibt es einen Latch, der durch Handbedienung aufgehoben werden soll?"""
        return any(
            self.schlummer[m.id].latch is not None and self._schlummer_einstellungen(m).aufheben_bei_manuell
            and self.modus_an.get(m.id, True)
            for m in self._schlummer_modi()
        )

    def _schlummer_melde(self, modus, zust: SchlummerZustand) -> None:
        """Jede Latch-Aenderung als Ereignis bekanntgeben (das Protokoll steht im Store und im Sensor)."""
        eintrag = zust.protokoll[-1]
        self._feuere(
            "schlummer_latch",
            {
                "rollladen": self.rollladen.name, "entity_id": self.rollladen.cover.entity_id,
                "modus": modus.name, "zustand": eintrag["ereignis"], "grund": self.anzeige(eintrag["grund"]),
                **({"behang": self.rollladen.behangtyp} if self.rollladen.behangtyp != "rollladen" else {}),
            },
        )
        self._protokoll(tr("Schlummermodus %s (%s)"), ereignis_wort(eintrag["ereignis"]), eintrag["grund"])

    def _pausiere_zeit_modi(self, jetzt: datetime) -> None:
        """Zeit-Modi (mit der Option) schweigen bis zu ihrem naechsten Zeitpunkt."""
        for m in self.rollladen.modi:
            if not m.aktiv or m.typ != "zeit" or not self.modus_an.get(m.id, True):
                continue
            try:
                einst = ZeitEinstellungen.aus_dict(m.einstellungen)
                if not einst.pause_nach_schlummer_latch:
                    continue
                jahreszeit = self._jahreszeit(jetzt, einst)
                ergebnis = werte_zeit_aus(
                    einst, jetzt, jahreszeit.wert, self._ereignisse, self._tagesart,
                    self._zeitzone(), False, f"{self.subentry.subentry_id}|{m.id}", self.helligkeit.get(m.id),
                )
            except Exception:
                _LOGGER.exception("%s: Zeit-Pause für %s nicht berechenbar", self.rollladen.name, m.id)
                continue
            bis = ergebnis.naechste_aenderung or ergebnis.wartet_bis or (jetzt + timedelta(hours=12))
            self._beende_zeit_pause(m.id)
            self.zeit_pause_bis[m.id] = bis
            if ergebnis.naechste_aenderung is None and ergebnis.wartet_bis is not None:
                self.zeit_pause_hell[m.id] = ergebnis.phase
                if ergebnis.letzte_zeit is not None:
                    self.zeit_pause_ab[m.id] = ergebnis.letzte_zeit
            self._protokoll(tr("Zeit-Modus %s pausiert bis %s (Schlummermodus aufgehoben)"), m.name or m.id, self._datum_zeit(bis))

    def _beende_zeit_pause(self, modus_id: str) -> None:
        self.zeit_pause_bis.pop(modus_id, None)
        self.zeit_pause_hell.pop(modus_id, None)
        self.zeit_pause_ab.pop(modus_id, None)

    def _hell_pause_vorbei(self, modus_id: str, ergebnis) -> bool:
        """Pause, die auf die Helligkeit wartet: endet bei Phasenwechsel oder wenn danach ein Zeitpunkt verging."""
        if ergebnis.phase != self.zeit_pause_hell[modus_id]:
            return True
        ab = self.zeit_pause_ab.get(modus_id)
        return ab is not None and ergebnis.letzte_zeit is not None and ergebnis.letzte_zeit > ab

    def _schlummer_aufheben_einzeln(self, modus_id: str, grund: str, verbrauchen: bool = False) -> bool:
        modus = next((m for m in self.rollladen.modi if m.id == modus_id), None)
        zust = self.schlummer.get(modus_id)
        if modus is None or zust is None:
            return False
        if zust.hebe_auf(dt_util.utcnow(), grund, verbrauchen):
            self._schlummer_melde(modus, zust)
            self.letztes_ziel = None
            self._verwerfe_fahrtkontrolle()
            if verbrauchen:  # von Hand aufgehoben (Handbedienung, Knopf): Zeit-Modi pausieren
                self._latch_aufgehoben_um = dt_util.utcnow()
                self._pausiere_zeit_modi(dt_util.utcnow())
            self._benachrichtige()
            self.anfordern()
            return True
        return False

    def _ist_oeffnen(self, ziel: int | None) -> bool:
        """Oeffnet ein Befehl auf ``ziel`` (0 = zu; ``None`` = Stopp) den Rollladen weiter?"""
        if ziel is None or ziel <= 0:
            return False
        if ziel >= 100:
            return True
        stand = self._logische_position()
        if stand is None:  # ohne Positionsmeldung zaehlt die Position, auf der der Latch haelt
            stand = min((z.latch.position for z in self.schlummer.values() if z.latch is not None), default=0)
        return ziel > stand

    def _gegen_das_unwetter(self, ziel: float) -> bool:
        """Führe dieses Ziel weiter hinaus als die erzwungene Position (Markise) bzw. tiefer (Raffstore außen)?"""
        if self.rollladen.wetter_ziel() == 100:
            return ziel < self.entscheidung.position
        return ziel > self.entscheidung.position

    def _zwingend_wer(self) -> str:
        e = self.entscheidung
        return tr("Alarm") if e is not None and e.gewinner == "alarm" else tr("Wetterschutz")

    def _wetter_zwingend(self) -> bool:
        """Muss eine Markise gerade eingefahren bleiben (Wetterschutz oder Alarm)?"""
        return (self.entscheidung is not None and self.entscheidung.zwingend
                and not self.testbetrieb and not self.automatik_gesperrt_durch)

    def _gegen_die_hand(self) -> None:
        """Wurde die Markise bei Unwetter am Schalter oder Antrieb bewegt, wird erneut eingefahren."""
        if self._wetter_zwingend() and not self._am_wetterziel(self._stand_fuer_wetter()):
            self.letztes_ziel = None

    @callback
    def _handbedienung(
        self, quelle: str, zusatz: dict[str, Any] | None = None, oeffnet: bool = True,
        vorgabe: tuple[datetime | None, str] | None = None,
    ) -> None:
        """Handbedienung: Oeffnen hebt einen Schlummermodus-Latch auf (ohne Pause), sonst startet die manuelle Pause.

        Zufahren und Stopp lassen einen Latch bestehen und starten auch keine Pause: Er haelt ohnehin.
        """
        self._lamellen_pruefung = None  # die Nachprüfung darf nicht gegen die Hand stellen
        self._von_taster = quelle == "wandschalter"
        if oeffnet:
            self._gegen_die_hand()
        if not oeffnet and self._schlummer_latch_aktiv():
            self._verwerfe_fahrtkontrolle()  # der alte Befehl darf nicht gegen die Hand wiederholt werden
            self.anfordern()
            return
        aufgehoben = False
        for m in self._schlummer_modi():
            if self.schlummer[m.id].latch is not None and self._schlummer_einstellungen(m).aufheben_bei_manuell:
                aufgehoben |= self._schlummer_aufheben_einzeln(m.id, tr("Handbedienung ({quelle})", quelle=quelle), verbrauchen=True)
        if aufgehoben:
            return
        manuell = self._manuell_modus()
        if manuell is not None and self.modus_an.get(manuell.id, True):
            self._starte_pause(quelle, zusatz, vorgabe)

    async def async_schlummer_latch_aufheben(self) -> None:
        """Knopf „Schlummermodus aufheben“."""
        for m in self._schlummer_modi():
            self._schlummer_aufheben_einzeln(m.id, tr("Knopf"), verbrauchen=True)
        await self._speichern()

    def _schlummer_neubewerten(self, jetzt: datetime) -> bool:
        """Wird der Schlummermodus wieder Gewinner oder endet eine Grenze/Sperre, haelt der Latch nur bei gueltigem Ausloeser.

        Gibt ``True`` zurueck, wenn ein Latch verworfen wurde (dann muss neu entschieden werden).
        """
        gewinner = self.entscheidung.gewinner if self.entscheidung else None
        verworfen = False
        beendet: set[str] = set()
        # In der Startphase sind Sensoren oft noch nicht da: das ist kein Ende einer Grenze/Sperre
        if not self._in_startphase(jetzt):
            beendet = self._begrenzer_wirkte - self._begrenzer_wirkt
            self._begrenzer_wirkte = set(self._begrenzer_wirkt)
        for m in self._schlummer_modi():
            zust = self.schlummer[m.id]
            if zust.latch is not None and (beendet or (gewinner == m.id and not zust.war_gewinner)):
                einst = self._schlummer_einstellungen(m)
                if not ausloeser_gueltig(zust.latch.ausloeser, jetzt, einst, self._ereignisse, self._zeitzone()):
                    zust.hebe_auf(jetzt, tr("Neubewertung: Auslöser nicht mehr gültig"))
                    self._schlummer_melde(m, zust)
                    self.letztes_ziel = None
                    verworfen = True
        return verworfen

    def _schlummer_festschreiben(self, jetzt: datetime) -> None:
        """Nach der endgueltigen Entscheidung: Latch setzen, wenn der Schlummermodus wirklich gewinnt."""
        gewinner = self.entscheidung.gewinner if self.entscheidung else None
        modi = [x for x in self.rollladen.modi if x.aktiv]
        ids = [x.id for x in modi]
        for m in self._schlummer_modi():
            zust = self.schlummer[m.id]
            gewinnt = gewinner == m.id
            hoeher = next((x for x in modi if x.id == gewinner), None)
            if (
                zust.latch is not None
                and hoeher is not None
                and hoeher.typ not in ("begrenzer", "manuell")
                and ids.index(hoeher.id) < ids.index(m.id)
                and not self.test_aktiv
            ):
                # Ein hoeherer Modus uebernimmt: der Latch faellt weg, der Ausloeser bleibt unverbraucht - endet der
                # hoehere Modus und der Ausloeser gilt noch, setzt der Schlummermodus den Latch neu
                zust.hebe_auf(jetzt, tr("Überdeckt von {name}", name=hoeher.name))
                self._schlummer_melde(m, zust)
                self.letztes_ziel = None
            kandidat = self._schlummer_kandidat.get(m.id)
            if gewinnt and zust.latch is None and kandidat is not None:
                zust.setze(jetzt, kandidat[0], kandidat[1])
                self._schlummer_melde(m, zust)
            zust.war_gewinner = gewinnt

    # --- Testwerkzeug: Modus festhalten, Schlummermodus auslösen ----------------------------------------

    def _beende_test(self) -> None:
        self.test_modus_id = self.test_bis = self.test_position = None

    @property
    def test_aktiv(self) -> bool:
        return self.test_modus_id is not None and self.test_bis is not None and self.test_bis > dt_util.utcnow()

    async def async_test_modus(self, modus_id: str | None, position: int | None = None) -> None:
        """Haelt einen Modus ``TEST_DAUER_MIN`` Minuten als Gewinner fest (``None`` beendet den Test).

        Der Modus gilt als aktiv, auch wenn seine Zeit/Bedingung nicht passt; Fenster-Verhalten, Grenze/Sperre
        und Sperren wirken weiter. ``position`` ueberschreibt seine Position (sonst die des Modus).
        """
        if modus_id is None:
            self._beende_test()
        else:
            modus = next((m for m in self.rollladen.modi if m.aktiv and m.id == modus_id), None)
            if modus is None:
                raise ServiceValidationError(tr("Modus „{modus_id}“ gibt es bei {name} nicht", modus_id=modus_id, name=self.rollladen.name))
            if position is not None and not 0 <= int(position) <= 100:
                raise ServiceValidationError(tr("Die Position muss zwischen 0 und 100 liegen"))
            self.test_modus_id = modus.id
            self.test_bis = dt_util.utcnow() + timedelta(minutes=TEST_DAUER_MIN)
            self.test_position = None if position is None else int(position)
            self.letztes_ziel = None  # Position auch bei gleichem Ziel neu anfahren
            self._protokoll(tr("Test: Modus „%s“ festgehalten bis %s"), modus.name, self._datum_zeit(self.test_bis))
        await self._speichern()
        self._benachrichtige()
        self.anfordern()

    def _test_modus_name(self) -> str | None:
        modus = next((m for m in self.rollladen.modi if m.id == self.test_modus_id), None)
        return modus.name if modus else None

    def _test_standardposition(self, m, jetzt: datetime) -> int | None:
        """Position, die ein festgehaltener Modus liefert, wenn er sonst keine haette."""
        try:
            if m.typ == "zeit":
                einst = ZeitEinstellungen.aus_dict(m.einstellungen)
                wert = einst.plan(self._jahreszeit(jetzt, einst).wert).zufahren.position
                return None if wert is None else int(wert)
            if m.typ == "schlummer":
                einst = SchlummerEinstellungen.aus_dict(m.einstellungen)
                wert = einst.plan(self._jahreszeit(jetzt, einst).wert).position
                return None if wert is None else int(wert)
            if m.typ == "sonderzeitraum":
                return int(SonderzeitraumEinstellungen.aus_dict(m.einstellungen).position)
            if m.typ == "hitzeschutz":
                return int(self._hitze_einstellungen(m).position)
            if m.typ == "wetterschutz":
                ausloeser = self._wetter_einstellungen(m).ausloeser
                return int(next((a.position for a in ausloeser if a.aktiv), 100))
        except Exception:
            _LOGGER.exception("%s: Testposition für %s nicht berechenbar", self.rollladen.name, m.id)
        return None

    def _wende_test_an(self, meldungen: list[ModusMeldung], jetzt: datetime) -> bool:
        """Der festgehaltene Modus rutscht an die Spitze und gilt als aktiv. ``True``, wenn er wirkt."""
        if self.test_modus_id is None:
            return False
        if self.test_bis is None or jetzt >= self.test_bis:
            self._protokoll(tr("Test beendet (Zeit um)"))
            self._beende_test()
            return False
        m = next((x for x in self.rollladen.modi if x.id == self.test_modus_id and x.aktiv), None)
        meldung = next((x for x in meldungen if x.modus_id == self.test_modus_id), None)
        if m is None or meldung is None:
            self._beende_test()
            return False
        meldung.aktiv = True
        meldung.automatik_gesteuert = False  # der Test gilt auch bei ausgeschalteter Automatik
        if m.typ == "manuell":
            meldung.pausiert = True
            meldung.position = None
        elif m.typ == "begrenzer":
            self._fuelle_begrenzer(m, meldung, BegrenzerEinstellungen.aus_dict(m.einstellungen))
        elif self.test_position is not None and not meldung.zwingend:  # bei Sturm fährt auch der Test nicht aus
            meldung.position = self.test_position
        elif meldung.position is None:
            meldung.position = self._test_standardposition(m, jetzt)
        lokal = self.test_bis.astimezone(self._zeitzone())
        meldung.grund = tr("{name}: TEST bis {lokal} (festgehalten)", name=m.name, lokal=f"{lokal:%H:%M}")
        meldungen.remove(meldung)
        meldungen.insert(0, meldung)
        return True

    async def async_schlummer_latch_setzen(self, position: int | None = None) -> None:
        """Testwerkzeug: setzt den Schlummermodus-Latch sofort (wie nach dem Ausloeser)."""
        modi = self._schlummer_modi()
        if not modi:
            raise ServiceValidationError(tr("{name} hat keinen Schlummermodus", name=self.rollladen.name))
        if position is not None and not 0 <= int(position) <= 100:
            raise ServiceValidationError(tr("Die Position muss zwischen 0 und 100 liegen"))
        jetzt = dt_util.utcnow()
        for m in modi:
            zust = self.schlummer[m.id]
            if zust.latch is not None:
                continue
            einst = self._schlummer_einstellungen(m)
            ziel = position if position is not None else einst.plan(self._jahreszeit(jetzt, einst).wert).position
            if ziel is None:  # Plan ausgeschaltet und nie ausgefüllt
                raise ServiceValidationError(tr("{name}: Für diese Jahreszeit ist keine Position eingestellt", name=self.rollladen.name))
            ziel = int(ziel)
            zust.setze(jetzt, jetzt, ziel, tr("Testweise gesetzt"))
            zust.war_gewinner = True
            self._schlummer_melde(m, zust)
        self.letztes_ziel = None
        await self._speichern()
        self._benachrichtige()
        self.anfordern()

    # --- Vorschau: was gilt zu einer anderen Uhrzeit? (nur Rechnen, kein Fahren, nichts wird gespeichert) -------

    def _vorschau_modus(self, m, meldung: ModusMeldung, t: datetime, sim_latch: dict[str, datetime],
                        kandidaten: dict[str, datetime]) -> None:
        zone = self._zeitzone()
        schluessel = f"{self.subentry.subentry_id}|{m.id}"
        if m.typ == "zeit":
            einst = ZeitEinstellungen.aus_dict(m.einstellungen)
            jahreszeit = self._jahreszeit(t, einst)
            plan = einst.plan(jahreszeit.wert)
            if plan.fenster_verhalten is not None:
                meldung.fenster_verhalten = plan.fenster_verhalten
            alternative = self._alt_zuletzt.get(m.id, False)
            ergebnis = werte_zeit_aus(einst, t, jahreszeit.wert, self._ereignisse, self._tagesart, zone, alternative, schluessel,
                                      self._helligkeit_vorschau(m.id))
            pause = self.zeit_pause_bis.get(m.id)
            if m.id in self.zeit_pause_hell:
                pausiert = not self._hell_pause_vorbei(m.id, ergebnis)
            else:
                pausiert = pause is not None and t < pause
            if pausiert:
                meldung.grund = tr("{name}: wartet nach Aufheben des Schlummermodus", name=m.name)
                return
            meldung.aktiv, meldung.position = ergebnis.aktiv, ergebnis.position
            if ergebnis.alternative_genutzt and plan.fenster_verhalten_alternativ is not None:
                meldung.fenster_verhalten = plan.fenster_verhalten_alternativ
            meldung.grund = f"{m.name}: {ergebnis.grund} ({jahreszeit.wert})"
        elif m.typ == "sonderzeitraum":
            z = self._zentrale()
            ergebnis = werte_sonderzeitraum_aus(
                SonderzeitraumEinstellungen.aus_dict(m.einstellungen), t, self._ereignisse, zone,
                z.get("land") or self.hass.config.country or "DE", z.get("bundesland") or None, schluessel,
            )
            meldung.aktiv, meldung.position = ergebnis.aktiv, ergebnis.position
            meldung.grund = f"{m.name}: {ergebnis.grund}"
        elif m.typ == "begrenzer":
            einst = BegrenzerEinstellungen.aus_dict(m.einstellungen)
            if einst.hat_wirkung and (einst.bedingung is None or self._alt_zuletzt.get(m.id, False)):
                meldung.aktiv = True
                self._fuelle_begrenzer(m, meldung, einst)
                meldung.grund = f"{m.name}: {einst.beschreibung()}"
        elif m.typ == "schlummer" and m.id in self.schlummer:
            einst = self._schlummer_einstellungen(m)
            zust = self.schlummer[m.id]
            plan = einst.plan(self._jahreszeit(t, einst).wert)
            if zust.latch is not None:
                meldung.aktiv, meldung.position = True, zust.latch.position
                meldung.grund = tr("{name}: bleibt zu", name=m.name)
            elif m.id in sim_latch:
                ende = ende_zeitpunkt(einst, sim_latch[m.id], self._ereignisse, zone, schluessel) if einst.ende else None
                if ende is not None and t >= ende:
                    del sim_latch[m.id]
                else:
                    meldung.aktiv, meldung.position = True, int(plan.position)
                    meldung.grund = tr("{name}: bleibt zu (seit {sim_latch})", name=m.name, sim_latch=f"{sim_latch[m.id].astimezone(zone):%H:%M}")
            if not meldung.aktiv:
                ausloeser = letzter_ausloeser(plan, t, self._ereignisse, zone, schluessel)
                tagesbeginn = t.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
                # Ausloeser vom Vortag gelten als schon erledigt (der echte Latch-Stand steht oben)
                if ausloeser is not None and ausloeser >= tagesbeginn and ausloeser_gueltig(
                    ausloeser, t, einst, self._ereignisse, zone, zust.verbraucht_ab
                ):
                    meldung.aktiv, meldung.position = True, int(plan.position)
                    meldung.grund = tr("{name}: Zufahren seit {astimezone}", name=m.name, astimezone=f"{ausloeser.astimezone(zone):%d.%m. %H:%M}")
                    kandidaten[m.id] = t
        elif m.typ == "manuell":
            if self.manuell_bis is not None and t < self.manuell_bis:
                meldung.aktiv, meldung.pausiert = True, True
                meldung.grund = tr("{name}: Pause läuft noch (bis {astimezone})", name=m.name, astimezone=f"{self.manuell_bis.astimezone(zone):%H:%M}")
        elif m.typ in ("hitzeschutz", "wetterschutz"):
            meldung.grund = tr("{name}: hängt von Sensorwerten ab und wird in der Vorschau nicht berechnet", name=m.name)

    def _vorschau_entscheidung(self, t: datetime, fenster_zustand: str, sim_latch: dict[str, datetime]):
        meldungen: list[ModusMeldung] = []
        kandidaten: dict[str, datetime] = {}
        for m in self.rollladen.modi:
            if not m.aktiv:
                continue
            meldung = ModusMeldung(
                modus_id=m.id, name=m.name, aktiv=False,
                automatik_gesteuert=m.automatik_gesteuert, fenster_verhalten=m.fenster_verhalten,
            )
            if self.modus_an.get(m.id, True):
                try:
                    self._vorschau_modus(m, meldung, t, sim_latch, kandidaten)
                except Exception:
                    _LOGGER.exception("%s: Vorschau für %s nicht berechenbar", self.rollladen.name, m.id)
                    meldung.aktiv, meldung.position = False, None
                    meldung.grund = tr("{name}: nicht berechenbar", name=m.name)
            else:
                meldung.grund = tr("{name}: ausgeschaltet", name=m.name)
            meldungen.append(meldung)
        entscheidung = entscheide(
            ArbiterEingang(
                meldungen=meldungen,
                fenster_zustand=fenster_zustand,
                fenster_aktion=self.rollladen.fenster_aktion(fenster_zustand),
                fenster_bei_automatik_aus=self.rollladen.fenster_bei_automatik_aus,
                automatik_an=self.automatik_an,
                standardposition=self.rollladen.standardposition,
                alarm_aktiv=False,
                aktuelle_position=None,
            )
        )
        if entscheidung.gewinner in kandidaten:  # der Schlummermodus gewinnt: sein Latch wuerde gesetzt
            sim_latch[entscheidung.gewinner] = t
        return entscheidung

    def vorschau(self, start: datetime, fenster_zustand: str = GESCHLOSSEN) -> dict[str, Any]:
        """Entscheidung zu ``start`` und der Verlauf des ganzen Tages in 5-Minuten-Schritten.

        Gerechnet wird mit dem aktuellen Stand (Schalter, Schlummermodus, Pausen); ein Latch, der im simulierten Tag
        neu gesetzt wuerde, wird im Verlauf mitgefuehrt. Es wird nichts gefahren und nichts gespeichert.
        """
        zone = self._zeitzone()
        namen = {m.id: m.name for m in self.rollladen.modi}

        def beschreibe(t: datetime, e) -> dict[str, Any]:
            return {
                "zeit": t.astimezone(zone).strftime("%H:%M"),
                "gewinner": e.gewinner,
                "modus": namen.get(e.gewinner) if e.gewinner else None,
                "position": e.position,
                "grund": e.grund,
            }

        sim_latch: dict[str, datetime] = {}
        tag0 = start.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
        verlauf: list[dict[str, Any]] = []
        punkt = None
        letzter = None
        for schritt in range(24 * 12):
            t = tag0 + timedelta(minutes=5 * schritt)
            if punkt is None and t > start:  # genauer Zeitpunkt mit dem Latch-Stand des Verlaufs bis dahin
                punkt = self._vorschau_entscheidung(start, fenster_zustand, dict(sim_latch))
            e = self._vorschau_entscheidung(t, fenster_zustand, sim_latch)
            if (e.gewinner, e.position) != letzter:
                verlauf.append(beschreibe(t, e))
                letzter = (e.gewinner, e.position)
        e = punkt or self._vorschau_entscheidung(start, fenster_zustand, dict(sim_latch))
        return {
            "zeitpunkt": start.astimezone(zone).strftime("%d.%m.%Y %H:%M"),
            "tagesart": self._tagesart(start.astimezone(zone).date()),
            "ergebnis": beschreibe(start, e) | {
                "min_position": e.min_position,
                "max_position": e.max_position,
                "spur": [{"modus": namen.get(s.modus_id, s.modus_id), "status": s.status} for s in e.spur],
            },
            "verlauf": verlauf,
        }

    # --- Berechnung ---------------------------------------------------------------

    def _cover_zustand(self):
        return self.hass.states.get(self.rollladen.cover.entity_id)

    def _aktuelle_position(self) -> int | None:
        zustand = self._cover_zustand()
        if zustand is None:
            return None
        pos = zustand.attributes.get("current_position")
        return int(pos) if isinstance(pos, (int, float)) else None

    @property
    def position_fuer_karte(self) -> int | None:
        """Position des Antriebs, wie sie die Karten zeigen (0 = zu)."""
        return self._logische_position()

    def _logische_position(self) -> int | None:
        """Position im Sinn der Einstellungen (0 = zu), auch bei invertiertem Antrieb."""
        pos = self._aktuelle_position()
        return 100 - pos if pos is not None and self.rollladen.cover.invertiert else pos

    @property
    def kann_position(self) -> bool:
        """Kann der Antrieb Positionen anfahren (Einstellung oder, solange offen, seine Fähigkeiten)?"""
        return self._hat_position()

    def _hat_position(self) -> bool:
        einstellung = self.rollladen.cover.position
        if einstellung is not None:
            return einstellung == "ja"
        zustand = self._cover_zustand()
        if zustand is None:
            return True
        return bool(int(zustand.attributes.get("supported_features", SET_POSITION)) & SET_POSITION)

    def _hat_stopp(self) -> bool:
        einstellung = self.rollladen.cover.stopp
        if einstellung is not None:
            return einstellung == "ja"
        zustand = self._cover_zustand()
        if zustand is None:
            return True
        return bool(int(zustand.attributes.get("supported_features", STOP)) & STOP)

    def _hat_fahrstatus(self) -> bool:
        """Meldet das Cover „oeffnet/schliesst“? Automatisch: sobald es einmal gemeldet wurde."""
        einstellung = self.rollladen.cover.fahrstatus
        if einstellung is not None:
            return einstellung == "ja"
        return self._fahrstatus_gesehen

    @property
    def simulierte_fahrt(self) -> str | None:
        """„opening“/„closing“ (Rollladen-Sicht), solange eine Fahrt nach Fahrzeit angenommen wird."""
        if self._hat_fahrstatus():
            return None  # dann zählt allein, was der Antrieb selbst meldet
        if self._sim_fahrt is not None and self._sim_fahrt[1] > dt_util.utcnow():
            return self._sim_fahrt[0]
        return None

    @property
    def geschaetzte_position(self) -> int | None:
        """Position während der Fahrt im Sinn des Antriebs; nie Grundlage für die Automatik."""
        if self._schaetzung is None:
            return None
        zustand = self._cover_zustand()
        if self._hat_fahrstatus() and (zustand is None or zustand.state not in ("opening", "closing")):
            return None
        stand = schaetze(self._schaetzung, self._aktuelle_position(), dt_util.utcnow())
        if self._schaetzung.haelt and (stand is None or (zustand is not None and zustand.state in ("opening", "closing"))):
            self._schaetzung = None  # neue Fahrt oder neue Meldung: der alte Stand gilt nicht mehr
            return None
        return stand

    def _beende_schaetzung(self) -> None:
        self._schaetzung = None
        if self._schaetz_takt is not None:
            self._schaetz_takt()
            self._schaetz_takt = None

    @callback
    def _schaetz_schritt(self, jetzt: datetime) -> None:
        f = self._schaetzung
        if f is None or schaetze(f, self._aktuelle_position(), dt_util.utcnow()) is None:
            self._beende_schaetzung()
        self._benachrichtige()

    def _beende_simulation(self) -> None:
        self._beende_schaetzung()
        self._sim_fahrt = None
        if self._sim_timer is not None:
            self._sim_timer()
            self._sim_timer = None

    def _starte_simulation(self, dienst: str, daten: dict[str, Any] | None) -> None:
        """Ohne Fahrstatus: nach einem Fahrbefehl gilt der Rollladen fuer die Fahrzeit als fahrend."""
        if dienst == "stop_cover":
            stand, gemeldet = self.geschaetzte_position, self._aktuelle_position()
            self._beende_simulation()
            if stand is not None and gemeldet is not None:
                # steht: ohne Zeitgrenze, bis der Antrieb etwas Neues meldet
                self._schaetzung = Fahrt(stand, gemeldet, stand, dt_util.utcnow(), 0.1, haelt=True)
            self._benachrichtige()
            return
        cover = self.rollladen.cover
        gemeldet = self._aktuelle_position()
        # läuft schon eine Schätzung, setzt die neue Fahrt dort an
        vorher = self.geschaetzte_position
        aktuell = vorher if vorher is not None else gemeldet
        ziel = (daten or {}).get("position")
        if dienst == "open_cover":
            original = "opening"
        elif dienst == "close_cover":
            original = "closing"
        elif dienst == "set_cover_position" and ziel is not None and aktuell is not None and ziel != aktuell:
            original = "opening" if ziel > aktuell else "closing"
        else:
            return
        richtung = original
        if cover.invertiert:
            richtung = "closing" if original == "opening" else "opening"
        fahrzeit = cover.fahrzeit_auf_s if richtung == "opening" else cover.fahrzeit_zu_s
        if not fahrzeit:
            return
        anteil = abs(ziel - aktuell) / 100 if dienst == "set_cover_position" and ziel is not None and aktuell is not None else 1.0
        dauer = max(fahrzeit * anteil, 1.0)
        self._beende_simulation()
        self._sim_fahrt = (richtung, dt_util.utcnow() + timedelta(seconds=dauer))
        if gemeldet is not None and aktuell is not None:
            ende = ziel if dienst == "set_cover_position" else (100 if original == "opening" else 0)
            # für „ganz auf/zu“ aus der Mitte dauert nur der Rest der Strecke
            dauer_ziel = max(fahrzeit * abs(ende - aktuell) / 100, 1.0)
            self._schaetzung = Fahrt(aktuell, gemeldet, int(ende), dt_util.utcnow(), dauer_ziel)
            self._schaetz_takt = async_track_time_interval(self.hass, self._schaetz_schritt, SCHAETZ_TAKT)
        self._sim_timer = async_call_later(self.hass, dauer, self._bei_simulation_ende)
        self._benachrichtige()

    @callback
    def _bei_simulation_ende(self, _zeit: datetime) -> None:
        self._sim_timer = None
        self._sim_fahrt = None  # die Schätzung hält das Ziel noch kurz, bis der Antrieb nachmeldet
        self._benachrichtige()

    async def async_berechne(self, fahren: bool = True) -> None:
        if self._gestoppt:
            return
        jetzt = dt_util.utcnow()
        rohwerte: dict[str, str | None] = {}
        for k in self.rollladen.kontakte:
            z = self.hass.states.get(k.entity_id)
            rohwerte[k.id] = z.state if z is not None else None
        fenster_zustand = self.tracker.aktualisiere(jetzt, rohwerte)
        if (naechster := self.tracker.naechster_wechsel()) is not None:
            self._plane_nachlauf(naechster)

        meldungen = self._modus_meldungen(jetzt)
        self.jahreszeit = self._jahreszeit_zur_anzeige(jetzt)
        if self._pruefe_pause_bei_neuer_fahrt(meldungen, fenster_zustand):
            meldungen = self._modus_meldungen(jetzt)
        self._zeige_geplante_fahrt(jetzt, meldungen, fenster_zustand)
        alarm = self._pruefe_alarm()
        self.entscheidung = entscheide(
            ArbiterEingang(
                meldungen=meldungen,
                fenster_zustand=fenster_zustand,
                fenster_aktion=self.rollladen.fenster_aktion(fenster_zustand),
                fenster_bei_automatik_aus=self.rollladen.fenster_bei_automatik_aus,
                automatik_an=self.automatik_an,
                standardposition=self.rollladen.standardposition,
                alarm=alarm,
                aktuelle_position=self._logische_position(),
            )
        )
        if self._schlummer_neubewerten(jetzt):
            meldungen = self._modus_meldungen(jetzt)
            self.entscheidung = entscheide(
                ArbiterEingang(
                    meldungen=meldungen,
                    fenster_zustand=fenster_zustand,
                    fenster_aktion=self.rollladen.fenster_aktion(fenster_zustand),
                    fenster_bei_automatik_aus=self.rollladen.fenster_bei_automatik_aus,
                    automatik_an=self.automatik_an,
                    standardposition=self.rollladen.standardposition,
                    alarm=alarm,
                    aktuelle_position=self._logische_position(),
                )
            )
        self._schlummer_festschreiben(jetzt)
        if fahren:
            await self._fahre(jetzt)
        await self._speichern()
        for zuhoerer in list(self._zuhoerer):
            zuhoerer()

    async def _fahre(self, jetzt: datetime) -> None:
        assert self.entscheidung is not None
        self.sperre_blockiert = None
        self.sperre_art = None
        self._staffel_wartet = None
        # Startphase: nach HA-Start kurz warten, bis Sensoren da sind
        if self._in_startphase(jetzt):
            self.fahrplan = None
            self._plane_nachlauf(self._fahrt_frei_ab)
            return
        if self.messung_laeuft:
            self.fahrplan = Fahrplan(None, tr("Messfahrt läuft"))
            return
        grund_gesperrt = self._sperrgrund()
        if grund_gesperrt and not self.entscheidung.gesperrt:
            self.fahrplan = Fahrplan(None, grund_gesperrt)
            return
        if self._korrektur_offen and self._neustart_korrektur(jetzt):
            return
        self._pruefe_nachfahrt(jetzt)
        self.fahrplan = plane_fahrbefehl(
            ziel=self.entscheidung.position,
            jetzt=jetzt,
            aktuell=None if self._trotzdem_senden else self._aktuelle_position(),
            letztes_ziel=self.letztes_ziel,
            letzter_befehl=self.letzter_befehl,
            mindest_aenderung=self.rollladen.mindest_aenderung_prozent,
            mindest_abstand_s=self._mindestabstand(self.entscheidung.gewinner),
            hat_position=self._hat_position(),
            invertiert=self.rollladen.cover.invertiert,
            ausnahme=self.entscheidung.gesperrt and self._alarm_frisch,
        )
        if self.fahrplan.wiederholen_um:
            self._plane_nachlauf(self.fahrplan.wiederholen_um)
        befehl = self.fahrplan.befehl
        if befehl is None:
            await self._stelle_lamellen(jetzt)
            um = self.fahrplan.wiederholen_um
            if um is not None and um != self._aufschub_gemeldet and not self.testbetrieb:
                self._aufschub_gemeldet = um
                self._protokoll(tr("Fahrt auf %s %% aufgeschoben: %s bis %s"), self.entscheidung.position,
                                self.fahrplan.grund, self._uhrzeit(um))
            return
        if (text := self._sperren_text(befehl)) is not None:
            self.sperre_blockiert = text
            self.fahrplan = Fahrplan(None, text)
            return
        wetter = any(m.id == self.entscheidung.gewinner and m.typ == "wetterschutz" for m in self.rollladen.modi)
        if not self.testbetrieb and (frei := self._motorschutz_bis(befehl, jetzt)) is not None:
            self.sperre_blockiert = self._motorschutz_text(frei)
            self.sperre_art = "motorschutz"
            self.fahrplan = Fahrplan(None, self.sperre_blockiert, wiederholen_um=frei)
            self._plane_nachlauf(frei)
            return
        if not (self.testbetrieb or self.entscheidung.gesperrt or wetter):  # Alarm und Wetterschutz warten nie
            spaeter = self.zentrale.staffel.warte_bis(self.subentry.subentry_id, self.zentrale.gruppen, jetzt)
            if spaeter is not None:
                self.fahrplan = Fahrplan(None, tr("wartet auf das versetzte Fahren der Gruppe"))
                self._staffel_wartet = befehl.ziel
                # erst melden, wenn der eigene Zeitpunkt feststeht (während der Sammelrunde gilt er für alle)
                if (self.zentrale.staffel.hat_platz(self.subentry.subentry_id)
                        and self._staffel_gemeldet != (befehl.ziel, spaeter)):
                    self._staffel_gemeldet = (befehl.ziel, spaeter)
                    self._protokoll(tr("%s aufgeschoben: wartet auf das versetzte Fahren der Gruppe bis %s"),
                                    befehl.dienst, self._uhrzeit(spaeter))
                self._plane_nachlauf(spaeter)
                return
        if self.testbetrieb:
            _LOGGER.debug("%s: Probebetrieb, würde fahren: %s", self.rollladen.name, befehl)
            return
        self._trotzdem_senden = False
        self._markiere_eigene_fahrt(befehl.ziel)
        if self.entscheidung.zwingend:
            self.letztes_ziel = befehl.ziel  # vorab: eine zweite Berechnung soll nicht noch einmal senden
        await self._sende(befehl)
        self.letztes_ziel = befehl.ziel
        self.letzter_befehl = jetzt
        self._alarm_frisch = False
        self._versuche = 0
        self._frost_runde = 0
        self._plane_verifikation(befehl)
        self._feuere(
            "cover_moved",
            {
                "entity_id": self.rollladen.cover.entity_id,
                "rollladen": self.rollladen.name,
                "position": befehl.ziel,
                "dienst": befehl.dienst,
                "grund": self.anzeige(self.entscheidung.grund),
                "modus": self.entscheidung.gewinner,
            },
        )
        self._protokoll("%s (%s)", befehl.dienst, self.entscheidung.grund)

    # --- Lamellen (Jalousie/Raffstore) ----------------------------------------------------

    @property
    def hat_lamellen(self) -> bool:
        zustand = self._cover_zustand()
        return (self.rollladen.behangtyp == "jalousie" and zustand is not None
                and bool(int(zustand.attributes.get("supported_features") or 0) & LAMELLEN_FAEHIG))

    async def async_lamellen(self, winkel: int) -> None:
        """Lamellen von Hand (Raum-Cover, Karte): zählt wie jede Handbedienung."""
        if not self.hat_lamellen:
            raise ServiceValidationError(tr("Der Antrieb bietet keine Lamellen-Verstellung an"))
        if self.messung_laeuft:
            raise ServiceValidationError(tr("Messfahrt läuft"))
        if (vorrang := self._vorrang_vor_hand()) is not None:
            raise ServiceValidationError(self.anzeige(vorrang))
        jetzt = dt_util.utcnow()
        if self.gesperrt_bis is not None:
            raise ServiceValidationError(tr("Bedienung gesperrt (Spielschutz)"))
        manuell = self._manuell_modus()
        if (manuell is not None and self.modus_an.get(manuell.id, True)) or self._schlummer_latch_aktiv():
            self._handbedienung("raum_cover", oeffnet=False)
        bis = jetzt + timedelta(seconds=15 + self._meldeverzoegerung_s())
        self._eigene_um, self._eigene_richtung, self._nachlauf_bis = jetzt, None, None
        self._eigene_fahrt_bis = max(self._eigene_fahrt_bis or bis, bis)
        self._lamellen_pruefung = None
        self._protokoll(tr("Handbefehl (Karte, Raum-Cover oder Gruppe): Lamellen %s %%"), winkel)
        await self.zentrale.fahrdienst.sende(
            "set_cover_tilt_position", {"entity_id": self.rollladen.cover.entity_id, "tilt_position": winkel}
        )
        self.anfordern()

    async def _stelle_lamellen(self, jetzt: datetime) -> None:
        """Lamellen stellen, sobald die Höhe stimmt und der Antrieb steht (``_fahre`` hat die Sperrgründe geprüft)."""
        e = self.entscheidung
        if self.rollladen.behangtyp != "jalousie" or e is None or e.position is None:
            return
        ziel = lamellen_ziel(e.lamellen, self.rollladen.lamellen_standard, self.rollladen.lamellen_leer, e.position)
        zustand = self._cover_zustand()
        if ziel is None or zustand is None or (e.sperren and not e.gesperrt):
            return
        if zustand.state in ("opening", "closing", "unavailable", "unknown"):
            return  # der nächste Zustand des Antriebs rechnet neu
        if self._hat_position():
            aktuell = self._logische_position()
            toleranz = max(self.rollladen.mindest_aenderung_prozent, 5)
            if aktuell is None or abs(aktuell - e.position) > toleranz:
                return
        elif self.letztes_ziel != (100 - e.position if self.rollladen.cover.invertiert else e.position):
            return
        # Solange die eigene Fahrt läuft, nicht: manche Antriebe melden erst das Ziel und dann die Fahrt,
        # und ein Wendebefehl hielte sie an
        if self._eigene_fahrt_bis is not None and jetzt < self._eigene_fahrt_bis:
            self._plane_nachlauf(self._eigene_fahrt_bis)
            return
        # Ohne „öffnet/schließt“ verrät nur die Fahrzeit, ob die Höhe schon fertig ist
        if not self.meldet_fahrstatus and self._fahrt_bis is not None and jetzt < self._fahrt_bis:
            self._plane_nachlauf(self._fahrt_bis)
            return
        merken = [e.position, ziel]
        stand = zustand.attributes.get("current_tilt_position")
        if lamellen_fertig(stand, ziel):
            self._lamellen_gestellt, self.lamellen_hinweis, self._lamellen_pruefung = merken, None, None
            return
        versuch = 0
        if self._lamellen_gestellt == merken:
            # Schon gesendet: nur die Fahrtkontrolle wiederholt, sonst nicht gegen die Hand stellen
            if self._lamellen_pruefung is None:
                return
            um, versuch = self._lamellen_pruefung
            if jetzt < um:
                self._plane_nachlauf(um)
                return
            if versuch >= self.zentrale.verifikation_versuche:
                self._lamellen_pruefung = None
                self.lamellen_hinweis = tr("Lamellen nicht angekommen: sollten auf {ziel} %, stehen auf {stand} %", ziel=ziel, stand=stand)
                self._protokoll("%s", self.lamellen_hinweis)
                return
            versuch += 1
        if not int(zustand.attributes.get("supported_features") or 0) & LAMELLEN_FAEHIG:
            if self.lamellen_hinweis is None:
                self.lamellen_hinweis = tr("Der Antrieb bietet in Home Assistant keine Lamellen-Verstellung an")
                self._protokoll("%s", self.lamellen_hinweis)
            return
        self.lamellen_hinweis = None
        if self.testbetrieb:
            _LOGGER.debug("%s: Probebetrieb, würde Lamellen auf %s %% stellen", self.rollladen.name, ziel)
            return
        # Manche Antriebe melden beim Verstellen „öffnet/schließt“: das ist unsere Fahrt, keine Handbedienung
        bis = jetzt + timedelta(seconds=15 + self._meldeverzoegerung_s())
        self._eigene_um, self._eigene_richtung, self._nachlauf_bis = jetzt, None, None
        self._eigene_fahrt_bis = max(self._eigene_fahrt_bis or bis, bis)
        self._lamellen_gestellt, self._lamellen_pruefung = merken, None
        if self.zentrale.verifikation_s > 0 and isinstance(stand, (int, float)):  # ohne Rückmeldung nicht prüfbar
            warte = max(self.zentrale.verifikation_s, 15) + self._meldeverzoegerung_s()
            self._lamellen_pruefung = (jetzt + timedelta(seconds=warte), versuch)
            self._plane_nachlauf(self._lamellen_pruefung[0])
        await self.zentrale.fahrdienst.sende(
            "set_cover_tilt_position", {"entity_id": self.rollladen.cover.entity_id, "tilt_position": ziel}
        )
        self._protokoll(tr("Lamellen auf %s %% (%s)"), ziel, e.grund)

    # --- Alarm-Eingänge -----------------------------------------------------------------

    def _alarme(self) -> list[AlarmEingang]:
        roh = self._zentrale().get("alarme") or []
        return [AlarmEingang.aus_dict(a) for a in roh if isinstance(a, dict)]

    def _pruefe_alarm(self) -> AlarmWirkung | None:
        """Der gerade geltende Alarm (oberster der Liste, der diesen Rollladen betrifft) oder ``None``.

        Beginnt oder endet ein Alarm oder wechselt er, wird das gemerkte Ziel vergessen, damit sicher neu gefahren
        wird; der erste Fahrbefehl eines Alarms unterliegt keiner Drosselung (Mindestabstand, Mindeständerung).
        """
        alarm = aktiver_alarm(
            self._alarme(), self.subentry.subentry_id,
            lambda entity_id: (z.state if (z := self.hass.states.get(entity_id)) is not None else None),
            markise=self.rollladen.behangtyp == "markise",
        )
        kennung = alarm.id if alarm else None
        if kennung != self._alarm_id:
            if alarm:
                self._protokoll(tr("Alarm „%s“ beginnt: Position %s %%"), alarm.anzeigename, alarm.position)
                eingestellt = next((a.position for a in self._alarme() if a.id == alarm.id), alarm.position)
                if eingestellt != alarm.position:
                    self._protokoll(tr("Alarm „%s“: eingestellt sind %s %%, nicht bestätigt – die Markise fährt ein"), alarm.anzeigename, eingestellt)
                self._melde("alarm", tr("„{anzeigename}“ beginnt, fährt auf {position} %", anzeigename=alarm.anzeigename, position=alarm.position)
                )
            else:
                self._protokoll(tr("Alarm ist vorbei – die Automatik rechnet neu"))
                if self._alarm_id is not None:
                    self._melde("alarm", tr("Alarm ist vorbei"))
            self._alarm_id = kennung
            self._alarm_frisch = alarm is not None
            self.letztes_ziel = None
        if alarm is None:
            return None
        return AlarmWirkung(
            name=alarm.anzeigename, position=int(alarm.position),
            ueberstimmt_min=alarm.ueberstimmt_min, ueberstimmt_max=alarm.ueberstimmt_max,
            ueberstimmt_fenster=alarm.ueberstimmt_fenster,
            zwingend=self.rollladen.behangtyp == "markise" and alarm.position == 0,
            weicht_wetter=(self.rollladen.behangtyp == "markise" and alarm.position != 0) or self.rollladen.wetter_ziel() == 100,
            lamellen=alarm.lamellen,
        )

    def _pruefe_nachfahrt(self, jetzt: datetime) -> None:
        """Markise bei Unwetter: Steht sie trotz Befehl nicht eingefahren (Funkfernbedienung, Schalter am Antrieb,
        Stopp), wird erneut gefahren – auch wenn die Handbedienung nicht erkannt wurde.

        Solange die Fahrtkontrolle prüft, wiederholt nur sie; gibt sie auf, ist auch hier Schluss.
        """
        stand = self._stand_fuer_wetter()
        if not self._wetter_zwingend() or self._am_wetterziel(stand):
            self._nachfahrten = 0
            return
        if stand is None or self.letztes_ziel is None or self._pruefung_um is not None:
            return
        if self._eigene_fahrt_bis is not None and jetzt < self._eigene_fahrt_bis:
            self._plane_nachlauf(self._eigene_fahrt_bis)  # erst ankommen lassen, dann nachsehen
            return
        zustand = self._cover_zustand()
        if (zustand is not None and zustand.state in ("opening", "closing")) or self._nachfahrten >= NACHFAHRTEN_MAX:
            return
        self._nachfahrten += 1
        self._protokoll(tr("%s: steht bei %s %%, erneuter Versuch %s von %s"), self._zwingend_wer(), stand, self._nachfahrten, NACHFAHRTEN_MAX)
        self.letztes_ziel = None

    def _stand_fuer_wetter(self) -> int | None:
        """Position im Sinn der Einstellungen; ohne Positionsmeldung aus „offen/geschlossen“."""
        stand = self._logische_position()
        zustand = self._cover_zustand()
        if stand is not None or zustand is None or zustand.state not in ("open", "closed"):
            return stand
        return 100 if (zustand.state == "open") != bool(self.rollladen.cover.invertiert) else 0

    def _am_wetterziel(self, stand: int | None) -> bool:
        """Dieselbe Toleranz wie bei der Fahrtkontrolle."""
        ziel = self.entscheidung.position if self.entscheidung is not None else None
        return stand is not None and ziel is not None and abs(stand - ziel) <= max(5, self.rollladen.mindest_aenderung_prozent)

    def _neustart_korrektur(self, jetzt: datetime) -> bool:
        """Positionskorrektur nach Neustart: Steht das Cover anders als beim letzten Fahrbefehl (z. B. nach einem
        Stromausfall oder weil ein Antrieb einen falschen Zustand wiederhergestellt hat), wird neu angefahren.

        Gibt ``True`` zurück, wenn noch gewartet wird (Cover nicht verfügbar). Ohne Positionsmeldung lässt sich
        die Abweichung nicht beurteilen: dann bleibt es beim gemerkten Ziel.
        """
        zustand = self._cover_zustand()
        if (zustand is None or zustand.state in ("unavailable", "unknown")) and self._korrektur_versuche < NEUSTART_KORREKTUR_VERSUCHE:
            self._korrektur_versuche += 1
            self.fahrplan = Fahrplan(None, tr("wartet nach dem Neustart auf das Cover"))
            self._plane_nachlauf(jetzt + timedelta(seconds=NEUSTART_KORREKTUR_WARTEN_S))
            return True
        self._korrektur_offen = False
        schwelle = self.rollladen.neustart_korrektur_prozent
        aktuell = self._aktuelle_position()
        if schwelle >= 100 or self.letztes_ziel is None or aktuell is None or not self._hat_position():
            return False
        abweichung = abs(aktuell - self.letztes_ziel)
        if abweichung > schwelle:
            self._protokoll(
                tr("Positionskorrektur nach Neustart: Cover steht auf %s %%, zuletzt gefahren auf %s %% (Abweichung %s %% > %s %%)"),
                aktuell, self.letztes_ziel, abweichung, schwelle,
            )
            self.letztes_ziel = None  # die Automatik fährt das berechnete Ziel neu an
        return False

    def _mindestabstand(self, gewinner: str | None) -> float:
        """Mindestabstand fuer den Modus, der gerade fahren will (sonst Standard des Rollladens)."""
        for m in self.rollladen.modi:
            if m.id == gewinner and m.mindest_abstand_s is not None:
                return m.mindest_abstand_s
        return self.rollladen.mindest_abstand_s

    def _sperrgrund(self) -> str | None:
        """Grund, warum gerade nicht automatisch gefahren werden darf (sonst ``None``)."""
        if not self.zentrale.hauptschalter_an:
            return tr("Hauptschalter aus")
        sperre = self.rollladen.sperr_entity
        if sperre:
            z = self.hass.states.get(sperre)
            if z is not None and z.state == "on":
                return tr("gesperrt durch {sperre}", sperre=sperre)
        return None

    async def _sende(self, befehl: Fahrbefehl) -> None:
        self._von_taster = False  # die Automatik fährt wieder: Grenzen gelten wieder ganz
        self._lamellen_gestellt = self._lamellen_pruefung = None  # beim Fahren drehen sie sich mit: neu stellen
        dienste = {"open": "open_cover", "close": "close_cover", "set_position": "set_cover_position"}
        daten: dict[str, Any] = {"entity_id": self.rollladen.cover.entity_id}
        if befehl.dienst == "set_position":
            daten["position"] = befehl.position
        if self._stopp_probe is not None and befehl is not self._stopp_probe.get("probe_befehl"):
            self._stopp_probe = None  # ein anderer Befehl (z. B. neues Ziel der Automatik) macht die Probe hinfällig
        self._letzter_befehl_obj = befehl
        self._zaehle_fahrt(befehl.ziel)
        self._starte_simulation(dienste[befehl.dienst], daten)
        await self.zentrale.fahrdienst.sende(dienste[befehl.dienst], daten)

    # --- Fahrzeit-Messung ------------------------------------------------------

    @property
    def meldet_fahrstatus(self) -> bool | None:
        """Meldet das Cover „öffnet/schließt“? ``None``: noch unbekannt (seit dem Einrichten nicht bewegt)."""
        einstellung = self.rollladen.cover.fahrstatus
        if einstellung is not None:
            return einstellung == "ja"
        if self._fahrstatus_gesehen:
            return True
        return False if self._bewegung_gesehen else None

    @property
    def fahrstatus_gesehen(self) -> bool:
        """Hat das Cover schon einmal „öffnet/schließt“ gemeldet? (Anzeige im Panel)"""
        return self._fahrstatus_gesehen

    @property
    def antriebstest_laeuft(self) -> bool:
        return self.antriebstest is not None and self.antriebstest.laeuft

    @property
    def messung_laeuft(self) -> bool:
        """Messfahrt (auch „Nur Fahrzeiten“): solange fährt die Automatik nicht, Bedienung bricht ab."""
        return self.antriebstest_laeuft

    async def _fahrzeit_zuruecksetzen(self) -> None:
        """Löscht Fahrzeit auf/zu (ohne Fahrstatus wird dieser wieder offen)."""
        if self.messung_laeuft:
            raise ServiceValidationError(tr("Die Messfahrt läuft noch – erst abbrechen."))
        self._protokoll(tr("Fahrzeiten zurückgesetzt"))
        daten = dict(self.subentry.data)
        cover = dict(daten.get("cover") or {})
        if cover.get("fahrzeit_auf_s") or cover.get("fahrzeit_zu_s"):
            cover["fahrzeit_auf_s"] = cover["fahrzeit_zu_s"] = None
            if cover.get("fahrstatus") == "nein":
                # ohne Fahrstatus sind Fahrzeiten Pflicht: wieder offen, sonst ließe sich nichts mehr speichern
                cover["fahrstatus"] = None
            daten["cover"] = cover
            self.hass.config_entries.async_update_subentry(self.entry, self.subentry, data=daten)  # laedt neu

    async def _messung_zeit(self, _zeit: datetime) -> None:
        self._messung_timer = None
        if self.antriebstest_laeuft:
            await self._test_ausfuehren(self.antriebstest.zeit(dt_util.utcnow()))

    # --- Messfahrt ------------------------------------------------------------------------

    async def async_antriebstest(
        self, aktion: str, fremd: str | None = None, hand: bool = False, keine_bedienung: bool = False,
        umfang: str = "komplett", durchlaeufe: int | None = None, pause_s: float | None = None,
        stoppuhr: bool = False,
    ) -> None:
        """Startet die Messfahrt, meldet „fertig“/„überspringen“ beim Schritt „von Hand“, „angekommen“
        (Stoppuhr), bricht ab oder leert die Fahrzeiten („fahrzeiten_leeren“)."""
        jetzt = dt_util.utcnow()
        if aktion == "fahrzeiten_leeren":
            await self._fahrzeit_zuruecksetzen()
            return
        if aktion == "start":
            if umfang not in UMFAENGE:
                raise ServiceValidationError(tr("Unbekannter Umfang: {umfang}", umfang=umfang))
            if self.messung_laeuft:
                raise ServiceValidationError(tr("Es läuft schon ein Test oder eine Messung."))
            zustand = self._cover_zustand()
            if zustand is None or zustand.state in ("unavailable", "unknown"):
                raise ServiceValidationError(tr("Das Cover ist nicht verfügbar."))
            if fremd:
                anderes = self.hass.states.get(fremd)
                if fremd == self.rollladen.cover.entity_id:
                    raise ServiceValidationError(tr("Als anderes Cover bitte einen anderen Rollladen wählen."))
                if not fremd.startswith("cover.") or anderes is None or anderes.state in ("unavailable", "unknown"):
                    raise ServiceValidationError(tr("Das andere Cover ist nicht verfügbar."))
            position = zustand.attributes.get("current_position")
            try:
                features = int(zustand.attributes.get("supported_features") or 0)
            except (TypeError, ValueError):
                features = 0
            self._verwerfe_wartenden()
            self._verwerfe_fahrtkontrolle()
            self.antriebstest = Antriebstest(
                invertiert=bool(self.rollladen.cover.invertiert),
                position_testen=bool(features & SET_POSITION) and isinstance(position, (int, float)),
                ha_position=bool(features & SET_POSITION), stopp_testen=bool(features & STOP),
                hand=bool(hand) and not keine_bedienung, keine_bedienung=bool(keine_bedienung), fremd=fremd or None,
                beobachten_s=self.zentrale.antriebstest_beobachten_s, fremd_s=self.zentrale.antriebstest_fremd_s,
                einstellung=dict(self.subentry.data.get("cover") or {}),
                umfang=umfang,
                durchlaeufe=min(5, max(1, int(durchlaeufe or (STANDARD_DURCHLAEUFE_FAHRZEIT if umfang == "fahrzeit" else 1)))),
                pause_s=min(900.0, max(30.0, float(pause_s if pause_s is not None else STANDARD_PAUSE_S))),
                stoppuhr=bool(stoppuhr) and umfang == "fahrzeit",
            )
            self._protokoll(tr("Messfahrt gestartet (%s)%s"), umfang, tr(", anderes Cover: {fremd}", fremd=fremd) if fremd else "")
            await self._test_ausfuehren(self.antriebstest.starten(jetzt, zustand.state, position))
        elif self.antriebstest_laeuft:
            if aktion in ("fertig", "ueberspringen"):
                if not self.antriebstest.wartet_auf_hand:
                    raise ServiceValidationError(tr("Der Test wartet gerade nicht auf die Bedienung von Hand."))
                await self._test_ausfuehren(self.antriebstest.weiter(jetzt, gefahren=aktion == "fertig"))
            elif aktion == "angekommen":
                if not self.antriebstest.wartet_auf_ankunft:
                    raise ServiceValidationError(tr("Der Test wartet gerade nicht auf „Angekommen“."))
                await self._test_ausfuehren(self.antriebstest.angekommen(jetzt))
            elif aktion == "abbrechen":
                await self._test_ausfuehren(self.antriebstest.abbrechen())
        self._melde_entitaeten()

    async def _test_ausfuehren(self, aktionen) -> None:
        eid = self.rollladen.cover.entity_id
        for a in aktionen:
            if a.art == "sende":
                if a.wert in ("open_cover", "close_cover"):
                    self._zaehle_fahrt(100 if a.wert == "open_cover" else 0)
                elif a.wert == "set_cover_position":
                    self._zaehle_fahrt((a.daten or {}).get("position", 50))
                await self.zentrale.fahrdienst.sende(a.wert, {"entity_id": eid, **(a.daten or {})})
            elif a.art == "fremd":
                await self._fremd_fahren(a.wert)
            elif a.art == "timer":
                if self._messung_timer is not None:
                    self._messung_timer()
                self._messung_timer = async_call_later(self.hass, a.wert, self._messung_zeit)
            elif a.art == "ende":
                if self._messung_timer is not None:
                    self._messung_timer()
                    self._messung_timer = None
                await self._antriebstest_ende()
        self._melde_entitaeten()

    def _koordinator_fuer(self, entity_id: str) -> RollladenKoordinator | None:
        for k in (getattr(self.entry, "runtime_data", None) or {}).values():
            if k is not self and k.rollladen.cover.entity_id == entity_id:
                return k
        return None

    async def _fremd_fahren(self, richtung: str) -> None:
        """Fährt das andere Cover hin (ganz in die Gegenrichtung) oder zurück an seinen Platz von vorher."""
        test = self.antriebstest
        if test is None or not test.fremd:
            return
        if richtung == "hin":
            z = self.hass.states.get(test.fremd)
            if z is None:
                return
            try:
                features = int(z.attributes.get("supported_features") or 0)
            except (TypeError, ValueError):
                features = 0
            pos = z.attributes.get("current_position")
            self._fremd_vorher = (test.fremd, z.state, pos, features)
            offen = pos > 50 if isinstance(pos, (int, float)) else z.state in ("open", "opening")
            dienst, ziel, daten = ("close_cover", 0, {}) if offen else ("open_cover", 100, {})
        else:
            if self._fremd_vorher is None:
                return
            _eid, zustand, pos, features = self._fremd_vorher
            self._fremd_vorher = None
            if isinstance(pos, (int, float)) and features & SET_POSITION:
                dienst, ziel, daten = "set_cover_position", round(pos), {"position": round(pos)}
            elif zustand in ("open", "opening"):
                dienst, ziel, daten = "open_cover", 100, {}
            else:
                dienst, ziel, daten = "close_cover", 0, {}
        anderer = self._koordinator_fuer(test.fremd)
        if anderer is not None:
            # für den anderen Rollladen ist das eine eigene Fahrt, keine Handbedienung
            anderer._markiere_eigene_fahrt(ziel)
            anderer._zaehle_fahrt(ziel)
        self._protokoll(tr("Messfahrt: anderes Cover %s: %s"), test.fremd, dienst)
        await self.zentrale.fahrdienst.sende(dienst, {"entity_id": test.fremd, **daten})

    async def _antriebstest_ende(self) -> None:
        t = self.antriebstest
        assert t is not None
        anzeige = t.anzeige()
        self.antriebstest_letzter = {**anzeige, "zeit": dt_util.utcnow().isoformat(), "schritte": []}
        if t.status != "fertig":
            self._markiere_eigene_fahrt()  # Meldungen nach dem Stopp gehören noch zum Test
        self.letztes_ziel = None  # danach wieder normal fahren: die Automatik berechnet neu
        await self._speichern()
        self._melde_entitaeten()
        self.anfordern()
        self._protokoll(tr("Messfahrt beendet: %s"), t.text)

    def antriebstest_anzeige(self) -> dict[str, Any]:
        """Zustand für Sensor und Panel: laufender Test, sonst der letzte."""
        t = self.antriebstest
        blockaden = list(reversed(self._blockaden[-10:]))  # neueste zuerst
        if t is not None and (t.laeuft or self.antriebstest_letzter is None):
            return {**t.anzeige(), "blockaden": blockaden}
        if self.antriebstest_letzter is None:
            return {"status": "bereit", "text": tr("Noch keine Messfahrt."), "wartet_auf_hand": False, "blockaden": blockaden}
        return {**self.antriebstest_letzter, "wartet_auf_hand": False, "blockaden": blockaden}

    # --- Positionssprünge ohne Befehl ----------------------------------------------------------

    def _beobachte_spruenge(self, alt, neu) -> None:
        if neu is None:
            return
        vorher = alt.attributes.get("current_position") if alt is not None else None
        if self._sprungwaechter.letzte is None and isinstance(vorher, (int, float)) and not isinstance(vorher, bool):
            self._sprungwaechter.letzte = float(vorher)  # Ausgangslage: der Stand vor der ersten Meldung
        jetzt = dt_util.utcnow()
        eigen = any(
            b is not None and jetzt < b
            for b in (self._eigene_fahrt_bis, self._eigene_fahrt_gesehen_bis, self._nachlauf_bis, self._fahrt_bis)
        ) or (  # kurz nach einem Befehl (auch Stopp oder von außen) ist es kein Sprung ohne Befehl
            self._befehl_um is not None
            and (jetzt - self._befehl_um).total_seconds() < self.zentrale.sprung_rueckkehr_s
        )
        treffer = self._sprungwaechter.meldung(jetzt, neu.state, neu.attributes.get("current_position"), eigen)
        if treffer is None:
            return
        vorher, wert = treffer
        self._spruenge = aufbewahren([*self._spruenge, jetzt], jetzt)
        self._protokoll(tr("Positionssprung ohne Befehl: %s %% -> %s %% und zurück"), f"{vorher:g}", f"{wert:g}")
        self.hass.async_create_task(self._speichern())
        async_dispatcher_send(self.hass, SIGNAL_PLAUSIBEL)

    @property
    def spruenge_anzahl(self) -> int:
        """Erkannte Positionssprünge ohne Befehl im Zeitraum des Plausibilitätshinweises."""
        return len(im_zeitraum(self._spruenge, dt_util.utcnow(), self.zentrale.sprung_hinweis_tage))

    @callback
    def _melde_entitaeten(self) -> None:
        for zuhoerer in list(self._zuhoerer):
            zuhoerer()

    # --- Fahrt-Verifikation -------------------------------------------------------------

    def _plane_verifikation(self, befehl: Fahrbefehl) -> None:
        if self._verifikation is not None:
            self._verifikation()
            self._verifikation = None
        self._pruefung_um = None
        verzoegerung = self.zentrale.verifikation_s
        if verzoegerung <= 0 or self._aktuelle_position() is None:
            return  # aus oder keine Positionsrueckmeldung
        fahrzeit = self.rollladen.cover.fahrzeit_zu_s if befehl.ziel <= 50 else self.rollladen.cover.fahrzeit_auf_s
        if fahrzeit:
            verzoegerung = max(verzoegerung, fahrzeit + 10)
        self._warte_auf_pruefung(verzoegerung + self._meldeverzoegerung_s())

    def _warte_auf_pruefung(self, sekunden: float, frost: bool = False) -> None:
        """Stellt den Wecker der Fahrtkontrolle (``frost``: dann erst nachschicken statt prüfen)."""
        if self._verifikation is not None:
            self._verifikation()
        self._pruefung_um = dt_util.utcnow() + timedelta(seconds=sekunden)
        self._pruefung_frost = frost
        self._verifikation = async_call_later(
            self.hass, sekunden, self._frost_nachversuch if frost else self._pruefe_fahrt
        )

    def _eigene_zu_dict(self) -> dict[str, Any]:
        """Das Fenster der eigenen Fahrt: ohne es hielte ein Neuladen die laufende Fahrt für die Hand."""
        def iso(z: datetime | None) -> str | None:
            return z.isoformat() if z else None

        return {
            "um": iso(self._eigene_um), "bis": iso(self._eigene_fahrt_bis), "gesehen_bis": iso(self._eigene_fahrt_gesehen_bis),
            "nachlauf_bis": iso(self._nachlauf_bis), "richtung": self._eigene_richtung,
        }

    def _lade_eigene_fahrt(self, daten: dict[str, Any] | None) -> None:
        def zeit(wert: str | None) -> datetime | None:
            return datetime.fromisoformat(wert) if wert else None

        try:
            daten = daten or {}
            um, bis, gesehen, nachlauf = (zeit(daten.get(k)) for k in ("um", "bis", "gesehen_bis", "nachlauf_bis"))
        except (AttributeError, TypeError, ValueError):
            return
        self._eigene_um, self._eigene_fahrt_bis, self._eigene_fahrt_gesehen_bis, self._nachlauf_bis = um, bis, gesehen, nachlauf
        self._eigene_richtung = daten.get("richtung")

    def _kontrolle_zu_dict(self) -> dict[str, Any] | None:
        befehl, um = self._letzter_befehl_obj, self._pruefung_um
        if self._stopp_probe is not None:
            befehl = self._stopp_probe["befehl"]  # nach dem Neuladen gilt wieder der ursprüngliche Befehl
        if befehl is None or um is None:
            return None
        return {
            "dienst": befehl.dienst, "position": befehl.position, "ziel": befehl.ziel, "um": um.isoformat(),
            "frost": self._pruefung_frost, "versuche": self._versuche, "frost_runde": self._frost_runde,
            "probe": befehl is self._probe_fuer or self._stopp_probe is not None,  # nur einmal je Befehl, auch nach dem Neuladen
        }

    def _lade_kontrolle(self, daten: dict[str, Any] | None) -> None:
        """Offene Fahrtkontrolle nach Neuladen oder Neustart fortsetzen."""
        if not daten:
            return
        try:
            befehl = Fahrbefehl(daten["dienst"], daten.get("position"), int(daten["ziel"]))
            um = datetime.fromisoformat(daten["um"])
            versuche, frost_runde = int(daten.get("versuche", 0)), int(daten.get("frost_runde", 0))
        except (KeyError, TypeError, ValueError):
            return
        self._letzter_befehl_obj = befehl
        self._probe_fuer = befehl if daten.get("probe") else None
        self._versuche, self._frost_runde = versuche, frost_runde
        # nach einem Neustart erst prüfen, wenn Cover und Sensoren wieder da sind
        # (dann auch erst, nachdem die Automatik nach der Startphase neu entschieden hat)
        fruehestens = 5 if self.hass.state is CoreState.running else self.rollladen.start_wartezeit_s + 10
        self._warte_auf_pruefung(max(fruehestens, (um - dt_util.utcnow()).total_seconds()), bool(daten.get("frost")))

    def _warte_auf_cover(self, frost: bool = False) -> None:
        """Cover (noch) nicht verfügbar: höchstens eine Stunde lang jede Minute nachsehen, dann aufgeben."""
        if self._eigene_um is not None and dt_util.utcnow() - self._eigene_um > timedelta(hours=1):
            self._protokoll(tr("Fahrtkontrolle beendet: Cover seit über einer Stunde nicht verfügbar"))
            self._verwerfe_fahrtkontrolle()
            return
        self._warte_auf_pruefung(60, frost=frost)

    async def _kontrolle_ueberholt(self, befehl: Fahrbefehl) -> bool:
        """Will die Automatik inzwischen etwas anderes? Dann wird der alte Befehl nicht mehr nachgeschickt."""
        ziel = self.entscheidung.position
        if ziel is None:
            if self.automatik_an:
                return False  # ein Modus pausiert nur: die letzte Fahrt gilt weiter
        else:
            antrieb = antriebs_ziel(ziel, bool(self.rollladen.cover.invertiert), self._hat_position())
            if abs(antrieb - befehl.ziel) <= max(5, self.rollladen.mindest_aenderung_prozent):
                return False
        self._protokoll(tr("Fahrtkontrolle für %s %% entfällt: Die Automatik will inzwischen etwas anderes"), befehl.ziel)
        self._verwerfe_fahrtkontrolle()
        if self.letztes_ziel == befehl.ziel:
            self.letztes_ziel = None  # falls sie doch dorthin zurück will, fährt sie neu
        self.anfordern()
        await self._speichern()
        return True

    async def _pruefe_fahrt(self, _zeit: datetime) -> None:
        self._verifikation = self._pruefung_um = None
        befehl = self._letzter_befehl_obj
        if befehl is None or self.testbetrieb:
            self._stopp_probe = None
            return
        if self.manuell_bis is not None and self.manuell_bis > dt_util.utcnow() and not self._wetter_zwingend():
            return  # manuelle Pause: nicht gegen die Handbedienung arbeiten
        zustand = self._cover_zustand()
        position = self._aktuelle_position()
        if self.entscheidung is None or position is None:
            self._warte_auf_cover()
            return
        if zustand is not None and zustand.state in ("opening", "closing"):
            self._warte_auf_pruefung(30)  # faehrt noch
            return
        if self._stopp_probe is not None and befehl is self._stopp_probe["probe_befehl"]:
            befehl = await self._werte_probe_aus(position)
            if befehl is None:
                return
        if abs(position - befehl.ziel) <= 5:
            return  # erreicht
        if await self._kontrolle_ueberholt(befehl) or self._wiederholung_gesperrt(befehl):
            return
        if (frei := self._motorschutz_bis(befehl, dt_util.utcnow())) is not None:
            self._warte_auf_pruefung((frei - dt_util.utcnow()).total_seconds() + 1)
            await self._speichern()
            return
        temp = self._aussen_temp()
        frost = temp is not None and temp <= self.zentrale.frost_grenze
        if await self._starte_probe(befehl, position):  # auch bei Frost: erst wenn die Probe nicht weiterkommt, gilt der Frostfall
            return
        bei = tr(" bei {temp} °C", temp=f"{temp:g}").replace(".", ",") if temp is not None else ""
        festgefroren_gemeldet = False
        if self._versuche == 0 and self._frost_runde == 0:
            self._merke_blockade(befehl.ziel, position, temp, frost)
            if frost:
                # nicht gegen einen festgefrorenen Rollladen anfahren: Hinweis, verzögerte Versuche zum Antauen
                nicht_hand = befehl is self._probe_fuer  # die Probe lief: von Hand war es nicht
                self._protokoll(
                    tr("Blockade%s: Position %s %% statt %s %% - Frost oder Hindernis") if nicht_hand
                    else tr("Blockade%s: Position %s %% statt %s %% - Frost, Hindernis oder von Hand angehalten"),
                    bei, position, befehl.ziel, stufe=logging.WARNING,
                )
                self._melde("fahrt",
                    tr("vermutlich festgefroren oder blockiert: sollte auf {ziel} %, steht auf {position} %{bei}", ziel=befehl.ziel, position=position, bei=bei) if nicht_hand
                    else tr("gestoppt (Frost, Hindernis oder von Hand angehalten): sollte auf {ziel} %, steht auf {position} %{bei}", ziel=befehl.ziel, position=position, bei=bei),
                )
                festgefroren_gemeldet = True
            else:
                self._protokoll(tr("Blockade%s: Position %s %% statt %s %%"), bei, position, befehl.ziel,
                                stufe=logging.WARNING)
        # Bei Frost höchstens die eingestellten schnellen Wiederholungen (Standard keine), danach verzögerte
        erlaubt = self.zentrale.verifikation_versuche
        if frost:
            erlaubt = min(self.zentrale.frost_schnell, erlaubt)
        if self._versuche < erlaubt:
            self._versuche += 1
            self._markiere_eigene_fahrt(befehl.ziel)
            self._protokoll(
                tr("Position %s %% statt %s %% - Befehl wird wiederholt (%s. Versuch)"),
                position, befehl.ziel, self._versuche, stufe=logging.WARNING,
            )
            await self._sende(befehl)
            self._warte_auf_pruefung(self.zentrale.verifikation_s)
            await self._speichern()
            return
        if frost and self.zentrale.verifikation_versuche > 0 and self._frost_runde < self.zentrale.frost_versuche:
            pause_s = self.zentrale.frost_pause_min * 60 * 2**self._frost_runde
            self._frost_runde += 1
            self._protokoll(
                tr("Frost, Position %s %% statt %s %% - naechster Versuch in %s Min. (%s. Frost-Versuch)"),
                position, befehl.ziel, round(pause_s / 60), self._frost_runde, stufe=logging.WARNING,
            )
            self._warte_auf_pruefung(pause_s, frost=True)
            await self._speichern()
            return
        self._nachfahrten = NACHFAHRTEN_MAX  # auch der Wetterschutz fährt nicht weiter gegen die Blockade
        self._protokoll(
            tr("Position %s %% statt %s %% nach %s Versuchen"), position, befehl.ziel, self._versuche + self._frost_runde,
            stufe=logging.ERROR,
        )
        if not festgefroren_gemeldet:  # sonst gleich zwei Meldungen zum selben Fehlschlag
            self._melde("fahrt",
                tr("sollte auf {ziel} %, steht auf {position} % (nach {frost_runde} Versuchen)", ziel=befehl.ziel, position=position, frost_runde=self._versuche + self._frost_runde),
            )
        self._feuere(
            "cover_failed",
            {
                "entity_id": self.rollladen.cover.entity_id,
                "rollladen": self.rollladen.name,
                "requested": befehl.ziel,
                "actual": position,
                "versuche": self._versuche + self._frost_runde,
                "frost": frost,
            },
        )
        await self._speichern()
        # Es wird nicht erneut versucht (auch nicht beim naechsten Durchlauf): erst ein neues Ziel faehrt wieder

    async def _starte_probe(self, befehl: Fahrbefehl, position: int) -> bool:
        """Stopp vor dem Ziel bei einem Antrieb mit Bedienung am Antrieb: kurze Probe-Fahrt, ob er nur angehalten wurde."""
        if (
            self._stopp_probe is not None or befehl is self._probe_fuer or self._versuche or self._frost_runde
            or self.rollladen.cover.handbedienung == "befehle" or not self._hat_position()
            or (self.entscheidung is not None and self.entscheidung.gesperrt) or self._wetter_zwingend()
        ):
            return False  # Alarm und Wetterschutz fahren nicht probeweise, sondern wiederholen wie bisher
        probe = plane_probe(position, befehl.ziel, self.zentrale.stopp_probe_prozent)
        if probe is None:
            return False
        self._probe_fuer = befehl
        dauer = self._eigene_fahrt_dauer_s(probe)
        probe_befehl = Fahrbefehl("set_position", probe, probe)
        self._stopp_probe = {"befehl": befehl, "probe_befehl": probe_befehl, "stopp": position, "probe": probe,
                             "bis": dt_util.utcnow() + timedelta(seconds=dauer)}
        self._protokoll(tr("Stopp bei %s %% statt %s %%: Probe-Fahrt auf %s %% (von Hand angehalten oder Hindernis?)"),
                        position, befehl.ziel, probe, stufe=logging.WARNING)
        self._markiere_eigene_fahrt(probe)
        await self._sende(probe_befehl)
        self._warte_auf_pruefung(dauer)
        await self._speichern()
        return True

    async def _werte_probe_aus(self, position: int) -> Fahrbefehl | None:
        """Ergebnis der Probe-Fahrt. Bei Hindernis: der ursprüngliche Befehl (die Fahrtkontrolle läuft weiter), sonst ``None``."""
        probe = self._stopp_probe
        if probe is None:
            return None
        rest = (probe["bis"] - dt_util.utcnow()).total_seconds()
        if rest > 0:
            self._warte_auf_pruefung(rest + 1)  # die Meldung des Antriebs kann noch kommen
            return None
        self._stopp_probe = None
        befehl = probe["befehl"]
        urteil = urteil_stopp(probe["stopp"], probe["probe"], position)
        invertiert = bool(self.rollladen.cover.invertiert)
        oeffnet = (befehl.ziel > probe["stopp"]) != invertiert  # im Sinn des Rollladens, wie die normale Erkennung
        if urteil == "anders":
            self._protokoll(tr("Bewegung während der Probe-Fahrt (%s %% statt %s %%): Handbedienung, keine Rückfahrt"),
                            position, probe["probe"], stufe=logging.WARNING)
            self._verwerfe_fahrtkontrolle()
            self._handbedienung("extern", oeffnet=(position > probe["stopp"]) != invertiert)
            await self._speichern()
            return None
        if urteil == "hindernis":
            self._protokoll(tr("Hindernis bei %s %%: Die Probe-Fahrt auf %s %% kam nicht weiter"), probe["stopp"], probe["probe"],
                            stufe=logging.WARNING)
            self._letzter_befehl_obj = befehl
            return befehl
        self._protokoll(tr("Von Hand angehalten bei %s %%: Der Rollladen ließ sich weiterfahren, er fährt zurück"), probe["stopp"])
        self._verwerfe_fahrtkontrolle()  # kein Nachfahren gegen die Hand
        self._handbedienung("extern", oeffnet=oeffnet)
        rueck = Fahrbefehl("set_position", probe["stopp"], probe["stopp"])
        alarm = self.entscheidung is not None and self.entscheidung.gesperrt
        if (sperre := (None if alarm else self._sperrgrund()) or self._sperren_text(rueck)
                or (tr("Motorschutz") if self._motorschutz_bis(rueck, dt_util.utcnow()) is not None else None)) is not None:
            self._protokoll(tr("Rückfahrt an die Stopp-Position entfällt: %s"), sperre)
        else:
            self._markiere_eigene_fahrt(probe["stopp"])
            await self._sende(rueck)
        self._verwerfe_fahrtkontrolle()
        await self._speichern()
        return None

    def _aussen_temp(self) -> float | None:
        """Außentemperatur der Zentrale (°C), ohne gültigen Messwert None."""
        entity_id = self._zentrale().get("aussentemperatur_entity")
        zustand = self.hass.states.get(entity_id) if entity_id else None
        try:
            wert = float(zustand.state) if zustand is not None else None
        except ValueError:
            return None
        return wert if wert is not None and math.isfinite(wert) else None

    def _merke_blockade(self, ziel: int, position: float, temp: float | None, frost: bool) -> None:
        """Fahrt hat ihr Ziel nicht erreicht: mit Temperatur aufheben (zeigt, ob es am Frost liegt).

        Gespeichert in der Sicht der Anzeige (bei invertierten Antrieben umgerechnet), wie Karten und Editor.
        """
        if self.rollladen.cover.invertiert:
            ziel, position = 100 - ziel, 100 - position
        self._blockaden = [*self._blockaden, {
            "zeit": dt_util.utcnow().isoformat(), "ziel": ziel, "position": position, "temp": temp, "frost": frost,
            "anzeige": True,
        }][-BLOCKADEN_MAX:]
        self._melde_entitaeten()

    async def _frost_nachversuch(self, _zeit: datetime) -> None:
        """Verzoegerter Nachversuch bei Frost; danach wird die Position wieder geprueft."""
        self._verifikation = self._pruefung_um = None
        befehl = self._letzter_befehl_obj
        if befehl is None or self.testbetrieb:
            return
        if self.manuell_bis is not None and self.manuell_bis > dt_util.utcnow():
            return  # manuelle Pause: nicht gegen die Handbedienung arbeiten
        if self.entscheidung is None or self._aktuelle_position() is None:
            self._warte_auf_cover(frost=True)
            return
        if await self._kontrolle_ueberholt(befehl) or self._wiederholung_gesperrt(befehl):
            return
        if (frei := self._motorschutz_bis(befehl, dt_util.utcnow())) is not None:
            self._warte_auf_pruefung((frei - dt_util.utcnow()).total_seconds() + 1, frost=True)
            await self._speichern()
            return
        self._markiere_eigene_fahrt(befehl.ziel)
        self._protokoll(tr("Frost-Nachversuch (%s. Versuch)"), self._frost_runde, stufe=logging.WARNING)
        await self._sende(befehl)
        self._warte_auf_pruefung(self.zentrale.verifikation_s)
        await self._speichern()

    @callback
    def _plane_nachlauf(self, zeitpunkt: datetime) -> None:
        """Zu einem bestimmten Zeitpunkt noch einmal berechnen (Wartezeit gegen Doppelmeldungen, Mindestabstand)."""
        if self._gestoppt:
            return
        if self._wiederholen is not None:
            if self._wiederholen_um is not None and self._wiederholen_um <= zeitpunkt:
                return  # der frühere Zeitpunkt bleibt; dort wird ohnehin neu geplant
            self._wiederholen()
        self._wiederholen_um = zeitpunkt
        verzoegerung = max((zeitpunkt - dt_util.utcnow()).total_seconds(), 0) + 0.1
        self._wiederholen = async_call_later(self.hass, verzoegerung, self._nachlauf)

    async def _nachlauf(self, _zeit: datetime) -> None:
        self._wiederholen = None
        await self.async_berechne()

    # --- Zentrale Einstellungen -----------------------------------------------------

    def _zentrale(self) -> dict[str, Any]:
        return dict(self.entry.options or {})

    def _zeitzone(self) -> ZoneInfo:
        return ZoneInfo(self.hass.config.time_zone)

    def _ereignisse(self, tag: date) -> dict[str, datetime | None]:
        if tag not in self._ereignis_cache:
            if len(self._ereignis_cache) > 40:
                self._ereignis_cache.clear()
            self._ereignis_cache[tag] = ereignis_zeiten(
                tag, self.hass.config.latitude, self.hass.config.longitude, self._zeitzone()
            )
        return self._ereignis_cache[tag]

    def _tagesart(self, tag: date) -> str:
        z = self._zentrale()
        land = z.get("land") or self.hass.config.country or "DE"
        return tagesart(tag, land, z.get("bundesland") or None)

    # --- Jahreszeit und Temperaturhistorie ---------------------------------------------

    @callback
    def _bei_temp_takt(self, _jetzt: datetime) -> None:
        self.hass.async_create_task(self.async_aktualisiere_temp7())

    async def async_aktualisiere_temp7(self) -> None:
        """7-Tage-Schnitt der Aussentemperatur aus der Historie (Recorder) berechnen."""
        entity_id = self._zentrale().get("aussentemperatur_entity")
        if not entity_id or "recorder" not in self.hass.config.components:
            return
        try:
            from homeassistant.components.recorder import get_instance, history

            bis = dt_util.utcnow()
            von = bis - timedelta(days=7)
            zustaende = await get_instance(self.hass).async_add_executor_job(
                history.get_significant_states, self.hass, von, bis, [entity_id], None, True, False
            )
            punkte: list[tuple[datetime, float]] = []
            for z in zustaende.get(entity_id, []):
                try:
                    punkte.append((z.last_changed, float(z.state)))
                except (TypeError, ValueError):
                    continue
            schnitt = zeitgewichteter_mittelwert(punkte, von, bis)
            if schnitt is not None:
                self.temp7 = schnitt
        except Exception:
            _LOGGER.debug("%s: Temperaturhistorie nicht lesbar", self.rollladen.name, exc_info=True)

    @property
    def hat_jahreszeit(self) -> bool:
        return any(m.aktiv and m.typ in ("zeit", "schlummer") for m in self.rollladen.modi)

    @property
    def jahreszeit_info(self) -> str:
        return f"{self.jahreszeit.wert} ({self.jahreszeit.grund})" if self.jahreszeit else ""

    def _jahreszeit_zur_anzeige(self, jetzt: datetime):
        """Sommer/Winter für Karte und Sensor: aus dem ersten eingeschalteten Zeit-Modus, sonst dem Schlummermodus.

        Ist alles ausgeschaltet, gilt trotzdem deren Einstellung: Die Jahreszeit hängt nicht am Schalter.
        """
        modi = [m for m in self.rollladen.modi if m.aktiv and m.typ in ("zeit", "schlummer")]
        for m in sorted(modi, key=lambda m: (not self.modus_an.get(m.id, True), m.typ != "zeit")):
            klasse = ZeitEinstellungen if m.typ == "zeit" else SchlummerEinstellungen
            try:
                return self._jahreszeit(jetzt, klasse.aus_dict(m.einstellungen))
            except Exception:
                _LOGGER.exception("%s: Jahreszeit für %s nicht berechenbar", self.rollladen.name, m.id)
        return None

    def _jahreszeit(self, jetzt: datetime, einst: ZeitEinstellungen):
        tag = jetzt.astimezone(self._zeitzone()).date()
        e = self._ereignisse(tag)
        auf, unter = e.get("sunriseStart"), e.get("sunsetEnd")
        laenge = (unter - auf).total_seconds() / 3600 if auf and unter else None
        zustand = None
        if einst.jahreszeit_entitaet:
            s = self.hass.states.get(einst.jahreszeit_entitaet)
            zustand = s.state if s is not None else None
        j = self._zentrale().get("jahreszeit", {})
        return bestimme_jahreszeit(
            einst.jahreszeit_modus, laenge, self.temp7, zustand,
            j.get("sommer_ab_h", 14.5), j.get("winter_bis_h", 9.5), j.get("temperatur_schwelle", 15.0),
        )

    def _alternative_aktiv(self, modus_id: str, jetzt: datetime, ignorieren_s: float = 0) -> bool:
        gruppe = self.konditionen.get(modus_id)
        if gruppe is None:
            return False
        zustaende: dict[str, str | None] = {}
        geaendert: dict[str, datetime] = {}
        for entity_id in gruppe.gruppe.entity_ids():
            z = self.hass.states.get(entity_id)
            zustaende[entity_id] = z.state if z is not None else None
            if z is not None:
                geaendert[entity_id] = z.last_changed
        ignorieren = False
        if ignorieren_s and self._fahrt_bis is not None:
            frei = self._fahrt_bis + timedelta(seconds=ignorieren_s)
            if jetzt < frei:
                ignorieren = True
                self._plane_nachlauf(frei)  # dann zählt wieder, was der Sensor meldet
        aktiv = gruppe.aktualisiere(jetzt, zustaende, ignorieren=ignorieren, geaendert=geaendert)
        self._alt_zuletzt[modus_id] = aktiv
        if (wechsel := gruppe.naechster_wechsel()) is not None:
            self._plane_nachlauf(wechsel)
        return aktiv

    # --- Modus-Meldungen ---------------------------------------------------------------

    # --- Hitzeschutz ---------------------------------------------------------------------

    # --- Wetterschutz --------------------------------------------------------------------

    def _wetter_modi(self) -> list:
        return [m for m in self.rollladen.modi if m.aktiv and m.typ == "wetterschutz" and m.id in self.wetter]

    def _wetter_quellen(self, einst: WetterschutzEinstellungen) -> dict[str, Any]:
        """Sensoren dieses Rollladens, sonst die der zentralen Wetterstation."""
        z = self._zentrale()
        return {
            "boeen": einst.boeen_entity or z.get("wetter_boeen_entity") or None,
            "regen": einst.regen_entity or z.get("wetter_regen_entity") or None,
            "blitz": einst.blitz_entity or z.get("wetter_blitz_entity") or None,
            "blitz_zeit": einst.blitz_zeit_entity or z.get("wetter_blitz_zeit_entity") or None,
            "hagel": einst.hagel_entity or z.get("wetter_hagel_entity") or None,
            "warnungen": list(einst.warn_entities or z.get("wetter_warn_entities") or []),
        }

    def _wetter_entitaeten(self, einst: WetterschutzEinstellungen) -> list[str]:
        q = self._wetter_quellen(einst)
        return [e for k, e in q.items() if k != "warnungen" and e] + warnquellen.beobachtete(self.hass, q["warnungen"])

    def _hagel(self, quellen: dict[str, Any], stichwort: str) -> tuple[bool | None, str]:
        """Liegt eine Hagelwarnung an? Binärsensor ``on`` oder eine aktive Warnung, deren Texte das Stichwort nennen.

        ``None``: keine Quelle eingerichtet oder alle nicht verfügbar.
        """
        verfuegbar = False
        if quellen["hagel"]:
            z = self.hass.states.get(quellen["hagel"])
            if z is not None and z.state not in ("unavailable", "unknown"):
                verfuegbar = True
                if z.state == "on":
                    return True, tr("Hagelsensor {quellen} ist an", quellen=quellen['hagel'])
        gefunden = warnquellen.passende(self.hass, quellen["warnungen"], stichwort)
        if gefunden:
            return True, tr("Warnung: {warnung}", warnung=gefunden[0])
        if gefunden is None and warnquellen.ohne_ueberschrift(self.hass, quellen["warnungen"]):
            return None, ""
        return (False, "") if verfuegbar or gefunden is not None else (None, "")

    def _warnungen_je_art(self, quellen: dict[str, Any]) -> dict[str, str | None]:
        """Für „auch bei Warnung“: Überschrift, "" (keine passende) oder ``None`` (nicht verfügbar); ohne Warnsensoren leer."""
        if not quellen["warnungen"]:
            return {}
        ergebnis: dict[str, str | None] = {}
        for art in ("sturm", "gewitter", "regen"):
            gefunden = warnquellen.passende(self.hass, quellen["warnungen"], warnungen.stichwort_fuer(art, self._zentrale()))
            ergebnis[art] = None if gefunden is None else (gefunden[0] if gefunden else "")
        return ergebnis

    def _wetter_einstellungen(self, modus) -> WetterschutzEinstellungen:
        try:
            return WetterschutzEinstellungen.aus_dict(wetter_mit_zentrale(modus.einstellungen, self._zentrale()))
        except (AttributeError, KeyError, TypeError, ValueError):
            return WetterschutzEinstellungen()

    def _ausgefallene_quellen(
        self, einst: WetterschutzEinstellungen, q: dict[str, Any], ein: WetterEingaben
    ) -> frozenset[str]:
        """Auslöser, deren eingerichtete Quelle gerade fehlt. Die Blitzentfernung meldet ohne Blitz „unbekannt“
        (z. B. Blitzortung): Dort zählt nur „nicht verfügbar“."""
        arten = {art for art, wert in (("sturm", ein.boeen), ("regen", ein.regen)) if wert is None and art not in ein.ohne_sensor}
        if q["blitz"] and ((z := self.hass.states.get(q["blitz"])) is None or z.state == "unavailable"):
            arten.add("gewitter")
        # Eine Warnung, deren Überschrift fehlt, ist kein Ausfall: Man weiß nur nicht, wovor sie warnt
        unlesbar = bool(q["warnungen"]) and warnquellen.ohne_ueberschrift(self.hass, q["warnungen"])
        hagelsensor = self.hass.states.get(q["hagel"]) if q["hagel"] else None
        if (q["hagel"] and (hagelsensor is None or hagelsensor.state == "unavailable")) or (
            ein.hagel is None and q["warnungen"] and not unlesbar
        ):
            arten.add("hagel")
        if not unlesbar:
            arten |= {a.art for a in einst.ausloeser if a.bei_warnung and a.art in ein.warnungen and ein.warnungen[a.art] is None}
        return frozenset(arten)

    def _wetter_meldung(self, m, meldung: ModusMeldung, jetzt: datetime) -> tuple[datetime, str] | None:
        einst = self._wetter_einstellungen(m)
        q = self._wetter_quellen(einst)
        blitz_zeit = None
        if q["blitz_zeit"] and (z := self.hass.states.get(q["blitz_zeit"])) is not None:
            blitz_zeit = dt_util.parse_datetime(z.state) if z.state not in ("unavailable", "unknown") else None
        hagel, hagel_text = self._hagel(q, einst.stichwort)
        eingaben = WetterEingaben(
            boeen=self._zahl(q["boeen"]), regen=self._zahl(q["regen"]), blitz_km=self._zahl(q["blitz"]),
            blitz_zeit=blitz_zeit, hagel=hagel, hagel_text=hagel_text,
            warnungen=self._warnungen_je_art(q),
            ohne_sensor=frozenset(art for art, k in (("sturm", "boeen"), ("regen", "regen"), ("gewitter", "blitz")) if not q[k]),
        )
        vorrang = self.rollladen.wetter_ziel()
        if vorrang is not None:
            eingaben.ausgefallen = self._ausgefallene_quellen(einst, q, eingaben)
        ergebnis = bewerte_wetter(einst, self.wetter[m.id], jetzt, eingaben)
        self._wetter_grund[m.id] = ergebnis.grund
        for text in ergebnis.ereignisse:
            self._protokoll("%s", text)
            self._melde("wetter", text)
            self._feuere("wetterschutz", {
                "entity_id": self.rollladen.cover.entity_id, "rollladen": self.rollladen.name, "meldung": self.anzeige(text),
            })
        meldung.aktiv, meldung.position = ergebnis.aktiv, ergebnis.position
        meldung.zwingend = vorrang is not None and ergebnis.aktiv
        if meldung.zwingend:
            meldung.position = vorrang  # auch bei alten Einstellungen nie in die gefährdete Richtung
        meldung.grund = f"{m.name}: {ergebnis.grund}"
        return (ergebnis.naechster, tr("Wetterschutz prüft erneut")) if ergebnis.naechster else None

    @property
    def hat_wetterschutz(self) -> bool:
        return bool(self._wetter_modi())

    def wetterschutz_text(self) -> str | None:
        """Was der Wetterschutz gerade festhält (für Karten und Aufheben-Knopf), sonst ``None``."""
        texte = [
            self._wetter_grund.get(m.id, m.name) for m in self._wetter_modi()
            if self.modus_an.get(m.id, True) and any(z.aktiv and not z.aufgehoben for z in self.wetter[m.id].ausloeser.values())
        ]
        return "; ".join(texte) or None

    async def async_wetterschutz_aufheben(self) -> None:
        """Knopf „Wetterschutz aufheben“: bis zur Entwarnung wirken die gerade aktiven Auslöser nicht."""
        arten = [
            art for m in self._wetter_modi() if self.modus_an.get(m.id, True) for art in self.wetter[m.id].hebe_auf()
        ]
        if not arten:
            return
        self._protokoll(tr("Wetterschutz von Hand aufgehoben (%s) – bis zur Entwarnung"),
                        ", ".join(tr(WETTER_NAMEN[a]) for a in arten))
        self.letztes_ziel = None  # die Automatik entscheidet und fährt neu
        await self._speichern()
        self.anfordern()

    def _hitze_modi(self) -> list:
        return [m for m in self.rollladen.modi if m.aktiv and m.typ == "hitzeschutz" and m.id in self.hitze]

    @property
    def hat_hitze(self) -> bool:
        return bool(self._hitze_modi())

    def _hitze_einstellungen(self, modus) -> HitzeschutzEinstellungen:
        try:
            return HitzeschutzEinstellungen.aus_dict(hitze_mit_zentrale(modus.einstellungen, self._zentrale()))
        except (AttributeError, KeyError, TypeError, ValueError):
            return HitzeschutzEinstellungen()

    def _hitze_quellen(self, einst: HitzeschutzEinstellungen) -> dict[str, str | None]:
        """Welche Entitaeten gelten: eigene des Rollladens, sonst die zentrale Wetterstation."""
        z = self._zentrale()
        return {
            "lux": einst.lux_entity or z.get("lux_entity") or None,
            "aussen": einst.aussentemp_entity or z.get("aussentemperatur_entity") or None,
            "innen": einst.innen_temp_entity,
        }

    def _hitze_entitaeten(self, einst: HitzeschutzEinstellungen) -> list[str]:
        return [e for e in self._hitze_quellen(einst).values() if e]

    def _zahl(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        z = self.hass.states.get(entity_id)
        if z is None or z.state in ("unavailable", "unknown", ""):
            return None
        try:
            return float(z.state)
        except (TypeError, ValueError):
            return None

    def _hitze_meldung(self, m, meldung: ModusMeldung, jetzt: datetime) -> tuple[datetime, str] | None:
        einst = self._hitze_einstellungen(m)
        zust = self.hitze[m.id]
        quellen = self._hitze_quellen(einst)
        hoehe, azimut = sonnenstand(jetzt, self.hass.config.latitude, self.hass.config.longitude)
        sonne = pruefe_sonne(einst.geometrie, hoehe, azimut)
        tag = jetzt.astimezone(self._zeitzone()).date()
        ereignisse = self._ereignisse(tag)
        schluessel = f"{self.subentry.subentry_id}|{m.id}"
        eingaben = HitzeEingaben(
            lux=self._zahl(quellen["lux"]),
            innen=self._zahl(quellen["innen"]),
            aussen=self._zahl(quellen["aussen"]),
            zeit_von=loese_zeitpunkt(einst.aktiv_von, tag, ereignisse, self._zeitzone(), schluessel) if einst.aktiv_von else None,
            zeit_bis=loese_zeitpunkt(einst.aktiv_bis, tag, ereignisse, self._zeitzone(), schluessel) if einst.aktiv_bis else None,
            sonnenhoehe=hoehe,
            startup_seit=self.gestartet_um,
            einstrahlung=sonne.einstrahlung,
            verschattet=sonne.verschattet,
            verschatter=sonne.verschatter,
            einstrahlung_cos=sonne.cos,
            sonnenrichtung=azimut,
            position=self._logische_position(),
        )
        vorher = zust.protokoll[-1] if zust.protokoll else None
        ergebnis = bewerte(einst, zust, jetzt, eingaben)
        self.hitze_info[m.id] = (eingaben, ergebnis)
        if zust.protokoll and zust.protokoll[-1] is not vorher:
            eintrag = zust.protokoll[-1]
            self._feuere(
                "hitzeschutz",
                {
                    "rollladen": self.rollladen.name, "entity_id": self.rollladen.cover.entity_id,
                    "modus": m.name, "zustand": eintrag["ereignis"], "grund": self.anzeige(eintrag["grund"]),
                },
            )
            self._protokoll(tr("Hitzeschutz %s (%s)"), ereignis_wort(eintrag["ereignis"]), eintrag["grund"])
        if ergebnis.aktiv:
            meldung.aktiv = True
            meldung.position = ergebnis.position
            meldung.lamellen = einst.lamellen
            meldung.grund = f"{m.name}: {ergebnis.grund}"
        if ergebnis.naechster is not None:
            text = tr("Hitzeschutz entspannt") if ergebnis.status == "entspannt_bald" else tr("Hitzeschutz zufahren")
            return ergebnis.naechster, text
        return None

    def _merke_sonder_zeitraum(self, m, jetzt: datetime) -> None:
        """Merkt, ob der Sonderzeitraum heute gilt (die Karten blenden die Kachel sonst aus)."""
        try:
            z = self._zentrale()
            heute = jetzt.astimezone(self._zeitzone()).date()
            self.sonder_im_zeitraum[m.id] = ist_im_zeitraum(
                SonderzeitraumEinstellungen.aus_dict(m.einstellungen), heute,
                z.get("land") or self.hass.config.country or "DE", z.get("bundesland") or None,
            )
        except Exception:
            _LOGGER.exception("%s: Zeitraum von %s nicht bestimmbar", self.rollladen.name, m.id)
            self.sonder_im_zeitraum[m.id] = True  # im Zweifel anzeigen

    @property
    def hitze_ausgesetzt(self) -> bool:
        return self.hitze_ausgesetzt_bis is not None and dt_util.utcnow() < self.hitze_ausgesetzt_bis

    @property
    def hitze_aussetzbar(self) -> bool:
        """Angeboten wird das Aussetzen nur, solange es etwas bewirkt (oder zurückgenommen werden kann)."""
        return self.hitze_ausgesetzt or any(
            self.modus_an.get(m.id, True) and (info := self.hitze_info.get(m.id)) is not None and info[1].aktiv
            for m in self._hitze_modi()
        )

    async def async_setze_hitze_aussetzen(self, an: bool) -> None:
        """Hitzeschutz bis Mitternacht (Ortszeit) aussetzen oder das zurücknehmen."""
        if an:
            morgen = dt_util.utcnow().astimezone(self._zeitzone()).date() + timedelta(days=1)
            self.hitze_ausgesetzt_bis = datetime(morgen.year, morgen.month, morgen.day, tzinfo=self._zeitzone())
        else:
            self.hitze_ausgesetzt_bis = None
        self._protokoll(tr("Hitzeschutz %s"), tr("für heute ausgesetzt") if an else tr("wieder aktiv"))
        await self._speichern()
        self.anfordern()

    def hitze_zustand(self):
        """(Modus, Zustand, Eingaben, Ergebnis) des ersten Hitzeschutz-Modus fuer Sensor und Anzeige."""
        modi = self._hitze_modi()
        if not modi:
            return None
        m = modi[0]
        eingaben, ergebnis = self.hitze_info.get(m.id, (None, None))
        return m, self.hitze[m.id], eingaben, ergebnis

    def _schlummer_meldung(self, m, meldung: ModusMeldung, jetzt: datetime) -> tuple[datetime, str] | None:
        """Meldung des Schlummermodus; gibt die naechste Aenderung (Zeit, Text) zurueck."""
        einst = SchlummerEinstellungen.aus_dict(m.einstellungen)
        zust = self.schlummer[m.id]
        zone = self._zeitzone()
        schluessel = f"{self.subentry.subentry_id}|{m.id}"
        jahreszeit = self._jahreszeit(jetzt, einst)
        plan = einst.plan(jahreszeit.wert)
        self._schlummer_kandidat.pop(m.id, None)

        if zust.latch is not None and einst.ende is not None:
            ende = ende_zeitpunkt(einst, zust.latch.gesetzt_um, self._ereignisse, zone, schluessel)
            if ende is not None and jetzt >= ende:
                zust.hebe_auf(jetzt, tr("Automatisches Ende"), verbrauchen=True)
                self._schlummer_melde(m, zust)
                self.letztes_ziel = None

        kommend: tuple[datetime, str] | None = None
        if zust.latch is not None:
            seit = zust.latch.gesetzt_um.astimezone(zone)
            meldung.aktiv = True
            meldung.position = zust.latch.position
            meldung.lamellen = plan.lamellen
            meldung.grund = tr("{name}: bleibt zu (seit {seit})", name=m.name, seit=f"{seit:%d.%m. %H:%M}")
            if einst.ende is not None:
                ende = ende_zeitpunkt(einst, zust.latch.gesetzt_um, self._ereignisse, zone, schluessel)
                if ende is not None:
                    kommend = (ende, tr("Ende des Schlummermodus"))
        else:
            ausloeser = letzter_ausloeser(plan, jetzt, self._ereignisse, zone, schluessel)
            if ausloeser_gueltig(ausloeser, jetzt, einst, self._ereignisse, zone, zust.verbraucht_ab):
                meldung.aktiv = True
                meldung.position = int(plan.position)
                meldung.lamellen = plan.lamellen
                lokal = ausloeser.astimezone(zone)
                meldung.grund = tr("{name}: Zufahren seit {lokal}", name=m.name, lokal=f"{lokal:%d.%m. %H:%M}")
                self._schlummer_kandidat[m.id] = (ausloeser, int(plan.position))
            naechster = naechster_ausloeser(plan, jetzt, self._ereignisse, zone, schluessel)
            if naechster is not None:
                kommend = (naechster, tr("Schlummermodus zufahren"))
        return kommend

    @staticmethod
    def _fuelle_begrenzer(m, meldung: ModusMeldung, einst: BegrenzerEinstellungen) -> None:
        meldung.position = None if einst.wirk_fest is None else int(einst.wirk_fest)
        meldung.lamellen = None if meldung.position is None else einst.fest_lamellen
        meldung.min_position = None if einst.wirk_min is None else int(einst.wirk_min)
        meldung.max_position = None if einst.wirk_max is None else int(einst.wirk_max)
        meldung.vorrang_min = None if einst.wirk_vorrang_min is None else int(einst.wirk_vorrang_min)
        if einst.ist_sperre:
            meldung.sperre = Sperre(m.id, m.name or m.id, einst.sperr_richtung, einst.sperr_wetter)

    def _sperren_text(self, befehl: Fahrbefehl) -> str | None:
        """Text, wenn eine Sperre diesen automatischen Fahrbefehl verhindert. Der Alarm fährt immer."""
        e = self.entscheidung
        if e is None or e.gesperrt or not e.sperren:
            return None
        # befehl.ziel ist im Sinn des Antriebs, die Sperre rechnet im Sinn der Einstellungen (0 = zu)
        ziel = 100 - befehl.ziel if self.rollladen.cover.invertiert else befehl.ziel
        # Nur Auf/Zu: die Richtung steht mit dem Befehl fest, auch wenn der Antrieb eine Position meldet
        aktuell = self._logische_position() if self._hat_position() else 50
        wetter = any(m.id == e.gewinner and m.typ == "wetterschutz" for m in self.rollladen.modi)
        treffer = blockierende_sperren(e.sperren, ziel, aktuell, wetter)
        if not treffer:
            return None
        return tr("Gesperrt durch {wer}", wer=", ".join(f"{s.name} ({tr(s.was)})" for s in treffer))

    def warnungen(self) -> list[str]:
        """Was man dem Rollladen nicht ansieht: Grenze/Sperre ohne Sensor, Jalousie ohne Lamellen-Verstellung."""
        liste = []
        if self.lamellen_hinweis:
            liste.append(self.lamellen_hinweis)
        for m in self.rollladen.modi:
            gruppe = self.konditionen.get(m.id)
            if m.typ != "begrenzer" or not m.aktiv or gruppe is None or not self.modus_an.get(m.id, True):
                continue
            if self._alt_zuletzt.get(m.id):
                continue  # er wirkt trotzdem (andere Bedingung oder Nachlauf)
            zustaende = {e: (z.state if (z := self.hass.states.get(e)) else None) for e in gruppe.gruppe.entity_ids()}
            namen = [
                tr("„{name_if}“", name_if=z.name if (z := self.hass.states.get(e)) else e)
                for e in ausgefallene(gruppe.gruppe, zustaende, dt_util.utcnow())
            ]
            if namen:
                liste.append(tr("{name} wirkt nicht: {sensoren} ist nicht verfügbar" if len(namen) == 1 else "{name} wirkt nicht: {sensoren} sind nicht verfügbar",
                                name=m.name, sensoren=", ".join(namen)))
        return liste

    def sperren_anzeige(self) -> list[dict[str, str]]:
        namen = {m.id: m for m in self.rollladen.modi}
        return [
            {
                "name": s.name, "was": s.was,
                "icon": SYMBOLE.get(getattr(namen.get(s.modus_id), "symbol", None), ("", "mdi:lock"))[1],
            }
            for s in (self.entscheidung.sperren if self.entscheidung else [])
        ]

    def _wiederholung_gesperrt(self, befehl: Fahrbefehl) -> bool:
        """Auch Nachversuche unterliegen Hauptschalter, Sperr-Entität und Sperren (nicht beim Alarm).

        Das Ziel wird dann vergessen, damit es später nachgeholt wird.
        """
        alarm = self.entscheidung is not None and self.entscheidung.gesperrt
        text = (None if alarm else self._sperrgrund()) or self._sperren_text(befehl)
        if text is None:
            return False
        self.letztes_ziel = None
        self._protokoll(tr("Nachversuch entfällt: %s"), text)
        return True

    # --- Motorschutz --------------------------------------------------------------------

    def _fahrzeiten_antrieb(self) -> tuple[float | None, float | None]:
        """Fahrzeit (steigend, fallend) in Sicht des Antriebs: bei invertierten Antrieben heißt steigend „zu“."""
        c = self.rollladen.cover
        return (c.fahrzeit_zu_s, c.fahrzeit_auf_s) if c.invertiert else (c.fahrzeit_auf_s, c.fahrzeit_zu_s)

    def _dauer_s(self, ziel: float) -> float:
        return fahrdauer_s(self._aktuelle_position(), ziel, *self._fahrzeiten_antrieb())

    def _zaehle_fahrt(self, ziel: float) -> None:
        """Jede Fahrt zählt, auch die von Hand (``ziel`` aus Sicht des Antriebs)."""
        jetzt = dt_util.utcnow()
        dauer = self._dauer_s(ziel)
        self._fahrten = [*im_fenster(self._fahrten, jetzt), (jetzt, dauer)]
        # die Rückmeldungen dieser Fahrt nicht noch einmal als Bewegung ohne Befehl zählen (volle Fahrzeit: die
        # geschätzte Position kann veraltet sein)
        ganz = fahrdauer_s(None, ziel, *self._fahrzeiten_antrieb())
        bis = jetzt + timedelta(seconds=ganz + self._meldeverzoegerung_s() + 30)
        self._gezaehlt_bis = bis if self._gezaehlt_bis is None or bis > self._gezaehlt_bis else self._gezaehlt_bis

    def _zaehle_bewegung_ohne_befehl(self, alt, neu, jetzt: datetime, fenster: bool = True) -> None:
        """Motorschutz: Fernbedienung oder Schalter direkt am Antrieb zählen nach der gemeldeten Strecke.

        Nur bei „Auch am Antrieb selbst“ (intern „Rückmeldungen“; bei „Nur über Home Assistant“ können die Meldungen falsch sein) und
        nicht, solange die Meldungen noch zu einem gezählten Befehl gehören.
        """
        if fenster and self._gezaehlt_bis is not None and jetzt < self._gezaehlt_bis:
            return
        steigend, fallend = self._fahrzeiten_antrieb()
        pa, pn = alt.attributes.get("current_position"), neu.attributes.get("current_position")
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (pa, pn)):
            if abs(pn - pa) < 1:
                return
            dauer = fahrdauer_s(float(pa), float(pn), steigend, fallend)
        elif neu.state in ("open", "closed") and alt.state != neu.state and pn is None:
            c = self.rollladen.cover
            dauer = float((c.fahrzeit_auf_s if neu.state == "open" else c.fahrzeit_zu_s) or STANDARD_FAHRZEIT_S)
        else:
            return
        self._fahrten = [*im_fenster(self._fahrten, jetzt), (jetzt, dauer)]

    def _motorschutz_bis(self, befehl: Fahrbefehl, jetzt: datetime) -> datetime | None:
        """Muss die Automatik warten? Alarm, Wetterschutz und Öffnen bei offenem Fenster nie (Aussperrschutz);
        die Hand wird hier gar nicht gefragt."""
        if self.fenster_zustand != GESCHLOSSEN:
            ziel = 100 - befehl.ziel if self.rollladen.cover.invertiert else befehl.ziel
            stand = self._logische_position()
            if ziel > (stand if stand is not None else 0):
                return None
        e = self.entscheidung
        if e is not None and (
            e.gesperrt or any(m.id == e.gewinner and m.typ == "wetterschutz" for m in self.rollladen.modi)
        ):
            return None
        frei = gesperrt_bis(self._fahrten, jetzt, self.rollladen.motorschutz_min, self._dauer_s(befehl.ziel))
        if frei is not None and frei != self._motor_gemeldet:
            self._motor_gemeldet = frei
            self._protokoll(tr("%s – die Automatik wartet (%s)"), self._motorschutz_text(frei), befehl.dienst,
                            stufe=logging.WARNING)
            self._melde("motorschutz", tr("{motorschutz_text}, die Automatik wartet", motorschutz_text=self._motorschutz_text(frei))
            )
        return frei

    def _motorschutz_text(self, frei: datetime) -> str:
        return tr("Motorschutz bis {zeit}", zeit=self._uhrzeit(frei))

    def _modus_meldungen(self, jetzt: datetime) -> list[ModusMeldung]:
        meldungen: list[ModusMeldung] = []
        abgelaufen: list[str] = []
        speichern = False  # Pausen geaendert
        naechste: tuple[datetime, str] | None = None
        warten: tuple[datetime, str, datetime] | None = None  # Helligkeit: (moeglich bis, Text, ab) ohne Uhrzeit
        # Ein Modus weiter oben, der gerade eine Position haelt oder pausiert, ueberdeckt alle Modi
        # darunter: deren Aenderungen koennen nichts bewirken und zaehlen nicht als „naechste Aenderung“.
        ueberdeckt = False
        self._begrenzer_wirkt = set()
        self._taster_gesperrt_durch, self._begrenzer_max = None, None
        self._taster_min, self._taster_max = None, None
        vorrang_min: int | None = None
        # Die Reihenfolge entscheidet: Nur Grenze/Sperre über „Manuell“ gelten auch gegen die Hand
        rang_manuell = next((i for i, m in enumerate(self.rollladen.modi) if m.aktiv and m.typ == "manuell"),
                            len(self.rollladen.modi))
        for m in self.rollladen.modi:
            if not m.aktiv:
                continue
            naechste_vor_modus, warten_vor_modus = naechste, warten
            meldung = ModusMeldung(
                modus_id=m.id,
                name=m.name,
                aktiv=False,
                automatik_gesteuert=m.automatik_gesteuert,
                fenster_verhalten=m.fenster_verhalten,
            )
            if self.modus_an.get(m.id, True) and m.typ == "zeit":
                try:
                    einst = ZeitEinstellungen.aus_dict(m.einstellungen)
                    jahreszeit = self._jahreszeit(jetzt, einst)
                    plan = einst.plan(jahreszeit.wert)
                    if plan.fenster_verhalten is not None:
                        meldung.fenster_verhalten = plan.fenster_verhalten
                    alternative = self._alternative_aktiv(m.id, jetzt)
                    self._beobachte_helligkeit(m.id, einst, jahreszeit.wert, jetzt)
                    ergebnis = werte_zeit_aus(
                        einst, jetzt, jahreszeit.wert, self._ereignisse, self._tagesart, self._zeitzone(),
                        alternative, f"{self.subentry.subentry_id}|{m.id}", self.helligkeit.get(m.id),
                    )
                except Exception:
                    _LOGGER.exception("%s: Zeit-Modus %s fehlerhaft", self.rollladen.name, m.id)
                else:
                    pause_bis = self.zeit_pause_bis.get(m.id)
                    if pause_bis is not None:
                        if m.id not in self.zeit_pause_hell:
                            vorbei = jetzt >= pause_bis
                        else:  # wartet auf die Helligkeit: kein Ablauf nach Uhr, sondern Phasenwechsel/Zeitpunkt
                            vorbei = self._hell_pause_vorbei(m.id, ergebnis)
                            if not vorbei and ergebnis.wartet_bis and ergebnis.wartet_bis != pause_bis:
                                pause_bis = self.zeit_pause_bis[m.id] = ergebnis.wartet_bis
                                speichern = True
                        if vorbei:
                            self._beende_zeit_pause(m.id)
                            pause_bis = None
                            speichern = True
                    meldung.aktiv = ergebnis.aktiv and pause_bis is None
                    meldung.position = ergebnis.position if pause_bis is None else None
                    meldung.lamellen = ergebnis.lamellen if pause_bis is None else None
                    if ergebnis.alternative_genutzt and plan.fenster_verhalten_alternativ is not None:
                        meldung.fenster_verhalten = plan.fenster_verhalten_alternativ
                    meldung.grund = f"{m.name}: {ergebnis.grund}"
                    if pause_bis is not None and m.id in self.zeit_pause_hell:
                        meldung.grund = tr("{name}: wartet auf die Helligkeit (Schlummermodus wurde aufgehoben)", name=m.name)
                        if pause_bis > jetzt:
                            self._plane_nachlauf(pause_bis)
                        if ergebnis.wartet_bis and (warten is None or ergebnis.wartet_bis < warten[0]):
                            warten = (ergebnis.wartet_bis, f"{ergebnis.wartet_text} ({m.name})", ergebnis.wartet_ab)
                    elif pause_bis is not None:
                        lokal = pause_bis.astimezone(self._zeitzone())
                        meldung.grund = tr("{name}: wartet bis {lokal} (Schlummermodus wurde aufgehoben)", name=m.name, lokal=f"{lokal:%d.%m. %H:%M}")
                        if naechste is None or pause_bis < naechste[0]:
                            naechste = (pause_bis, tr("Wieder aktiv nach Schlummermodus ({name})", name=m.name))
                    if ergebnis.naechste_aenderung and (
                        naechste is None or ergebnis.naechste_aenderung < naechste[0]
                    ):
                        naechste = (
                            ergebnis.naechste_aenderung,
                            f"{ergebnis.naechste_aenderung_text} ({m.name})",
                        )
                    if ergebnis.wartet_bis and pause_bis is None and (warten is None or ergebnis.wartet_bis < warten[0]):
                        warten = (ergebnis.wartet_bis, f"{ergebnis.wartet_text} ({m.name})", ergebnis.wartet_ab)
            if self.modus_an.get(m.id, True) and m.typ == "hitzeschutz" and m.id in self.hitze:
                try:
                    kommend = self._hitze_meldung(m, meldung, jetzt)
                except Exception:
                    _LOGGER.exception("%s: Hitzeschutz %s fehlerhaft", self.rollladen.name, m.id)
                else:
                    # ausgesetzt: weiter mitrechnen (Zurücknehmen wirkt sofort), aber nichts melden
                    if self.hitze_ausgesetzt_bis is not None and jetzt < self.hitze_ausgesetzt_bis:
                        meldung.aktiv, meldung.position = False, None
                        meldung.grund = tr("{name}: für heute ausgesetzt", name=m.name)
                        kommend = (self.hitze_ausgesetzt_bis, tr("Aussetzen endet"))
                    if kommend and (naechste is None or kommend[0] < naechste[0]):
                        naechste = (kommend[0], f"{kommend[1]} ({m.name})")
            if self.modus_an.get(m.id, True) and m.typ == "wetterschutz" and m.id in self.wetter:
                try:
                    kommend = self._wetter_meldung(m, meldung, jetzt)
                except Exception:
                    _LOGGER.exception("%s: Wetterschutz %s fehlerhaft", self.rollladen.name, m.id)
                else:
                    if kommend and (naechste is None or kommend[0] < naechste[0]):
                        naechste = (kommend[0], f"{kommend[1]} ({m.name})")
            if self.modus_an.get(m.id, True) and m.typ == "begrenzer":
                try:
                    einst = BegrenzerEinstellungen.aus_dict(m.einstellungen)
                    gilt = einst.hat_wirkung and (einst.bedingung is None or self._alternative_aktiv(m.id, jetzt, einst.ignorieren_s))
                    if gilt:
                        self._begrenzer_wirkt.add(m.id)
                        ueber_hand = self.rollladen.modi.index(m) < rang_manuell
                        if einst.wirk_vorrang_min is not None:  # schützt den Rollladen auch gegen Hand und Taster
                            vorrang_min = max(int(einst.wirk_vorrang_min), vorrang_min or 0)
                        if self.automatik_an or not m.automatik_gesteuert:
                            if einst.wirk_fest is not None and ueber_hand:
                                self._taster_gesperrt_durch = m.name or tr("Grenze/Sperre")
                            if einst.wirk_max is not None:
                                self._begrenzer_max = min(einst.wirk_max, 100 if self._begrenzer_max is None
                                                          else self._begrenzer_max)
                            if ueber_hand:
                                if einst.wirk_min is not None:
                                    self._taster_min = max(int(einst.wirk_min), self._taster_min or 0)
                                if einst.wirk_max is not None:
                                    self._taster_max = min(int(einst.wirk_max),
                                                           100 if self._taster_max is None else self._taster_max)
                except Exception:
                    _LOGGER.exception("%s: Grenze/Sperre %s fehlerhaft", self.rollladen.name, m.id)
                else:
                    if gilt:
                        meldung.aktiv = True
                        self._fuelle_begrenzer(m, meldung, einst)
                        # unter „Manuell“: was von Hand darüber hinaus gefahren wurde, bleibt stehen
                        meldung.grenzen_nur_ziel = not ueber_hand and (self.manuell_bis is not None or self._von_taster)
                        meldung.grund = f"{m.name}: {einst.beschreibung()}"
            if self.modus_an.get(m.id, True) and m.typ == "schlummer" and m.id in self.schlummer:
                try:
                    kommend = self._schlummer_meldung(m, meldung, jetzt)
                except Exception:
                    _LOGGER.exception("%s: Schlummermodus %s fehlerhaft", self.rollladen.name, m.id)
                else:
                    if kommend and (naechste is None or kommend[0] < naechste[0]):
                        naechste = (kommend[0], f"{kommend[1]} ({m.name})")
            if self.modus_an.get(m.id, True) and m.typ == "manuell":
                if self.manuell_bis is not None and jetzt >= self.manuell_bis:
                    self._von_taster = False
                    self.manuell_bis = None
                    self.manuell_grund = ""
                if self.manuell_bis is not None:
                    lokal = self.manuell_bis.astimezone(self._zeitzone())
                    meldung.aktiv = True
                    meldung.pausiert = True
                    meldung.grund = tr("{name}: Pause bis {lokal} ({manuell_grund})", name=m.name, lokal=f"{lokal:%d.%m. %H:%M}", manuell_grund=self.manuell_grund)
                    if naechste is None or self.manuell_bis < naechste[0]:
                        naechste = (self.manuell_bis, tr("Ende der manuellen Pause ({name})", name=m.name))
            if m.typ == "sonderzeitraum":
                self._merke_sonder_zeitraum(m, jetzt)
            if self.modus_an.get(m.id, True) and m.typ == "sonderzeitraum":
                try:
                    z = self._zentrale()
                    ergebnis = werte_sonderzeitraum_aus(
                        SonderzeitraumEinstellungen.aus_dict(m.einstellungen), jetzt, self._ereignisse,
                        self._zeitzone(), z.get("land") or self.hass.config.country or "DE",
                        z.get("bundesland") or None, f"{self.subentry.subentry_id}|{m.id}",
                    )
                except Exception:
                    _LOGGER.exception("%s: Sonderzeitraum %s fehlerhaft", self.rollladen.name, m.id)
                else:
                    meldung.aktiv = ergebnis.aktiv
                    meldung.position = ergebnis.position
                    meldung.lamellen = ergebnis.lamellen
                    meldung.grund = f"{m.name}: {ergebnis.grund}"
                    if ergebnis.abgelaufen:
                        self.modus_an[m.id] = False
                        abgelaufen.append(m.name)
                        self._protokoll(tr("Sonderzeitraum „%s“ ist abgelaufen und wurde ausgeschaltet"), m.name)
                    if ergebnis.naechste_aenderung and (
                        naechste is None or ergebnis.naechste_aenderung < naechste[0]
                    ):
                        naechste = (
                            ergebnis.naechste_aenderung,
                            f"{ergebnis.naechste_aenderung_text} ({m.name})",
                        )
            if ueberdeckt or (m.automatik_gesteuert and not self.automatik_an):
                # überdeckt, oder stumm bei ausgeschalteter Automatik: seine Änderungen bewirken nichts
                naechste, warten = naechste_vor_modus, warten_vor_modus
            elif (
                meldung.aktiv
                and (meldung.position is not None or meldung.pausiert)
                and not (m.automatik_gesteuert and not self.automatik_an)
            ):
                ueberdeckt = True
            meldungen.append(meldung)
        self._schutz_min = vorrang_min
        if vorrang_min is not None:  # eine schützende Mindestposition geht vor jeder Höchstposition
            self._taster_min = max(vorrang_min, self._taster_min or 0)
            if self._taster_max is not None and self._taster_max < vorrang_min:
                self._taster_max = vorrang_min
            if self._begrenzer_max is not None and self._begrenzer_max < vorrang_min:
                self._begrenzer_max = vorrang_min
        if abgelaufen or speichern:
            self.hass.async_create_task(self._speichern())
        if self._wende_test_an(meldungen, jetzt):
            naechste = (self.test_bis, tr("Ende des Tests ({test_modus_name})", test_modus_name=self._test_modus_name()))
        if naechste:
            self._plane_nachlauf(naechste[0])
        if self.test_bis is None and warten is not None and (naechste is None or naechste[0] > warten[0]):
            self.naechste_aenderung, self.naechste_aenderung_text = None, warten[1]
        else:
            self.naechste_aenderung, self.naechste_aenderung_text = naechste if naechste else (None, "")
            if naechste and warten is not None and self.test_bis is None and warten[2] < naechste[0]:
                self.naechste_aenderung_text += tr("; früher möglich: {warten}", warten=warten[1])
        return meldungen

    # --- Zeitpunkte „Helligkeit“ ---------------------------------------------------

    def _helligkeit_vorschau(self, modus_id: str) -> HelligkeitsZustand | None:
        zustand = self.helligkeit.get(modus_id)
        return replace(zustand, stand=dt_util.utcnow()) if zustand is not None else None

    def _lux_quelle(self, einst: ZeitEinstellungen) -> str | None:
        return einst.lux_entity or self._zentrale().get("lux_entity") or None

    def _helligkeits_entitaeten(self) -> list[str]:
        """Lux-Sensoren, auf deren Aenderungen Zeit-Modi mit Zeitpunkt „Helligkeit“ reagieren muessen."""
        ergebnis = []
        for m in self.rollladen.modi:
            if m.id not in self.helligkeit:
                continue
            try:
                einst = ZeitEinstellungen.aus_dict(m.einstellungen)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            nutzt = any(
                zp.art == "helligkeit"
                for plan in (einst.sommer, einst.winter) if plan.aktiv
                for zp in (plan.zufahren.zeitpunkt, plan.auffahren.zeitpunkt, plan.auffahren.frei_zeitpunkt)
            )
            if nutzt and (quelle := self._lux_quelle(einst)):
                ergebnis.append(quelle)
        return ergebnis

    def _beobachte_helligkeit(self, modus_id: str, einst: ZeitEinstellungen, jahreszeit: str, jetzt: datetime) -> None:
        """Lux-Wert in die Zeitpunkte „Helligkeit“ einfliessen lassen (nur bei echter Berechnung)."""
        zustand = self.helligkeit.get(modus_id)
        plan = einst.plan(jahreszeit)
        if zustand is None or not plan.aktiv:
            return
        zone = self._zeitzone()
        tag = jetzt.astimezone(zone).date()
        halten = self._zentrale().get("helligkeit_halten_min")
        if not isinstance(halten, (int, float)):
            halten = HALTEN_STANDARD_MIN
        vorher = zustand.zu_dict()
        for art, zp in zeitpunkte_des_tages(plan, self._tagesart(tag)):
            if zp.art != "helligkeit":
                continue
            erneut = beobachte(
                zp, art, jetzt, self._zahl(self._lux_quelle(einst)), self._ereignisse(tag), zone, zustand, halten,
            )
            if erneut is not None and erneut > jetzt:
                self._plane_nachlauf(erneut)
            key = f"{art}|{tag.isoformat()}"
            if key in zustand.ausloeser and key not in vorher["ausloeser"]:
                self._beende_zeit_pause(modus_id)  # Zeitpunkt erreicht: Pause nach Schlummermodus endet
                self._protokoll(tr("Helligkeit: Zeitpunkt zum %s erreicht"), tr("Auffahren") if art == "auf" else tr("Zufahren"))
        zustand.raeume_auf(tag)
        if zustand.zu_dict() != vorher:
            self.hass.async_create_task(self._speichern())

    # --- Speicher -----------------------------------------------------------------

    async def _speichern(self) -> None:
        await self._store.async_save(self._speicherdaten())

    def _speicherdaten(self) -> dict[str, Any]:
        """Der innere Zustand, wie er gespeichert wird (auch für die Diagnose-Datei)."""
        return (
            {
                "automatik_an": self.automatik_an,
                "testbetrieb": self.testbetrieb,
                "von_taster": self._von_taster,
                "fenster": self.tracker.zu_dict(),
                "modus_an": self.modus_an,
                "cover": self.rollladen.cover.entity_id,
                "letztes_ziel": self.letztes_ziel,
                "lamellen": self._lamellen_gestellt,
                "kontrolle": self._kontrolle_zu_dict(),
                "eigene": self._eigene_zu_dict(),
                "fahrten": [[um.isoformat(), dauer] for um, dauer in im_fenster(self._fahrten, dt_util.utcnow())],
                "manuell_bis": self.manuell_bis.isoformat() if self.manuell_bis else None,
                "pause_art": self._pause_art,
                "pause_art_basis": (e.ende_art if (e := self._manuell_einstellungen()) is not None else None),
                "pause_merk": self._pause_merk,
                "modus_stand": self._modus_stand,
                "manuell_grund": self.manuell_grund,
                "pause_fest": self._pause_fest,
                "modus_frist": {mid: [bis.isoformat(), vorher] for mid, (bis, vorher) in self.modus_frist.items()},
                "spielschutz_bis": self.spielschutz_bis.isoformat() if self.spielschutz_bis else None,
                "fahrstatus_gesehen": self._fahrstatus_gesehen,
                "bewegung_gesehen": self._bewegung_gesehen,
                "antriebstest": self.antriebstest_letzter,
                "spruenge": [z.isoformat() for z in self._spruenge],
                "blockaden": list(self._blockaden),
                "protokoll": list(self.protokoll),
                "schlummer": {mid: z.zu_dict() for mid, z in self.schlummer.items()},
                "hitze": {mid: z.zu_dict() for mid, z in self.hitze.items()},
                "hitze_ausgesetzt_bis": self.hitze_ausgesetzt_bis.isoformat() if self.hitze_ausgesetzt_bis else None,
                "wetter": {mid: z.zu_dict() for mid, z in self.wetter.items()},
                "helligkeit": {mid: z.zu_dict() for mid, z in self.helligkeit.items()},
                "zeit_pause_hell": dict(self.zeit_pause_hell),
                "begrenzer_wirkte": sorted(self._begrenzer_wirkte),
                "zeit_pause_ab": {mid: t.isoformat() for mid, t in self.zeit_pause_ab.items()},
                "zeit_pause": {mid: bis.isoformat() for mid, bis in self.zeit_pause_bis.items()},
                "test_modus": self.test_modus_id,
                "test_bis": self.test_bis.isoformat() if self.test_bis else None,
                "test_position": self.test_position,
                "letzter_befehl": self.letzter_befehl.isoformat() if self.letzter_befehl else None,
                "konditionen": {mid: g.zu_dict() for mid, g in self.konditionen.items()},
            }
        )

    def diagnose(self) -> dict[str, Any]:
        """Alles für die Diagnose-Datei: Einstellungen, Entscheidung, innerer Zustand, beteiligte Entitäten."""
        entitaeten: dict[str, Any] = {}
        for eid, art in finde_entitaeten(dict(self.subentry.data)):
            z = self.hass.states.get(eid)
            eintrag = entitaeten.setdefault(eid, {"verwendung": []})
            if art not in eintrag["verwendung"]:
                eintrag["verwendung"].append(art)
            eintrag.update(
                zustand=z.state if z else None,
                attribute=dict(z.attributes) if z else None,
                geaendert=z.last_changed.isoformat() if z else None,
            )
        e = self.entscheidung
        return {
            "name": self.rollladen.name,
            "einstellungen": dict(self.subentry.data),
            "status": self.status_text,
            "entscheidung": asdict(e) if e is not None else None,
            "anzeige": {
                "fahrplan": self.fahrplan.grund if self.fahrplan else None,
                "sperre_blockiert": self.sperre_blockiert,
                "automatik_gesperrt": self.automatik_gesperrt_durch,
                "hand_vorrang": self.hand_vorrang,
                "wetterschutz": self.wetterschutz_text(),
                "warnungen": self.warnungen(),
                "jahreszeit": self.jahreszeit_info or None,
                "position": self.position_fuer_karte,
            },
            "zustand": {k: v for k, v in self._speicherdaten().items() if k != "protokoll"},
            "entitaeten": entitaeten,
            "protokoll": list(self.protokoll),
        }

    # --- Anzeige --------------------------------------------------------------------

    @property
    def fenster_zustand(self) -> str:
        return self.tracker.zustand or GESCHLOSSEN

    @property
    def status_kurz(self) -> str:
        """Ein Wort für die kompakte Liste der Gruppenkarte: wer gerade bestimmt."""
        e = self.entscheidung
        if e is None:
            return ""
        if e.gewinner == "alarm":
            return tr("Alarm")
        if e.gewinner == "fenster":
            return tr("Fenster")
        if self.automatik_gesperrt_durch:
            return tr("Hauptschalter aus") if not self.zentrale.hauptschalter_an else tr("Gesperrt")
        name = next((m.name for m in self.rollladen.modi if m.id == e.gewinner), None)
        if name:
            return name
        return tr("Standard") if self.automatik_an else tr("Automatik aus")

    @property
    def automatik_gesperrt_durch(self) -> str | None:
        """Hauptschalter aus oder Sperr-Entität an: die Automatik fährt nicht (der Alarm schon)."""
        if self.entscheidung is not None and self.entscheidung.gesperrt:
            return None
        return self._sperrgrund()

    @property
    def status_text(self) -> str:
        e = self.entscheidung
        if e is None:
            return tr("noch nicht berechnet")
        ziel = tr("keine Fahrt") if e.position is None else f"{e.position} %"
        grund = self.anzeige(e.grund)
        zusatz = tr(" (Probebetrieb)") if self.testbetrieb else ""
        gesperrt = self.automatik_gesperrt_durch
        if gesperrt:
            return tr("{gesperrt} – fährt nicht automatisch (sonst {ziel}: {grund}){zusatz}", gesperrt=gesperrt, ziel=ziel, grund=grund, zusatz=zusatz)
        return f"{ziel}: {grund}{zusatz}"
