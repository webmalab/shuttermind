"""Jedes Bild, auf das Handbuch, Seitenreferenz und README verweisen, gibt es."""

import re
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
DATEIEN = ["README.md", "README_EN.md", "HANDBUCH.md", "HANDBUCH_EN.md", "HANDBUCH_SEITEN.md", "HANDBUCH_SEITEN_EN.md"]


@pytest.mark.parametrize("name", DATEIEN)
def test_verlinkte_bilder_und_seiten_existieren(name):
    text = (WURZEL / name).read_text(encoding="utf-8")
    ziele = re.findall(r"!?\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)", text)
    fehlt = [z for z in ziele if not z.startswith("http") and z != "LICENSE" and not (WURZEL / z).exists()]
    assert not fehlt, fehlt


def _anker(text: str) -> tuple[list[tuple[int, str, str]], set[str]]:
    """Überschriften (Ebene, Titel, Anker) nach den GitHub-Regeln; Doppelte bekommen -1, -2 …"""
    gesehen: dict[str, int] = {}
    liste = []
    im_code = False
    for zeile in text.splitlines():
        if zeile.startswith("```"):
            im_code = not im_code
        m = None if im_code else re.match(r"^(#{1,6}) (.+?)\s*$", zeile)
        if not m:
            continue
        a = re.sub(r"[`*~]", "", m.group(2).lower())
        a = re.sub(r"[^\w -]", "", a).strip().replace(" ", "-")
        n = gesehen.get(a, 0)
        gesehen[a] = n + 1
        liste.append((len(m.group(1)), m.group(2), f"{a}-{n}" if n else a))
    return liste, {x[2] for x in liste}


@pytest.mark.parametrize("name", DATEIEN)
def test_sprungmarken_treffen_eine_ueberschrift(name):
    text = (WURZEL / name).read_text(encoding="utf-8")
    fehlt = []
    for datei, anker in re.findall(r"\]\(([^)#\s]*)#([^)\s]+)\)", text):
        ziel = text if not datei else (WURZEL / datei).read_text(encoding="utf-8")
        if anker not in _anker(ziel)[1]:
            fehlt.append(f"{datei}#{anker}")
    assert not fehlt, fehlt


@pytest.mark.parametrize("name", ["HANDBUCH.md", "HANDBUCH_EN.md", "HANDBUCH_SEITEN.md", "HANDBUCH_SEITEN_EN.md"])
def test_inhaltsverzeichnis_ist_aktuell(name):
    """Fehlt hier etwas: `node frontend_tests/inhalt.mjs <Datei>` (die Seitenreferenz erzeugt doku_bilder.mjs mit)."""
    text = (WURZEL / name).read_text(encoding="utf-8")
    auf, zu = text.index("<!-- inhalt -->"), text.index("<!-- /inhalt -->")
    verzeichnis = text[auf:zu]
    ueberschriften, _ = _anker(text)
    erwartet = [f"[{titel}](#{anker})" for ebene, titel, anker in ueberschriften if ebene in (2, 3)]
    assert [z.strip("- ").strip() for z in verzeichnis.splitlines() if "](#" in z] == erwartet
