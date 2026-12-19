# ruff: noqa: F811
"""Symbole und Farben der Modi: Standard immer gleich, frei waehlbar nur bei Grenze/Sperre und Sonderzeitraum."""
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import Rollladen
from custom_components.shuttermind.logic.symbole import (
    FARBEN,
    STANDARD,
    SYMBOLE,
    symbol_und_farbe,
)

from .test_schlummer_e2e import _daten, _id, _t, _weiter, start  # noqa: F401


def test_standard_modi_haben_immer_dasselbe_symbol_auch_wenn_etwas_gesetzt_ist():
    for typ in ("zeit", "schlummer", "hitzeschutz", "manuell"):
        assert symbol_und_farbe(typ) == symbol_und_farbe(typ, "katze", "rot"), typ
    assert symbol_und_farbe("schlummer")[0] == "mdi:human-male-child"


def test_begrenzer_und_sonderzeitraum_waehlen_symbol_und_farbe():
    assert symbol_und_farbe("begrenzer", "katze", "grau") == ("mdi:cat", FARBEN["grau"][1])
    assert symbol_und_farbe("sonderzeitraum", "weihnachten", "gruen") == ("mdi:pine-tree", FARBEN["gruen"][1])
    # unbekannte Werte fallen auf den Standard zurueck
    assert symbol_und_farbe("begrenzer", "gibt-es-nicht", "auch-nicht") == symbol_und_farbe("begrenzer")


def test_auswahl_ist_ausreichend_gross_und_gueltig():
    assert len(SYMBOLE) >= 25 and len(FARBEN) >= 8
    assert {"katze", "klimaanlage", "weihnachten", "ostern"} <= set(SYMBOLE)
    assert all(i.startswith("mdi:") for _n, i in SYMBOLE.values())
    assert all(h.startswith("#") and len(h) == 7 for _n, h in FARBEN.values())
    assert all(f in FARBEN for _i, f in STANDARD.values())


def test_modell_prueft_unbekanntes_symbol_und_farbe():
    daten = {
        "name": "Büro", "cover": {"entity_id": "cover.b"}, "standardposition": 100,
        "modi": [{"id": "katze", "typ": "begrenzer", "name": "Katzenschutz", "symbol": "ufo", "farbe": "neon",
                  "einstellungen": {"max_position": 50}}],
    }
    fehler = Rollladen.aus_dict(daten).pruefe()
    assert any("unbekanntes Symbol" in f for f in fehler) and any("unbekannte Farbe" in f for f in fehler)
    daten["modi"][0].update(symbol="katze", farbe="grau")
    assert not any("Symbol" in f or "Farbe" in f for f in Rollladen.aus_dict(daten).pruefe())
    assert Rollladen.aus_dict(daten).modi[0].symbol == "katze"


async def test_modus_schalter_tragen_symbol_und_farbe(hass, freezer, start):
    daten = _daten(zeit=True)
    daten["modi"].append({
        "id": "katze", "typ": "begrenzer", "name": "Katzenschutz", "symbol": "katze", "farbe": "gruen",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"max_position": 40},
    })
    await start(daten)
    await _weiter(hass, freezer, _t(27, 12))
    katze = hass.states.get(_id(hass, "switch", "modus_katze"))
    assert attribute_intern(katze.attributes)["shuttermind_symbol"] == "mdi:cat"
    assert attribute_intern(katze.attributes)["shuttermind_farbe"] == FARBEN["gruen"][1]
    assert attribute_intern(katze.attributes)["shuttermind_typ"] == "begrenzer"
    assert attribute_intern(katze.attributes)["icon"] == "mdi:cat"
    schlummer = hass.states.get(_id(hass, "switch", "modus_schlummer"))
    assert attribute_intern(schlummer.attributes)["shuttermind_symbol"] == "mdi:human-male-child"


def test_alle_symbole_gibt_es_im_icon_satz_von_home_assistant():
    import glob
    import json
    import os

    import hass_frontend

    liste = glob.glob(os.path.join(os.path.dirname(hass_frontend.__file__), "**", "iconList.json"), recursive=True)
    assert liste, "iconList.json des Frontends nicht gefunden"
    with open(liste[0], encoding="utf-8") as datei:
        vorhanden = {x["name"] for x in json.load(datei)}
    benutzt = {i[4:] for _n, i in SYMBOLE.values()} | {i[4:] for i, _f in STANDARD.values()}
    benutzt |= {"calendar-text", "test-tube", "restore", "restore-alert", "power"}  # feste Kacheln der Karten
    assert not sorted(n for n in benutzt if n not in vorhanden)
