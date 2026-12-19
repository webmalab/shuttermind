"""Sichern und Wiederherstellen (WebSocket-Befehle des Panels)."""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import instance_id
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SUBENTRY_ROLLLADEN
from .logic.gruppen import gemischte_gruppen, lies_gruppen
from .logic.modell import BEHANG_FEST, Rollladen
from .logic.sicherung import (
    FORMAT,
    KENNUNG,
    domains_zu,
    ersetze_entitaeten,
    finde_entitaeten,
    pruefe_datei,
    version_schluessel,
)
from .logic.sprache import tr
from .logic.zentralwerte import entferne_vorgaben
from .verwaltung import VERSION, _eindeutige_id, _zentrale, pruefe_zentrale

_LOGGER = logging.getLogger(__name__)
# solange gesetzt, lädt die Integration bei Änderungen nicht neu (am Ende einmal gemeinsam)
SPERRE_NEULADEN = f"{DOMAIN}_stellt_wieder_her"
_SCHLOSS = f"{DOMAIN}_wiederherstellen_schloss"
_ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def _rueckweg(hass: HomeAssistant) -> Store:
    return Store(hass, 1, f"{DOMAIN}_vor_wiederherstellen")


def _schloss(hass: HomeAssistant) -> asyncio.Lock:
    """Immer nur ein Wiederherstellen bzw. Rückgängig gleichzeitig."""
    return hass.data.setdefault(_SCHLOSS, asyncio.Lock())


def _antrieb(daten: Any) -> str | None:
    cover = daten.get("cover")
    return cover.get("entity_id") if isinstance(cover, dict) else None


async def _stand(hass: HomeAssistant) -> dict[str, Any] | None:
    """Der Rückweg, falls er zur installierten Version passt (sonst wäre er womöglich im alten Format)."""
    stand = await _rueckweg(hass).async_load()
    return stand if stand and stand.get("version") == VERSION else None


def _rollladen(entry: ConfigEntry) -> dict[str, ConfigSubentry]:
    return {sid: s for sid, s in entry.subentries.items() if s.subentry_type == SUBENTRY_ROLLLADEN}


