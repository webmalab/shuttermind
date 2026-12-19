"""Fensterzustand: Kontaktwerte -> Zustand der Regelliste, mit Wartezeit gegen Doppelmeldungen.

Regeln:
- Pro Rollladen beliebig viele Kontakte (Fensterkontakt, Tuergriff, mehrere Fluegel).
- Die Fensterzustaende sind eine geordnete Liste; der erste zutreffende Zustand gewinnt.
  Trifft keiner zu, gilt der implizite Zustand ``geschlossen``.
- Ein Kontakt, der ``unavailable``/``unknown`` meldet, behaelt seinen letzten bekannten Wert.
- Wartezeit gegen Doppelmeldungen getrennt: Wechsel in einen offenen Zustand erst nach ``offen_s``,
  Wechsel nach ``geschlossen`` erst nach ``zu_s``. Der allererste Zustand gilt sofort.

Reines Python, keine Home-Assistant-Importe; die Zeit wird von aussen uebergeben.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .modell import GEOEFFNET, GESCHLOSSEN, Fensterzustand, Kontakt

_OFFEN = {"on", "open", "offen", "opening", "true", "1", "detected"}
_ZU = {"off", "closed", "closing", "zu", "geschlossen", "false", "0", "clear"}
_GEKIPPT = {"tilted", "tilt", "gekippt", "kipp", "kippstellung"}


def normalisiere(kontakt_typ: str, ha_zustand: str | None) -> str | None:
    """Uebersetzt den HA-Zustand in zu/offen/gekippt; ``None`` = nicht verfuegbar/unbekannt."""
    if ha_zustand is None:
        return None
    z = str(ha_zustand).strip().lower()
    if z in ("unavailable", "unknown", "", "none"):
        return None
    if z in _GEKIPPT and kontakt_typ == "griff":
        return "gekippt"
    if z in _OFFEN:
        return "offen"
    if z in _ZU:
        return "zu"
    return None


def bestimme_zustand(
    zustaende: list[Fensterzustand],
    werte: dict[str, str],
) -> str:
    """Erster zutreffender Zustand der geordneten Liste, sonst ``geschlossen``.

    ``werte``: Kontakt-ID -> zu/offen/gekippt (fehlende Kontakte gelten als nicht zutreffend).
    Sind gar keine Fensterzustaende angelegt, gilt ``geoeffnet``, sobald irgendein Kontakt
    offen oder gekippt meldet.
    """
    if not zustaende:
        return GEOEFFNET if any(w in ("offen", "gekippt") for w in werte.values()) else GESCHLOSSEN
    for zustand in zustaende:
        treffer = [werte.get(b.kontakt_id) == b.ist for b in zustand.bedingungen]
        if not treffer:
            continue
        if (zustand.verknuepfung == "oder" and any(treffer)) or (
            zustand.verknuepfung != "oder" and all(treffer)
        ):
            return zustand.id
    return GESCHLOSSEN


@dataclass
class FensterTracker:
    """Haelt letzte Kontaktwerte und den entprellten Fensterzustand."""

    kontakte: list[Kontakt]
    zustaende: list[Fensterzustand]
    offen_s: float = 0
    zu_s: float = 0
    werte: dict[str, str] = field(default_factory=dict)  # letzter bekannter Wert je Kontakt
    zustand: str | None = None  # wirksamer (entprellter) Zustand
    kandidat: str | None = None
    kandidat_seit: datetime | None = None

    def aktualisiere(self, jetzt: datetime, ha_zustaende: dict[str, str | None]) -> str:
        """Neue Rohzustaende je Kontakt-ID einlesen und den wirksamen Zustand liefern."""
        typen = {k.id: k.typ for k in self.kontakte}
        for kontakt_id, roh in ha_zustaende.items():
            wert = normalisiere(typen.get(kontakt_id, "kontakt"), roh)
            if wert is not None:  # unavailable: letzten Wert behalten
                self.werte[kontakt_id] = wert
        return self.pruefe_zeit(jetzt)

    def pruefe_zeit(self, jetzt: datetime) -> str:
        """Wartezeit gegen Doppelmeldungen weiterlaufen lassen (auch ohne neue Kontaktwerte aufrufbar)."""
        roh = bestimme_zustand(self.zustaende, self.werte)
        if self.zustand is None:  # allererster Wert gilt sofort
            self.zustand = roh
            self.kandidat = self.kandidat_seit = None
            return self.zustand
        if roh == self.zustand:
            self.kandidat = self.kandidat_seit = None
            return self.zustand
        if roh != self.kandidat:
            self.kandidat, self.kandidat_seit = roh, jetzt
        verzoegerung = self.zu_s if roh == GESCHLOSSEN else self.offen_s
        if self.kandidat_seit is not None and jetzt - self.kandidat_seit >= timedelta(seconds=verzoegerung):
            self.zustand = roh
            self.kandidat = self.kandidat_seit = None
        return self.zustand

    def naechster_wechsel(self) -> datetime | None:
        """Zeitpunkt, zu dem ein wartender Zustandswechsel wirksam wird (fuer einen Timer)."""
        if self.kandidat is None or self.kandidat_seit is None:
            return None
        verzoegerung = self.zu_s if self.kandidat == GESCHLOSSEN else self.offen_s
        return self.kandidat_seit + timedelta(seconds=verzoegerung)

    # --- Speichern fuer den HA-Store (ueberlebt Neustart) ---

    def zu_dict(self) -> dict[str, Any]:
        return {
            "werte": dict(self.werte),
            "zustand": self.zustand,
            "kandidat": self.kandidat,
            "kandidat_seit": self.kandidat_seit.isoformat() if self.kandidat_seit else None,
        }

    def lade(self, d: dict[str, Any]) -> None:
        self.werte = dict(d.get("werte", {}))
        self.zustand = d.get("zustand")
        self.kandidat = d.get("kandidat")
        seit = d.get("kandidat_seit")
        self.kandidat_seit = datetime.fromisoformat(seit) if seit else None
