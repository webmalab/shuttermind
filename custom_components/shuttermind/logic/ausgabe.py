"""Ausgabe: aus dem Ziel des Arbiters wird (oder wird nicht) ein Fahrbefehl.

- Mindest-Positionsaenderung und Mindest-Abstand zwischen Fahrbefehlen schonen den Motor.
  Endpositionen (0/100) werden immer angefahren; Alarm ist von beiden Regeln ausgenommen.
- Gleiches Ziel wird nicht erneut gesendet (wichtig bei Rollllaeden ohne Rueckmeldung).
- 100 -> Dienst "open", 0 -> "close", sonst "set_position"; Rollllaeden ohne Positionsfaehigkeit
  bekommen nur open/close (Schwelle einstellbar).
- ``invertiert`` dreht 0/100 fuer Rollllaeden mit vertauschter Richtung.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .sprache import tr


@dataclass(frozen=True)
class Fahrbefehl:
    dienst: str  # "set_position" | "open" | "close"
    position: int | None  # nur bei set_position
    ziel: int  # Zielposition im Rollladen-Sinn (nach Inversion)


@dataclass(frozen=True)
class Fahrplan:
    befehl: Fahrbefehl | None
    grund: str
    wiederholen_um: datetime | None = None  # Zeitpunkt, zu dem erneut geprueft werden soll


def antriebs_ziel(ziel: int, invertiert: bool = False, hat_position: bool = True, schwelle_oeffnen: int = 50) -> int:
    """Zielposition im Sinn des Antriebs (invertiert gedreht; ohne Positionsfahrt nur ganz auf oder zu)."""
    wert = 100 - ziel if invertiert else ziel
    if not hat_position:
        return 100 if wert >= schwelle_oeffnen else 0
    return int(wert)


def plane_fahrbefehl(
    ziel: int | None,
    jetzt: datetime,
    aktuell: int | None = None,
    letztes_ziel: int | None = None,
    letzter_befehl: datetime | None = None,
    mindest_aenderung: int = 2,
    mindest_abstand_s: float = 5,
    hat_position: bool = True,
    invertiert: bool = False,
    schwelle_oeffnen: int = 50,
    ausnahme: bool = False,
) -> Fahrplan:
    """Entscheidet, ob und wie gefahren wird. ``ausnahme`` = Alarm (keine Drosselung)."""
    if ziel is None:
        return Fahrplan(None, tr("kein Fahrwunsch"))

    cover_ziel = antriebs_ziel(ziel, invertiert, hat_position, schwelle_oeffnen)

    if not ausnahme and letztes_ziel is not None and letztes_ziel == cover_ziel:
        return Fahrplan(None, tr("Ziel unverändert"))

    if aktuell is not None:
        diff = abs(aktuell - cover_ziel)
        if diff == 0:
            return Fahrplan(None, tr("Position bereits erreicht"))
        if not ausnahme and diff < mindest_aenderung and cover_ziel not in (0, 100):
            return Fahrplan(None, tr("Änderung unter {mindest_aenderung} %", mindest_aenderung=mindest_aenderung))

    if not ausnahme and letzter_befehl is not None:
        frei = letzter_befehl + timedelta(seconds=mindest_abstand_s)
        if jetzt < frei:
            return Fahrplan(None, tr("Mindestabstand zwischen Fahrbefehlen"), wiederholen_um=frei)

    if cover_ziel == 100:
        befehl = Fahrbefehl("open", None, 100)
    elif cover_ziel == 0:
        befehl = Fahrbefehl("close", None, 0)
    else:
        befehl = Fahrbefehl("set_position", int(cover_ziel), int(cover_ziel))
    return Fahrplan(befehl, tr("Fahrbefehl"))
