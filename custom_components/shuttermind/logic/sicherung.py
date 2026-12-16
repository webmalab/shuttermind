"""Sicherungsdatei: Aufbau prüfen, verwendete Entitäten finden und umbenennen.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from .sprache import tr

FORMAT = 1
KENNUNG = "shuttermind_sicherung"
# Die Rollladen-Kennung wird Teil eines Dateinamens in Home Assistant: nur Buchstaben und Ziffern,
# und keine Namen, die Shuttermind selbst für seine Dateien benutzt
_KENNUNG_ROLLLADEN = re.compile(r"[A-Za-z0-9]{1,64}")
_RESERVIERT = {"zentrale"}

# Entitäten dieser Arten sind beim Zuordnen untereinander austauschbar
_GRUPPEN = (
    ("cover",),
    ("sensor", "number", "input_number"),
    ("binary_sensor", "input_boolean", "switch"),
    ("event", "button", "input_button"),
    ("select", "input_select"),
)

_NAMEN = {
    "cover": "Rollladen", "sperr_entity": "Sperr-Entität", "lux_entity": "Lux-Sensor",
    "aussentemperatur_entity": "Außentemperatur", "aussentemp_entity": "Außentemperatur",
    "innen_temp_entity": "Innentemperatur", "wetter_boeen_entity": "Windböen", "boeen_entity": "Windböen",
    "wetter_regen_entity": "Niederschlagsrate", "regen_entity": "Niederschlagsrate",
    "wetter_blitz_entity": "Blitzentfernung", "blitz_entity": "Blitzentfernung",
    "wetter_blitz_zeit_entity": "Zeit des letzten Blitzes", "blitz_zeit_entity": "Zeit des letzten Blitzes",
    "wetter_hagel_entity": "Hagelsensor", "hagel_entity": "Hagelsensor", "wetter_warn_entities": "Warnsensor",
    "warn_entities": "Warnsensor", "auf_entity": "Wandschalter auf", "zu_entity": "Wandschalter zu",
    "quell_entity": "Wandschalter (angelernt)", "lang_entity": "Wandschalter lang", "auf_lang_entity": "Wandschalter auf (lang)", "zu_lang_entity": "Wandschalter zu (lang)",
    "jahreszeit_entitaet": "Jahreszeit", "kontakte": "Kontakt", "konditionen": "Bedingung", "alarme": "Alarm",
}


def domains_zu(entity_id: str) -> list[str]:
    domain = entity_id.split(".", 1)[0]
    return list(next((g for g in _GRUPPEN if domain in g), (domain,)))


def _ist_schluessel(schluessel: str) -> bool:
    return schluessel == "entity_id" or schluessel.endswith(("_entity", "_entities")) or schluessel == "jahreszeit_entitaet"


def finde_entitaeten(daten: Any, pfad: tuple[str, ...] = ()) -> Iterator[tuple[str, str]]:
    """Alle (Entität, Verwendung) in einer Konfiguration."""
    if isinstance(daten, list):
        for eintrag in daten:
            yield from finde_entitaeten(eintrag, pfad)
        return
    if not isinstance(daten, dict):
        return
    name = str(daten.get("name") or "")
    for schluessel, wert in daten.items():
        if _ist_schluessel(schluessel):
            if schluessel == "entity_id":
                oben = pfad[-1] if pfad else ""
                art = tr(_NAMEN.get(oben, "Entität"))
                if name and oben in ("kontakte", "alarme"):
                    art = f"{art} „{name}“"
            else:
                art = tr(_NAMEN.get(schluessel, schluessel))
            for e in wert if isinstance(wert, list) else [wert]:
                if isinstance(e, str) and e:
                    yield e, art
        else:
            yield from finde_entitaeten(wert, (*pfad, schluessel))


def ersetze_entitaeten(daten: Any, zuordnung: dict[str, str | None]) -> Any:
    """Kopie mit umbenannten Entitäten; ``None`` in der Zuordnung heißt weglassen."""
    if isinstance(daten, list):
        return [ersetze_entitaeten(e, zuordnung) for e in daten]
    if not isinstance(daten, dict):
        return daten
    neu = {}
    for schluessel, wert in daten.items():
        if not _ist_schluessel(schluessel):
            neu[schluessel] = ersetze_entitaeten(wert, zuordnung)
        elif isinstance(wert, list):
            neu[schluessel] = [x for x in (zuordnung.get(e, e) if isinstance(e, str) else e for e in wert) if x]
        elif isinstance(wert, str) and wert in zuordnung:
            ziel = zuordnung[wert]
            # „entity_id“ ist überall ein Pflichtfeld: leer lassen, damit die Prüfung die Stelle nennt
            neu[schluessel] = ziel if ziel else ("" if schluessel == "entity_id" else None)
        else:
            neu[schluessel] = wert
    return neu


_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:(\.dev|a|b|rc)(\d+))?")
_STUFE = {".dev": 0, "a": 1, "b": 2, "rc": 3, None: 4}  # die fertige Version kommt nach ihren Vorabversionen


def version_schluessel(text: Any) -> tuple[int, ...]:
    """Vergleichbare Form von „1.2.3“ oder „1.2.3b1“; ValueError, wenn nicht lesbar."""
    treffer = _VERSION.fullmatch(str(text).strip())
    if not treffer:
        raise ValueError(f"Version nicht lesbar: {text!r}")
    *zahlen, stufe, nummer = treffer.groups()
    return (*(int(z) for z in zahlen), _STUFE[stufe], int(nummer or 0))


def pruefe_datei(datei: Any, installiert: str) -> list[str]:
    """Grober Aufbau; die Inhalte prüfen die üblichen Prüfungen beim Einlesen."""
    if not isinstance(datei, dict) or datei.get("art") != KENNUNG:
        return [tr("Das ist keine Shuttermind-Sicherung.")]
    try:
        neuer = version_schluessel(datei.get("version")) > version_schluessel(installiert)
        neues_format = int(datei.get("format")) > FORMAT
    except (TypeError, ValueError):
        return [tr("Die Sicherung ist beschädigt (Versionsangabe nicht lesbar).")]
    if neuer or neues_format:
        return [tr("Die Sicherung stammt aus Version {get}, installiert ist {installiert}. Bitte zuerst aktualisieren.", get=datei.get('version'), installiert=installiert)]
    zentral, rollladen = datei.get("zentral"), datei.get("rollladen")
    if not isinstance(zentral, dict) or not isinstance(rollladen, list):
        return [tr("Die Sicherung ist beschädigt (Einstellungen fehlen).")]
    ids = []
    for r in rollladen:
        if not (isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("daten"), dict)):
            return [tr("Die Sicherung ist beschädigt (ein Rollladen ist unvollständig).")]
        if not _KENNUNG_ROLLLADEN.fullmatch(r["id"]) or r["id"].lower() in _RESERVIERT:
            return [tr("Die Sicherung ist beschädigt (ungültige Rollladen-Kennung).")]
        ids.append(r["id"])
    if len(ids) != len(set(ids)):
        return [tr("Die Sicherung ist beschädigt (ein Rollladen kommt doppelt vor).")]
    return []
