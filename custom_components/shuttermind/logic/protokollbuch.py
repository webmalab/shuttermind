"""Langes Protokoll: eine Datei je Tag (JSON-Zeilen), Aufbewahrungsfrist, Filter.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

STANDARD_TAGE = 30
MAX_TAGE = 365
_DATEI = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")


def dateiname(tag: date) -> str:
    return f"{tag.isoformat()}.jsonl"


def tag_der_datei(name: str) -> date | None:
    treffer = _DATEI.match(name)
    if not treffer:
        return None
    try:
        return date.fromisoformat(treffer.group(1))
    except ValueError:
        return None


def aufbewahrung(wert: Any) -> int:
    """Frist in Tagen aus der Zentrale; ungültig → Standard."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return STANDARD_TAGE
    return max(1, min(MAX_TAGE, int(wert)))


def zu_loeschen(namen: Iterable[str], heute: date, tage: int) -> list[str]:
    """Dateien älter als die Frist (heute zählt als erster Tag); fremde Dateien bleiben unberührt."""
    grenze = heute - timedelta(days=tage - 1)
    return sorted(n for n in namen if (t := tag_der_datei(n)) is not None and t < grenze)


def zeile(eintrag: dict[str, Any]) -> str:
    return json.dumps(eintrag, ensure_ascii=False, separators=(",", ":")) + "\n"


def lies_zeilen(text: str) -> list[dict[str, Any]]:
    """Zeilen einer Tagesdatei; kaputte Zeilen (z. B. nach einem Absturz mitten im Schreiben) werden übersprungen."""
    ergebnis = []
    for z in text.splitlines():
        try:
            eintrag = json.loads(z)
        except ValueError:
            continue
        if isinstance(eintrag, dict) and "zeit" in eintrag and "text" in eintrag:
            ergebnis.append(eintrag)
    return ergebnis


def tage(von: date, bis: date) -> list[date]:
    if bis < von:
        von, bis = bis, von
    return [von + timedelta(days=i) for i in range((bis - von).days + 1)]


def filtere(
    eintraege: Iterable[dict[str, Any]], rolllaeden: set[str] | None = None, suche: str | None = None
) -> list[dict[str, Any]]:
    """Nach Rollladen-Kennung und Suchtext (Groß-/Kleinschreibung egal, auch im Rollladennamen)."""
    suche = (suche or "").strip().lower()
    ergebnis = []
    for e in eintraege:
        if rolllaeden and e.get("rollladen") not in rolllaeden:
            continue
        if suche and suche not in f"{e.get('text', '')} {e.get('name', '')}".lower():
            continue
        ergebnis.append(e)
    return ergebnis
