"""Sprache der Texte, die aus der Steuerung kommen (Status, Begründungen, Meldungen). Reines Python.

Der deutsche Text ist der Schlüssel. Deutsch bei deutscher Systemsprache, sonst Englisch;
fehlt ein Text im Wörterbuch, bleibt er deutsch.
"""
from __future__ import annotations

import re

from .texte_en import EN

_PLATZHALTER = re.compile(r"\{(\w+)\}")
_englisch = False


def setze_sprache(sprache: str | None) -> None:
    """Systemsprache von Home Assistant übernehmen (z. B. ``de``, ``de-CH``, ``en-GB``)."""
    global _englisch
    _englisch = bool(sprache) and not str(sprache).lower().startswith("de")


def ist_englisch() -> bool:
    return _englisch


def tr(text: str, /, **werte: object) -> str:
    """Text in der eingestellten Sprache; ``{name}`` wird durch ``werte["name"]`` ersetzt."""
    roh = EN.get(text, text) if _englisch else text
    if not werte:
        return roh
    return _PLATZHALTER.sub(lambda m: str(werte.get(m[1], m[0])), roh)


def ereignis_wort(ereignis: str) -> str:
    """Anzeige für den Wert eines Latch-Ereignisses; das Ereignis selbst behält den deutschen Wert."""
    worte = {"gesetzt": tr("gesetzt"), "aufgehoben": tr("aufgehoben"), "entspannt": tr("entspannt"),
             "zugefahren": tr("zugefahren")}
    return worte.get(ereignis, ereignis)
