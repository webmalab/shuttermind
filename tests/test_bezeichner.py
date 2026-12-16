"""Nach außen englisch: Ereignisnamen, Felder, feste Werte, Dienste."""
import json
import re
from pathlib import Path

import pytest
import yaml

from custom_components.shuttermind.logic.bezeichner import (
    ATTRIBUT_WERTE,
    ATTRIBUTE,
    EREIGNISSE,
    FELDER,
    WERTE,
    attribute,
    attribute_intern,
    deutscher_wert,
    ereignisdaten,
)


def test_ereignisdaten_felder_und_werte():
    assert ereignisdaten({"rollladen": "Büro", "quelle": "wandschalter", "richtung": "zu", "bis": "x", "grund": "frei gewählt"}) == {
        "name": "Büro", "source": "wall_switch", "direction": "down", "until": "x", "reason": "frei gewählt"}
    assert ereignisdaten({"zustand": "gesetzt", "behang": "markise", "versuche": 2}) == {
        "state": "set", "cover_type": "awning", "attempts": 2}


def test_eigene_namen_und_texte_bleiben():
    """Nur feste Werte werden ersetzt – ein Rollladen namens „zu“ oder ein Grund „frei“ bleibt."""
    assert ereignisdaten({"rollladen": "zu", "grund": "frei", "modus": "auf"}) == {"name": "zu", "reason": "frei", "mode": "auf"}


@pytest.mark.parametrize("feld", list(WERTE))
def test_rueckweg_fuer_die_anzeige(feld):
    for deutsch, englisch in WERTE[feld].items():
        assert deutscher_wert(feld, englisch) == deutsch
    assert deutscher_wert(feld, "unbekannt") == "unbekannt"


def test_namen_sind_englisch_und_eindeutig():
    for tabelle in (EREIGNISSE, FELDER, *WERTE.values()):
        neu = list(tabelle.values())
        assert len(neu) == len(set(neu))
        assert all(n.isascii() and n == n.lower() for n in neu)


def test_dienste_in_services_yaml():
    with open("custom_components/shuttermind/services.yaml", encoding="utf-8") as f:
        dienste = yaml.safe_load(f)
    assert set(dienste) == {"move", "pause", "resume", "set_mode_temporarily", "test_mode", "test_set_latch"}
    assert set(dienste["move"]["fields"]) == {"position", "pause", "duration", "until", "reason"}
    assert dienste["move"]["fields"]["pause"]["selector"]["select"]["options"] == ["configured", "none"]
    assert set(dienste["set_mode_temporarily"]["fields"]) == {"enabled", "duration", "until"}


FRONTEND = Path("custom_components/shuttermind/frontend")


def test_attribute_hin_und_zurueck():
    """Dasselbe Beispiel prüfen die JS-Tests gegen Panel und Karten."""
    beispiel = json.loads(Path("frontend_tests/bezeichner_beispiel.json").read_text(encoding="utf-8"))
    assert attribute(beispiel["intern"]) == beispiel["extern"]
    assert attribute_intern(beispiel["extern"]) == beispiel["intern"]


def test_fremde_attribute_bleiben():
    fremd = {"state": "x", "current": 1, "mode": "heat"}
    assert attribute_intern(fremd) is fremd


@pytest.mark.parametrize("datei", ["panel.js", "shuttermind-karten.js"])
def test_panel_und_karten_haben_dieselben_tabellen(datei):
    quelle = (FRONTEND / datei).read_text(encoding="utf-8")
    for name, tabelle in (("ATTRIBUTE", ATTRIBUTE), ("ATTRIBUT_WERTE", ATTRIBUT_WERTE)):
        treffer = re.search(rf"(?m)^const {name} = (\{{.*\}});\r?$", quelle)
        assert json.loads(treffer[1]) == tabelle, name
