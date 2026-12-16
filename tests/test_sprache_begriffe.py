"""Englische Begriffe einheitlich, und das Panel bekommt zum Angelernten die Einzelwerte."""

from pathlib import Path

from custom_components.shuttermind.logic import anlernen, texte_en

FRONTEND = Path(__file__).resolve().parent.parent / "custom_components" / "shuttermind" / "frontend"


def test_ein_begriff_fuer_testbetrieb_und_fahrverhalten():
    texte = Path(texte_en.__file__).read_text(encoding="utf-8") + (FRONTEND / "panel.js").read_text(encoding="utf-8")
    assert "test operation" not in texte.lower()
    assert "drive behaviour" not in texte.lower()


def test_panel_bekommt_die_werte_zum_uebersetzen():
    taste = anlernen.Taste(typ=anlernen.EREIGNIS, entity="event.t", kurz="a", lang="b")
    ergebnis = anlernen.Ergebnis(tasten={"auf": taste})
    werte = anlernen.als_dict(ergebnis)["tasten"]["auf"]
    assert (werte["kurz"], werte["lang"], werte["typ"]) == ("a", "b", "ereignis")
