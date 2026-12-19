"""Was zur Einrichtung der Zentrale noch fehlt (reine Funktion, für den Hinweis „Noch zu tun“ im Panel)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def zentrale_offen(optionen: Mapping[str, Any] | None, land_vorgabe: str = "DE") -> list[str]:
    """Schlüssel der Einstellungen für alle Rollläden, die noch fehlen.

    ``aussentemperatur``: Hitzeschutz, Jahreszeit und Frost brauchen sie.
    ``bundesland``: nur in Deutschland, für regionale Feiertage (Zeit-Modus, Sonderzeitraum).
    Fehlerhafte Werte zählen als fehlend, nie als Absturz.
    """
    o = optionen if isinstance(optionen, Mapping) else {}
    offen = []
    if not str(o.get("aussentemperatur_entity") or "").strip():
        offen.append("aussentemperatur")
    land = str(o.get("land") or land_vorgabe or "DE").strip().upper()
    if land == "DE" and not str(o.get("bundesland") or "").strip():
        offen.append("bundesland")
    return offen