async def erstelle(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    koordinatoren = getattr(entry, "runtime_data", None) or {}
    liste = []
    for sid, sub in _rollladen(entry).items():
        daten = dict(sub.data)
        if sid in koordinatoren:
            daten["testbetrieb"] = koordinatoren[sid].testbetrieb
        liste.append({"id": sid, "daten": daten})
    return {
        "art": KENNUNG, "format": FORMAT, "version": VERSION, "erstellt": dt_util.now().isoformat(timespec="seconds"),
        "system": await instance_id.async_get(hass), "zentral": dict(entry.options), "rollladen": liste,
    }


def _angepasst(datei: dict[str, Any], daten: dict[str, Any]) -> dict[str, Any]:
    """Ältere Sicherungen auf den heutigen Stand bringen (früher standen Vorgabewerte im Modus)."""
    if version_schluessel(datei["version"]) >= version_schluessel("0.38.0"):
        return daten
    modi = [
        {**m, "einstellungen": entferne_vorgaben(m.get("typ"), m["einstellungen"])}
        if isinstance(m, dict) and isinstance(m.get("einstellungen"), dict) else m
        for m in daten.get("modi") or []
    ]
    return {**daten, "modi": modi}


def _vorhanden(hass: HomeAssistant, entity_id: str) -> bool:
    return hass.states.get(entity_id) is not None or er.async_get(hass).async_get(entity_id) is not None


async def plane(
    hass: HomeAssistant, entry: ConfigEntry, datei: Any, auswahl: dict[str, Any] | None,
    zuordnung: dict[str, str | None],
) -> dict[str, Any]:
    """Vorschau: was würde geschrieben, was ist zuzuordnen, was ist falsch. Ändert nichts."""
    fehler = pruefe_datei(datei, VERSION)
    if fehler:
        return {"ok": False, "fehler": fehler, "lesbar": False}
    try:
        return await _plane(hass, entry, datei, auswahl, zuordnung)
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        _LOGGER.debug("Sicherung nicht lesbar", exc_info=True)
        return {"ok": False, "fehler": [tr("Die Sicherung ist nicht lesbar: {err}", err=err)], "lesbar": False}


async def _plane(hass, entry, datei, auswahl, zuordnung) -> dict[str, Any]:
    anderes_system = datei.get("system") != await instance_id.async_get(hass)
    wahl_zentral = True if auswahl is None else bool(auswahl.get("zentral"))
    wahl_ids = {r["id"] for r in datei["rollladen"]} if auswahl is None else set(auswahl.get("rollladen") or [])
    gewaehlt = [(r["id"], _angepasst(datei, r["daten"])) for r in datei["rollladen"] if r["id"] in wahl_ids]

    # verwendete Entitäten der ausgewählten Teile
    verwendung: dict[str, list[str]] = {}
    teile = [(tr("Zentral"), datei["zentral"])] if wahl_zentral else []
    teile += [(str(daten.get("name") or rid), daten) for rid, daten in gewaehlt]
    for wo, daten in teile:
        for entity_id, art in finde_entitaeten(daten):
            text = f"{wo}: {art}"
            if text not in verwendung.setdefault(entity_id, []):
                verwendung[entity_id].append(text)
    entitaeten = []
    for entity_id in sorted(verwendung):
        da = _vorhanden(hass, entity_id)
        if anderes_system or not da:
            entitaeten.append({
                "entity_id": entity_id, "verwendung": verwendung[entity_id], "fehlt": not da,
                "domains": domains_zu(entity_id),
            })

    fehler: list[str] = []
    zuordnung = {k: v or None for k, v in zuordnung.items() if k in verwendung}
    for alt, neu in zuordnung.items():
        if neu is not None and not _ENTITY.match(str(neu)):
            fehler.append(tr("{alt}: „{neu}“ ist keine gültige Entität", alt=alt, neu=neu))
        elif neu is not None and neu.split(".")[0] not in domains_zu(alt):
            fehler.append(tr("{alt}: „{neu}“ ist von der Art her nicht passend", alt=alt, neu=neu))
    offen = [e["entity_id"] for e in entitaeten if anderes_system and e["entity_id"] not in zuordnung]

    zentral = None
    if wahl_zentral:
        zentral = ersetze_entitaeten(datei["zentral"], zuordnung)
        fehler += pruefe_zentrale(zentral)

    vorhanden = _rollladen(entry)
    ziele: dict[str, str] = {}  # Kennung in der Datei -> Kennung hier
    plan = []
    hinweise: list[str] = []
    for rid, roh in gewaehlt:
        daten = ersetze_entitaeten(roh, zuordnung)
        name = str(daten.get("name") or rid)
        modell = Rollladen.aus_dict(daten)
        gelockert = modell.lockere_fahrverhalten()
        if gelockert:
            hinweise.append(
                tr("{name}: „{join}“ passt nicht zu den Pflichten und wird auf offen gesetzt. Danach bitte die Messfahrt durchführen; bis dahin bleibt der Probebetrieb an.", name=name, join='“, „'.join(gelockert))
            )
            modell.testbetrieb = True
        fehler += [f"{name} – {t}" for t in modell.pruefe()]
        daten = modell.zu_dict()
        cover = modell.cover.entity_id
        ziel = rid if rid in vorhanden else next(
            (sid for sid, s in vorhanden.items() if _antrieb(s.data) == cover and sid not in wahl_ids), None
        )
        if ziel is None:
            aktion = "neu"
        else:
            alt = Rollladen.aus_dict(dict(vorhanden[ziel].data)).zu_dict()
            if alt.get("behangtyp", "rollladen") != daten.get("behangtyp", "rollladen"):
                fehler.append(f"{name} – {BEHANG_FEST}")
            aktion = "unveraendert" if {**alt, "testbetrieb": None} == {**daten, "testbetrieb": None} else "ueberschrieben"
            ziele[rid] = ziel
        plan.append({
            "id": rid, "ziel": ziel, "name": name, "aktion": aktion, "daten": daten, "cover": cover,
            "gelockert": bool(gelockert),
        })

    # kein Antrieb darf danach zu zwei Rollläden gehören
    belegt = {
        _antrieb(s.data): s.title
        for sid, s in vorhanden.items() if sid not in {p["ziel"] for p in plan}
    }
    for p in plan:
        if p["cover"] and p["cover"] in belegt:
            fehler.append(tr("{p}: Der Antrieb {p2} gehört schon zu „{belegt}“", p=p['name'], p2=p['cover'], belegt=belegt[p['cover']]))
        belegt[p["cover"]] = p["name"]

    typen = {sid: str(s.data.get("behangtyp") or "rollladen") for sid, s in vorhanden.items()}
    typen.update({p["ziel"] or p["id"]: p["daten"].get("behangtyp", "rollladen") for p in plan})

    if zentral is not None:
        # auch nicht ausgewählte Rollläden der Datei, die es hier unter anderer Kennung gibt
        for r in datei["rollladen"]:
            if r["id"] not in ziele and r["id"] not in vorhanden:
                cover = _antrieb(ersetze_entitaeten(r["daten"], zuordnung))
                hier = next((sid for sid, s in vorhanden.items() if cover and _antrieb(s.data) == cover), None)
                if hier:
                    ziele[r["id"]] = hier
        for gruppe in zentral.get("gruppen") or []:  # Mitglieder auf die hiesigen Kennungen umschreiben
            gruppe["rollladen"] = [ziele.get(r, r) for r in gruppe.get("rollladen") or []]
        fehler += gemischte_gruppen(lies_gruppen(zentral.get("gruppen")), typen)
        for alarm in zentral.get("alarme") or []:
            alarm["rollladen"] = [ziele.get(r, r) for r in alarm.get("rollladen") or []]
            fehlend = [r for r in alarm["rollladen"] if r not in vorhanden and r not in {p["id"] for p in plan}]
            if fehlend:
                namen = {r["id"]: str(r["daten"].get("name") or r["id"]) for r in datei["rollladen"]}
                wer = ", ".join(f"„{namen.get(r, tr('unbekannt'))}“" for r in fehlend)
                hinweise.append(
                    tr("Alarm „{get}“ gilt für {wer}: hier nicht gefunden, dort wirkt er nicht. Wähle den Rollladen mit aus oder prüfe den Alarm danach.", get=alarm.get('name') or alarm.get('entity_id'), wer=wer)
                )

    return {
        "ok": not fehler and not offen and bool(plan or zentral is not None), "lesbar": True, "fehler": fehler,
        "offen": offen, "hinweise": hinweise, "anderes_system": anderes_system, "entitaeten": entitaeten,
        "version": datei["version"], "erstellt": datei.get("erstellt"),
        "zentral": None if zentral is None else ("unveraendert" if zentral == dict(entry.options) else "ueberschrieben"),
        "rollladen": plan,
        "alle_rollladen": [{"id": r["id"], "name": str(r["daten"].get("name") or r["id"])} for r in datei["rollladen"]],
        "_zentral": zentral,
    }


async def _schreibe(hass: HomeAssistant, entry: ConfigEntry, aenderung) -> None:
    """Änderungen am Eintrag gesammelt ausführen und danach einmal neu laden (auch nach einem Abbruch)."""
    hass.data[SPERRE_NEULADEN] = True
    try:
        aenderung()
    finally:
        await asyncio.sleep(0)  # bereits angestoßene Neulade-Aufgaben sehen die Sperre
        hass.data.pop(SPERRE_NEULADEN, None)
        await hass.config_entries.async_reload(entry.entry_id)


async def fuehre_aus(hass: HomeAssistant, entry: ConfigEntry, plan: dict[str, Any]) -> bool:
    """Schreibt den Plan; False, wenn es nichts zu ändern gab (dann bleibt auch der Rückweg erhalten)."""
    koordinatoren = getattr(entry, "runtime_data", None) or {}
    vorhanden = _rollladen(entry)
    anderes = plan["anderes_system"]
    schreiben = [p for p in plan["rollladen"] if p["aktion"] != "unveraendert" or anderes]

    zentral = None if plan["zentral"] == "unveraendert" else plan["_zentral"]
    if not schreiben and zentral is None:
        return False

    # Rückweg sichern, bevor irgendetwas geändert wird
    await _rueckweg(hass).async_save({
        "zeit": dt_util.now().isoformat(timespec="seconds"), "version": VERSION,
        "zentral": dict(entry.options) if zentral is not None else None,
        "rollladen": [
            {
                "id": p["ziel"], "daten": dict(vorhanden[p["ziel"]].data),
                # nur merken, wenn das Wiederherstellen den Schalter selbst umstellt
                "testbetrieb": koordinatoren[p["ziel"]].testbetrieb
                if (anderes or p.get("gelockert")) and p["ziel"] in koordinatoren else None,
            }
            for p in schreiben if p["ziel"]
        ],
    })

    for p in schreiben:
        if p["ziel"]:
            # der Schalter „Probebetrieb“ bleibt wie er ist; auf einem anderen System oder mit
            # gelockertem (offenem) Antriebswerte geht er an
            bisher = koordinatoren.get(p["ziel"])
            if anderes or p.get("gelockert"):
                p["daten"]["testbetrieb"] = True
                if bisher:
                    await bisher.async_setze_testbetrieb(True)
                else:  # nicht geladen: den gemerkten Schalter direkt setzen, er hätte sonst Vorrang
                    speicher = Store(hass, 1, f"{DOMAIN}_{p['ziel']}")
                    if gemerkt := await speicher.async_load():
                        await speicher.async_save({**gemerkt, "testbetrieb": True})
            else:
                p["daten"]["testbetrieb"] = vorhanden[p["ziel"]].data.get("testbetrieb", True)
        else:
            p["daten"]["testbetrieb"] = True
            # ein früher gemerkter Zustand (Probebetrieb aus, Latch) dürfte das nicht aushebeln
            await Store(hass, 1, f"{DOMAIN}_{p['id']}").async_remove()

    def aenderung() -> None:
        for p in schreiben:
            daten = p["daten"]
            if p["ziel"]:
                hass.config_entries.async_update_subentry(entry, entry.subentries[p["ziel"]], data=daten, title=daten["name"])
            else:
                hass.config_entries.async_add_subentry(entry, ConfigSubentry(
                    data=daten, subentry_type=SUBENTRY_ROLLLADEN, title=daten["name"], subentry_id=p["id"],
                    unique_id=_eindeutige_id(entry, daten["name"]),
                ))
        if zentral is not None:
            hass.config_entries.async_update_entry(entry, options=zentral)

    await _schreibe(hass, entry, aenderung)
    return True


async def rueckgaengig(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    stand = await _stand(hass)
    if not stand:
        return False
    liste = [r for r in stand["rollladen"] if r["id"] in entry.subentries]

    def aenderung() -> None:
        for r in liste:
            hass.config_entries.async_update_subentry(
                entry, entry.subentries[r["id"]], data=r["daten"], title=r["daten"].get("name", "")
            )
        if stand["zentral"] is not None:
            hass.config_entries.async_update_entry(entry, options=stand["zentral"])

    await _schreibe(hass, entry, aenderung)
    # erst jetzt: die Sperre prüft das wiederhergestellte Antriebswerte (nach dem Neuladen neue Koordinatoren)
    koordinatoren = getattr(entry, "runtime_data", None) or {}
    for r in liste:
        if r["testbetrieb"] is not None and r["id"] in koordinatoren:
            k = koordinatoren[r["id"]]
            try:
                await k.async_setze_testbetrieb(r["testbetrieb"])
            except ServiceValidationError as err:
                k._protokoll(tr("Rückgängig: Der Probebetrieb bleibt an - %s"), str(err))
    await _rueckweg(hass).async_remove()
    return True


def _eintrag(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> ConfigEntry | None:
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
    return entry


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/sicherung"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_sicherung(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (entry := _eintrag(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], {"datei": await erstelle(hass, entry)})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/sicherung_stand"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_sicherung_stand(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    stand = await _stand(hass)
    connection.send_result(msg["id"], {"rueckgaengig": stand["zeit"] if stand else None})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/wiederherstellen",
        vol.Required("datei"): dict,
        vol.Optional("auswahl"): dict,
        vol.Optional("zuordnung"): dict,
        vol.Optional("ausfuehren", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_wiederherstellen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (entry := _eintrag(hass, connection, msg)) is None:
        return
    ausgefuehrt = geaendert = False
    async with _schloss(hass):  # geplant wird immer auf dem aktuellen Stand
        plan = await plane(hass, entry, msg["datei"], msg.get("auswahl"), msg.get("zuordnung") or {})
        if msg["ausfuehren"] and plan["ok"]:
            geaendert = await fuehre_aus(hass, entry, plan)
            ausgefuehrt = True
    antwort = {k: v for k, v in plan.items() if k != "_zentral"}
    if "rollladen" in antwort:
        antwort["rollladen"] = [{k: p[k] for k in ("id", "name", "aktion")} for p in antwort["rollladen"]]
    connection.send_result(msg["id"], {**antwort, "ausgefuehrt": ausgefuehrt, "geaendert": geaendert})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/wiederherstellen_rueckgaengig"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_rueckgaengig(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (entry := _eintrag(hass, connection, msg)) is not None:
        async with _schloss(hass):
            ok = await rueckgaengig(hass, entry)
        connection.send_result(msg["id"], {"ok": ok})


@callback
def registriere_sicherung(hass: HomeAssistant) -> None:
    for befehl in (ws_sicherung, ws_sicherung_stand, ws_wiederherstellen, ws_rueckgaengig):
        websocket_api.async_register_command(hass, befehl)
