"""Gleiches Thema, gleiches Zeichen: „Modi“ trägt im Panel überall dasselbe."""
import re
from pathlib import Path

PANEL = Path(__file__).parents[1] / "custom_components" / "shuttermind" / "frontend" / "panel.js"


def test_modi_hat_ueberall_dasselbe_zeichen():
    zeichen = re.findall(r"""["'`](\S+) (?:Modi|Modes) \(\{n\}\)""", PANEL.read_text(encoding="utf-8"))
    assert zeichen
    assert set(zeichen) == {"🧩"}
