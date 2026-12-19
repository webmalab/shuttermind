"""Gruppen: Mitglieder, gemeinsame Grenze/Sperre-Regeln und versetztes Fahren der Fahrbefehle. Reines Python.

Gruppen stehen in den Einstellungen der Zentrale unter ``gruppen``:
``{id, name, rollladen: [ids], staffelung_s, regeln: [Modus-Dicts vom Typ begrenzer, zeit oder schlummer]}``.
Zeit- und Schlummermodus einer Gruppe kennen die Fensterzustände der Rollläden nicht: Sie haben nur ein
Fensterverhalten für alle (``pro_zustand`` wird verworfen).
Am Rollladen kann je Regel ``gruppen_regeln[modus_id] = {aus, nach, position_zu, position_auf, versatz_min}``
stehen (abschalten, Anpassungen für Zeit/Schlummer bzw. Platz in der
Modus-Liste: ``nach`` = Kennung des Eintrags davor – eigener Modus oder andere Gruppenregel –,
``""`` oder ohne Angabe = ganz oben).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .modell import FensterAktion, Rollladen
from .sprache import tr

MAX_STAFFELUNG_S = 60.0
GRUPPEN_TYPEN = ("begrenzer", "zeit", "schlummer")
MAX_VERSATZ_MIN = 720
_KENNUNG = re.compile(r"[a-z0-9_]{1,40}")


@dataclass
class Gruppe:
    id: str
    name: str = ""
    rollladen: list[str] = field(default_factory=list)
    staffelung_s: float = 0.0
    regeln: list[dict[str, Any]] = field(default_factory=list)


def _regel_fehler(regel: dict[str, Any]) -> list[str]:
    try:
        probe = Rollladen.aus_dict({"name": "Probe", "cover": {"entity_id": "cover.probe"}, "modi": [regel]})
        return probe.pruefe()
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        return [tr("ist nicht lesbar: {err}", err=err)]


def lies_gruppen(roh: Any) -> list[Gruppe]:
    """Fehlertolerant: Unbrauchbares wird übergangen, nie ein Absturz."""
    gruppen: list[Gruppe] = []
    for d in roh if isinstance(roh, list) else []:
        if not isinstance(d, dict) or not _KENNUNG.fullmatch(str(d.get("id") or "")):
            continue
        staffel = d.get("staffelung_s")
        if isinstance(staffel, bool) or not isinstance(staffel, (int, float)):
            staffel = 0
        liste = d.get("rollladen") if isinstance(d.get("rollladen"), list) else []
        regeln = d.get("regeln") if isinstance(d.get("regeln"), list) else []
        gruppen.append(Gruppe(
            id=str(d["id"]), name=str(d.get("name") or d["id"]), rollladen=[str(r) for r in liste],
            staffelung_s=min(max(float(staffel), 0.0), MAX_STAFFELUNG_S),
            # eine kaputte Regel (z. B. aus einer Sicherung) darf nie den Start verhindern
            regeln=[r for r in (ohne_fensterzustaende(r) for r in regeln
                                if isinstance(r, dict) and r.get("typ") in GRUPPEN_TYPEN and r.get("id"))
                    if not _regel_fehler(r)],
        ))
    return gruppen


def pruefe_gruppe(daten: Any, andere: list[Gruppe]) -> list[str]:
    """Fehlertexte (Deutsch) für eine zu speichernde Gruppe."""
    if not isinstance(daten, dict):
        return [tr("Gruppe: ungültige Angaben")]
    f: list[str] = []
    name = str(daten.get("name") or "").strip()
    if not name:
        f.append(tr("Name fehlt"))
    elif any(g.name.strip().lower() == name.lower() for g in andere):
        f.append(tr("Eine Gruppe „{name}“ gibt es schon", name=name))
    if not isinstance(daten.get("rollladen"), list):
        f.append(tr("Rollläden: Liste erwartet"))
    staffel = daten.get("staffelung_s", 0)
    if isinstance(staffel, bool) or not isinstance(staffel, (int, float)) or not 0 <= staffel <= MAX_STAFFELUNG_S:
        f.append(tr("Versetzt fahren: muss zwischen 0 und {int} s liegen", int=int(MAX_STAFFELUNG_S)))
    regeln = daten.get("regeln", [])
    if not isinstance(regeln, list) or not all(isinstance(r, dict) for r in regeln):
        return [*f, tr("Gemeinsame Regeln: ungültige Angaben")]
    ids = [str(r.get("id") or "") for r in regeln]
    if len(ids) != len(set(ids)) or not all(_KENNUNG.fullmatch(i) for i in ids):
        f.append(tr("Gemeinsame Regeln: Kennung fehlt oder ist doppelt"))
    for r in regeln:
        if r.get("typ") not in GRUPPEN_TYPEN:
            f.append(tr("Gemeinsame Modi: nur Grenze/Sperre, Zeit- und Schlummermodus sind möglich"))
            continue
        wer = tr("Regel „{get}“", get=r.get('name') or r.get('id'))
        f += [f"{wer} – {t}" for t in _regel_fehler(ohne_fensterzustaende(r))]
    return f


def _ohne_pro_zustand(fv: Any) -> Any:
    return {**fv, "pro_zustand": {}} if isinstance(fv, dict) else fv


def ohne_fensterzustaende(regel: dict[str, Any]) -> dict[str, Any]:
    """Fensterverhalten einer Gruppenregel: nur das Standardverhalten (gilt für jeden offenen Zustand)."""
    neu = dict(regel)
    if "fenster_verhalten" in regel:
        neu["fenster_verhalten"] = _ohne_pro_zustand(regel["fenster_verhalten"])
    plaene = (regel.get("einstellungen") or {}).get("plaene")
    if regel.get("typ") == "zeit" and isinstance(plaene, dict):
        neu["einstellungen"] = {**regel["einstellungen"], "plaene": {
            k: {**p, "fenster_verhalten": _ohne_pro_zustand(p.get("fenster_verhalten")),
                "fenster_verhalten_alternativ": _ohne_pro_zustand(p.get("fenster_verhalten_alternativ"))}
            if isinstance(p, dict) else p for k, p in plaene.items()}}
    return neu


def _prozent(wert: Any) -> int | None:
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not 0 <= wert <= 100:
        return None
    return math.floor(wert + 0.5)  # wie Math.round im Panel (2,5 -> 3)


def _verschoben(zp: Any, minuten: int) -> Any:
    """Zeitpunkt um ``minuten`` verschoben; die Summe bleibt in ±MAX_VERSATZ_MIN."""
    if not isinstance(zp, dict) or not minuten:
        return zp
    alt = zp.get("versatz_min")
    alt = alt if isinstance(alt, (int, float)) and not isinstance(alt, bool) else 0
    return {**zp, "versatz_min": max(-MAX_VERSATZ_MIN, min(MAX_VERSATZ_MIN, int(alt) + minuten))}


def _setze_verschoben(d: dict[str, Any], minuten: int) -> None:
    """Nur einen vorhandenen Zeitpunkt verschieben – ein fehlender bleibt fehlend (dann gilt die Vorgabe)."""
    if "zeitpunkt" in d:
        d["zeitpunkt"] = _verschoben(d["zeitpunkt"], minuten)


def angepasst(regel: dict[str, Any], abweichung: dict[str, Any]) -> dict[str, Any]:
    """Zeit-/Schlummermodus einer Gruppe mit den Anpassungen eines Rollladens. Unbrauchbare Werte gelten als leer.

    ``position_zu``: Zufahr-Position (Zeit: Sommer und Winter; Schlummer: beide Pläne), ``position_auf``: Auffahr-Position
    (nur Zeit), ``versatz_min``: wird auf jeden Zeitpunkt des Modus addiert (höchstens ±12 Std.).
    """
    if regel.get("typ") not in ("zeit", "schlummer") or not isinstance(regel.get("einstellungen"), dict):
        return regel
    zu = _prozent(abweichung.get("position_zu"))
    auf = _prozent(abweichung.get("position_auf"))
    v = abweichung.get("versatz_min")
    versatz = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= MAX_VERSATZ_MIN else 0
    if zu is None and auf is None and not versatz:
        return regel
    e = regel["einstellungen"]
    plaene = e.get("plaene") if isinstance(e.get("plaene"), dict) else {}
    neu_plaene: dict[str, Any] = {}
    for name, p in plaene.items():
        if not isinstance(p, dict):
            neu_plaene[name] = p
            continue
        p = dict(p)
        if regel["typ"] == "schlummer":
            if zu is not None:
                p["position"] = zu
            if isinstance(p.get("zeitpunkte"), list):
                p["zeitpunkte"] = [_verschoben(z, versatz) for z in p["zeitpunkte"]]
        else:
            if isinstance(p.get("zufahren"), dict):
                z = dict(p["zufahren"])
                if zu is not None:
                    z["position"] = zu
                _setze_verschoben(z, versatz)
                p["zufahren"] = z
            if isinstance(p.get("auffahren"), dict):
                a = dict(p["auffahren"])
                if auf is not None:
                    a["position"] = auf
                _setze_verschoben(a, versatz)
                if isinstance(a.get("frei"), dict):
                    a["frei"] = dict(a["frei"])
                    _setze_verschoben(a["frei"], versatz)
                p["auffahren"] = a
        neu_plaene[name] = p
    return {**regel, "einstellungen": {**e, "plaene": neu_plaene}}


def regel_modus_id(gruppe: Gruppe, regel: dict[str, Any]) -> str:
    return f"g_{gruppe.id}_{regel['id']}"


def gruppe_von(gruppen: list[Gruppe], modus_id: str) -> Gruppe | None:
    """Die Gruppe, aus deren Regel ein Modus stammt (None = eigener Modus des Rollladens)."""
    return next((g for g in gruppen if any(regel_modus_id(g, r) == modus_id for r in g.regeln)), None)


def anordnen(modi: list[dict[str, Any]], regeln: list[tuple[str, dict[str, Any], Any]]) -> list[Any]:
    """Reihenfolge aus eigenen Modi und Gruppenregeln ``(modus_id, regel, nach)``.

    ``nach`` ist die Kennung des Eintrags davor: ein eigener Modus oder eine andere Gruppenregel; ``""``,
    ohne Angabe oder unbekannt = ganz oben (in der Reihenfolge der Gruppen und Regeln). Ringe werden
    aufgebrochen (die erste Regel im Ring rutscht nach oben). Gibt eigene Modi und Regel-Tupel gemischt zurück.
    """
    eigene = {m.get("id") for m in modi if m.get("id")}
    regel_ids = {mid for mid, _, _ in regeln}
    anker: dict[str, str] = {}
    for mid, _, platz in regeln:
        platz = platz if isinstance(platz, str) else ""
        anker[mid] = platz if platz != mid and (platz in eigene or platz in regel_ids) else ""

    def schlummer(von: str) -> list[tuple[str, dict[str, Any], Any]]:
        return [r for r in regeln if anker[r[0]] == von]

    while True:  # Ringe auflösen: Unerreichbares bekommt den Platz ganz oben
        erreicht: set[str] = set()
        stapel = ["", *eigene]
        while stapel:
            for r in schlummer(stapel.pop()):
                if r[0] not in erreicht:
                    erreicht.add(r[0])
                    stapel.append(r[0])
        rest = [mid for mid, _, _ in regeln if mid not in erreicht]
        if not rest:
            break
        anker[rest[0]] = ""

    aus: list[Any] = []

    def folge(von: str) -> None:
        for r in schlummer(von):
            aus.append(r)
            folge(r[0])

    folge("")
    for m in modi:
        aus.append(m)
        if m.get("id"):
            folge(m["id"])
    return aus


def mit_gruppenregeln(daten: dict[str, Any], gruppen: list[Gruppe], rollladen_id: str) -> dict[str, Any]:
    """Die Rollladen-Daten samt den Regeln seiner Gruppen (nur für die Laufzeit, wird nie gespeichert).

    Abgeschaltete Regeln zählen beim Platzieren mit (andere Regeln können „nach“ ihnen stehen) und fallen
    erst danach heraus.
    """
    abweichung = daten.get("gruppen_regeln") if isinstance(daten.get("gruppen_regeln"), dict) else {}
    modi = list(daten.get("modi") or [])
    regeln: list[tuple[str, dict[str, Any], Any]] = []
    aus: set[str] = set()
    for g in gruppen:
        if rollladen_id not in g.rollladen:
            continue
        for regel in g.regeln:
            mid = regel_modus_id(g, regel)
            if any(mid == r[0] for r in regeln):
                continue
            a = abweichung.get(mid) if isinstance(abweichung.get(mid), dict) else {}
            if a.get("aus"):
                aus.add(mid)
            regeln.append((mid, angepasst(regel, a), a.get("nach")))
    if len(aus) == len(regeln):
        return daten
    neu = []
    for e in anordnen(modi, regeln):
        if isinstance(e, tuple):
            if e[0] not in aus:
                neu.append({**e[1], "id": e[0]})
        else:
            neu.append(e)
    return {**daten, "modi": neu}


def sicheres_ziel(ziel: int, fenster: FensterAktion | None) -> int:
    """Gruppentaste „zu“: Eine Fenster-Einstellung (offen/gekippt) begrenzt, damit niemand ausgesperrt wird."""
    if fenster is not None and fenster.aktion in ("position", "min_position") and fenster.wert is not None:
        return max(ziel, int(fenster.wert))
    return ziel


SAMMEL_S = 1.0  # so lange sammelt das versetzte Fahren, wer fahren will, bevor sie die Plätze nach Reihenfolge vergibt


class Staffel:
    """Verteilt die Fahrbefehle der Gruppenmitglieder zeitlich. Wer in mehreren Gruppen ist: größter Abstand.

    Reihenfolge: Wer fahren will, meldet sich zu einer **Runde** an (``SAMMEL_S`` lang offen). Danach werden
    die Plätze in der Reihenfolge der Gruppe vergeben (Liste ``rollladen``), nicht danach, wer zuerst gerechnet hat.
    """

    def __init__(self) -> None:
        self._letzter: dict[str, datetime] = {}  # Gruppe -> zuletzt vergebener Zeitpunkt
        self._platz: dict[str, datetime] = {}  # Rollladen -> reservierter Zeitpunkt
        self._runde: dict[str, tuple[datetime, list[str]]] = {}  # Gruppe -> (Ende der Anmeldung, Rollläden)

    @staticmethod
    def _gruppen_von(rollladen_id: str, gruppen: list[Gruppe]) -> list[Gruppe]:
        return [g for g in gruppen if g.staffelung_s > 0 and rollladen_id in g.rollladen]

    def warte_bis(self, rollladen_id: str, gruppen: list[Gruppe], jetzt: datetime) -> datetime | None:
        """``None`` = jetzt fahren, sonst der Zeitpunkt, zu dem neu gerechnet werden soll."""
        meine = self._gruppen_von(rollladen_id, gruppen)
        if not meine:
            return None
        abstand = timedelta(seconds=max(g.staffelung_s for g in meine))
        platz = self._platz.get(rollladen_id)
        if platz is not None and jetzt - platz > abstand:  # verfallener Platz
            del self._platz[rollladen_id]
            platz = None
        if platz is None:
            offen = [self._runde[g.id][0] for g in meine if g.id in self._runde and self._runde[g.id][0] > jetzt]
            if offen:  # eine Runde sammelt noch: anmelden und bis zu ihrem Ende warten
                ende = max(offen)
                for g in meine:
                    bis, liste = self._runde.get(g.id, (ende, []))
                    if rollladen_id not in liste:
                        liste.append(rollladen_id)
                    self._runde[g.id] = (bis, liste)
                return ende
            for g in meine:
                if g.id in self._runde and rollladen_id in self._runde[g.id][1]:
                    self._verteile(g, gruppen)
            platz = self._platz.get(rollladen_id)
            if platz is None:  # keine Runde, die ihn kennt: eine neue eröffnen
                ende = jetzt + timedelta(seconds=SAMMEL_S)
                for g in meine:
                    self._runde[g.id] = (ende, [rollladen_id])
                return ende
        if platz - jetzt > timedelta(seconds=0.2):
            return platz
        del self._platz[rollladen_id]
        for g in meine:  # kam die Fahrt später als geplant, zählt der Abstand ab jetzt
            self._letzter[g.id] = max(self._letzter.get(g.id, jetzt), jetzt)
        return None

    def hat_platz(self, rollladen_id: str) -> bool:
        """Hat der Rollladen schon seinen eigenen Zeitpunkt (die Sammelrunde ist abgeschlossen)?"""
        return rollladen_id in self._platz

    def _verteile(self, gruppe: Gruppe, gruppen: list[Gruppe]) -> None:
        """Vergibt die Plätze einer abgeschlossenen Runde in der Reihenfolge der Gruppe."""
        ende, angemeldet = self._runde.pop(gruppe.id)
        rang = {rid: i for i, rid in enumerate(gruppe.rollladen)}
        for rid in sorted(angemeldet, key=lambda r: rang.get(r, len(rang))):
            if rid in self._platz:
                continue
            seine = self._gruppen_von(rid, gruppen)
            if not seine:
                continue
            abstand = timedelta(seconds=max(g.staffelung_s for g in seine))
            platz = ende
            for g in seine:
                if g.id in self._letzter:
                    platz = max(platz, self._letzter[g.id] + abstand)
            for g in seine:
                self._letzter[g.id] = platz
            self._platz[rid] = platz


def gemischte_gruppen(gruppen: list[Gruppe], typ_von: dict[str, str]) -> list[str]:
    """Gruppen, die Behangtypen mischen. Gemeinsame Werte hätten dort gegensätzliche Bedeutung (100 %: offen bzw.
    ausgefahren)."""
    return [
        tr("Gruppe „{name}“: Rollläden, Markisen und Jalousien gehen nicht zusammen in eine Gruppe", name=g.name)
        for g in gruppen
        if len({typ_von[r] for r in g.rollladen if r in typ_von}) > 1
    ]
