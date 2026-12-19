"""Grenze/Sperre: hält den Rollladen auf einer festen Position, begrenzt ihn auf einen Bereich oder sperrt Fahrten.

Drei Arten (entweder – oder):
- **Feste Position** (``art = "fest"``): der Rollladen fährt auf diese Position und hält sie
  (z. B. Mittagsschlaf). Sie zählt wie ein normaler Modus nach seiner Stelle in der
  Prioritätsliste; Mindest-/Höchstgrenzen anderer Grenzen/Sperren gelten zusätzlich.
- **Grenzen** (``art = "grenzen"``): Mindestposition (der Rollladen fährt nie weiter zu, z. B.
  Katzenschutz) und/oder Höchstposition (nie weiter auf). Die Grenzen gelten immer, egal wo der
  Grenze/Sperre in der Liste steht, und fahren nie von selbst.
- **Sperre** (``art = "sperre"``, z. B. Frost): solange sie gilt, geht kein automatischer Fahrbefehl in die
  gesperrte Richtung raus (``alle``, ``auf``, ``zu``). Handbedienung und Alarm bleiben frei; der Wetterschutz
  nur, wenn ``sperr_wetter`` gesetzt ist.

Die Grenze/Sperre wirkt, solange ihr Schalter an ist – und, wenn eine Bedingung eingestellt ist, nur
solange diese erfüllt ist (fällt die Entität aus, gilt die Bedingung als nicht erfüllt).

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .kondition import KonditionsGruppe
from .modell import MODUS_PRUEFER, _ist_prozent, _ist_zahl
from .sprache import tr

ARTEN = ("fest", "grenzen", "sperre")
RICHTUNGEN = {"alle": "jede Fahrt", "auf": "Auffahren", "zu": "Zufahren"}


@dataclass
class BegrenzerEinstellungen:
    art: str = "grenzen"
    min_position: int | None = None
    max_position: int | None = None
    fest_position: int | None = None
    fest_lamellen: int | None = None  # nur Jalousie, zur festen Position
    bedingung: KonditionsGruppe | None = None
    sperr_richtung: str = "alle"
    sperr_wetter: bool = False  # darf der Wetterschutz trotz Sperre fahren?
    ignorieren_s: float = 0  # Bedingung während der eigenen Fahrt und so lange danach einfrieren (0 = aus)
    min_vorrang: bool = False  # Mindestposition geht vor jeder Höchstposition (auch vor dem Alarm), z. B. Lüftungskanal

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> BegrenzerEinstellungen:
        art = d.get("art")
        if art is None:
            # ältere Einstellungen ohne Art: war eine feste Position gesetzt, bleibt es dabei
            art = "fest" if d.get("fest_position") is not None else "grenzen"
        return cls(
            art=art,
            min_position=d.get("min_position"),
            max_position=d.get("max_position"),
            fest_position=d.get("fest_position"),
            fest_lamellen=d.get("fest_lamellen"),
            bedingung=KonditionsGruppe.aus_dict(d.get("bedingung")),
            sperr_richtung=d.get("sperr_richtung") or "alle",
            sperr_wetter=d.get("sperr_wetter") is True,  # ein Text wie "false" erlaubt nichts
            ignorieren_s=d.get("ignorieren_s") or 0,
            min_vorrang=d.get("min_vorrang") is True,
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "art": self.art,
            "min_position": self.min_position,
            "max_position": self.max_position,
            "fest_position": self.fest_position,
            "fest_lamellen": self.fest_lamellen,
            "bedingung": self.bedingung.zu_dict() if self.bedingung else None,
            "sperr_richtung": self.sperr_richtung,
            "sperr_wetter": self.sperr_wetter,
            "ignorieren_s": self.ignorieren_s,
            "min_vorrang": self.min_vorrang,
        }

    # --- Was wirkt tatsächlich? (je nach Art nur die passenden Positionen) -----------------

    @property
    def wirk_fest(self) -> int | None:
        return self.fest_position if self.art == "fest" else None

    @property
    def wirk_min(self) -> int | None:
        return self.min_position if self.art == "grenzen" else None

    @property
    def wirk_vorrang_min(self) -> int | None:
        """Mindestposition, die vor Höchstpositionen und dem Alarm geht."""
        return self.wirk_min if self.min_vorrang else None

    @property
    def wirk_max(self) -> int | None:
        return self.max_position if self.art == "grenzen" else None

    @property
    def ist_sperre(self) -> bool:
        return self.art == "sperre"

    @property
    def hat_wirkung(self) -> bool:
        return self.ist_sperre or any(p is not None for p in (self.wirk_fest, self.wirk_min, self.wirk_max))

    def beschreibung(self) -> str:
        if self.ist_sperre:
            return tr("sperrt {richtung}", richtung=tr(RICHTUNGEN.get(self.sperr_richtung, RICHTUNGEN["alle"])))
        teile: list[str] = []
        if self.wirk_fest is not None:
            teile.append(tr("fährt auf {wirk_fest} % und hält sie", wirk_fest=self.wirk_fest))
        if self.wirk_min is not None:
            teile.append(tr("mindestens {wert} % offen", wert=self.wirk_min) + (tr(" (geht vor)") if self.min_vorrang else ""))
        if self.wirk_max is not None:
            teile.append(tr("höchstens {wirk_max} % offen", wirk_max=self.wirk_max))
        return ", ".join(teile)

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if self.art not in ARTEN:
            f.append(tr("Grenze/Sperre: Art muss „fest“, „grenzen“ oder „sperre“ sein"))
            return f
        if self.ist_sperre:
            if self.sperr_richtung not in RICHTUNGEN:
                f.append(tr("Sperre: Richtung muss „alle“, „auf“ oder „zu“ sein"))
        elif self.art == "fest":
            if self.fest_position is not None and not _ist_prozent(self.fest_position):
                f.append(tr("Feste Position muss zwischen 0 und 100 liegen"))
            if self.fest_lamellen is not None and not _ist_prozent(self.fest_lamellen):
                f.append(tr("Lamellen müssen zwischen 0 und 100 liegen"))
        else:
            for wert, name in ((self.min_position, tr("Mindestposition")), (self.max_position, tr("Höchstposition"))):
                if wert is not None and not _ist_prozent(wert):
                    f.append(tr("{name} muss zwischen 0 und 100 liegen", name=name))
            if (
                _ist_prozent(self.min_position) and _ist_prozent(self.max_position)
                and self.min_position > self.max_position
            ):
                f.append(tr("Die Mindestposition darf nicht über der Höchstposition liegen"))
        if not _ist_zahl(self.ignorieren_s, 0, 3600):
            f.append(tr("Ignorierzeit nach eigener Fahrt muss zwischen 0 und 3600 Sekunden liegen"))
        if self.bedingung is not None:
            f += self.bedingung.pruefe(tr("Bedingung"))
        return f


MODUS_PRUEFER["begrenzer"] = lambda einstellungen: BegrenzerEinstellungen.aus_dict(einstellungen).pruefe()
