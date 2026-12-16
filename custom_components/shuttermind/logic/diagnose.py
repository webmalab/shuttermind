"""Lesbare Diagnose für das Panel: Auffälligkeiten erkennen und als Text zusammenfassen.

Reines Python ohne Home-Assistant-Importe. ``diagnosebericht.py`` sammelt die Zustände aus Home Assistant
und reicht sie hier als einfache Dictionaries herein; Zeiten kommen schon als lesbarer Text.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from .sprache import tr

FEHLER = "fehler"
WARNUNG = "warnung"
INFO = "info"
_RANG = {FEHLER: 0, WARNUNG: 1, INFO: 2}
_STUFE_TEXT = {FEHLER: "Fehler", WARNUNG: "Warnung", INFO: "Info"}

STANDARD_VERALTET_H = 24.0  # Messwert ohne Meldung seit so vielen Stunden (Einstellung „diagnose_veraltet_h“)
MAX_VERALTET_H = 720.0
# Nur Messwerte können „veralten“; Schalter, Kontakte und Cover melden sich zu Recht tagelang nicht
_KANN_VERALTEN = ("sensor.",)


@dataclass
class Auffaelligkeit:
    stufe: str
    text: str

    def als_dict(self) -> dict[str, Any]:
        return asdict(self)


def veraltet_grenze_h(wert: Any) -> float:
    """Einstellung lesen; ungültig → Standard, 0 = aus."""
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return STANDARD_VERALTET_H
    if math.isnan(zahl) or zahl < 0:
        return STANDARD_VERALTET_H
    return min(zahl, MAX_VERALTET_H)


def dauer_text(sekunden: float) -> str:
    """„5 Min.“, „3 Std.“, „2 Tagen“ (für „seit …“)."""
    minuten = int(max(0.0, sekunden) // 60)
    if minuten < 1:
        return tr("weniger als 1 Min.")
    if minuten < 60:
        return tr("{minuten} Min.", minuten=minuten)
    stunden = minuten // 60
    if stunden < 48:
        return tr("{stunden} Std.", stunden=stunden)
    return tr("{stunden_24} Tagen", stunden_24=stunden // 24)


def entitaet_problem(e: dict[str, Any], grenze_h: float) -> Auffaelligkeit | None:
    """Was mit einer eingetragenen Entität nicht stimmt (``None``: alles in Ordnung).

    ``e``: ``entity_id``, ``zustand`` (``None`` = kein Zustand), ``alter_s`` (seit der letzten Meldung),
    ``deaktiviert``.
    """
    eid = str(e.get("entity_id") or "")
    zustand = e.get("zustand")
    if e.get("deaktiviert"):
        return Auffaelligkeit(FEHLER, tr("ist deaktiviert"))
    if zustand is None:
        return Auffaelligkeit(FEHLER, tr("fehlt in Home Assistant"))
    if zustand == "unavailable":
        return Auffaelligkeit(WARNUNG, tr("ist nicht verfügbar"))
    if zustand == "unknown":
        return Auffaelligkeit(WARNUNG, tr("hat keinen Wert (unbekannt)"))
    alter = e.get("alter_s")
    if grenze_h > 0 and eid.startswith(_KANN_VERALTEN) and isinstance(alter, (int, float)) and alter > grenze_h * 3600:
        return Auffaelligkeit(WARNUNG, tr("meldet sich seit {dauer_text} nicht", dauer_text=dauer_text(alter)))
    return None


def _entitaeten_auffaelligkeiten(entitaeten: list[dict[str, Any]], grenze_h: float) -> list[Auffaelligkeit]:
    liste = []
    for e in entitaeten:
        p = entitaet_problem(e, grenze_h)
        if p is None:
            continue
        verwendung = ", ".join(e.get("verwendung") or []) or tr("Entität")
        name = e.get("name") or e.get("entity_id")
        liste.append(Auffaelligkeit(p.stufe, tr("{verwendung} „{name}“ {text}", verwendung=verwendung, name=name, text=p.text)))
    return liste


def sortiert(liste: list[Auffaelligkeit]) -> list[Auffaelligkeit]:
    return sorted(liste, key=lambda a: _RANG.get(a.stufe, 9))


def rollladen_auffaelligkeiten(d: dict[str, Any], grenze_h: float) -> list[Auffaelligkeit]:
    """Alles, was beim Rollladen auffällt, wichtigstes zuerst.

    Erwartete Schlüssel (alle optional): ``entitaeten``, ``fahrverhalten_offen`` (Namen), ``fahrzeiten_fehlen``,
    ``hauptschalter_an``, ``automatik_an``, ``testbetrieb``, ``gesperrt_durch``, ``sperre_blockiert``,
    ``manuell_bis``, ``motorschutz`` (``{"min": .., "gefahren_min": ..}``), ``blockaden`` (Liste mit ``text``),
    ``hinweise`` und ``warnungen`` (Texte), ``antriebstest_laeuft``, ``test_bis``, ``hand_vorrang``.
    """
    a: list[Auffaelligkeit] = _entitaeten_auffaelligkeiten(d.get("entitaeten") or [], grenze_h)
    offen = d.get("fahrverhalten_offen") or []
    if offen:
        a.append(Auffaelligkeit(WARNUNG, tr("Fahrverhalten unvollständig ({join}) – Antriebstest im Reiter „Testen“", join=', '.join(offen))))
    if d.get("fahrzeiten_fehlen"):
        a.append(Auffaelligkeit(INFO, tr("Keine Fahrzeiten eingetragen: Motorschutz und Fahrtanzeige rechnen mit Schätzwerten")))
    for text in d.get("warnungen") or []:
        a.append(Auffaelligkeit(WARNUNG, text))
    for text in d.get("hinweise") or []:
        a.append(Auffaelligkeit(WARNUNG, tr("Hinweis zu den Einstellungen: {text}", text=text)))
    blockaden = d.get("blockaden") or []
    if blockaden:
        letzte = blockaden[0].get("text") or ""
        a.append(Auffaelligkeit(WARNUNG, tr("{len} Fahrt(en) nicht angekommen, zuletzt: {letzte}", len=len(blockaden), letzte=letzte).rstrip(", :")))
    ms = d.get("motorschutz") or {}
    if ms.get("min") and ms.get("gefahren_min", 0) >= ms["min"]:
        a.append(Auffaelligkeit(WARNUNG, tr("Motorschutz: {ms} von {ms2} Min. in der letzten Stunde gefahren, die Automatik wartet", ms=f"{ms['gefahren_min']:g}", ms2=f"{ms['min']:g}")))
    if d.get("hauptschalter_an") is False:
        a.append(Auffaelligkeit(WARNUNG, tr("Hauptschalter ist aus: keine automatischen Fahrten")))
    elif d.get("gesperrt_durch"):
        a.append(Auffaelligkeit(WARNUNG, tr("Automatik gesperrt: {d}", d=d['gesperrt_durch'])))
    if d.get("sperre_blockiert"):
        a.append(Auffaelligkeit(INFO, str(d["sperre_blockiert"])))
    if d.get("testbetrieb"):
        a.append(Auffaelligkeit(INFO, tr("Testbetrieb ist an: Shuttermind rechnet, fährt aber nicht")))
    if d.get("automatik_an") is False:
        a.append(Auffaelligkeit(INFO, tr("Automatik-Schalter ist aus")))
    if d.get("manuell_bis"):
        a.append(Auffaelligkeit(INFO, tr("Manuelle Pause bis {d}", d=d['manuell_bis'])))
    if d.get("hand_vorrang"):
        a.append(Auffaelligkeit(INFO, str(d["hand_vorrang"])))
    if d.get("test_bis"):
        a.append(Auffaelligkeit(INFO, tr("Ein Modus ist zum Testen festgehalten bis {d}", d=d['test_bis'])))
    if d.get("antriebstest_laeuft"):
        a.append(Auffaelligkeit(INFO, tr("Antriebstest läuft")))
    return sortiert(a)


def gesamt_auffaelligkeiten(d: dict[str, Any], grenze_h: float) -> list[Auffaelligkeit]:
    """Zentrale: Entitäten der Einstellungen für alle Rollläden und der Hauptschalter."""
    a = _entitaeten_auffaelligkeiten(d.get("entitaeten") or [], grenze_h)
    if d.get("hauptschalter_an") is False:
        a.append(Auffaelligkeit(WARNUNG, tr("Hauptschalter ist aus: keine automatischen Fahrten")))
    return sortiert(a)


# --- Text zum Kopieren ---------------------------------------------------------------------------------------


def _wert(w: Any) -> str:
    if w is None or w == "":
        return "–"
    if w is True:
        return tr("ja")
    if w is False:
        return tr("nein")
    return str(w)


def _abschnitt(titel: str, zeilen: list[str]) -> list[str]:
    return ["", titel, *(zeilen or [tr("- (nichts)")])]


def _auffaelligkeiten_zeilen(liste: list[dict[str, Any]]) -> list[str]:
    if not liste:
        return [tr("- keine")]
    return [f"- [{tr(_STUFE_TEXT.get(x.get('stufe'), x.get('stufe')))}] {x.get('text')}" for x in liste]


def _entitaeten_zeilen(liste: list[dict[str, Any]]) -> list[str]:
    zeilen = []
    for e in liste:
        alter = e.get("alter_s")
        seit = tr(", seit {dauer_text}", dauer_text=dauer_text(alter)) if isinstance(alter, (int, float)) else ""
        verwendung = ", ".join(e.get("verwendung") or [])
        zustand = tr("fehlt") if e.get("zustand") is None else e.get("zustand")
        zeilen.append(f"- {e.get('entity_id')} ({verwendung}): {zustand}{seit}")
    return zeilen


def bericht_text(b: dict[str, Any]) -> str:
    """Kompakter Text eines Berichts (Rollladen oder gesamt), zum Einfügen in eine Nachricht."""
    if b.get("art") == "rollladen":
        kopf = tr("Shuttermind-Diagnose: {get} (Version {get2}, {get3})", get=b.get('name'), get2=b.get('version'), get3=b.get('zeit'))
    else:
        kopf = tr("Shuttermind-Diagnose: alle Rollläden (Version {get}, Home Assistant {get2}, {get3})", get=b.get('version'), get2=b.get('home_assistant'), get3=b.get('zeit'))
    z = [kopf]
    z += _abschnitt(tr("Auffälligkeiten"), _auffaelligkeiten_zeilen(b.get("auffaelligkeiten") or []))
    if b.get("art") == "rollladen":
        z += _abschnitt(tr("Jetzt"), [f"- {k}: {_wert(v)}" for k, v in (b.get("jetzt") or {}).items()])
        modi = [
            f"{i}. {m.get('name')}: {m.get('status')}"
            + (f", {m['position']} %" if m.get("position") is not None else "")
            + (f" – {m['text']}" if m.get("text") else "")
            for i, m in enumerate(b.get("modi") or [], 1)
        ]
        z += _abschnitt(tr("Modi (oberster mit Position gewinnt)"), modi)
        z += _abschnitt(tr("Fahrverhalten"), [f"- {k}: {_wert(v)}" for k, v in (b.get("fahrverhalten") or {}).items()])
        z += _abschnitt(tr("Nicht angekommen"), [f"- {x.get('zeit', '')} {x.get('text', '')}".rstrip() for x in b.get("blockaden") or []])
        z += _abschnitt(tr("Entitäten"), _entitaeten_zeilen(b.get("entitaeten") or []))
        z += _abschnitt(tr("Protokoll (neueste zuerst)"), [f"- {x.get('zeit')} {x.get('text')}" for x in b.get("protokoll") or []])
    else:
        z += _abschnitt(tr("Allgemein"), [f"- {k}: {_wert(v)}" for k, v in (b.get("allgemein") or {}).items()])
        rolllaeden = []
        for r in b.get("rolllaeden") or []:
            rolllaeden.append(
                f"- {r.get('name')}: {r.get('status') or '–'}"
                + (tr(" (Ziel {r} %", r=r['ziel']) if r.get("ziel") is not None else tr(" (Ziel –"))
                + (tr(", jetzt {r} %)", r=r['position']) if r.get("position") is not None else ")")
            )
            rolllaeden += [f"  {zeile}" for zeile in _auffaelligkeiten_zeilen(
                [x for x in r.get("auffaelligkeiten") or [] if x.get("stufe") != INFO]) if zeile != tr("- keine")]
        z += _abschnitt(tr("Rollläden (Fehler und Warnungen eingerückt)"), rolllaeden)
        z += _abschnitt(tr("Gruppen"), [f"- {g.get('name')}: {', '.join(g.get('mitglieder') or [])}" for g in b.get("gruppen") or []])
        z += _abschnitt(tr("Entitäten der Einstellungen für alle Rollläden"), _entitaeten_zeilen(b.get("entitaeten") or []))
    return "\n".join(z) + "\n"
