"""Wetterwarnungen: Passt der Text einer Warnung zu den Stichwörtern? Reines Python ohne Home Assistant."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

# Art -> (Name, Vorgabe-Stichwörter, Symbol). Zentral änderbar; „hagel“ liegt aus der Vergangenheit unter „wetter_stichwort“.
ARTEN: dict[str, tuple[str, str, str]] = {
    "hagel": ("Hagel", "Hagel", "mdi:weather-hail"),
    "sturm": ("Sturm", "Sturm, Orkan", "mdi:weather-windy"),
    "gewitter": ("Gewitter", "Gewitter", "mdi:weather-lightning"),
    "regen": ("Starkregen", "Starkregen, Dauerregen", "mdi:weather-pouring"),
    "frost": ("Frost", "Frost", "mdi:snowflake-thermometer"),
    "glaette": ("Glätte", "Glätte, Glatteis", "mdi:car-traction-control"),
    "schnee": ("Schnee", "Schnee", "mdi:weather-snowy-heavy"),
    "hitze": ("Hitze", "Hitze", "mdi:thermometer-high"),
    "uv": ("UV", "UV", "mdi:sun-wireless"),
}


def stichwort_fuer(art: str, optionen: dict[str, Any]) -> str:
    """Die zentral eingestellten Stichwörter einer Warnart, sonst die Vorgabe."""
    eigene = optionen.get("wetter_stichwort") if art == "hagel" else (optionen.get("wetter_stichwoerter") or {}).get(art)
    return eigene if isinstance(eigene, str) and woerter(eigene) else ARTEN[art][1]


def woerter(stichwort: str | None) -> list[str]:
    """„Sturm, Orkan“ -> ["sturm", "orkan"]."""
    return [w.strip().casefold() for w in str(stichwort or "").split(",") if w.strip()]


def treffer(texte: Iterable[str], stichwort: str | None) -> str | None:
    """Der erste Text, der eines der Stichwörter nennt, sonst ``None``.

    Kurze Stichwörter (bis 3 Zeichen, z. B. „UV“) zählen nur als eigenes Wort, längere auch als Wortteil
    (STURMBÖEN, Bodenfrost).
    """
    gesucht = woerter(stichwort)
    for text in texte:
        klein = str(text).casefold()
        for w in gesucht:
            if (re.search(rf"(?<!\w){re.escape(w)}(?!\w)", klein) if len(w) <= 3 else w in klein):
                return str(text)
    return None
