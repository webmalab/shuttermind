"""Dienste: Namen und Beschreibungen stehen in den Übersetzungen (Deutsch und Englisch), nicht in services.yaml."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

PFAD = Path(__file__).parents[1] / "custom_components" / "shuttermind"
DIENSTE = yaml.safe_load((PFAD / "services.yaml").read_text(encoding="utf-8"))
DATEIEN = ["strings.json", "translations/de.json", "translations/en.json"]


def _lade(datei: str) -> dict:
    return json.loads((PFAD / datei).read_text(encoding="utf-8"))


@pytest.mark.parametrize("datei", DATEIEN)
def test_jeder_dienst_und_jedes_feld_ist_uebersetzt(datei):
    texte = _lade(datei)["services"]
    assert set(texte) == set(DIENSTE)
    for dienst, werte in DIENSTE.items():
        assert texte[dienst]["name"].strip() and texte[dienst]["description"].strip(), dienst
        for feld in werte.get("fields") or {}:
            uebersetzt = texte[dienst]["fields"][feld]
            assert uebersetzt["name"].strip() and uebersetzt["description"].strip(), f"{dienst}.{feld}"
        assert set(texte[dienst].get("fields", {})) == set(werte.get("fields") or {}), dienst


def test_services_yaml_enthaelt_keine_texte_mehr():
    for dienst, werte in DIENSTE.items():
        assert "name" not in werte and "description" not in werte, dienst
        for feld, f in (werte.get("fields") or {}).items():
            assert "name" not in f and "description" not in f, f"{dienst}.{feld}"


@pytest.mark.parametrize("datei", DATEIEN)
def test_auswahl_der_pause_ist_uebersetzt(datei):
    auswahl = DIENSTE["move"]["fields"]["pause"]["selector"]["select"]
    assert auswahl["translation_key"] == "pause_after"
    assert set(_lade(datei)["selector"]["pause_after"]["options"]) == set(auswahl["options"])


def test_englisch_ist_nicht_deutsch():
    de, en = _lade("translations/de.json")["services"], _lade("translations/en.json")["services"]
    for dienst in de:
        assert de[dienst]["description"] != en[dienst]["description"], dienst
        assert not any(w in en[dienst]["description"] for w in (" der ", " und ", " wird ")), dienst
