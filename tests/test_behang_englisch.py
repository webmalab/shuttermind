"""Englische Wörter für Markise und Jalousie; dieselben Beispiele prüfen Panel und Karten."""

import json
from pathlib import Path

import pytest

from custom_components.shuttermind.logic import markise

BEISPIELE = json.loads((Path(__file__).resolve().parent.parent / "frontend_tests" / "behang_englisch_beispiele.json").read_text(encoding="utf-8"))


@pytest.fixture
def englisch(monkeypatch):
    monkeypatch.setattr(markise, "ist_englisch", lambda: True)


@pytest.mark.parametrize(("art", "vorher", "nachher"), BEISPIELE)
def test_beispiele(art, vorher, nachher):
    assert markise.englisch_text(vorher, art) == nachher
    assert markise.englisch_text(nachher, art) == nachher  # zweimal ändert nichts


def test_die_systemsprache_waehlt_die_regeln(englisch):
    assert markise.markise_text("The roller shutter closes.") == "The awning retracts."
    assert markise.jalousie_text("The roller shutter closes.") == "The venetian blind closes."


def test_eigene_namen_bleiben(englisch):
    assert markise.markise_text("Open door closes", ["Open door"]) == "Open door retracts"


def test_ueberschriften_fuer_alle(englisch):
    assert markise.gemeinsam_text("All roller shutters", 1, 2) == "All roller shutters and awnings"
    assert markise.gemeinsam_text("All roller shutters", 2, 2) == "All awnings"
