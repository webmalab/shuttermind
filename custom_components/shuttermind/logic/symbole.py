"""Symbole und Farben der Modi (fuer Schalter und Karten).

Die Standard-Modi haben immer dasselbe Symbol und dieselbe Farbe. Nur bei Grenze/Sperre und Sonderzeitraum
(z. B. Weihnachten, Ostern, Katzenschutz, Klimaanlage) waehlt man Symbol und Farbe selbst aus.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from .sprache import tr

# Farben: Schluessel -> (Name, Hex)
FARBEN: dict[str, tuple[str, str]] = {
    "gruen": ("Grün", "#4caf50"),
    "orange": ("Orange", "#ff9800"),
    "rot": ("Rot", "#e53935"),
    "pink": ("Pink", "#ec407a"),
    "lila": ("Lila", "#8e5bd6"),
    "blau": ("Blau", "#2f7fe0"),
    "hellblau": ("Hellblau", "#29b6f6"),
    "tuerkis": ("Türkis", "#26a69a"),
    "gelb": ("Gelb", "#fdd835"),
    "braun": ("Braun", "#a1744b"),
    "grau": ("Grau", "#9e9e9e"),
}

# Auswahl fuer Grenze/Sperre und Sonderzeitraum: Schluessel -> (Name, Symbol)
SYMBOLE: dict[str, tuple[str, str]] = {
    # Tiere
    "katze": ("Katze", "mdi:cat"),
    "hund": ("Hund", "mdi:dog"),
    "vogel": ("Vogel", "mdi:bird"),
    "fisch": ("Fisch / Aquarium", "mdi:fish"),
    # Klima und Wetter
    "klimaanlage": ("Klimaanlage", "mdi:air-conditioner"),
    "heizung": ("Heizung", "mdi:radiator"),
    "ventilator": ("Ventilator", "mdi:fan"),
    "frost": ("Frost / Schnee", "mdi:snowflake"),
    "regen": ("Regen", "mdi:weather-rainy"),
    "wind": ("Wind", "mdi:weather-windy"),
    "sonne": ("Sonne", "mdi:white-balance-sunny"),
    "mond": ("Mond", "mdi:weather-night"),
    # Feste und Anlaesse
    "weihnachten": ("Weihnachten", "mdi:pine-tree"),
    "ostern": ("Ostern", "mdi:egg-easter"),
    "halloween": ("Halloween", "mdi:ghost"),
    "silvester": ("Silvester", "mdi:firework"),
    "geburtstag": ("Geburtstag", "mdi:cake-variant"),
    "party": ("Party", "mdi:party-popper"),
    "herz": ("Herz / Valentinstag", "mdi:heart"),
    "stern": ("Stern", "mdi:star"),
    # Alltag
    "urlaub": ("Urlaub", "mdi:palm-tree"),
    "besuch": ("Besuch", "mdi:account-group"),
    "homeoffice": ("Homeoffice", "mdi:laptop"),
    "schlafen": ("Schlafen / Ruhe", "mdi:sleep"),
    "kind": ("Kind", "mdi:baby-face-outline"),
    "pflanze": ("Pflanzen", "mdi:flower"),
    "sichtschutz": ("Sichtschutz", "mdi:eye-off"),
    "schloss": ("Sperre", "mdi:lock"),
    "haus": ("Haus", "mdi:home"),
    "auto": ("Auto / Garage", "mdi:car"),
    "grill": ("Grillen / Terrasse", "mdi:grill"),
}

# Standard-Modi: immer gleich (Symbol, Farbe-Schluessel). Gleich fuer Grenze/Sperre und Sonderzeitraum,
# solange nichts ausgewaehlt ist.
STANDARD: dict[str, tuple[str, str]] = {
    "zeit": ("mdi:sun-clock", "gruen"),
    "schlummer": ("mdi:human-male-child", "orange"),
    "hitzeschutz": ("mdi:sun-thermometer", "rot"),
    "wetterschutz": ("mdi:weather-windy", "blau"),
    "manuell": ("mdi:hand-back-right", "hellblau"),
    "schlaf": ("mdi:weather-night", "blau"),
    "sonderzeitraum": ("mdi:calendar-star", "lila"),
    "begrenzer": ("mdi:arrow-collapse-vertical", "grau"),
}
STANDARD_UNBEKANNT = ("mdi:toggle-switch-outline", "grau")

# Modi, bei denen Symbol und Farbe frei waehlbar sind
WAEHLBAR = ("begrenzer", "sonderzeitraum")


def symbol_und_farbe(typ: str, symbol: str | None = None, farbe: str | None = None) -> tuple[str, str]:
    """(Symbol, Farbe als Hex) eines Modus. Frei waehlbar nur bei ``WAEHLBAR``; sonst immer der Standard."""
    standard_symbol, standard_farbe = STANDARD.get(typ, STANDARD_UNBEKANNT)
    if typ in WAEHLBAR:
        if symbol in SYMBOLE:
            standard_symbol = SYMBOLE[symbol][1]
        if farbe in FARBEN:
            standard_farbe = farbe
    return standard_symbol, FARBEN[standard_farbe][1]


def pruefe_auswahl(typ: str, symbol: str | None, farbe: str | None) -> list[str]:
    fehler: list[str] = []
    if symbol is not None and symbol not in SYMBOLE:
        fehler.append(tr("unbekanntes Symbol „{symbol}“", symbol=symbol))
    if farbe is not None and farbe not in FARBEN:
        fehler.append(tr("unbekannte Farbe „{farbe}“", farbe=farbe))
    return fehler
