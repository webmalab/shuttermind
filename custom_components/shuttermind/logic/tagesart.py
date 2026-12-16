"""Tagesart: Werktag oder freier Tag (Wochenende / gesetzlicher Feiertag).

Feiertage kommen aus der Bibliothek ``holidays`` (Land + optional Bundesland).
Eine optionale Ueberstimmung (z. B. Arbeitstag-Sensor fuer Urlaub/Schule) hat Vorrang.
"""
from __future__ import annotations

import logging
from datetime import date
from functools import lru_cache

_LOGGER = logging.getLogger(__name__)

WERKTAG = "werktag"
FREI = "frei"


@lru_cache(maxsize=16)
def _feiertage(land: str, bundesland: str | None, jahr: int):
    try:
        import holidays
    except ImportError:
        # Ohne die Bibliothek zaehlen nur Wochenenden als frei – der Zeit-Modus laeuft weiter
        _LOGGER.warning(
            "Die Bibliothek „holidays“ fehlt: gesetzliche Feiertage werden nicht erkannt (nur Wochenenden). "
            "Home Assistant installiert sie normalerweise beim Start der Integration automatisch."
        )
        return {}

    try:
        return holidays.country_holidays(land, subdiv=bundesland or None, years=jahr)
    except (NotImplementedError, KeyError, ValueError):
        # Unbekanntes Land/Bundesland: nur Wochenende zaehlt (kein Absturz)
        return {}


def feiertag_name(tag: date, land: str = "DE", bundesland: str | None = None) -> str | None:
    """Name des gesetzlichen Feiertags oder ``None``."""
    return _feiertage(land, bundesland, tag.year).get(tag)


def tagesart(
    tag: date,
    land: str = "DE",
    bundesland: str | None = None,
    ueberstimmung: bool | None = None,
) -> str:
    """``werktag`` oder ``frei``.

    ``ueberstimmung``: True = Werktag erzwingen, False = freier Tag erzwingen, None = berechnen.
    """
    if ueberstimmung is not None:
        return WERKTAG if ueberstimmung else FREI
    if tag.weekday() >= 5:
        return FREI
    return FREI if feiertag_name(tag, land, bundesland) else WERKTAG
