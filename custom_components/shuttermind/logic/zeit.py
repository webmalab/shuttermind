"""Zeit-Modus: faehrt zu einem Zeitpunkt zu (und optional zu einem Zeitpunkt auf).

Aufbau:
- Je Jahreszeit (Sommer/Winter) ein Plan, abschaltbar.
- Zufahren: Zeitpunkt + Position, optional alternative Position (wenn eine Bedingung gilt).
- Auffahren: optional aktiv mit Zeitpunkt + Position; ohne aktives Auffahren meldet der Modus
  nach dem Auffahr-Zeitpunkt nichts mehr (Standardposition uebernimmt).
- An freien Tagen (Wochenende/Feiertag): Auffahren gleich / spaeter / gar nicht.

Phase zu einem Zeitpunkt ``jetzt`` = Art des letzten Ereignisses (zu/auf) davor, bis zu
``RUECKBLICK_TAGE`` Tage zurueck - so bleibt ein "gar nicht auffahren" ueber mehrere Tage erhalten.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

from .helligkeitszeit import ART as HELLIGKEIT
from .helligkeitszeit import (
    HelligkeitsZustand,
    bedingung_text,
    fenster_ende,
    loese_helligkeit,
)
from .helligkeitszeit import schluessel as hell_schluessel
from .kondition import KonditionsGruppe
from .modell import (
    MODUS_PRUEFER,
    FensterVerhalten,
    Zeitpunkt,
    _entity_fehler,
    _ist_prozent,
)
from .sprache import tr
from .tagesart import WERKTAG
from .zeitpunkt import loese_zeitpunkt

RUECKBLICK_TAGE = 8
VORAUS_TAGE = 8
FREI_ARTEN = ("gleich", "spaeter", "nicht")
JAHRESZEIT_MODI = ("automatisch", "sommer", "winter", "entitaet")


@dataclass
class Auffahren:
    aktiv: bool = False  # aktives Auffahren melden (sonst: nichts melden, Standardposition uebernimmt)
    zeitpunkt: Zeitpunkt = field(default_factory=lambda: Zeitpunkt("sonne", "goldenHourDawnEnd"))
    position: int = 100
    lamellen: int | None = None  # nur Jalousie; None = Einstellung des Geräts
    frei_art: str = "gleich"  # an freien Tagen: gleich | spaeter | nicht
    frei_zeitpunkt: Zeitpunkt = field(default_factory=lambda: Zeitpunkt("uhrzeit", "09:00"))

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Auffahren:
        frei = d.get("frei", {})
        return cls(
            aktiv=d.get("aktiv", False),
            zeitpunkt=Zeitpunkt.aus_dict(d.get("zeitpunkt", {"art": "sonne", "wert": "goldenHourDawnEnd"})),
            position=d.get("position", 100),
            lamellen=d.get("lamellen"),
            frei_art=frei.get("art", "gleich"),
            frei_zeitpunkt=Zeitpunkt.aus_dict(frei.get("zeitpunkt", {"art": "uhrzeit", "wert": "09:00"})),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "aktiv": self.aktiv,
            "zeitpunkt": self.zeitpunkt.zu_dict(),
            "position": self.position,
            "lamellen": self.lamellen,
            "frei": {"art": self.frei_art, "zeitpunkt": self.frei_zeitpunkt.zu_dict()},
        }


@dataclass
class Zufahren:
    zeitpunkt: Zeitpunkt = field(default_factory=lambda: Zeitpunkt("sonne", "blueHourDuskStart"))
    position: int = 0
    alternative_position: int | None = None  # gilt, solange die Bedingung erfuellt ist
    lamellen: int | None = None  # nur Jalousie; None = Einstellung des Geräts
    alternative_lamellen: int | None = None  # None = wie ``lamellen``

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Zufahren:
        return cls(
            zeitpunkt=Zeitpunkt.aus_dict(d.get("zeitpunkt", {"art": "sonne", "wert": "blueHourDuskStart"})),
            position=d.get("position", 0),
            alternative_position=d.get("alternative_position"),
            lamellen=d.get("lamellen"),
            alternative_lamellen=d.get("alternative_lamellen"),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "zeitpunkt": self.zeitpunkt.zu_dict(),
            "position": self.position,
            "alternative_position": self.alternative_position,
            "lamellen": self.lamellen,
            "alternative_lamellen": self.alternative_lamellen,
        }


@dataclass
class Plan:
    aktiv: bool = True
    zufahren: Zufahren = field(default_factory=Zufahren)
    auffahren: Auffahren = field(default_factory=Auffahren)
    # Eigenes Verhalten bei offenem Fenster; None = das allgemeine Verhalten des Modus gilt.
    fenster_verhalten: FensterVerhalten | None = None
    # Eigenes Verhalten, solange die Alternative Position gefahren wird; None = wie der Plan.
    fenster_verhalten_alternativ: FensterVerhalten | None = None

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> Plan:
        fv = d.get("fenster_verhalten")
        fva = d.get("fenster_verhalten_alternativ")
        return cls(
            aktiv=d.get("aktiv", True),
            zufahren=Zufahren.aus_dict(d.get("zufahren", {})),
            auffahren=Auffahren.aus_dict(d.get("auffahren", {})),
            fenster_verhalten=FensterVerhalten.aus_dict(fv) if fv else None,
            fenster_verhalten_alternativ=FensterVerhalten.aus_dict(fva) if fva else None,
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "aktiv": self.aktiv,
            "zufahren": self.zufahren.zu_dict(),
            "auffahren": self.auffahren.zu_dict(),
            "fenster_verhalten": self.fenster_verhalten.zu_dict() if self.fenster_verhalten else None,
            "fenster_verhalten_alternativ": (
                self.fenster_verhalten_alternativ.zu_dict() if self.fenster_verhalten_alternativ else None
            ),
        }


@dataclass
class ZeitEinstellungen:
    jahreszeit_modus: str = "automatisch"
    jahreszeit_entitaet: str | None = None
    sommer: Plan = field(default_factory=lambda: Plan(aktiv=False))
    winter: Plan = field(default_factory=Plan)
    # An: Der Sommer-Plan ist eine Kopie des Winter-Plans (wird beim Laden aus den Winter-Daten gebildet).
    sommer_wie_winter: bool = False
    alternative_bedingung: KonditionsGruppe | None = None  # gilt fuer beide Plaene
    # Wird ein Schlummermodus-Latch von Hand aufgehoben, pausiert dieser Zeit-Modus bis zu seinem
    # naechsten Zeitpunkt (sonst fuehre er gleich wieder zu).
    pause_nach_schlummer_latch: bool = True
    lux_entity: str | None = None  # fuer Zeitpunkte „Helligkeit“; leer = zentraler Lux-Sensor

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> ZeitEinstellungen:
        plaene = d.get("plaene", {})
        if not isinstance(plaene, dict):
            raise TypeError(tr("plaene muss ein Objekt sein"))
        wie_winter = d.get("sommer_wie_winter") is True
        if wie_winter:
            plaene = {**plaene, "sommer": plaene.get("winter") or Plan().zu_dict()}
        return cls(
            jahreszeit_modus=d.get("jahreszeit_modus", "automatisch"),
            jahreszeit_entitaet=d.get("jahreszeit_entitaet"),
            sommer_wie_winter=wie_winter,
            sommer=Plan.aus_dict(plaene["sommer"]) if "sommer" in plaene else Plan(aktiv=False),
            winter=Plan.aus_dict(plaene["winter"]) if "winter" in plaene else Plan(),
            alternative_bedingung=KonditionsGruppe.aus_dict(d.get("alternative_bedingung")),
            pause_nach_schlummer_latch=bool(d.get("pause_nach_schlummer_latch", True)),
            lux_entity=d.get("lux_entity") or None,
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "jahreszeit_modus": self.jahreszeit_modus,
            "jahreszeit_entitaet": self.jahreszeit_entitaet,
            "sommer_wie_winter": self.sommer_wie_winter,
            "plaene": {"sommer": self.sommer.zu_dict(), "winter": self.winter.zu_dict()},
            "alternative_bedingung": (
                self.alternative_bedingung.zu_dict() if self.alternative_bedingung else None
            ),
            "pause_nach_schlummer_latch": self.pause_nach_schlummer_latch,
            "lux_entity": self.lux_entity,
        }

    def plan(self, jahreszeit: str) -> Plan:
        return self.sommer if jahreszeit == "sommer" else self.winter

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if self.lux_entity:
            f += _entity_fehler(self.lux_entity, tr("Lux-Sensor"))
        if self.jahreszeit_modus not in JAHRESZEIT_MODI:
            f.append(tr("Jahreszeit: unbekannter Modus"))
        if self.jahreszeit_modus == "entitaet" and not self.jahreszeit_entitaet:
            f.append(tr("Jahreszeit: Entität fehlt"))
        for name, plan in ((tr("Sommer"), self.sommer), (tr("Winter"), self.winter)):
            f += _pruefe_plan(name, plan)
        if self.alternative_bedingung is not None:
            f += self.alternative_bedingung.pruefe(tr("Alternative Position, Bedingung"))
        hat_alternative = any(
            p.aktiv and p.zufahren.alternative_position is not None for p in (self.sommer, self.winter)
        )
        if hat_alternative and self.alternative_bedingung is None:
            f.append(tr("Alternative Zufahr-Position braucht eine Bedingung"))
        return f


def _pruefe_plan(name: str, plan: Plan) -> list[str]:
    f: list[str] = []
    f += plan.zufahren.zeitpunkt.pruefe(tr("{name}: Zufahren", name=name), helligkeit=True)
    if plan.zufahren.zeitpunkt.art == HELLIGKEIT and _ist_null_oder_weniger(plan.zufahren.zeitpunkt.wert):
        f.append(tr("{name}: Zufahren nach Helligkeit braucht mehr als 0 Lux (dunkler als 0 gibt es nicht)", name=name))
    zu = plan.zufahren.position
    if not (_ist_prozent(zu) or (zu is None and not plan.aktiv)):
        f.append(tr("{name}: Zufahr-Position muss zwischen 0 und 100 liegen", name=name))
    alt = plan.zufahren.alternative_position
    if alt is not None and not _ist_prozent(alt):
        f.append(tr("{name}: Alternative Zufahr-Position muss zwischen 0 und 100 liegen", name=name))
    for titel, wert in (
        (tr("Lamellen beim Zufahren"), plan.zufahren.lamellen),
        (tr("Lamellen bei der alternativen Position"), plan.zufahren.alternative_lamellen),
        (tr("Lamellen beim Auffahren"), plan.auffahren.lamellen),
    ):
        if wert is not None and not _ist_prozent(wert):
            f.append(tr("{name}: {titel} muss zwischen 0 und 100 liegen", name=name, titel=titel))
    a = plan.auffahren
    f += a.zeitpunkt.pruefe(tr("{name}: Auffahren", name=name), helligkeit=True)
    if plan.aktiv and a.aktiv and not _ist_prozent(a.position):
        f.append(tr("{name}: Auffahr-Position muss zwischen 0 und 100 liegen", name=name))
    if a.frei_art not in FREI_ARTEN:
        f.append(tr("{name}: Auffahren an freien Tagen muss gleich, spaeter oder nicht sein", name=name))
    if a.frei_art == "spaeter":
        f += a.frei_zeitpunkt.pruefe(tr("{name}: Auffahren an freien Tagen", name=name), helligkeit=True)
    for titel, fv in (
        (tr("Fenster"), plan.fenster_verhalten),
        (tr("Fenster (Alternative Position)"), plan.fenster_verhalten_alternativ),
    ):
        if fv is not None:
            f += fv.standard.pruefe(tr("{name}: {titel}-Standard", name=name, titel=titel))
            for zid, aktion in fv.pro_zustand.items():
                f += aktion.pruefe(tr("{name}: {titel}, Zustand „{zid}“", name=name, titel=titel, zid=zid))
    return f


@dataclass
class ZeitErgebnis:
    aktiv: bool
    position: int | None
    grund: str
    phase: str  # "zu" | "auf" | "keine"
    naechste_aenderung: datetime | None = None
    naechste_aenderung_text: str = ""
    alternative_genutzt: bool = False  # die alternative Zufahr-Position wird gerade gefahren
    # Die naechste Aenderung haengt an der Helligkeit und hat keine Uhrzeit: Text und bis wann sie moeglich ist
    wartet_text: str = ""
    wartet_bis: datetime | None = None
    wartet_ab: datetime | None = None  # ab wann der Ausloeser fruehestens zaehlt
    letzte_zeit: datetime | None = None  # Zeitpunkt des letzten Ereignisses (bestimmt die Phase)
    lamellen: int | None = None


def _ist_null_oder_weniger(wert) -> bool:
    try:
        return float(wert) <= 0
    except (TypeError, ValueError):
        return False  # andere Fehler meldet die Pruefung des Zeitpunkts


@dataclass(frozen=True)
class _Ereignis:
    zeit: datetime
    art: str  # "zu" | "auf"
    tag: date


def _ereignisse_eines_tages(
    plan: Plan,
    tag: date,
    ereignisse: dict[str, datetime | None],
    zeitzone: tzinfo,
    art_des_tages: str,
    schluessel: str,
    jetzt: datetime,
    helligkeit: HelligkeitsZustand | None,
) -> list[_Ereignis]:
    liste: list[_Ereignis] = []
    for art, zeitpunkt in zeitpunkte_des_tages(plan, art_des_tages):
        if zeitpunkt.art == HELLIGKEIT:
            zeit = loese_helligkeit(zeitpunkt, art, tag, jetzt, ereignisse, zeitzone, helligkeit)
        else:
            zeit = loese_zeitpunkt(zeitpunkt, tag, ereignisse, zeitzone, f"{schluessel}|{art}")
        if zeit is not None:
            liste.append(_Ereignis(zeit, art, tag))
    return liste


def zeitpunkte_des_tages(plan: Plan, art_des_tages: str) -> list[tuple[str, Zeitpunkt]]:
    """Welche Zeitpunkte an einem Tag dieser Art gelten: [("zu", ...), ("auf", ...)]."""
    liste = [("zu", plan.zufahren.zeitpunkt)]
    auf_art = "gleich" if art_des_tages == WERKTAG else plan.auffahren.frei_art
    if auf_art != "nicht":
        liste.append(("auf", plan.auffahren.zeitpunkt if auf_art == "gleich" else plan.auffahren.frei_zeitpunkt))
    return liste


def werte_zeit_aus(
    einstellungen: ZeitEinstellungen,
    jetzt: datetime,
    jahreszeit: str,
    ereignisse_fuer: Callable[[date], dict[str, datetime | None]],
    tagesart_fuer: Callable[[date], str],
    zeitzone: tzinfo,
    alternative_aktiv: bool = False,
    schluessel: str = "",
    helligkeit: HelligkeitsZustand | None = None,
) -> ZeitErgebnis:
    """Meldung des Zeit-Modus fuer den Zeitpunkt ``jetzt``."""
    plan = einstellungen.plan(jahreszeit)
    if not plan.aktiv:
        return ZeitErgebnis(False, None, tr("Plan {jahreszeit} ist ausgeschaltet", jahreszeit=tr(jahreszeit)), "keine")

    heute = jetzt.astimezone(zeitzone).date()
    alle: list[_Ereignis] = []
    for versatz in range(-RUECKBLICK_TAGE, VORAUS_TAGE + 1):
        tag = heute + timedelta(days=versatz)
        alle += _ereignisse_eines_tages(
            plan, tag, ereignisse_fuer(tag), zeitzone, tagesart_fuer(tag), schluessel, jetzt, helligkeit
        )
    alle.sort(key=lambda e: e.zeit)

    vergangen = [e for e in alle if e.zeit <= jetzt]
    kommend = [e for e in alle if e.zeit > jetzt]

    # Naechste relevante Aenderung: ein "auf" ohne aktives Auffahren aendert die Meldung trotzdem
    # (Modus wird inaktiv), ein "zu" nach "zu" aendert nichts.
    letzte = vergangen[-1] if vergangen else None
    phase = letzte.art if letzte else "keine"
    naechste = None
    naechste_text = ""
    for e in kommend:
        if e.art != phase:
            naechste = e
            break
    if naechste is not None:
        naechste_text = tr("Zufahren") if naechste.art == "zu" else tr("Auffahren")

    # Helligkeit: naechster Wechsel ohne Uhrzeit (kein „spaetestens“) oder nur die Obergrenze bekannt
    wartet_text, wartet_bis, wartet_ab = "", None, None
    for tag in (heute, heute + timedelta(days=1)):
        for art, zp in zeitpunkte_des_tages(plan, tagesart_fuer(tag)):
            if zp.art != HELLIGKEIT or art == phase:
                continue
            if helligkeit is not None and hell_schluessel(art, tag) in helligkeit.ausloeser:
                continue
            ende = fenster_ende(art, tag, ereignisse_fuer(tag), zeitzone)
            tun = tr("Zufahren") if art == "zu" else tr("Auffahren")
            if zp.spaetestens:
                if naechste is not None and naechste.tag == tag and naechste.art == art:
                    naechste_text = tr("{tun} spätestens, früher {bedingung_text}", tun=tun, bedingung_text=bedingung_text(zp, art))
            elif wartet_bis is None and ende > jetzt and (naechste is None or naechste.zeit > ende):
                wartet_text, wartet_bis = f"{tun} {bedingung_text(zp, art)}", ende
                # Auffahren zaehlt ab Tagesbeginn, Zufahren ab dem Sonnenhoechststand
                wartet_ab = (fenster_ende("auf", tag, ereignisse_fuer(tag), zeitzone) if art == "zu"
                             else datetime.combine(tag, time(0), tzinfo=zeitzone))
                if zp.fruehestens:
                    stunde, minute = zp.fruehestens.split(":")
                    wartet_ab = max(wartet_ab, datetime.combine(tag, time(int(stunde), int(minute)), tzinfo=zeitzone))
        if wartet_bis is not None:
            naechste, naechste_text = None, ""
            break

    if letzte is None:
        return ZeitErgebnis(False, None, tr("kein Zeitpunkt bestimmbar"), "keine",
                            naechste.zeit if naechste else None, naechste_text,
                            wartet_text=wartet_text, wartet_bis=wartet_bis, wartet_ab=wartet_ab)

    if phase == "zu":
        position = plan.zufahren.position
        lamellen = plan.zufahren.lamellen
        zusatz = ""
        if alternative_aktiv and plan.zufahren.alternative_position is not None:
            position = plan.zufahren.alternative_position
            zusatz = tr(" (alternative Position)")
            if plan.zufahren.alternative_lamellen is not None:
                lamellen = plan.zufahren.alternative_lamellen
        return ZeitErgebnis(
            True, int(position),
            tr("Zufahren seit {astimezone}{zusatz}", astimezone=f"{letzte.zeit.astimezone(zeitzone):%d.%m. %H:%M}", zusatz=zusatz),
            "zu", naechste.zeit if naechste else None, naechste_text,
            alternative_genutzt=bool(zusatz), wartet_text=wartet_text, wartet_bis=wartet_bis, wartet_ab=wartet_ab,
            letzte_zeit=letzte.zeit, lamellen=lamellen,
        )

    # phase == "auf"
    if plan.auffahren.aktiv:
        return ZeitErgebnis(
            True, int(plan.auffahren.position),
            tr("Auffahren seit {astimezone}", astimezone=f"{letzte.zeit.astimezone(zeitzone):%d.%m. %H:%M}"),
            "auf", naechste.zeit if naechste else None, naechste_text,
            wartet_text=wartet_text, wartet_bis=wartet_bis, wartet_ab=wartet_ab, letzte_zeit=letzte.zeit,
            lamellen=plan.auffahren.lamellen,
        )
    return ZeitErgebnis(
        False, None, tr("nach dem Auffahren: Standardposition"), "auf",
        naechste.zeit if naechste else None, naechste_text,
        wartet_text=wartet_text, wartet_bis=wartet_bis, wartet_ab=wartet_ab, letzte_zeit=letzte.zeit,
    )


MODUS_PRUEFER["zeit"] = lambda einstellungen: ZeitEinstellungen.aus_dict(einstellungen).pruefe()
