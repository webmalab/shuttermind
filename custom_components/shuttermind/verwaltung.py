"""Schnittstelle fuer das Verwaltungs-Panel: WebSocket-Befehle und Panel-Registrierung.

Das Panel liest und schreibt die Rollladen-Konfigurationen (Unter-Eintraege der Zentrale)
ausschliesslich ueber diese Befehle; es gibt keine zweite Datenhaltung.
Alle Befehle erfordern Administratorrechte.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.util.ulid import ulid_now

from . import warnquellen
from .anlernen_ha import aufnehmen
from .benachrichtigung import benachrichtiger_fuer, notify_dienste
from .const import DOMAIN, SUBENTRY_ROLLLADEN, VOR_VEROEFFENTLICHUNG
from .logic.alarm import pruefe_alarme
from .logic.anlernen import Meldung, als_dict, bleibt_an, erkenne
from .logic.ansicht import ansicht, ist_beta
from .logic.antriebstest import UMFAENGE
from .logic.benachrichtigung import ANLAESSE, STANDARD_ANLAESSE
from .logic.benachrichtigung import pruefe as pruefe_benachrichtigung
from .logic.einrichtung import zentrale_offen
from .logic.geometrie import Geometrie
from .logic.gruppen import (
    gemischte_gruppen,
    lies_gruppen,
    pruefe_gruppe,
)
from .logic.helligkeitsverlauf import SCHRITT_MIN, mittel_je_zeitraum, simuliere
from .logic.helligkeitsverlauf import berechne as berechne_helligkeitsverlauf
from .logic.hitzeschutz import HitzeschutzEinstellungen
from .logic.modell import (
    BEHANG_FEST,
    BEHANGTYPEN,
    FAEHIGKEIT_WERTE,
    FENSTER_AKTIONEN,
    KONTAKT_TYPEN,
    KONTAKT_ZUSTAENDE,
    MODUS_TYPEN,
    Rollladen,
)
from .logic.protokollbuch import MAX_TAGE
from .logic.sonderzeitraum import TERMINE, feiertage_des_jahres
from .logic.sonne import EREIGNISSE, ereignis_zeiten
from .logic.sonnenverlauf import berechne as berechne_sonnenverlauf
from .logic.sprache import tr
from .logic.stand import bewerte_stand, lese_stand
from .logic.symbole import FARBEN, STANDARD, SYMBOLE, WAEHLBAR, symbol_und_farbe
from .logic.wetterschutz import VORGABEN, WetterschutzEinstellungen
from .logic.zentralwerte import hitze_mit_zentrale, zentrale_werte

_LOGGER = logging.getLogger(__name__)

BUNDESLAENDER = [
    ("BW", "Baden-Württemberg"), ("BY", "Bayern"), ("BE", "Berlin"), ("BB", "Brandenburg"),
    ("HB", "Bremen"), ("HH", "Hamburg"), ("HE", "Hessen"), ("MV", "Mecklenburg-Vorpommern"),
    ("NI", "Niedersachsen"), ("NW", "Nordrhein-Westfalen"), ("RP", "Rheinland-Pfalz"),
    ("SL", "Saarland"), ("SN", "Sachsen"), ("ST", "Sachsen-Anhalt"),
    ("SH", "Schleswig-Holstein"), ("TH", "Thüringen"),
]

PANEL_URL = "shuttermind"
STATIC_URL = "/shuttermind_static"
_STATISCH = "shuttermind_static_registriert"
VERSION = "1.2.0b1"
_ORDNER = Path(__file__).parent / "frontend"
_STAND_DATEI = Path(__file__).parent / "stand.json"  # optional: legt nur ein Hilfsskript des Entwicklers an


def _stand_lesen() -> dict[str, str] | None:
    try:
        return lese_stand(_STAND_DATEI.read_text(encoding="utf-8"))
    except OSError:
        return None


_STAND_GELADEN = _stand_lesen()  # beim Laden des Moduls: das ist der Stand, der wirklich läuft
_REGISTRIERT = f"{DOMAIN}_ws_registriert"


def _zentrale(hass: HomeAssistant) -> ConfigEntry | None:
    eintraege = hass.config_entries.async_entries(DOMAIN)
    return eintraege[0] if eintraege else None


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
    return s.strip("_") or "rollladen"


def _eindeutige_id(entry: ConfigEntry, name: str) -> str:
    vorhanden = {s.unique_id for s in entry.subentries.values()}
    basis, nummer, kandidat = _slug(name), 1, _slug(name)
    while kandidat in vorhanden:
        nummer += 1
        kandidat = f"{basis}_{nummer}"
    return kandidat


# --- WebSocket-Befehle ------------------------------------------------------------


def _feiertagsnamen(hass: HomeAssistant) -> list[str]:
    """Namen der gesetzlichen Feiertage des laufenden Jahres (je nach Land/Bundesland der Zentrale)."""
    entry = _zentrale(hass)
    optionen = dict(entry.options) if entry else {}
    land = optionen.get("land") or hass.config.country or "DE"
    try:
        return list(feiertage_des_jahres(datetime.now().year, land, optionen.get("bundesland") or None))
    except Exception:  # noqa: BLE001 - Anzeige darf nie am Panel scheitern
        return []


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/stand"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_stand(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Version, Zwischenstand und ob nach dem Einspielen noch ein Neustart fehlt (Kopfzeile des Panels)."""
    platte = await hass.async_add_executor_job(_stand_lesen)
    connection.send_result(msg["id"], {
        "version": VERSION, "dev": bool(VOR_VEROEFFENTLICHUNG), **bewerte_stand(_STAND_GELADEN, platte),
    })


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/info"})
@websocket_api.require_admin
@callback
def ws_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Konstanten fuer die Formulare, Sonnenereignisse mit der heutigen Uhrzeit."""
    try:
        zeiten = ereignis_zeiten(
            datetime.now(ZoneInfo(hass.config.time_zone)).date(),
            hass.config.latitude,
            hass.config.longitude,
            ZoneInfo(hass.config.time_zone),
        )
    except Exception:  # noqa: BLE001 - Anzeige darf nie am Panel scheitern
        zeiten = {}
    connection.send_result(
        msg["id"],
        {
            "behangtypen": list(BEHANGTYPEN),
            "modus_typen": list(MODUS_TYPEN),
            "symbole": [{"schluessel": k, "name": n, "icon": i} for k, (n, i) in SYMBOLE.items()],
            "farben": [{"schluessel": k, "name": n, "hex": h} for k, (n, h) in FARBEN.items()],
            "symbol_waehlbar": list(WAEHLBAR),
            "modus_symbole": {t: dict(zip(("icon", "farbe"), symbol_und_farbe(t), strict=True)) for t in STANDARD},
            "kontakt_typen": list(KONTAKT_TYPEN),
            "kontakt_zustaende": {k: list(v) for k, v in KONTAKT_ZUSTAENDE.items()},
            "fenster_aktionen": list(FENSTER_AKTIONEN),
            "faehigkeit_werte": list(FAEHIGKEIT_WERTE),
            "bundeslaender": [{"code": c, "name": n} for c, n in BUNDESLAENDER],
            "termine": [{"schluessel": k, "name": tr(n)} for k, (n, _f) in TERMINE.items()],
            "feiertage": _feiertagsnamen(hass),
            "ansicht": ansicht(entry.options if (entry := _zentrale(hass)) else {}, ist_beta(VERSION, VOR_VEROEFFENTLICHUNG)),
            "zentrale_werte": zentrale_werte(entry.options if (entry := _zentrale(hass)) else {}),
            "land_vorgabe": hass.config.country or "DE",
            "zentrale_offen": zentrale_offen(entry.options if (entry := _zentrale(hass)) else {}, hass.config.country or "DE"),
            "nina_ueberschriften": warnquellen.zuordnung(hass),
            "zentrale_warnsensoren": list(getattr(_zentrale(hass), "options", {}).get("wetter_warn_entities") or []),
            "notify_dienste": notify_dienste(hass),
            "benachrichtigung_anlaesse": [{"schluessel": k, "name": n} for k, n in ANLAESSE.items()],
            "benachrichtigung_standard": list(STANDARD_ANLAESSE),
            "zentrale_sensoren": {
                k: v for k, v in getattr(_zentrale(hass), "options", {}).items()
                if k.endswith("_entity") and isinstance(v, str)
            },
            "sonnenereignisse": [
                {
                    "schluessel": e.schluessel,
                    "name": tr(e.name),
                    "winkel": e.winkel,
                    "zeit": zeiten[e.schluessel].strftime("%H:%M") if zeiten.get(e.schluessel) else None,
                }
                for e in EREIGNISSE
            ],
        },
    )


# Entitaeten, die das Panel braucht: Rolle (unique_id-Endung) -> Domain
_PANEL_ENTITAETEN = {
    "status": "sensor", "testbetrieb": "switch", "automatik": "switch", "protokoll": "sensor",
    "hitzeschutz": "sensor", "antriebstest": "sensor",
}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/liste"})
@websocket_api.require_admin
@callback
def ws_liste(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Alle Rollladen-Konfigurationen."""
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    registry = er.async_get(hass)

    def entitaeten(sid: str) -> dict[str, str]:
        gefunden = {}
        for rolle, domain in _PANEL_ENTITAETEN.items():
            entity_id = registry.async_get_entity_id(domain, DOMAIN, f"{sid}_{rolle}")
            if entity_id:
                gefunden[rolle] = entity_id
        return gefunden

    # erst hier importieren: reparaturen -> sicherung -> verwaltung
    from .reparaturen import sichtbare_hinweise

    koordinatoren = getattr(entry, "runtime_data", None) or {}
    rollladen = [
        {
            "id": sid,
            "daten": dict(sub.data),
            "entitaeten": entitaeten(sid),
            "fahrstatus_gesehen": bool((k := koordinatoren.get(sid)) and k.fahrstatus_gesehen),
            "hinweise": len(sichtbare_hinweise(hass, entry, sid)),
        }
        for sid, sub in entry.subentries.items()
        if sub.subentry_type == SUBENTRY_ROLLLADEN
    ]
    connection.send_result(msg["id"], {"rollladen": rollladen})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/speichern",
        vol.Optional("rollladen_id"): str,
        vol.Required("daten"): dict,
        vol.Optional("testbetrieb_ein"): bool,  # z. B. nach einem Wechsel des Covers
    }
)
@websocket_api.require_admin
@callback
def ws_speichern(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Rollladen anlegen (ohne id) oder aendern (mit id). Ungueltiges wird nicht gespeichert."""
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    try:
        modell = Rollladen.aus_dict(msg["daten"])
    except (AttributeError, TypeError, ValueError) as err:
        connection.send_result(msg["id"], {"ok": False, "fehler": [tr("Daten nicht lesbar: {err}", err=err)]})
        return
    fehler = modell.pruefe()
    if fehler:
        connection.send_result(msg["id"], {"ok": False, "fehler": fehler})
        return
    daten = modell.zu_dict()
    if "rollladen_id" in msg:
        unter = entry.subentries.get(msg["rollladen_id"])
        if unter is None:
            connection.send_error(msg["id"], "unbekannt", tr("Rollladen nicht gefunden"))
            return
        if str(unter.data.get("behangtyp") or "rollladen") != modell.behangtyp:
            connection.send_result(msg["id"], {"ok": False, "fehler": [BEHANG_FEST]})
            return
        if msg.get("testbetrieb_ein"):
            daten["testbetrieb"] = True
            # der gemerkte Schalter hat Vorrang; die laufende Steuerung sichert ihn beim Neuladen
            if koordinator := (getattr(entry, "runtime_data", None) or {}).get(unter.subentry_id):
                koordinator.testbetrieb = True
        hass.config_entries.async_update_subentry(entry, unter, data=daten, title=daten["name"])
        connection.send_result(msg["id"], {"ok": True, "id": unter.subentry_id})
        return
    if not daten.get("testbetrieb", True) and (offen := modell.fahrverhalten_offen()):
        text = (
            tr("Ein neuer Rollladen startet im Probebetrieb, solange die Antriebswerte offen sind ({join}). Nach der Messfahrt lässt er sich ausschalten.", join=', '.join(offen))
        )
        connection.send_result(msg["id"], {"ok": False, "fehler": [text]})
        return
    neu = ConfigSubentry(
        data=daten,
        subentry_type=SUBENTRY_ROLLLADEN,
        title=daten["name"],
        unique_id=_eindeutige_id(entry, daten["name"]),
    )
    hass.config_entries.async_add_subentry(entry, neu)
    connection.send_result(msg["id"], {"ok": True, "id": neu.subentry_id})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/loeschen", vol.Required("rollladen_id"): str}
)
@websocket_api.require_admin
@callback
def ws_loeschen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _zentrale(hass)
    if entry is None or msg["rollladen_id"] not in entry.subentries:
        connection.send_error(msg["id"], "unbekannt", tr("Rollladen nicht gefunden"))
        return
    hass.config_entries.async_remove_subentry(entry, msg["rollladen_id"])
    connection.send_result(msg["id"], {"ok": True})


def _behangtypen(entry: ConfigEntry) -> dict[str, str]:
    return {
        sid: str(u.data.get("behangtyp") or "rollladen")
        for sid, u in entry.subentries.items() if u.subentry_type == SUBENTRY_ROLLLADEN
    }


def _koordinator(hass: HomeAssistant, rollladen_id: str):
    entry = _zentrale(hass)
    return (getattr(entry, "runtime_data", None) or {}).get(rollladen_id) if entry else None


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/abweichung", vol.Required("rollladen_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_abweichung(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Nach dem Speichern: Steht der Rollladen anders als berechnet? ``warten`` = wird noch geladen."""
    koordinator = _koordinator(hass, msg["rollladen_id"])
    if koordinator is None:
        connection.send_result(msg["id"], {"warten": True, "abweichung": None})
        return
    connection.send_result(msg["id"], {"warten": False, "abweichung": await koordinator.async_abweichung()})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/anfahren", vol.Required("rollladen_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_anfahren(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    koordinator = _koordinator(hass, msg["rollladen_id"])
    if koordinator is None:
        connection.send_error(msg["id"], "unbekannt", tr("Rollladen nicht gefunden"))
        return
    await koordinator.async_fahre_berechnet()
    connection.send_result(msg["id"], {"ok": True})


# --- Zentrale Einstellungen ---------------------------------------------------------


def pruefe_zentrale(daten: dict[str, Any]) -> list[str]:
    """Prueft die Zentrale-Einstellungen (Land, Bundesland, Jahreszeit, Aussentemperatur)."""
    f: list[str] = []
    land = daten.get("land")
    if land is not None and (not isinstance(land, str) or not re.fullmatch(r"[A-Za-z]{2}", land)):
        f.append(tr("Land: zweistelliger Ländercode (z. B. DE)"))
    bundesland = daten.get("bundesland")
    if bundesland not in (None, "") and (not isinstance(bundesland, str) or len(bundesland) > 3):
        f.append(tr("Bundesland: ungültiger Code"))
    entity = daten.get("aussentemperatur_entity")
    if entity not in (None, "") and not (isinstance(entity, str) and re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", entity)):
        f.append(tr("Außentemperatur: ungültige Entität"))
    warnungen = daten.get("wetter_warn_entities")
    if warnungen not in (None, "") and not (
        isinstance(warnungen, list) and all(isinstance(e, str) and re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", e) for e in warnungen)
    ):
        f.append(tr("Warnsensoren: Liste von Entitäten erwartet"))
    woerter = daten.get("wetter_stichwoerter")
    if woerter is not None and not (isinstance(woerter, dict) and all(isinstance(v, str) and len(v) <= 200 for v in woerter.values())):
        f.append(tr("Stichwörter der Warnarten: Texte erwartet"))
    for schluessel, name in (
        ("lux_entity", tr("Lux")), ("wetter_boeen_entity", tr("Böen")), ("wetter_regen_entity", tr("Niederschlagsrate")),
        ("wetter_blitz_entity", tr("Blitzentfernung")), ("wetter_blitz_zeit_entity", tr("Blitz-Zeit")), ("wetter_hagel_entity", tr("Hagelsensor")),
    ):
        entity = daten.get(schluessel)
        if entity not in (None, "") and not (isinstance(entity, str) and re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", entity)):
            f.append(tr("{name}: ungültige Entität", name=name))
    f += pruefe_benachrichtigung(daten)
    for schluessel, minimum, maximum, name in (
        ("mindestabstand_global_s", 0, 10, tr("Abstand zwischen Rollläden (s)")),
        ("protokoll_tage", 1, MAX_TAGE, tr("Protokoll aufbewahren (Tage)")),
        ("diagnose_veraltet_h", 0, 720, tr("Diagnose: Messwert veraltet nach (Stunden)")),
        ("karten_zuklappen_s", 0, 3600, tr("Karten: Einstellungen zuklappen nach (s)")),
        ("helligkeit_halten_min", 0, 60, tr("Helligkeit: Haltedauer (Minuten)")),
        ("verifikation_s", 0, 3600, tr("Position prüfen nach (s)")),
        ("verifikation_versuche", 0, 5, tr("Wiederholungen")),
        ("frost_grenze", -30, 20, tr("Frost bis Außentemperatur (°C)")),
        ("frost_pause_min", 1, 1440, tr("Frost: Pause vor dem nächsten Versuch (Minuten)")),
        ("frost_versuche", 0, 10, tr("Frost: Anzahl der verzögerten Versuche")),
        ("frost_schnell", 0, 5, tr("Frost: schnelle Wiederholungen")),
        ("stopp_probe_prozent", 0, 20, tr("Stopp-Probe: Schritt (%)")),
        ("nachlauf_meldung_s", 0, 120, tr("Nachmeldungen nach Fahrtende (s)")),
        ("spaete_meldung_min", 0, 120, tr("Späte Positionsmeldungen bis (Minuten)")),
        ("sprung_schwelle_prozent", 5, 100, tr("Positionssprung ab (%)")),
        ("sprung_rueckkehr_s", 5, 600, tr("Positionssprung: zurück binnen (s)")),
        ("sprung_hinweis_anzahl", 0, 100, tr("Hinweis ab so vielen Sprüngen")),
        ("sprung_hinweis_tage", 1, 30, tr("Sprünge zählen über (Tage)")),
        ("antriebstest_beobachten_s", 30, 900, tr("Messfahrt: beobachten (s)")),
        ("antriebstest_fremd_s", 30, 600, tr("Messfahrt: anderes Cover beobachten (s)")),
        ("hitze_sensor_faktor", 10, 1000, tr("Sensor-Faktor (%)")),
        ("hitze_startup_fenster_min", 0, 1440, tr("Hitzeschutz: Startphase (Minuten)")),
        ("hitze_startup_verzoegerung_min", 0, 1440, tr("Hitzeschutz: Verzögerung in der Startphase (Minuten)")),
        ("wetter_blitz_max_alter_min", 1, 1440, tr("„Blitz zählt höchstens“ (Minuten)")),
    ):
        wert = daten.get(schluessel)
        if wert is not None and not (
            isinstance(wert, (int, float)) and not isinstance(wert, bool) and minimum <= wert <= maximum
        ):
            f.append(tr("{name}: muss zwischen {minimum} und {maximum} liegen", name=name, minimum=minimum, maximum=maximum))
    f += pruefe_alarme(daten.get("alarme"))
    schwellen = daten.get("wetter_schwellen")
    if schwellen not in (None, {}):
        if not isinstance(schwellen, dict) or not all(isinstance(v, dict) for v in schwellen.values()):
            f.append(tr("Wetterschutz-Schwellen: ungültige Angaben"))
        else:
            pruefling = WetterschutzEinstellungen.aus_dict({"ausloeser": [{"art": art, **w} for art, w in schwellen.items() if art in VORGABEN]})
            f += [tr("Zentral – {t}", t=t) for t in pruefling.pruefe()]
    j = daten.get("jahreszeit", {})
    if not isinstance(j, dict):
        return [*f, tr("Jahreszeit: ungültige Angaben")]
    for schluessel, minimum, maximum, name in (
        ("sommer_ab_h", 0, 24, tr("Sommer ab Tageslänge (Stunden)")),
        ("winter_bis_h", 0, 24, tr("Winter bis Tageslänge (Stunden)")),
        ("temperatur_schwelle", -30, 50, tr("Temperatur-Schwelle (°C)")),
    ):
        wert = j.get(schluessel)
        if wert is not None and not (isinstance(wert, (int, float)) and not isinstance(wert, bool) and minimum <= wert <= maximum):
            f.append(tr("{name}: muss zwischen {minimum} und {maximum} liegen", name=name, minimum=minimum, maximum=maximum))
    if (
        isinstance(j.get("sommer_ab_h"), (int, float))
        and isinstance(j.get("winter_bis_h"), (int, float))
        and j["winter_bis_h"] >= j["sommer_ab_h"]
    ):
        f.append(tr("Jahreszeit: „Winter bis“ muss kleiner sein als „Sommer ab“"))
    return f


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/zentrale"})
@websocket_api.require_admin
@callback
def ws_zentrale(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    connection.send_result(msg["id"], {"einstellungen": dict(entry.options)})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/zentrale_speichern", vol.Required("einstellungen"): dict}
)
@websocket_api.require_admin
@callback
def ws_zentrale_speichern(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    # Gruppen haben eigene Befehle; ein veralteter Stand aus dem Formular darf sie nicht überschreiben
    daten = {k: v for k, v in msg["einstellungen"].items() if k != "gruppen"}
    if "gruppen" in entry.options:
        daten["gruppen"] = entry.options["gruppen"]
    fehler = pruefe_zentrale(daten)
    if fehler:
        connection.send_result(msg["id"], {"ok": False, "fehler": fehler})
        return
    hass.config_entries.async_update_entry(entry, options=daten)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/gruppe_speichern", vol.Required("gruppe"): dict})
@websocket_api.require_admin
@callback
def ws_gruppe_speichern(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Gruppe anlegen (ohne id) oder ändern (mit id)."""
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    daten = dict(msg["gruppe"])
    gruppen = list(entry.options.get("gruppen") or [])
    alt = daten.get("id")
    if alt and not any(g.get("id") == alt for g in gruppen):
        connection.send_error(msg["id"], "unbekannt", tr("Gruppe nicht gefunden"))
        return
    fehler = pruefe_gruppe(daten, [g for g in lies_gruppen(gruppen) if g.id != alt])
    if not fehler:
        fehler = gemischte_gruppen(lies_gruppen([{**daten, "id": alt or "neu"}]), _behangtypen(entry))
    if fehler:
        connection.send_result(msg["id"], {"ok": False, "fehler": fehler})
        return
    gid = alt or ulid_now()[-10:].lower()
    neu = {
        "id": gid, "name": str(daten["name"]).strip(),
        "rollladen": [r for r in daten["rollladen"] if isinstance(r, str) and r in entry.subentries],
        "staffelung_s": daten.get("staffelung_s", 0), "regeln": daten.get("regeln", []),
    }
    gruppen = [neu if g.get("id") == gid else g for g in gruppen] if alt else [*gruppen, neu]
    hass.config_entries.async_update_entry(entry, options={**entry.options, "gruppen": gruppen})
    connection.send_result(msg["id"], {"ok": True, "id": gid})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/gruppe_loeschen", vol.Required("gruppe_id"): str})
@websocket_api.require_admin
@callback
def ws_gruppe_loeschen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _zentrale(hass)
    gruppen = list((entry.options.get("gruppen") if entry else None) or [])
    rest = [g for g in gruppen if g.get("id") != msg["gruppe_id"]]
    if len(rest) == len(gruppen):
        connection.send_error(msg["id"], "unbekannt", tr("Gruppe nicht gefunden"))
        return
    hass.config_entries.async_update_entry(entry, options={**entry.options, "gruppen": rest})
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/test",
        vol.Required("rollladen_id"): str,
        vol.Required("aktion"): vol.In(["modus", "ende", "latch"]),
        vol.Optional("modus_id"): str,
        vol.Optional("position"): vol.Any(None, vol.All(int, vol.Range(min=0, max=100))),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_test(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Testwerkzeug: Modus 30 Minuten festhalten, Test beenden, Schlummermodus-Latch setzen."""
    entry = _zentrale(hass)
    koordinator = None if entry is None else entry.runtime_data.get(msg["rollladen_id"])
    if koordinator is None:
        connection.send_result(
            msg["id"], {"ok": False, "fehler": tr("Der Rollladen ist nicht geladen – erst speichern (und kurz warten).")}
        )
        return
    try:
        if msg["aktion"] == "modus":
            await koordinator.async_test_modus(msg.get("modus_id"), msg.get("position"))
        elif msg["aktion"] == "ende":
            await koordinator.async_test_modus(None)
        else:
            await koordinator.async_schlummer_latch_setzen(msg.get("position"))
    except ServiceValidationError as fehler:
        connection.send_result(msg["id"], {"ok": False, "fehler": str(fehler)})
        return
    connection.send_result(
        msg["id"],
        {
            "ok": True,
            "test_bis": koordinator.test_bis.isoformat() if koordinator.test_aktiv else None,
            "modus": koordinator._test_modus_name() if koordinator.test_aktiv else None,
        },
    )


_SEKUNDEN = vol.All(vol.Coerce(float), vol.Range(min=0.05, max=120))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/anlernen",
        vol.Required("aktion"): vol.In(["aufnehmen", "auswerten", "beenden"]),
        vol.Optional("rollladen_id"): vol.Any(None, str),
        vol.Optional("aufnahmen"): {vol.In(["auf", "zu"]): {vol.In(["kurz", "lang", "kurz2"]): [dict]}},
        vol.Optional("antworten"): dict,
        vol.Optional("bisher", default=list): [str],
        vol.Optional("antrieb_gefahren", default=False): bool,
        vol.Optional("ruhe_s"): _SEKUNDEN,
        vol.Optional("ruhe_an_s"): _SEKUNDEN,
        vol.Optional("hoechstens_s"): _SEKUNDEN,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_anlernen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Wandschalter anlernen: ein Aufnahmefenster, Auswertung, Ende (Wandschalter wirken wieder)."""
    entry = _zentrale(hass)
    if entry is None:
        connection.send_result(msg["id"], {"ok": False, "fehler": tr("Shuttermind ist nicht geladen.")})
        return
    zentrale = hass.data[DOMAIN][entry.entry_id]
    if msg["aktion"] == "beenden":
        zentrale.anlernen(False)
        connection.send_result(msg["id"], {"ok": True})
        return
    if msg["aktion"] == "aufnehmen":
        koordinator = entry.runtime_data.get(msg.get("rollladen_id") or "")
        cover = None if koordinator is None else koordinator.rollladen.cover.entity_id
        befehl = None if koordinator is None else koordinator.letzter_befehl
        zentrale.anlernen(True)
        meldungen, gefahren = await aufnehmen(
            hass, cover, **{k: msg[k] for k in ("ruhe_s", "ruhe_an_s", "hoechstens_s") if k in msg}
        )
        eigene = koordinator is not None and koordinator.letzter_befehl != befehl
        an = bleibt_an([Meldung(**m) for m in meldungen], msg["bisher"])
        connection.send_result(msg["id"], {
            "ok": True, "meldungen": meldungen, "antrieb_gefahren": gefahren and not eigene, "bleibt_an": an,
        })
        return
    try:
        tasten = {
            richtung: {s: [Meldung(**m) for m in liste] for s, liste in schritte.items()}
            for richtung, schritte in msg.get("aufnahmen", {}).items()
        }
        ergebnis = erkenne(tasten, msg.get("antworten"), msg["antrieb_gefahren"])
    except (TypeError, ValueError, KeyError):
        connection.send_result(msg["id"], {"ok": False, "fehler": tr("Die Aufnahmen sind unlesbar.")})
        return
    connection.send_result(msg["id"], {"ok": True, "ergebnis": als_dict(ergebnis)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/antriebstest",
        vol.Required("rollladen_id"): str,
        vol.Required("aktion"): vol.In(["start", "fertig", "ueberspringen", "angekommen", "abbrechen", "fahrzeiten_leeren"]),
        vol.Optional("fremd"): vol.Any(None, str),
        vol.Optional("hand", default=False): bool,
        vol.Optional("keine_bedienung", default=False): bool,
        vol.Optional("umfang", default="komplett"): vol.In(list(UMFAENGE)),
        vol.Optional("durchlaeufe"): vol.All(int, vol.Range(min=1, max=5)),
        vol.Optional("pause_s"): vol.All(vol.Coerce(float), vol.Range(min=30, max=900)),
        vol.Optional("stoppuhr", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_antriebstest(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Messfahrt: starten (mit Umfang), „von Hand“ beenden/überspringen, „angekommen“, abbrechen, Fahrzeiten leeren."""
    entry = _zentrale(hass)
    koordinator = None if entry is None else entry.runtime_data.get(msg["rollladen_id"])
    if koordinator is None:
        connection.send_result(
            msg["id"], {"ok": False, "fehler": tr("Der Rollladen ist nicht geladen – erst speichern (und kurz warten).")}
        )
        return
    try:
        await koordinator.async_antriebstest(
            msg["aktion"], msg.get("fremd") or None, msg["hand"], msg["keine_bedienung"],
            umfang=msg["umfang"], durchlaeufe=msg.get("durchlaeufe"), pause_s=msg.get("pause_s"), stoppuhr=msg["stoppuhr"],
        )
    except ServiceValidationError as fehler:
        connection.send_result(msg["id"], {"ok": False, "fehler": str(fehler)})
        return
    connection.send_result(msg["id"], {"ok": True, **koordinator.antriebstest_anzeige()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/vorschau",
        vol.Required("rollladen_id"): str,
        vol.Required("datum"): str,  # JJJJ-MM-TT
        vol.Required("zeit"): str,  # HH:MM
        vol.Optional("fenster_zustand"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_vorschau(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Vorschau: Entscheidung zu einem beliebigen Datum/einer Uhrzeit und Verlauf dieses Tages (ohne Fahren)."""
    entry = _zentrale(hass)
    koordinator = None if entry is None else entry.runtime_data.get(msg["rollladen_id"])
    if koordinator is None:
        connection.send_result(
            msg["id"], {"ok": False, "fehler": tr("Der Rollladen ist nicht geladen – erst speichern (und kurz warten).")}
        )
        return
    try:
        start = datetime.strptime(f"{msg['datum']} {msg['zeit']}", "%Y-%m-%d %H:%M").replace(
            tzinfo=ZoneInfo(hass.config.time_zone)
        )
    except ValueError:
        connection.send_result(msg["id"], {"ok": False, "fehler": tr("Datum oder Uhrzeit sind ungültig.")})
        return
    zustand = msg.get("fenster_zustand") or "geschlossen"
    connection.send_result(msg["id"], {"ok": True, **koordinator.vorschau(start, zustand)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sonnenverlauf",
        vol.Required("geometrie"): dict,  # der Entwurf aus dem Panel (muss nicht gespeichert sein)
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_sonnenverlauf(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Daten fuer die Sonnenverlauf-Grafik (Hitzeschutz, Reiter „Fenster & Schatten“)."""
    geo = Geometrie.aus_dict(msg["geometrie"])
    zone = ZoneInfo(hass.config.time_zone)
    jetzt = datetime.now(zone)
    ergebnis = await hass.async_add_executor_job(
        berechne_sonnenverlauf, geo, hass.config.latitude, hass.config.longitude, zone, jetzt
    )
    connection.send_result(msg["id"], ergebnis)


def _verlaufswerte(
    hass: HomeAssistant, entity_ids: list[str], beginn: datetime, ende: datetime
) -> dict[str, list[tuple[datetime, float | None]]]:
    """Zahlenwerte der Entitäten im Zeitraum aus dem Verlauf, nach Zeit sortiert (Executor, ohne Attribute)."""
    from homeassistant.components.recorder import history

    zustaende = history.get_significant_states(
        hass, beginn, ende, entity_ids, None, True, False, no_attributes=True
    )
    ergebnis: dict[str, list[tuple[datetime, float | None]]] = {}
    for entity_id in entity_ids:
        werte: list[tuple[datetime, float | None]] = []
        for z in zustaende.get(entity_id, []):
            start = max(z.last_updated, beginn)  # der Startzustand trägt ggf. die Zeit des Vortags
            try:
                werte.append((start, float(z.state)))
            except (TypeError, ValueError):
                werte.append((start, None))  # „nicht verfügbar“: der echte Hitzeschutz tut dann nichts
        ergebnis[entity_id] = werte
    return ergebnis


def _cover_positionen(
    hass: HomeAssistant, entity_id: str, beginn: datetime, ende: datetime
) -> list[list[float]]:
    """Position des Rollladens im Zeitraum aus dem Verlauf: ``[Minute des Tages, Position %]`` bei jeder Änderung (Executor)."""
    from homeassistant.components.recorder import history

    zustaende = history.get_significant_states(hass, beginn, ende, [entity_id], None, True, False)
    punkte: list[list[float]] = []
    for z in zustaende.get(entity_id, []):
        pos = z.attributes.get("current_position")
        if pos is None:
            pos = {"open": 100, "closed": 0}.get(z.state)
        if pos is None:
            continue
        lokal = max(z.last_updated, beginn).astimezone(beginn.tzinfo)
        minute = lokal.hour * 60 + lokal.minute
        if punkte and punkte[-1][1] == pos:
            continue
        punkte.append([minute, float(pos)])
    return punkte


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/helligkeitsverlauf",
        vol.Required("einstellungen"): dict,  # Entwurf der Hitzeschutz-Einstellungen aus dem Panel
        vol.Optional("tage_zurueck", default=0): vol.All(int, vol.Range(min=0, max=9)),  # 0 = heute
        vol.Optional("rollladen_id"): vol.Any(str, None),  # für denselben Zufallsversatz wie im echten Betrieb
        vol.Optional("modus_id"): vol.Any(str, None),
        vol.Optional("cover_entity"): vol.Any(str, None),  # für die tatsächlichen Fahrten
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_helligkeitsverlauf(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tagesverlauf der Helligkeit (Hitzeschutz, Reiter „Helligkeit“): Klar-Kurve, aktive Zeiten, Messwerte,
    nachgespielte Entscheidung und tatsächliche Fahrten – für heute und die letzten Tage."""
    # Während des Tippens sind Felder leer (None) oder halb ausgefüllt: dann gelten die Vorgaben bzw. es gibt einen Hinweis
    roh = {k: v for k, v in msg["einstellungen"].items() if v is not None}
    zone = ZoneInfo(hass.config.time_zone)
    jetzt = datetime.now(zone)
    tag = jetzt.date() - timedelta(days=msg["tage_zurueck"])
    breite, laenge = hass.config.latitude, hass.config.longitude
    hinweis = None
    schluessel = f"{msg['rollladen_id']}|{msg['modus_id']}" if msg.get("rollladen_id") and msg.get("modus_id") else ""
    try:
        zentrale_eintrag = _zentrale(hass)
        einst = HitzeschutzEinstellungen.aus_dict(hitze_mit_zentrale(roh, zentrale_eintrag.options if zentrale_eintrag else {}))
        ergebnis = await hass.async_add_executor_job(
            berechne_helligkeitsverlauf, einst, breite, laenge, zone, jetzt, schluessel, tag
        )
    except (TypeError, ValueError, KeyError, AttributeError):
        einst = HitzeschutzEinstellungen()
        einst.lux_entity = roh.get("lux_entity") if isinstance(roh.get("lux_entity"), str) else None
        ergebnis = {"schritt": SCHRITT_MIN, "punkte": [], "aktiv": [], "datum": tag.isoformat()}
        hinweis = tr("Die Eingaben sind noch unvollständig oder ungültig – die Grafik erscheint, sobald sie stimmen.")
    ergebnis["hinweis"] = hinweis
    entry = _zentrale(hass)
    optionen = entry.options if entry else {}
    lux_id = einst.lux_entity or optionen.get("lux_entity") or None
    innen_id = einst.innen_temp_entity or None
    aussen_id = einst.aussentemp_entity or optionen.get("aussentemperatur_entity") or None
    ergebnis.update(
        lux_entity=lux_id, tage_zurueck=msg["tage_zurueck"], gemessen=None, sim=None, fahrten=None,
        jetzt=(jetzt.hour * 60 + jetzt.minute) if tag == jetzt.date() else None,
    )
    if hinweis is None and "recorder" in hass.config.components:
        from homeassistant.components.recorder import get_instance

        beginn = datetime(tag.year, tag.month, tag.day, tzinfo=zone)
        ende = min(beginn + timedelta(days=1), jetzt)
        recorder = get_instance(hass)
        ids = [i for i in dict.fromkeys((lux_id, innen_id, aussen_id)) if i]
        try:
            werte = await recorder.async_add_executor_job(_verlaufswerte, hass, ids, beginn, ende) if ids else {}
            if lux_id:
                ergebnis["gemessen"] = mittel_je_zeitraum(werte.get(lux_id, []), zone)
                if werte.get(lux_id):
                    ergebnis["sim"] = await hass.async_add_executor_job(
                        simuliere, einst, werte[lux_id], werte.get(innen_id, []), werte.get(aussen_id, []),
                        breite, laenge, zone, tag, ende, schluessel,
                    )
                    ergebnis["sim_ohne_temperatur"] = not (werte.get(innen_id) and werte.get(aussen_id))
        except Exception:  # Verlauf nicht lesbar: die Grafik zeigt dann nur die Kurven
            _LOGGER.warning("Verlauf von %s nicht lesbar", lux_id, exc_info=True)
            ergebnis["hinweis_verlauf"] = tr("Der Verlauf konnte nicht gelesen oder nachgespielt werden (Details im Log).")
        cover_id = msg.get("cover_entity")
        if cover_id:
            try:
                ergebnis["fahrten"] = await recorder.async_add_executor_job(_cover_positionen, hass, cover_id, beginn, ende)
            except Exception:
                _LOGGER.debug("Verlauf von %s nicht lesbar", cover_id, exc_info=True)
    connection.send_result(msg["id"], ergebnis)


# --- Registrierung ---------------------------------------------------------------


@callback
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/protokoll",
        vol.Required("von"): cv.date,
        vol.Required("bis"): cv.date,
        vol.Optional("rollladen"): [str],
        vol.Optional("suche"): vol.All(str, vol.Length(max=200)),
        vol.Optional("maximal", default=5000): vol.All(int, vol.Range(min=1, max=20000)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_protokoll(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Langes Protokoll lesen: Zeitraum (höchstens ein Jahr), Rollläden, Suchtext; neueste zuerst."""
    entry = _zentrale(hass)
    zentrale = hass.data.get(DOMAIN, {}).get(entry.entry_id) if entry else None
    if zentrale is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    von, bis = sorted((msg["von"], msg["bis"]))
    if (bis - von).days > MAX_TAGE:
        connection.send_error(msg["id"], "zeitraum", tr("Höchstens {MAX_TAGE} Tage auf einmal", MAX_TAGE=MAX_TAGE))
        return
    eintraege, abgeschnitten = await zentrale.protokollbuch.async_lies(
        von, bis, set(msg.get("rollladen") or []) or None, msg.get("suche"), msg["maximal"]
    )
    connection.send_result(msg["id"], {
        "eintraege": eintraege, "abgeschnitten": abgeschnitten, "aufbewahrung": zentrale.protokollbuch.tage,
    })


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/diagnose",
        vol.Optional("rollladen_id"): str,  # ohne: die ganze Integration
        vol.Optional("voll", default=False): bool,  # zusätzlich die vollständige Diagnose-Datei (JSON)
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_diagnose(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Lesbare Diagnose für das Panel (Rollladen oder gesamt), auf Wunsch mit der Diagnose-Datei."""
    from .diagnosebericht import gesamt_bericht, rollladen_bericht
    from .diagnostics import async_get_config_entry_diagnostics

    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    sid = msg.get("rollladen_id")
    if sid:
        k = _koordinator(hass, sid)
        if k is None:
            connection.send_error(msg["id"], "nicht_gefunden", tr("Rollladen nicht gefunden oder nicht geladen"))
            return
        antwort: dict[str, Any] = {"bericht": rollladen_bericht(hass, entry, k)}
    else:
        antwort = {"bericht": gesamt_bericht(hass, entry)}
    if msg["voll"]:
        datei = await async_get_config_entry_diagnostics(hass, entry)
        if sid:
            datei["rolllaeden"] = {s: d for s, d in datei.get("rolllaeden", {}).items() if s == sid}
            datei.pop("andere_eintraege", None)
        antwort["datei"] = datei
    connection.send_result(msg["id"], antwort)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/plausibel",
        vol.Optional("rollladen_id"): str,
        vol.Optional("daten"): dict,  # Entwurf im Panel; ohne: der gespeicherte Stand
    }
)
@websocket_api.require_admin
@callback
def ws_plausibel(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Plausibilitätshinweise zu einem Rollladen (auch für einen noch nicht gespeicherten Entwurf)."""
    from .reparaturen import ausgeblendet, hinweise_fuer

    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    sid = msg.get("rollladen_id") or ""
    weg = ausgeblendet(hass, entry, sid)
    hinweise = [
        {**h.als_dict(), "ausgeblendet": weg.get(h.schluessel) == h.text}
        for h in hinweise_fuer(hass, entry, sid, msg.get("daten"))
    ]
    connection.send_result(msg["id"], {"hinweise": hinweise})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/hinweis_ausblenden",
        vol.Required("rollladen_id"): str,
        vol.Required("schluessel"): vol.All(str, vol.Length(max=200)),
        vol.Optional("text"): vol.Any(None, vol.All(str, vol.Length(max=2000))),  # ohne Text: wieder einblenden
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_hinweis_ausblenden(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    from .reparaturen import plausibel_geaendert

    entry = _zentrale(hass)
    zentrale = hass.data.get(DOMAIN, {}).get(entry.entry_id) if entry is not None else None
    if zentrale is None or msg["rollladen_id"] not in entry.subentries:
        connection.send_error(msg["id"], "unbekannt", tr("Rollladen nicht gefunden"))
        return
    await zentrale.async_blende_aus(msg["rollladen_id"], msg["schluessel"], msg.get("text"))
    plausibel_geaendert(hass)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/benachrichtigung_test",
        vol.Required("dienste"): vol.All([vol.All(str, vol.Length(max=200))], vol.Length(max=20)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_benachrichtigung_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Probenachricht an die (im Panel gerade gewählten, evtl. noch nicht gespeicherten) Dienste."""
    entry = _zentrale(hass)
    if entry is None:
        connection.send_error(msg["id"], "nicht_eingerichtet", tr("Shuttermind ist nicht eingerichtet"))
        return
    if not msg["dienste"]:
        connection.send_result(msg["id"], {"ok": False, "fehler": [tr("Kein Dienst gewählt")]})
        return
    fehler = await benachrichtiger_fuer(hass, entry).async_sende(
        "Shuttermind: Test", tr("Diese Nachricht kommt von Shuttermind. Die Benachrichtigungen funktionieren."), msg["dienste"]
    )
    connection.send_result(msg["id"], {"ok": not fehler, "fehler": fehler})


def registriere_websocket(hass: HomeAssistant) -> bool:
    """WebSocket-Befehle einmalig anmelden; True beim ersten Mal."""
    if hass.data.get(_REGISTRIERT):
        return False
    for befehl in (
        ws_info, ws_stand, ws_liste, ws_speichern, ws_loeschen, ws_zentrale, ws_zentrale_speichern, ws_test, ws_vorschau,
        ws_antriebstest, ws_sonnenverlauf, ws_helligkeitsverlauf, ws_gruppe_speichern, ws_gruppe_loeschen,
        ws_abweichung, ws_anfahren, ws_protokoll, ws_plausibel, ws_hinweis_ausblenden,
        ws_benachrichtigung_test, ws_diagnose, ws_anlernen,
    ):
        websocket_api.async_register_command(hass, befehl)
    hass.data[_REGISTRIERT] = True
    return True


async def async_registriere_panel(hass: HomeAssistant) -> None:
    """Statische Dateien und das Seitenleisten-Panel anmelden (nur wenn die Webumgebung da ist)."""
    if "frontend" not in hass.config.components or "panel_custom" not in hass.config.components:
        return  # z. B. in Tests ohne Frontend
    if hass.http is None or not _ORDNER.is_dir():
        return
    if frontend.async_panel_exists(hass, PANEL_URL):
        return
    if not hass.data.get(_STATISCH):
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(_ORDNER), False)])
        # Karten: fuer alle Benutzer laden (nicht nur fuer Administratoren)
        frontend.add_extra_js_url(hass, f"{STATIC_URL}/shuttermind-karten.js?v={VERSION}")
        hass.data[_STATISCH] = True
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="shuttermind-panel",
        sidebar_title="Shuttermind",
        sidebar_icon="mdi:window-shutter-cog",
        module_url=f"{STATIC_URL}/panel.js?v={VERSION}",
        require_admin=True,
    )


@callback
def entferne_panel(hass: HomeAssistant) -> None:
    if "frontend" in hass.config.components and frontend.async_panel_exists(hass, PANEL_URL):
        frontend.async_remove_panel(hass, PANEL_URL)
