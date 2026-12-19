# ruff: noqa: F811
"""Sprache der Texte aus der Steuerung und der Übersetzungen für Home Assistant."""
import ast
import json
import re
from pathlib import Path

import pytest
from homeassistant.core import Event
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.button import (
    GRUPPEN_KNOEPFE,
    GRUPPEN_LATCH,
    GRUPPEN_SPERRE,
    GRUPPEN_WETTER,
    MARKISEN_KNOEPFE,
)
from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logbook import _QUELLEN, async_describe_events
from custom_components.shuttermind.logic import sprache
from custom_components.shuttermind.logic.benachrichtigung import (
    TITEL,
    Meldung,
    zusammenfassen,
)
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import Rollladen
from custom_components.shuttermind.logic.sonne import EREIGNISSE
from custom_components.shuttermind.logic.texte_en import EN
from custom_components.shuttermind.logic.warnungen import ARTEN
from custom_components.shuttermind.logic.wetterschutz import NAMEN as WETTER_NAMEN

from .test_manuell import _daten, _id, _weiter, start  # noqa: F401
from .test_schlummer_e2e import _t

ORDNER = Path(__file__).parent.parent / "custom_components" / "shuttermind"


def _platzhalter(text: str) -> list[str]:
    return sorted(re.findall(r"\{\w+\}", text))


def _prozent(text: str) -> list[str]:
    """%-Platzhalter der Protokolltexte: Reihenfolge muss gleich bleiben."""
    return re.findall(r"%%|%[sd]", text)


@pytest.mark.parametrize(("system", "englisch"), [(None, False), ("de", False), ("de-CH", False), ("en", True), ("fr", True)])
def test_deutsch_bleibt_deutsch_alles_andere_wird_englisch(system, englisch):
    sprache.setze_sprache(system)
    assert sprache.ist_englisch() is englisch
    erwartet = "Motor protection until 21:05" if englisch else "Motorschutz bis 21:05"
    assert sprache.tr("Motorschutz bis {zeit}", zeit="21:05") == erwartet


def test_unbekannter_text_bleibt_deutsch():
    sprache.setze_sprache("en")
    assert sprache.tr("Gibt es {x} nicht", x=3) == "Gibt es 3 nicht"
    assert sprache.tr("Mit {geschweiften} Klammern") == "Mit {geschweiften} Klammern"


def test_jeder_text_in_tr_hat_eine_englische_fassung_mit_denselben_platzhaltern():
    fehlt = []
    for datei in ORDNER.rglob("*.py"):
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if not (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name) and knoten.func.id == "tr" and knoten.args):
                continue
            erstes = knoten.args[0]
            teile = [erstes.body, erstes.orelse] if isinstance(erstes, ast.IfExp) else [erstes]
            fehlt += [f"{datei.name}: {x.value}" for x in teile if isinstance(x, ast.Constant) and x.value not in EN]
    assert not fehlt
    for de, en in EN.items():
        assert _platzhalter(de) == _platzhalter(en), de
        assert _prozent(de) == _prozent(en), de


def _schluessel(wert, pfad="") -> dict[str, list[str]]:
    if isinstance(wert, str):
        return {pfad: _platzhalter(wert)}
    return {k: v for name, teil in wert.items() for k, v in _schluessel(teil, f"{pfad}.{name}").items()}


def test_uebersetzungen_fuer_home_assistant_haben_in_beiden_sprachen_dieselben_eintraege():
    lies = lambda name: _schluessel(json.loads((ORDNER / name).read_text(encoding="utf-8")))
    assert lies("translations/en.json") == lies("translations/de.json") == lies("strings.json")


async def test_systemsprache_englisch_wird_beim_einrichten_uebernommen(hass, echte_systemsprache):
    hass.config.language = "en"
    eintrag = MockConfigEntry(domain=DOMAIN, data={})
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    assert sprache.ist_englisch()


DEUTSCH = re.compile(r"[äöüÄÖÜß„]|\b(Gewinner|Sperre|Warnung|Fenster|Standardposition|Hauptschalter|der|die|das|und|nicht|ist|Uhr|oder|für|mit|wird|kein|keine|Fahrt|Sonne|Modus|wartet|aus|zu|auf|bis|seit)\b")


def _texte(wert, schluessel=""):
    """Alle Texte in einem Attribut, ohne Kennungen und Werte, an denen Karten und Panel etwas erkennen."""
    if schluessel in {"was", "status", "modus_id", "gewinner", "spur", "schluessel", "icon"} or schluessel.startswith("shuttermind_"):
        return []
    if isinstance(wert, dict):
        return [t for k, v in wert.items() for t in _texte(v, str(k))]
    if isinstance(wert, list | tuple):
        return [t for v in wert for t in _texte(v)]
    return [wert] if isinstance(wert, str) else []


