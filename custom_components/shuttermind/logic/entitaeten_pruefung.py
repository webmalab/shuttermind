"""Eingetragene Entitäten prüfen: Wo wird welche verwendet, welche fehlen oder sind deaktiviert?

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .sicherung import finde_entitaeten
from .sprache import tr

FEHLT = "fehlt"
DEAKTIVIERT = "deaktiviert"


def verwendungen(optionen: dict[str, Any], rolllaeden: Iterable[tuple[str, dict[str, Any]]]) -> dict[str, list[str]]:
    """Entität → lesbare Fundstellen, z. B. ``["Zentrale: Lux-Sensor", "Büro OG: Kontakt „Fenster“"]``."""
    ergebnis: dict[str, list[str]] = {}

    def merke(eid: str, ort: str) -> None:
        orte = ergebnis.setdefault(eid, [])
        if ort not in orte:
            orte.append(ort)

    for eid, art in finde_entitaeten(optionen or {}):
        merke(eid, tr("Zentrale: {art}", art=art))
    for titel, daten in rolllaeden:
        for eid, art in finde_entitaeten(daten or {}):
            merke(eid, f"{titel}: {art}")
    return ergebnis


def probleme(
    benutzt: Iterable[str], registriert: dict[str, bool], mit_zustand: set[str]
) -> dict[str, str]:
    """Entität → ``FEHLT`` oder ``DEAKTIVIERT``.

    ``registriert``: Entität im Entitäten-Register → deaktiviert ja/nein. Entitäten ohne Registereintrag
    (z. B. aus YAML ohne ``unique_id``) gelten als vorhanden, solange sie einen Zustand haben.
    """
    ergebnis = {}
    for eid in benutzt:
        if eid in registriert:
            if registriert[eid]:
                ergebnis[eid] = DEAKTIVIERT
        elif eid not in mit_zustand:
            ergebnis[eid] = FEHLT
    return ergebnis
