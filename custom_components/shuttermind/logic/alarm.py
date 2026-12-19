"""Alarm-Eingänge: ein Zustand einer Entität (Rauchmelder, Sturm, Einbruch …) fährt Rollläden auf eine feste Position.

Die Eingänge stehen in den Einstellungen für alle Rollläden (``alarme``, Reihenfolge = Vorrang: der oberste
aktive Alarm gilt). Jeder Eingang betrifft alle oder bestimmte Rollläden und legt fest, ob er die Grenzen eines
Grenze/Sperre („Darf nicht unter X % zufahren“ / „Darf nicht über X % auffahren“) und die Fenster-Einstellung
(Reiter „Fenster“: Feste Position oder Mindestposition bei offenem Fenster) überstimmt. Alle Modi und die
Handbedienung überstimmt ein Alarm immer.
Ausnahme Markise: Sie fährt bei jedem Alarm, der für sie gilt, ein (0 %), solange eine andere Position nicht
eigens bestätigt ist; ein wirkender Wetterschutz geht auch dann vor.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from .sprache import tr

_ENTITAET = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
UNGUELTIG = ("unavailable", "unknown", "", None)


@dataclass
class AlarmEingang:
    id: str
    name: str = ""
    entity_id: str = ""
    zustand: str = "on"  # der Alarm gilt, solange die Entität in diesem Zustand ist
    position: int = 100  # 0 = ganz zu, 100 = ganz auf
    rollladen: list[str] = field(default_factory=list)  # Rollladen-IDs; leer = alle
    ueberstimmt_min: bool = False  # überstimmt „Darf nicht unter X % zufahren“ der Grenze/Sperre
    ueberstimmt_max: bool = False  # überstimmt „Darf nicht über X % auffahren“ der Grenze/Sperre
    ueberstimmt_fenster: bool = True  # überstimmt die Fenster-Einstellung (offenes Fenster ändert den Alarm nicht)
    markise_bestaetigt: int | None = None  # bestätigt: Markisen fahren auf diese Position statt einzufahren
    lamellen: int | None = None  # für Jalousien; None = Einstellung des Geräts

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> AlarmEingang:
        return cls(
            id=str(d.get("id") or ""),
            name=str(d.get("name") or ""),
            entity_id=str(d.get("entity_id") or ""),
            zustand=str(d.get("zustand") if d.get("zustand") not in (None, "") else "on"),
            position=d.get("position", 100),
            rollladen=[str(r) for r in (d.get("rollladen") or [])],
            ueberstimmt_min=bool(d.get("ueberstimmt_min", False)),
            ueberstimmt_max=bool(d.get("ueberstimmt_max", False)),
            ueberstimmt_fenster=bool(d.get("ueberstimmt_fenster", True)),
            markise_bestaetigt=d.get("markise_bestaetigt"),
            lamellen=d.get("lamellen"),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "entity_id": self.entity_id, "zustand": self.zustand,
            "position": self.position, "rollladen": list(self.rollladen),
            "ueberstimmt_min": self.ueberstimmt_min, "ueberstimmt_max": self.ueberstimmt_max,
            "ueberstimmt_fenster": self.ueberstimmt_fenster,
            **({} if self.markise_bestaetigt is None else {"markise_bestaetigt": self.markise_bestaetigt}),
            **({} if self.lamellen is None else {"lamellen": self.lamellen}),
        }

    def betrifft(self, rollladen_id: str) -> bool:
        """Ohne Auswahl gilt ein Alarm für alle Rollläden und Markisen."""
        return not self.rollladen or rollladen_id in self.rollladen

    @property
    def anzeigename(self) -> str:
        return self.name or self.entity_id or self.id


def pruefe_alarme(daten: Any) -> list[str]:
    """Fehlertexte (Deutsch) für die Liste der Alarm-Eingänge aus den Zentrale-Einstellungen."""
    if daten in (None, ""):
        return []
    if not isinstance(daten, list):
        return [tr("Alarm-Eingänge: ungültige Angaben")]
    fehler: list[str] = []
    ids: set[str] = set()
    for nr, roh in enumerate(daten, start=1):
        if not isinstance(roh, dict):
            fehler.append(tr("Alarm {nr}: ungültige Angaben", nr=nr))
            continue
        a = AlarmEingang.aus_dict(roh)
        wer = f"Alarm {nr}" + (tr(" („{name}“)", name=a.name) if a.name else "")
        if not a.id:
            fehler.append(tr("{wer}: Kennung fehlt", wer=wer))
        elif a.id in ids:
            fehler.append(tr("{wer}: Kennung „{id}“ ist doppelt", wer=wer, id=a.id))
        ids.add(a.id)
        if not _ENTITAET.fullmatch(a.entity_id):
            fehler.append(tr("{wer}: Entität fehlt oder ist ungültig", wer=wer))
        if isinstance(a.position, bool) or not isinstance(a.position, (int, float)) or not 0 <= a.position <= 100:
            fehler.append(tr("{wer}: Position muss zwischen 0 und 100 liegen", wer=wer))
        if a.lamellen is not None and (isinstance(a.lamellen, bool) or not isinstance(a.lamellen, (int, float)) or not 0 <= a.lamellen <= 100):
            fehler.append(tr("{wer}: Lamellen müssen zwischen 0 und 100 liegen", wer=wer))
        if len(a.zustand) > 100:
            fehler.append(tr("{wer}: Zustand ist zu lang", wer=wer))
    return fehler


def aktiver_alarm(
    alarme: list[AlarmEingang], rollladen_id: str, zustand_von: Callable[[str], str | None], markise: bool = False
) -> AlarmEingang | None:
    """Der oberste Alarm der Liste, der diesen Rollladen betrifft und gerade gilt (nicht verfügbare Entitäten zählen nicht).

    Eine Markise fährt bei jedem Alarm ein, und keine Grenze hält sie auf – außer für genau diese Position ist
    bestätigt, dass sie dorthin fahren soll (``markise_bestaetigt``), z. B. bei einem Hitzealarm.
    """
    for a in alarme:
        if not a.betrifft(rollladen_id):
            continue
        z = zustand_von(a.entity_id)
        if z in UNGUELTIG:
            continue
        if str(z).lower() == a.zustand.strip().lower():
            if markise and (a.position == 0 or a.markise_bestaetigt != a.position):
                return replace(a, position=0, ueberstimmt_min=True, ueberstimmt_max=True, ueberstimmt_fenster=True)
            return a
    return None
