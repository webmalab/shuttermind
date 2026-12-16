"""Die Wortliste für Markisen: Python, Panel und Karten übersetzen gleich."""
import json
from pathlib import Path

import pytest

from custom_components.shuttermind.logic.markise import gemeinsam_text, markise_text

BEISPIELE = json.loads((Path(__file__).parent.parent / "frontend_tests" / "markise_beispiele.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("vorher", "nachher"), BEISPIELE)
def test_beispiele(vorher, nachher):
    assert markise_text(vorher, ["Rollladen Süd"]) == nachher


def test_eigene_namen_bleiben():
    assert markise_text("Zufahren bei „Rollladen Zufahrt“", ["Rollladen Zufahrt", None, ""]) == "Einfahren bei „Rollladen Zufahrt“"


@pytest.mark.parametrize(("vorher", "nachher"), BEISPIELE)
def test_zweimal_uebersetzen_aendert_nichts(vorher, nachher):
    assert markise_text(nachher, ["Rollladen Süd"]) == nachher


def test_ueberschriften_fuer_alle():
    text = "Diagnose: alle Rollläden"
    assert gemeinsam_text(text, 0, 2) == text
    assert gemeinsam_text(text, 1, 2) == "Diagnose: alle Rollläden und Markisen"
    assert gemeinsam_text(gemeinsam_text(text, 1, 2), 1, 2) == "Diagnose: alle Rollläden und Markisen"
    assert gemeinsam_text(text, 2, 2) == "Diagnose: alle Markisen"


def test_verlauf_beim_hitzeschutz_faehrt_die_markise_aus():
    satz = "Liegt die Linie über der roten, fährt der Rollladen zu; sonst hilft der Faktor."
    assert markise_text(satz, hitze=True).startswith("Liegt die Linie über der roten, fährt die Markise aus;")
