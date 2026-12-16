"""Benachrichtigungen: welche Anlässe, Ruhezeit, Drosselung und Sammelnachrichten.

Reines Python, keine Home-Assistant-Importe. Die HA-Seite (``benachrichtigung.py``) sammelt Meldungen kurz,
fragt hier, was davon raus darf, und schickt den fertigen Text an die gewählten ``notify``-Dienste.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any

from .sprache import tr

# Anlass -> Anzeigename (Reihenfolge = Anzeige im Panel)
ANLAESSE = {
    "fahrt": "Fahrt fehlgeschlagen",
    "wetter": "Wetterschutz ausgelöst oder freigegeben",
    "alarm": "Alarm beginnt oder endet",
    "motorschutz": "Motorschutz hält eine Fahrt zurück",
    "ausfall": "Sensor oder Entität ausgefallen",
    "plausibel": "Neuer Hinweis zu den Einstellungen",
}
STANDARD_ANLAESSE = [a for a in ANLAESSE if a != "motorschutz"]
# kommt auch in der Ruhezeit sofort
OHNE_RUHEZEIT = ("alarm",)
TITEL = {
    "fahrt": "Fahrt fehlgeschlagen",
    "wetter": "Wetterschutz",
    "alarm": "Alarm",
    "motorschutz": "Motorschutz",
    "ausfall": "Ausgefallen",
    "plausibel": "Hinweis zu den Einstellungen",
}
STANDARD_RUHE_VON = "22:00"
STANDARD_RUHE_BIS = "07:00"
STANDARD_ABSTAND_MIN = 60
STANDARD_AUSFALL_MIN = 15


def _uhrzeit(text: Any) -> time | None:
    try:
        stunde, minute = str(text).split(":")
        return time(int(stunde), int(minute))
    except (TypeError, ValueError):
        return None


def _zahl(wert: Any, standard: float, unten: float, oben: float) -> float:
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return standard
    return zahl if unten <= zahl <= oben else standard


@dataclass
class Einstellungen:
    dienste: list[str] = field(default_factory=list)
    anlaesse: list[str] = field(default_factory=lambda: list(STANDARD_ANLAESSE))
    ruhe_von: time | None = None
    ruhe_bis: time | None = None
    abstand_min: float = STANDARD_ABSTAND_MIN
    ausfall_min: float = STANDARD_AUSFALL_MIN

    @classmethod
    def aus_optionen(cls, optionen: dict[str, Any]) -> Einstellungen:
        dienste = optionen.get("benachrichtigung_dienste") or []
        anlaesse = optionen.get("benachrichtigung_anlaesse")
        von = optionen.get("benachrichtigung_ruhe_von", STANDARD_RUHE_VON)
        bis = optionen.get("benachrichtigung_ruhe_bis", STANDARD_RUHE_BIS)
        return cls(
            dienste=[str(d) for d in dienste if d] if isinstance(dienste, list) else [],
            anlaesse=[a for a in anlaesse if a in ANLAESSE] if isinstance(anlaesse, list) else list(STANDARD_ANLAESSE),
            ruhe_von=_uhrzeit(von) if von else None,
            ruhe_bis=_uhrzeit(bis) if bis else None,
            abstand_min=_zahl(optionen.get("benachrichtigung_abstand_min"), STANDARD_ABSTAND_MIN, 0, 1440),
            ausfall_min=_zahl(optionen.get("benachrichtigung_ausfall_min"), STANDARD_AUSFALL_MIN, 1, 1440),
        )

    @property
    def aktiv(self) -> bool:
        return bool(self.dienste)

    def will(self, anlass: str) -> bool:
        return self.aktiv and anlass in self.anlaesse

    def in_ruhezeit(self, lokal: datetime) -> bool:
        """``lokal``: Ortszeit. Über Mitternacht (22–7 Uhr) wie am selben Tag (12–14 Uhr); von = bis: keine."""
        von, bis = self.ruhe_von, self.ruhe_bis
        if von is None or bis is None or von == bis:
            return False
        jetzt = lokal.time().replace(second=0, microsecond=0)
        return von <= jetzt < bis if von < bis else (jetzt >= von or jetzt < bis)

    def ruhezeit_ende(self, lokal: datetime) -> datetime | None:
        """Nächstes Ende der Ruhezeit ab ``lokal`` (oder ``None``, wenn gerade keine gilt)."""
        if not self.in_ruhezeit(lokal) or self.ruhe_bis is None:
            return None
        ende = lokal.replace(hour=self.ruhe_bis.hour, minute=self.ruhe_bis.minute, second=0, microsecond=0)
        return ende if ende > lokal else ende + timedelta(days=1)


def pruefe(optionen: dict[str, Any]) -> list[str]:
    """Fehler in den Einstellungen (für das Speichern der Zentrale)."""
    f: list[str] = []
    dienste = optionen.get("benachrichtigung_dienste")
    if dienste is not None and (not isinstance(dienste, list) or not all(isinstance(d, str) for d in dienste)):
        f.append(tr("Benachrichtigungen: Dienste müssen eine Liste sein"))
    anlaesse = optionen.get("benachrichtigung_anlaesse")
    if anlaesse is not None and (not isinstance(anlaesse, list) or any(a not in ANLAESSE for a in anlaesse)):
        f.append(tr("Benachrichtigungen: unbekannter Anlass"))
    for schluessel, name in (("benachrichtigung_ruhe_von", tr("Ruhezeit von")), ("benachrichtigung_ruhe_bis", tr("Ruhezeit bis"))):
        wert = optionen.get(schluessel)
        if wert and _uhrzeit(wert) is None:
            f.append(tr("Benachrichtigungen: {name} muss eine Uhrzeit (HH:MM) sein", name=name))
    if bool(optionen.get("benachrichtigung_ruhe_von")) != bool(optionen.get("benachrichtigung_ruhe_bis")):
        f.append(tr("Benachrichtigungen: Für die Ruhezeit „von“ und „bis“ angeben (oder beide leer lassen)"))
    for schluessel, name, unten, oben in (
        ("benachrichtigung_abstand_min", tr("Abstand"), 0, 1440),
        ("benachrichtigung_ausfall_min", tr("Ausfall melden nach"), 1, 1440),
    ):
        wert = optionen.get(schluessel)
        if wert is not None and wert != "" and _zahl(wert, -1, unten, oben) == -1:
            f.append(tr("Benachrichtigungen: {name} muss zwischen {unten} und {oben} Minuten liegen", name=name, unten=unten, oben=oben))
    return f


@dataclass
class Meldung:
    anlass: str
    rollladen: str  # Name des Rollladens (leer = allgemein)
    text: str


@dataclass
class Drossel:
    """Dieselbe Meldung (Anlass, Rollladen, Text) höchstens einmal je Abstand."""

    gesendet: dict[tuple[str, str, str], datetime] = field(default_factory=dict)

    def darf(self, m: Meldung, jetzt: datetime, abstand_min: float) -> bool:
        if abstand_min <= 0:
            return True
        schluessel = (m.anlass, m.rollladen, m.text)
        zuletzt = self.gesendet.get(schluessel)
        if zuletzt is not None and jetzt - zuletzt < timedelta(minutes=abstand_min):
            return False
        self.gesendet[schluessel] = jetzt
        # Altes vergessen, damit die Liste nicht wächst
        grenze = jetzt - timedelta(minutes=max(abstand_min, 1))
        for k in [k for k, t in self.gesendet.items() if t < grenze]:
            del self.gesendet[k]
        return True


def zusammenfassen(meldungen: list[Meldung], nach_ruhezeit: bool = False) -> tuple[str, str] | None:
    """(Titel, Text) einer Nachricht aus mehreren Meldungen.

    Gleiche Texte mehrerer Rollläden werden zu einer Zeile („Büro OG, Küche OG: Sturm …“).
    """
    if not meldungen:
        return None
    anlaesse = list(dict.fromkeys(m.anlass for m in meldungen))
    titel = "Shuttermind"
    if len(anlaesse) == 1:
        titel += f": {tr(TITEL.get(anlaesse[0], anlaesse[0]))}"
    zeilen: list[str] = []
    for anlass in anlaesse:
        je_text: dict[str, list[str]] = {}
        for m in meldungen:
            if m.anlass == anlass:
                namen = je_text.setdefault(m.text, [])
                if m.rollladen and m.rollladen not in namen:
                    namen.append(m.rollladen)
        for text, namen in je_text.items():
            zeile = f"{', '.join(namen)}: {text}" if namen else text
            zeilen.append(zeile if len(anlaesse) == 1 else f"{tr(TITEL.get(anlass, anlass))} – {zeile}")
    if nach_ruhezeit:
        zeilen.insert(0, tr("Während der Ruhezeit:"))
    return titel, "\n".join(zeilen)
