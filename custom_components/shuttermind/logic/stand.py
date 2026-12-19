"""Eingespielter und geladener Stand (optional, nur für selbst eingespielte Zwischenstände).

Reine Funktionen ohne Home Assistant. Ein Hilfsskript des Entwicklers legt neben die Integration eine Datei ``stand.json``
mit Commit-Kennung, Zeit und einer Kennung der Python-Dateien. Beim Start merkt sich die Integration, was dort
stand (geladen); beim Anzeigen wird die Datei erneut gelesen (eingespielt). Weichen die Python-Kennungen
voneinander ab, wurde nach dem Einspielen noch nicht neu gestartet. Fremde Installationen haben die Datei nicht.
"""

from __future__ import annotations

import json
from typing import Any


def lese_stand(text: str | None) -> dict[str, str] | None:
    """Inhalt von ``stand.json`` als Wörterbuch aus Texten, bei fehlender oder kaputter Datei ``None``."""
    if not text:
        return None
    try:
        daten = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(daten, dict):
        return None
    stand = {k: str(daten[k]) for k in ("commit", "zeit", "python") if daten.get(k)}
    return stand or None


def bewerte_stand(geladen: dict[str, str] | None, platte: dict[str, str] | None) -> dict[str, Any]:
    """Was zeigt das Panel? ``commit`` = eingespielt, ``laeuft`` = geladener Commit, ``neustart`` = Python wurde geändert."""
    if platte is None:
        return {"commit": None, "laeuft": None, "neustart": False}
    commit = platte.get("commit")
    if geladen is None:
        # Datei kam erst nach dem Start dazu (erstes Einspielen mit dieser Funktion): der Neustart steht noch aus
        return {"commit": commit, "laeuft": None, "neustart": True}
    neustart = geladen.get("python") != platte.get("python")
    return {"commit": commit, "laeuft": geladen.get("commit") if neustart else commit, "neustart": neustart}