async def test_status_und_begruendungen_auf_englisch(hass, freezer, echte_systemsprache, start):
    hass.config.language = "en"
    daten = _daten()
    daten["name"] = "Office"
    daten["modi"][0]["name"], daten["modi"][1]["name"] = "Manual", "Time"
    hass.states.async_set("sensor.lux", "90000", {})
    daten["modi"] += [
        {"id": "hitze", "typ": "hitzeschutz", "name": "Heat", "einstellungen": {"lux_entity": "sensor.lux", "geometrie": {"ausrichtung": 180}}},
        {"id": "wetter", "typ": "wetterschutz", "name": "Weather", "einstellungen": {}},
        {"id": "grenze", "typ": "begrenzer", "name": "Limit", "einstellungen": {"art": "grenzen", "min_position": 15}},
        {"id": "schlummer", "typ": "schlummer", "name": "Slumber", "einstellungen": {}},
        {"id": "sonder", "typ": "sonderzeitraum", "name": "Special", "einstellungen": {}},
    ]
    await start(daten)
    gesehen = []
    for zeit in (_t(27, 14, 5), _t(27, 20, 5), _t(28, 9, 0)):
        await _weiter(hass, freezer, zeit)
        status = hass.states.get(_id(hass, "sensor", "status"))
        gesehen.append(status.state)
        gesehen += _texte(dict(attribute_intern(status.attributes)))
        gesehen.append(attribute_intern(hass.states.get(_id(hass, "sensor", "jahreszeit")).attributes)["grund"])
    namen = re.compile(r"Büro OG|friendly_name")
    assert not sorted({t for t in gesehen if DEUTSCH.search(t) and not namen.search(t)})
    assert any("Default position" in t or "Winner" in t for t in gesehen)


def test_namen_die_erst_bei_der_verwendung_uebersetzt_werden_stehen_im_woerterbuch():
    worte = [*TITEL.values(), *_QUELLEN.values(), *WETTER_NAMEN.values(),
             "gesetzt", "aufgehoben", "entspannt", "zugefahren",
             *(e.name for e in EREIGNISSE)]
    assert not [w for w in worte if w not in EN]


