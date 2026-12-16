"""Lesbare Diagnose im Panel: sammelt Zustände aus Home Assistant für ``logic/diagnose.py``.

Je Rollladen (Reiter „🩺 Diagnose“) und für die ganze Integration (Einstellungen → „🩺 Diagnose“).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .logic.diagnose import (
    bericht_text,
    gesamt_auffaelligkeiten,
    rollladen_auffaelligkeiten,
    veraltet_grenze_h,
)
from .logic.markise import gemeinsam_text
from .logic.modell import FAHRVERHALTEN_NAMEN
from .logic.motorschutz import im_fenster
from .logic.sicherung import finde_entitaeten
from .logic.sonne import ereignis_zeiten
from .logic.sprache import tr

PROTOKOLL_ZEILEN = 20
STATUS_TEXT = {
    "gewinner": "gewinnt", "ueberstimmt": "überstimmt", "inaktiv": "inaktiv", "stumm": "stumm",
    "fenster": "Fenster", "grenzen": "Grenzen", "sperre": "Sperre", "wartet": "wartet",
}
_FAEHIGKEIT = {"ja": "ja", "nein": "nein", "rueckmeldung": "Rückmeldungen des Antriebs", "befehle": "Befehlen in Home Assistant"}


def _zone(hass: HomeAssistant) -> ZoneInfo:
    return ZoneInfo(hass.config.time_zone)


def _zeit(hass: HomeAssistant, wert: datetime | str | None, mit_datum: bool = True) -> str | None:
    if wert is None:
        return None
    if isinstance(wert, str):
        try:
            wert = datetime.fromisoformat(wert)
        except ValueError:
            return wert
    lokal = wert.astimezone(_zone(hass))
    return f"{lokal:%d.%m. %H:%M:%S}" if mit_datum else f"{lokal:%H:%M}"


def _entitaeten(hass: HomeAssistant, daten: dict[str, Any]) -> list[dict[str, Any]]:
    """Eingetragene Entitäten mit Zustand und Alter der letzten Meldung."""
    registry = er.async_get(hass)
    jetzt = dt_util.utcnow()
    gesammelt: dict[str, dict[str, Any]] = {}
    for eid, art in finde_entitaeten(daten):
        eintrag = gesammelt.setdefault(eid, {"entity_id": eid, "verwendung": []})
        if art not in eintrag["verwendung"]:
            eintrag["verwendung"].append(art)
    for eid, eintrag in gesammelt.items():
        z = hass.states.get(eid)
        reg = registry.async_get(eid)
        gemeldet = (getattr(z, "last_reported", None) or z.last_updated) if z is not None else None
        eintrag.update(
            name=(z.name if z is not None else None) or (reg.name or reg.original_name if reg else None) or eid,
            zustand=z.state if z is not None else None,
            alter_s=round((jetzt - gemeldet).total_seconds()) if gemeldet is not None else None,
            deaktiviert=bool(reg and reg.disabled_by),
        )
    return list(gesammelt.values())


def _grenze(entry: ConfigEntry) -> float:
    return veraltet_grenze_h((entry.options or {}).get("diagnose_veraltet_h"))


def rollladen_bericht(hass: HomeAssistant, entry: ConfigEntry, k: Any) -> dict[str, Any]:
    """Bericht eines Rollladens: Auffälligkeiten, Stand, Modi, Fahrverhalten, Entitäten, Protokoll."""
    from .reparaturen import sichtbare_hinweise
    from .verwaltung import VERSION

    jetzt = dt_util.utcnow()
    r = k.rollladen
    c = r.cover
    e = k.entscheidung
    entitaeten = _entitaeten(hass, dict(k.subentry.data))
    gefahren_s = sum(dauer for _um, dauer in im_fenster(k._fahrten, jetzt))
    blockaden = [
        {"zeit": _zeit(hass, b.get("zeit")),
         "text": tr("Ziel {get} %, stehen geblieben bei {get2} %", get=b.get('ziel'), get2=b.get('position'))
                 + (f", {b['temp']:g} °C" if isinstance(b.get("temp"), (int, float)) else "")
                 + (tr(" (Frost)") if b.get("frost") else "")}
        for b in reversed(k._blockaden[-10:])
    ]
    cover_zustand = hass.states.get(c.entity_id)
    roh = {
        "entitaeten": entitaeten,
        "fahrverhalten_offen": r.fahrverhalten_offen(),
        "fahrzeiten_fehlen": not (c.fahrzeit_auf_s and c.fahrzeit_zu_s),
        "hauptschalter_an": k.zentrale.hauptschalter_an,
        "automatik_an": k.automatik_an,
        "testbetrieb": k.testbetrieb,
        "gesperrt_durch": k.automatik_gesperrt_durch,
        "sperre_blockiert": k.sperre_blockiert,
        "manuell_bis": _zeit(hass, k.manuell_bis, mit_datum=False) if k.manuell_bis and k.manuell_bis > jetzt else None,
        "hand_vorrang": k.hand_vorrang,
        "motorschutz": {"min": r.motorschutz_min or 0, "gefahren_min": round(gefahren_s / 60, 1)},
        "blockaden": blockaden,
        "hinweise": [h.text for h in sichtbare_hinweise(hass, entry, k.subentry.subentry_id)],
        "warnungen": k.warnungen(),
        "antriebstest_laeuft": k.antriebstest_laeuft,
        "test_bis": _zeit(hass, k.test_bis, mit_datum=False) if k.test_bis and k.test_bis > jetzt else None,
    }
    auffaellig = rollladen_auffaelligkeiten(roh, _grenze(entry))
    position = k.position_fuer_karte
    jetzt_daten = {
        tr("Status"): k.status_text,
        tr("Ziel"): (f"{e.position} %" if e.position is not None else tr("keine Fahrt")) if e is not None else None,
        tr("Grund"): e.grund if e is not None else None,
        tr("Position"): f"{position} %" if position is not None else None,
        tr("Zustand des Antriebs"): cover_zustand.state if cover_zustand is not None else None,
        tr("Fahrplan"): k.fahrplan.grund if k.fahrplan else None,
        tr("Automatik"): k.automatik_an,
        tr("Testbetrieb"): k.testbetrieb,
    }
    fahrverhalten = {
        tr("Fahrzeit auf"): f"{c.fahrzeit_auf_s:g} s" if c.fahrzeit_auf_s else None,
        tr("Fahrzeit zu"): f"{c.fahrzeit_zu_s:g} s" if c.fahrzeit_zu_s else None,
        tr("Verzögerung der Rückmeldung"): f"{c.meldeverzoegerung_s:g} s" if c.meldeverzoegerung_s else "0 s",
        **{tr(FAHRVERHALTEN_NAMEN[n]): tr(_FAEHIGKEIT.get(getattr(c, n), getattr(c, n))) for n in ("fahrstatus", "position", "stopp", "handbedienung")},
        tr("Richtung invertiert"): bool(c.invertiert),
        tr("Motorschutz"): (tr("{roh} von {motorschutz_min} Min. in der letzten Stunde", roh=f"{roh['motorschutz']['gefahren_min']:g}", motorschutz_min=f"{r.motorschutz_min:g}")
                        if r.motorschutz_min else tr("aus")),
        tr("Positionssprünge ohne Befehl"): k.spruenge_anzahl,
    }
    modi = [
        {"name": z.get("name"), "status": tr(STATUS_TEXT.get(z.get("status"), z.get("status"))), "position": z.get("position"),
         "text": z.get("text") + (f" ({z['grund']})" if z.get("grund") and z.get("grund") != z.get("text") else "")}
        for z in (e.zeilen if e is not None else [])
    ]
    protokoll = [
        {"zeit": _zeit(hass, x.get("zeit")), "text": x.get("text"), "stufe": x.get("stufe")}
        for x in list(reversed(k.protokoll))[:PROTOKOLL_ZEILEN]
    ]
    bericht = {
        "art": "rollladen", "id": k.subentry.subentry_id, "name": r.name, "version": VERSION,
        "zeit": _zeit(hass, jetzt), "auffaelligkeiten": [a.als_dict() for a in auffaellig],
        "jetzt": jetzt_daten, "modi": modi, "fahrverhalten": fahrverhalten, "blockaden": blockaden,
        "entitaeten": entitaeten, "protokoll": protokoll,
    }
    bericht["text"] = k.anzeige(bericht_text(bericht))
    bericht["auffaelligkeiten"] = k.anzeige(bericht["auffaelligkeiten"])
    return bericht


def gesamt_bericht(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Bericht der ganzen Integration: Allgemeines, alle Rollläden in Kürze, Gruppen, zentrale Entitäten."""
    from .verwaltung import VERSION

    zentrale = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    koordinatoren = getattr(entry, "runtime_data", None) or {}
    optionen = dict(entry.options or {})
    jetzt = dt_util.utcnow()
    entitaeten = _entitaeten(hass, optionen)
    hauptschalter = getattr(zentrale, "hauptschalter_an", None)
    allgemein: dict[str, Any] = {tr("Hauptschalter"): hauptschalter}
    try:
        tag = jetzt.astimezone(_zone(hass)).date()
        sonne = ereignis_zeiten(tag, hass.config.latitude, hass.config.longitude, _zone(hass))
        for schluessel, name in (("sunriseStart", tr("Sonnenaufgang")), ("solarNoon", tr("Sonnenhöchststand")), ("sunsetEnd", tr("Sonnenuntergang"))):
            allgemein[name] = _zeit(hass, sonne.get(schluessel), mit_datum=False)
    except (TypeError, ValueError):
        pass  # ohne Standort keine Sonnenzeiten
    allgemein[tr("Zeitzone")] = str(hass.config.time_zone)
    rolllaeden = []
    for sid, k in koordinatoren.items():
        b = rollladen_bericht(hass, entry, k)
        stufen = [a["stufe"] for a in b["auffaelligkeiten"]]
        e = k.entscheidung
        rolllaeden.append({
            "id": sid, "name": k.rollladen.name, "status": k.status_kurz or k.status_text,
            "ziel": e.position if e is not None else None, "position": k.position_fuer_karte,
            "fehler": stufen.count("fehler"), "warnungen": stufen.count("warnung"),
            "auffaelligkeiten": k.anzeige(b["auffaelligkeiten"]),
        })
    rolllaeden.sort(key=lambda x: str(x["name"]).lower())
    namen = {sid: k.rollladen.name for sid, k in koordinatoren.items()}
    gruppen = [
        {"name": g.name, "mitglieder": [namen.get(r, r) for r in g.rollladen]}
        for g in (getattr(zentrale, "gruppen", None) or [])
    ]
    auffaellig = gesamt_auffaelligkeiten({"entitaeten": entitaeten, "hauptschalter_an": hauptschalter}, _grenze(entry))
    bericht = {
        "art": "gesamt", "version": VERSION, "home_assistant": HA_VERSION, "zeit": _zeit(hass, jetzt),
        "auffaelligkeiten": [a.als_dict() for a in auffaellig], "allgemein": allgemein,
        "rolllaeden": rolllaeden, "gruppen": gruppen, "entitaeten": entitaeten,
    }
    markisen = sum(k.rollladen.behangtyp == "markise" for k in koordinatoren.values())
    bericht["text"] = gemeinsam_text(bericht_text(bericht), markisen, len(koordinatoren), [*namen.values(), *(g["name"] for g in gruppen)])
    return bericht
