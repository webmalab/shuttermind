"""Jahreszeit: Sommer oder Winter.

Automatisch: Tageslaenge (Sonnenaufgang bis -untergang) entscheidet im Regelfall,
in der Uebergangszeit die Aussentemperatur (7-Tage-Schnitt) gegen einen Schwellwert.
Alternativ fest eingestellt oder ueber eine Entitaet. Kann nichts berechnet werden,
gilt "winter" (die vorsichtigere Annahme: Rollladen faehrt eher zu) - der Grund nennt das.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass

from .sprache import tr

SOMMER = "sommer"
WINTER = "winter"

MODI = ("automatisch", "sommer", "winter", "entitaet")


@dataclass(frozen=True)
class Jahreszeit:
    wert: str  # "sommer" | "winter"
    grund: str
    ist_fallback: bool = False


def _aus_entitaet(zustand: str | None) -> str | None:
    if zustand is None:
        return None
    z = str(zustand).strip().lower()
    if z in ("sommer", "summer", "on", "true"):
        return SOMMER
    if z in ("winter", "off", "false"):
        return WINTER
    return None


def bestimme_jahreszeit(
    modus: str = "automatisch",
    tageslaenge_h: float | None = None,
    temperatur_7_tage: float | None = None,
    entitaet_zustand: str | None = None,
    sommer_ab_h: float = 14.5,
    winter_bis_h: float = 9.5,
    temperatur_schwelle: float = 15.0,
) -> Jahreszeit:
    """Ermittelt die Jahreszeit nach Einstellung (siehe Modulbeschreibung)."""
    if modus == SOMMER:
        return Jahreszeit(SOMMER, tr("fest eingestellt: Sommer"))
    if modus == WINTER:
        return Jahreszeit(WINTER, tr("fest eingestellt: Winter"))
    if modus == "entitaet":
        wert = _aus_entitaet(entitaet_zustand)
        if wert is not None:
            return Jahreszeit(wert, tr("laut Entität: {wert}", wert=wert))
        # Entitaet unbrauchbar -> automatisch weiterrechnen, aber als Fallback kenntlich machen
        automatisch = bestimme_jahreszeit(
            "automatisch", tageslaenge_h, temperatur_7_tage, None, sommer_ab_h, winter_bis_h,
            temperatur_schwelle,
        )
        return Jahreszeit(
            automatisch.wert, tr("Entität nicht lesbar, automatisch: {grund}", grund=automatisch.grund), True
        )

    if tageslaenge_h is None:
        return Jahreszeit(WINTER, tr("Tageslänge nicht berechenbar, Annahme Winter"), True)
    if tageslaenge_h >= sommer_ab_h:
        return Jahreszeit(SOMMER, tr("Tageslänge {tageslaenge_h} h ≥ {sommer_ab_h} h", tageslaenge_h=f"{tageslaenge_h:.1f}", sommer_ab_h=sommer_ab_h))
    if tageslaenge_h <= winter_bis_h:
        return Jahreszeit(WINTER, tr("Tageslänge {tageslaenge_h} h ≤ {winter_bis_h} h", tageslaenge_h=f"{tageslaenge_h:.1f}", winter_bis_h=winter_bis_h))
    if temperatur_7_tage is None:
        return Jahreszeit(
            WINTER, tr("Übergangszeit, Temperatur fehlt, Annahme Winter (Tageslänge {tageslaenge_h} h)", tageslaenge_h=f"{tageslaenge_h:.1f}"), True
        )
    if temperatur_7_tage >= temperatur_schwelle:
        return Jahreszeit(
            SOMMER, tr("Übergangszeit: {temperatur_7_tage} °C ≥ {temperatur_schwelle} °C", temperatur_7_tage=f"{temperatur_7_tage:.1f}", temperatur_schwelle=temperatur_schwelle)
        )
    return Jahreszeit(WINTER, tr("Übergangszeit: {temperatur_7_tage} °C < {temperatur_schwelle} °C", temperatur_7_tage=f"{temperatur_7_tage:.1f}", temperatur_schwelle=temperatur_schwelle))