def test_kein_text_wird_schon_beim_laden_uebersetzt():
    """Sonst steht die Sprache noch nicht fest (z. B. als Vorgabewert einer Funktion)."""
    zu_frueh = []

    def lauf(knoten, in_funktion, datei):
        if isinstance(knoten, ast.Call) and getattr(knoten.func, "id", "") == "tr" and not in_funktion:
            zu_frueh.append(f"{datei}:{knoten.lineno}")
        if isinstance(knoten, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            for vorgabe in [*knoten.args.defaults, *(k for k in knoten.args.kw_defaults if k)]:
                lauf(vorgabe, in_funktion, datei)
            for teil in knoten.body if isinstance(knoten.body, list) else [knoten.body]:
                lauf(teil, True, datei)
            return
        for kind in ast.iter_child_nodes(knoten):
            lauf(kind, in_funktion, datei)

    for datei in ORDNER.rglob("*.py"):
        lauf(ast.parse(datei.read_text(encoding="utf-8")), False, datei.name)
    assert not zu_frueh


@pytest.mark.parametrize(("system", "titel", "erste", "zeile"), [
    ("de", "Shuttermind", "Während der Ruhezeit:", "Wetterschutz – Büro: Sturm"),
    ("en", "Shuttermind", "During quiet hours:", "Weather protection – Büro: Sturm"),
])
def test_sammelnachricht_in_der_systemsprache(system, titel, erste, zeile):
    sprache.setze_sprache(system)
    meldungen = [Meldung("wetter", "Büro", "Sturm"), Meldung("alarm", "Büro", "x")]
    ergebnis = zusammenfassen(meldungen, nach_ruhezeit=True)
    assert ergebnis[0] == titel
    assert ergebnis[1].split("\n")[:2] == [erste, zeile]


@pytest.mark.parametrize(("system", "erwartet"), [
    ("de", "Schlummer: gesetzt – Auslöser erreicht per Wandschalter"),
    ("en", "Schlummer: set – Auslöser erreicht by wall switch"),
])
def test_logbuch_in_der_systemsprache(hass, system, erwartet):
    sprache.setze_sprache(system)
    beschreiber = {}
    async_describe_events(hass, lambda domain, art, f: beschreiber.setdefault(art, f))
    daten = {"mode": "Schlummer", "state": "set", "reason": "Auslöser erreicht (wandschalter)",
             "name": "Büro", "cover_type": "awning"}
    eintrag = beschreiber[f"{DOMAIN}_slumber_latch"](Event("x", daten))
    assert eintrag["message"] == erwartet


async def test_protokoll_auf_englisch(hass, freezer, echte_systemsprache, start):
    hass.config.language = "en"
    daten = _daten()
    daten["name"] = "Office"
    daten["modi"][0]["name"], daten["modi"][1]["name"] = "Manual", "Time"
    daten["modi"].append({"id": "schlummer", "typ": "schlummer", "name": "Slumber", "einstellungen": {}})
    eintrag = await start(daten)
    k = eintrag.runtime_data["buero"]
    for zeit in (_t(27, 14, 5), _t(27, 20, 5), _t(28, 9, 0)):
        await _weiter(hass, freezer, zeit)
    await k.async_bediene("open_cover")
    await k.async_beende_pause()
    await k.async_setze_modus(k.rollladen.modi[1].id, False)
    await k.async_reset()
    await hass.async_block_till_done()
    texte = [e["text"] for e in k.protokoll]
    assert not [t for t in texte if DEUTSCH.search(t) or re.search(r"Handbefehl|beendet|Sperre", t)], texte
    assert any(t.startswith("Manual command (Card, room cover or group)") for t in texte), texte
    assert any("Sunset end)" in t for t in texte), texte


def test_fehlermeldungen_beim_speichern_auf_englisch():
    sprache.setze_sprache("en")
    daten = {
        "name": "", "behangtyp": "rollladen", "standardposition": 500,
        "cover": {"entity_id": "quatsch", "position": "vielleicht", "handbedienung": "nie"},
        "kontakte": [{"id": "k", "name": "Contact", "typ": "klappe", "entity_id": "binary_sensor.k"}],
        "fensterzustaende": [{"id": "offen", "name": "Open", "verknuepfung": "und", "bedingungen": []}],
        "modi": [
            {"id": "a", "typ": "zeit", "name": "Times", "einstellungen": {}},
            {"id": "a", "typ": "hitzeschutz", "name": "Heat", "einstellungen": {"position": 300}},
            {"id": "b", "typ": "begrenzer", "name": "Limit", "einstellungen": {"art": "grenzen", "min_position": 90, "max_position": 10}},
            {"id": "c", "typ": "wetterschutz", "name": "Weather", "einstellungen": {"ausloeser": [{"art": "sturm", "position": 900}]}},
            {"id": "d", "typ": "schlummer", "name": "Slumber", "einstellungen": {}},
            {"id": "e", "typ": "sonderzeitraum", "name": "Special", "einstellungen": {}},
            {"id": "f", "typ": "manuell", "name": "Hand", "einstellungen": {"ende_art": "x", "max_stunden": 999}},
            {"id": "g", "typ": "quatsch", "name": "Odd", "einstellungen": {}},
        ],
    }
    fehler = Rollladen.aus_dict(daten).pruefe()
    assert len(fehler) > 8, fehler
    deutsch = re.compile(r"[äöüÄÖÜß]|\b(der|die|das|und|nicht|ist|mit|muss|kein|keine|zwischen|liegen|sein|fehlt|unbekannt\w*)\b")
    # „muss und oder oder sein“: Werte, die so in der Konfiguration stehen
    assert not [f for f in fehler if deutsch.search(f.replace("must be und or oder", ""))], fehler


def test_jede_warnart_und_jede_gruppentaste_hat_einen_namen():
    namen = json.loads((ORDNER / "translations" / "en.json").read_text(encoding="utf-8"))["entity"]
    assert not [a for a in ARTEN if f"warnung_{a}" not in namen["binary_sensor"]]
    rollen = [k[0] for k in GRUPPEN_KNOEPFE] + [GRUPPEN_LATCH[0], GRUPPEN_WETTER[0], GRUPPEN_SPERRE[0]]
    schluessel = [f"gruppe_{r}" for r in rollen] + [f"gruppe_{r}_markisen" for r in MARKISEN_KNOEPFE]
    assert not [s for s in schluessel if s not in namen["button"]]


async def test_entitaetsnamen_auf_englisch(hass, echte_systemsprache, start):
    hass.config.language = "en"
    daten = _daten()
    daten["name"] = "Office"
    daten["modi"][0]["name"], daten["modi"][1]["name"] = "Manual", "Time"
    await start(daten)
    namen = {attribute_intern(hass.states.get(_id(hass, art, rolle)).attributes)["friendly_name"] for art, rolle in (
        ("sensor", "naechste_aenderung"), ("switch", "testbetrieb"), ("button", "reset"), ("select", "test_modus"))}
    assert namen == {"Office Next change", "Office Trial mode", "Office Reset", "Office Test: hold mode"}
