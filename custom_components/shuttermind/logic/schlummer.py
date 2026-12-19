"""Schlummermodus: fährt zu einem Zeitpunkt zu und bleibt zu, bis jemand ihn aufhebt.

Begriffe
- **Auslöser**: ein Zufahr-Zeitpunkt der aktuellen Jahreszeit (z. B. Sommer morgens, Winter abends).
- **Gültigkeit**: ein Auslöser gilt ab seinem Zeitpunkt, bis das nächste Gültig-bis-Ereignis
  (Standard: Goldene Stunde Ende am Morgen) eintritt. So wird nach einem Neustart am Tag
  nicht rückwirkend zugefahren.
- **Latch**: wird gesetzt, sobald der Schlummermodus tatsächlich Gewinner ist und ein gültiger,
  nicht verbrauchter Auslöser vorliegt. Der Latch gilt danach unabhängig von Tageszeit und
  Jahreszeit, bis er aufgehoben wird (Schalter aus, Reset, Handbedienung, automatisches Ende).
- **Verbraucht**: nach einer Aufhebung durch Handbedienung oder automatisches Ende kann der
  Auslöser, der den Latch gesetzt hatte, ihn nicht sofort wieder setzen – erst der nächste.
- **Neubewertung**: wird der Schlummermodus wieder Gewinner (z. B. weil ein höherer Modus endet),
  hält der Latch nur, wenn sein Auslöser noch gültig ist.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .modell import MODUS_PRUEFER, Zeitpunkt, _ist_prozent
from .sonne import EREIGNISSE
from .sprache import tr
from .zeitpunkt import loese_zeitpunkt

_NAMEN = {e.schluessel: e.name for e in EREIGNISSE}
JAHRESZEIT_MODI = ("automatisch", "sommer", "winter", "entitaet")
SUCHTAGE = (-2, -1, 0, 1, 2)
PROTOKOLL_LAENGE = 30
GUELTIG_BIS_STANDARD = "goldenHourDawnEnd"  # Goldene Stunde Ende (Morgen)


@dataclass
class SchlummerPlan:
    """Zufahr-Zeitpunkte und Position einer Jahreszeit."""

    aktiv: bool = True
    zeitpunkte: list[Zeitpunkt] = field(default_factory=list)
    position: int = 0
    lamellen: int | None = None  # nur Jalousie

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> SchlummerPlan:
        return cls(
            aktiv=bool(d.get("aktiv", True)),
            zeitpunkte=[Zeitpunkt.aus_dict(z) for z in d.get("zeitpunkte", []) or []],
            position=d.get("position", 0),
            lamellen=d.get("lamellen"),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {"aktiv": self.aktiv, "zeitpunkte": [z.zu_dict() for z in self.zeitpunkte], "position": self.position,
                "lamellen": self.lamellen}


def _plan_sommer() -> SchlummerPlan:
    return SchlummerPlan(zeitpunkte=[Zeitpunkt(art="sonne", wert="blueHourDawnStart")])


def _plan_winter() -> SchlummerPlan:
    return SchlummerPlan(zeitpunkte=[Zeitpunkt(art="sonne", wert="blueHourDuskStart")])


@dataclass
class SchlummerEinstellungen:
    jahreszeit_modus: str = "automatisch"
    jahreszeit_entitaet: str | None = None
    sommer: SchlummerPlan = field(default_factory=_plan_sommer)
    winter: SchlummerPlan = field(default_factory=_plan_winter)
    # An: Der Sommer-Plan ist eine Kopie des Winter-Plans (wird beim Laden aus den Winter-Daten gebildet).
    sommer_wie_winter: bool = False
    gueltig_bis: str = GUELTIG_BIS_STANDARD  # Ereignis, bei dem ein Auslöser verfällt
    ende: Zeitpunkt | None = None  # optionales automatisches Ende des Latch
    aufheben_bei_manuell: bool = True

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> SchlummerEinstellungen:
        plaene = d.get("plaene", {})
        if not isinstance(plaene, dict):
            raise TypeError(tr("plaene muss ein Objekt sein"))
        ende = d.get("ende")
        wie_winter = d.get("sommer_wie_winter") is True
        if wie_winter:
            plaene = {**plaene, "sommer": plaene.get("winter") or _plan_winter().zu_dict()}
        return cls(
            jahreszeit_modus=d.get("jahreszeit_modus", "automatisch"),
            jahreszeit_entitaet=d.get("jahreszeit_entitaet"),
            sommer_wie_winter=wie_winter,
            sommer=SchlummerPlan.aus_dict(plaene["sommer"]) if "sommer" in plaene else _plan_sommer(),
            winter=SchlummerPlan.aus_dict(plaene["winter"]) if "winter" in plaene else _plan_winter(),
            gueltig_bis=d.get("gueltig_bis", GUELTIG_BIS_STANDARD),
            ende=Zeitpunkt.aus_dict(ende) if ende else None,
            aufheben_bei_manuell=bool(d.get("aufheben_bei_manuell", True)),
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "jahreszeit_modus": self.jahreszeit_modus,
            "jahreszeit_entitaet": self.jahreszeit_entitaet,
            "sommer_wie_winter": self.sommer_wie_winter,
            "plaene": {"sommer": self.sommer.zu_dict(), "winter": self.winter.zu_dict()},
            "gueltig_bis": self.gueltig_bis,
            "ende": self.ende.zu_dict() if self.ende else None,
            "aufheben_bei_manuell": self.aufheben_bei_manuell,
        }

    def plan(self, jahreszeit: str) -> SchlummerPlan:
        return self.sommer if jahreszeit == "sommer" else self.winter

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if self.jahreszeit_modus not in JAHRESZEIT_MODI:
            f.append(tr("Jahreszeit: unbekannter Modus"))
        if self.jahreszeit_modus == "entitaet" and not self.jahreszeit_entitaet:
            f.append(tr("Jahreszeit: Entität fehlt"))
        for name, plan in ((tr("Sommer"), self.sommer), (tr("Winter"), self.winter)):
            if plan.lamellen is not None and not _ist_prozent(plan.lamellen):
                f.append(tr("Schlummermodus: Lamellen müssen zwischen 0 und 100 liegen"))
            if not (_ist_prozent(plan.position) or (plan.position is None and not plan.aktiv)):
                f.append(tr("{name}: Position muss zwischen 0 und 100 liegen", name=name))
            if plan.aktiv and not plan.zeitpunkte:
                f.append(tr("{name}: mindestens ein Zufahr-Zeitpunkt nötig (oder den Plan ausschalten)", name=name))
            for i, z in enumerate(plan.zeitpunkte, start=1):
                f += z.pruefe(tr("{name}, Zeitpunkt {i}", name=name, i=i))
        if self.gueltig_bis not in _NAMEN:
            f.append(tr("Gültig bis: unbekanntes Sonnenereignis „{gueltig_bis}“", gueltig_bis=self.gueltig_bis))
        if self.ende is not None:
            f += self.ende.pruefe(tr("Automatisches Ende"))
        return f


def ereignis_name(schluessel: str) -> str:
    return _NAMEN.get(schluessel, schluessel)


# --- Zeitpunkte bestimmen ---------------------------------------------------------------------


def _zeiten(
    zeitpunkte: list[Zeitpunkt],
    jetzt: datetime,
    ereignisse_fuer: Callable[[date], dict[str, datetime | None]],
    zeitzone: tzinfo,
    schluessel: str,
) -> list[datetime]:
    heute = jetzt.astimezone(zeitzone).date()
    zeiten: list[datetime] = []
    for versatz in SUCHTAGE:
        tag = heute + timedelta(days=versatz)
        ereignisse = ereignisse_fuer(tag)
        for i, z in enumerate(zeitpunkte):
            t = loese_zeitpunkt(z, tag, ereignisse, zeitzone, f"{schluessel}|{i}")
            if t is not None:
                zeiten.append(t)
    return sorted(set(zeiten))


def letzter_ausloeser(plan: SchlummerPlan, jetzt, ereignisse_fuer, zeitzone, schluessel: str = "") -> datetime | None:
    """Jüngster Auslöser, der bereits eingetreten ist (``<= jetzt``)."""
    if not plan.aktiv:
        return None
    vergangen = [t for t in _zeiten(plan.zeitpunkte, jetzt, ereignisse_fuer, zeitzone, schluessel) if t <= jetzt]
    return vergangen[-1] if vergangen else None


def naechster_ausloeser(plan: SchlummerPlan, jetzt, ereignisse_fuer, zeitzone, schluessel: str = "") -> datetime | None:
    if not plan.aktiv:
        return None
    kommend = [t for t in _zeiten(plan.zeitpunkte, jetzt, ereignisse_fuer, zeitzone, schluessel) if t > jetzt]
    return kommend[0] if kommend else None


def gueltig_bis(
    ausloeser: datetime, ereignis: str, ereignisse_fuer, zeitzone: tzinfo
) -> datetime:
    """Zeitpunkt, an dem ein Auslöser verfällt: das nächste ``ereignis`` nach dem Auslöser."""
    start = ausloeser.astimezone(zeitzone).date()
    for versatz in range(4):
        t = ereignisse_fuer(start + timedelta(days=versatz)).get(ereignis)
        if t is not None and t > ausloeser:
            return t
    return ausloeser + timedelta(hours=12)  # Notnagel, wenn das Ereignis nicht existiert


def ausloeser_gueltig(
    ausloeser: datetime | None,
    jetzt: datetime,
    einst: SchlummerEinstellungen,
    ereignisse_fuer,
    zeitzone: tzinfo,
    verbraucht_ab: datetime | None = None,
) -> bool:
    """Gilt der Auslöser jetzt noch (eingetreten, nicht verfallen, nicht verbraucht)?"""
    if ausloeser is None or ausloeser > jetzt:
        return False
    if verbraucht_ab is not None and ausloeser <= verbraucht_ab:
        return False
    return jetzt < gueltig_bis(ausloeser, einst.gueltig_bis, ereignisse_fuer, zeitzone)


def ende_zeitpunkt(
    einst: SchlummerEinstellungen, nach: datetime, ereignisse_fuer, zeitzone: tzinfo, schluessel: str = ""
) -> datetime | None:
    """Erster automatischer Ende-Zeitpunkt nach ``nach`` (``None``, wenn kein Ende eingestellt ist)."""
    if einst.ende is None:
        return None
    kommend = [t for t in _zeiten([einst.ende], nach, ereignisse_fuer, zeitzone, schluessel) if t > nach]
    return kommend[0] if kommend else None


# --- Latch-Zustand und Protokoll ----------------------------------------------------------------


@dataclass
class Latch:
    gesetzt_um: datetime
    ausloeser: datetime
    position: int

    def zu_dict(self) -> dict[str, Any]:
        return {"gesetzt_um": self.gesetzt_um.isoformat(), "ausloeser": self.ausloeser.isoformat(), "position": self.position}

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> Latch | None:
        if not d:
            return None
        return cls(
            datetime.fromisoformat(d["gesetzt_um"]), datetime.fromisoformat(d["ausloeser"]), int(d["position"])
        )


@dataclass
class SchlummerZustand:
    """Gemerkter Zustand eines Schlummermodus (kommt in den HA-Store)."""

    latch: Latch | None = None
    verbraucht_ab: datetime | None = None
    war_gewinner: bool = False
    protokoll: list[dict[str, str]] = field(default_factory=list)

    def logge(self, jetzt: datetime, ereignis: str, grund: str) -> None:
        self.protokoll.append({"zeit": jetzt.isoformat(), "ereignis": ereignis, "grund": grund})
        del self.protokoll[:-PROTOKOLL_LAENGE]

    def zu_dict(self) -> dict[str, Any]:
        return {
            "latch": self.latch.zu_dict() if self.latch else None,
            "verbraucht_ab": self.verbraucht_ab.isoformat() if self.verbraucht_ab else None,
            "war_gewinner": self.war_gewinner,
            "protokoll": list(self.protokoll),
        }

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> SchlummerZustand:
        d = d or {}
        return cls(
            latch=Latch.aus_dict(d.get("latch")),
            verbraucht_ab=datetime.fromisoformat(d["verbraucht_ab"]) if d.get("verbraucht_ab") else None,
            war_gewinner=bool(d.get("war_gewinner", False)),
            protokoll=[dict(p) for p in d.get("protokoll", [])],
        )

    # --- Zustandsaenderungen (jede wird protokolliert) -------------------------------------

    def setze(self, jetzt: datetime, ausloeser: datetime, position: int, grund: str | None = None) -> None:
        self.latch = Latch(jetzt, ausloeser, position)
        self.logge(jetzt, "gesetzt", tr("Auslöser erreicht") if grund is None else grund)

    def hebe_auf(self, jetzt: datetime, grund: str, verbrauchen: bool = False) -> bool:
        """Hebt den Latch auf. ``verbrauchen``: sein Auslöser darf ihn nicht sofort neu setzen."""
        if self.latch is None:
            return False
        if verbrauchen:
            self.verbraucht_ab = self.latch.ausloeser
        self.latch = None
        self.logge(jetzt, "aufgehoben", grund)
        return True

    def vergiss_alles(self, jetzt: datetime, grund: str) -> None:
        hatte = self.latch is not None
        self.latch = None
        self.verbraucht_ab = None
        self.war_gewinner = False
        if hatte:
            self.logge(jetzt, "aufgehoben", grund)


MODUS_PRUEFER["schlummer"] = lambda einstellungen: SchlummerEinstellungen.aus_dict(einstellungen).pruefe()
