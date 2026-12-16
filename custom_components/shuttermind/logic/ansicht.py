"""Ansicht des Panels: Expertenmodus und experimentelle Funktionen.

Experimentelle Funktionen gibt es nur in Beta-Versionen (Versionsnummer mit Vorabkennung wie ``1.1.0b1``)
und nur zusammen mit dem Expertenmodus. Reines Python ohne Home-Assistant-Importe.
"""
from __future__ import annotations

import re
from typing import Any

# Vorabversion nach PEP 440 / AwesomeVersion: 1.2.0a1, 1.2.0b2, 1.2.0rc1, 1.2.0.dev3
_VORAB = re.compile(r"\d(a|b|rc|\.dev)\d*$")


def ist_beta(version: str, vor_veroeffentlichung: bool) -> bool:
    """Beta-Version? Mit dem Schalter jede, sonst nur eine mit Vorabkennung."""
    return bool(vor_veroeffentlichung) or bool(_VORAB.search(str(version or "").strip()))


def ansicht(optionen: dict[str, Any] | None, beta: bool) -> dict[str, bool]:
    """Was das Panel zeigt. Ohne eigene Einstellung gilt die alte „Entwicklerfunktionen“ (bis 0.66) für beides."""
    o = optionen or {}
    alt = bool(o.get("entwicklerfunktionen"))
    experte = bool(o["expertenmodus"]) if isinstance(o.get("expertenmodus"), bool) else alt
    gewaehlt = bool(o["experimentell"]) if isinstance(o.get("experimentell"), bool) else alt
    return {
        "beta": bool(beta),
        "experte": experte,
        "experimentell_gewaehlt": gewaehlt,
        "experimentell": bool(beta) and experte and gewaehlt,
    }
