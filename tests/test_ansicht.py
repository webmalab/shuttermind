"""Ansicht: Expertenmodus, experimentelle Funktionen nur in Beta-Versionen."""
import pytest

from custom_components.shuttermind.logic.ansicht import ansicht, ist_beta


@pytest.mark.parametrize(("version", "beta"), [
    ("1.0.0", False), ("1.1.0b1", True), ("1.1.0a2", True), ("1.1.0rc1", True), ("1.1.0.dev3", True),
    ("0.67.0", False), ("", False), (None, False), ("1.0.0-beta", False),
])
def test_beta_nur_mit_vorabkennung(version, beta):
    assert ist_beta(version, vor_veroeffentlichung=False) is beta


def test_vor_der_veroeffentlichung_ist_alles_beta():
    assert ist_beta("1.0.0", vor_veroeffentlichung=True) is True


def test_experimentell_nur_in_beta_und_mit_expertenmodus():
    an = {"expertenmodus": True, "experimentell": True}
    assert ansicht(an, beta=True)["experimentell"] is True
    stabil = ansicht(an, beta=False)
    assert stabil["experimentell"] is False and stabil["experimentell_gewaehlt"] is True, "Wahl bleibt gespeichert"
    assert ansicht({"expertenmodus": False, "experimentell": True}, beta=True)["experimentell"] is False


def test_alte_entwicklerfunktionen_und_unsinn():
    assert ansicht({"entwicklerfunktionen": True}, beta=True) == {
        "beta": True, "experte": True, "experimentell_gewaehlt": True, "experimentell": True,
    }
    assert ansicht({"entwicklerfunktionen": True, "expertenmodus": False}, beta=True)["experte"] is False
    assert ansicht({"expertenmodus": "ja"}, beta=True)["experte"] is False  # kein bool → Vorgabe
    assert ansicht(None, beta=False) == {"beta": False, "experte": False, "experimentell_gewaehlt": False, "experimentell": False}
