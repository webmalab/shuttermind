"""Arbiter: entscheidet, welcher Modus gewinnt und wohin gefahren wird.

Regeln:
1. Alarm steht ueber allen Modi, dem Fenster-Verhalten und der Handbedienung: feste Position, gesperrt.
   Die Grenzen einer Grenze/Sperre gelten weiter, ausser der Alarm ist so eingestellt, dass er sie ueberstimmt.
2. Jeder Modus meldet, ob er aktiv ist und was er will (Position, "Pause ohne Position",
   Min-/Max-Grenze). Modi, die bei ausgeschaltetem Automatik-Schalter stumm sind, zaehlen nicht.
3. Das Fenster-Verhalten jedes Modus (pro Fensterzustand) wird VOR der Entscheidung angewandt:
   standard / nichts ändern / pausieren / Mindestposition / feste Position. „Standard“ ist das,
   was im Reiter „Fenster“ für den Zustand eingestellt ist (Feste Position oder Mindestposition).
4. Gewinner = erster aktiver Modus in der Prioritaetsliste mit eigener Position oder
   "Pause ohne Position". Reine Grenzen/Sperren (nur Min/Max) gewinnen nie.
5. Pausieren alle Modi, gilt bei eingeschalteter Automatik die Standardposition. Bei
   ausgeschalteter Automatik wirkt die Einstellung aus dem Reiter „Fenster“ trotzdem (Sicherheit,
   abschaltbar): Feste Position fährt, Mindestposition begrenzt.
6. Keine Meldung und Automatik an -> Standardposition; Automatik aus -> nichts fahren.
7. Min-/Max-Grenzen aller aktiven Modi gelten immer; bei min > max gewinnt max.
8. Ausnahme Markise: Ein wirkender Wetterschutz (``zwingend``) geht allen Modi, Grenzen, Sperren und dem
   Fenster-Verhalten vor; nur der Alarm steht darüber.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .modell import GESCHLOSSEN, FensterAktion, FensterVerhalten
from .sprache import tr


@dataclass
class ModusMeldung:
    """Was ein Modus in diesem Durchlauf meldet (vor Anwendung des Fenster-Verhaltens)."""

    modus_id: str
    name: str = ""
    aktiv: bool = False
    position: int | None = None
    pausiert: bool = False  # aktiv, will aber ausdruecklich nichts fahren (z. B. manuelle Pause)
    min_position: int | None = None
    max_position: int | None = None
    automatik_gesteuert: bool = True
    fenster_verhalten: FensterVerhalten = field(default_factory=FensterVerhalten)
    grund: str = ""
    sperre: Sperre | None = None  # sperrt Fahrten; hat weder Position noch Fenster-Verhalten
    grenzen_nur_ziel: bool = False  # Handbedienung geht vor: gelten für Ziele, holen aber nichts zurück
    vorrang_min: int | None = None  # Mindestposition, die vor jeder Höchstposition und dem Alarm geht
    zwingend: bool = False  # Wetterschutz der Markise: geht Modi, Grenzen, Sperren und Fenster vor (nicht dem Alarm)
    lamellen: int | None = None  # Jalousie: Winkel zur Position (None = Einstellung des Geräts)


@dataclass(frozen=True)
class Sperre:
    """Eine gerade geltende Sperre (Grenze/Sperre der Art „sperre“)."""

    modus_id: str
    name: str
    richtung: str = "alle"  # "alle" | "auf" | "zu"
    wetter_darf: bool = False

    @property
    def was(self) -> str:
        return {"auf": "kein Auffahren", "zu": "kein Zufahren"}.get(self.richtung, "keine Fahrt")


def blockierende_sperren(sperren: list[Sperre], ziel: int, aktuell: int | None, wetter: bool = False) -> list[Sperre]:
    """Welche Sperren verhindern die Fahrt von ``aktuell`` nach ``ziel``? Ohne bekannte Position: jede aktive."""
    if aktuell is not None and aktuell == ziel:
        return []
    richtung = None if aktuell is None else ("auf" if ziel > aktuell else "zu")
    return [
        s for s in sperren
        if not (wetter and s.wetter_darf) and (richtung is None or s.richtung in ("alle", richtung))
    ]


@dataclass(frozen=True)
class AlarmWirkung:
    """Ein gerade geltender Alarm (siehe ``logic/alarm.py``)."""

    name: str = "Alarm"
    position: int = 100
    ueberstimmt_min: bool = True  # überstimmt „Darf nicht unter X % zufahren“ der Grenze/Sperre
    ueberstimmt_max: bool = True  # überstimmt „Darf nicht über X % auffahren“ der Grenze/Sperre
    ueberstimmt_fenster: bool = True  # überstimmt die Fenster-Einstellung des Rollladens (Reiter „Fenster“)
    zwingend: bool = False  # Markise: einfahren geht allem vor, auch einer Mindestposition mit Vorrang
    weicht_wetter: bool = False  # ein wirkender Wetterschutz geht vor (Markise mit anderer Position, Raffstore außen)
    lamellen: int | None = None


@dataclass
class ArbiterEingang:
    meldungen: list[ModusMeldung]  # in Prioritaetsreihenfolge, oberster zuerst
    fenster_zustand: str = GESCHLOSSEN
    # Einstellung aus dem Reiter „Fenster“ für den aktuellen Zustand (Feste Position / Mindestposition)
    fenster_aktion: FensterAktion | None = None
    fenster_bei_automatik_aus: bool = True
    automatik_an: bool = True
    standardposition: int = 100
    alarm_aktiv: bool = False  # einfacher Alarm: 100 %, überstimmt auch die Grenzen
    alarm: AlarmWirkung | None = None  # Alarm mit Position und Auswahl, was er überstimmt
    aktuelle_position: int | None = None


@dataclass
class SpurEintrag:
    modus_id: str
    status: str


@dataclass
class Entscheidung:
    position: int | None  # None = nichts fahren
    gewinner: str | None
    grund: str
    min_position: int | None = None
    max_position: int | None = None
    gesperrt: bool = False  # Alarm: keine Bedienung erlaubt
    spur: list[SpurEintrag] = field(default_factory=list)
    # Diagnose: eine Zeile je Modus in Prioritätsreihenfolge (Einzelheiten siehe ``entscheide``)
    zeilen: list[dict] = field(default_factory=list)
    sperren: list[Sperre] = field(default_factory=list)  # geltende Sperren (der Alarm ignoriert sie)
    zwingend: bool = False  # ein zwingender Wetterschutz hat gewonnen: Handbefehle dürfen nicht dagegen fahren
    lamellen: int | None = None  # Lamellenwunsch des gewinnenden Modus (Alarm und Fenster haben keinen)


def fenster_aktion(verhalten: FensterVerhalten, zustand: str) -> FensterAktion:
    """Aktion eines Modus fuer den aktuellen Fensterzustand."""
    if zustand == GESCHLOSSEN:
        return FensterAktion("ignorieren")
    return verhalten.pro_zustand.get(zustand, verhalten.standard)


def _wirke_fenster(
    m: ModusMeldung, zustand: str, standard: FensterAktion | None = None
) -> tuple[ModusMeldung, str | None]:
    """Wendet das Fenster-Verhalten auf eine Meldung an. Gibt (Meldung, Hinweis) zurueck."""
    if not m.aktiv:
        return m, None
    aktion = fenster_aktion(m.fenster_verhalten, zustand)
    if aktion.aktion == "standard":  # wie im Reiter „Fenster“ eingestellt
        aktion = standard if standard is not None else FensterAktion("ignorieren")
    if aktion.aktion == "pausieren":
        return replace(m, aktiv=False), tr("pausiert wegen Fenster")
    if aktion.aktion == "position" and aktion.wert is not None:
        return replace(m, position=int(aktion.wert), pausiert=False, lamellen=aktion.lamellen), tr("Fenster: Position {wert} %", wert=aktion.wert)
    if aktion.aktion == "min_position" and aktion.wert is not None:
        mindest = max(m.min_position or 0, int(aktion.wert))
        return replace(m, min_position=mindest), tr("Fenster: mindestens {wert} %", wert=aktion.wert)
    return m, None


def _begrenze(position: int, minimum: int | None, maximum: int | None) -> int:
    """Min zuerst, dann Max - bei Widerspruch gewinnt die Obergrenze."""
    if minimum is not None:
        position = max(position, minimum)
    if maximum is not None:
        position = min(position, maximum)
    return position


def entscheide(eingang: ArbiterEingang) -> Entscheidung:
    """Trifft die Entscheidung fuer einen Rollladen."""
    alarm = eingang.alarm or (AlarmWirkung() if eingang.alarm_aktiv else None)

    spur: list[SpurEintrag] = []
    wirksam: list[ModusMeldung] = []
    zeilen: dict[str, dict] = {}

    def zeile(m: ModusMeldung, status: str, text: str, position: int | None = None) -> None:
        zeilen[m.modus_id] = {
            "id": m.modus_id, "name": m.name or m.modus_id, "status": status, "text": text,
            "position": position, "grund": m.grund,
        }

    sperren: list[Sperre] = []
    for m in eingang.meldungen:
        if m.sperre is not None and m.aktiv:  # gilt auch bei ausgeschalteter Automatik und offenem Fenster
            sperren.append(m.sperre)
            spur.append(SpurEintrag(m.modus_id, tr("Sperre: {was}", was=tr(m.sperre.was))))
            zeile(m, "sperre", tr("Sperre: {was}", was=tr(m.sperre.was)))
            continue
        if m.automatik_gesteuert and not eingang.automatik_an:
            spur.append(SpurEintrag(m.modus_id, tr("stumm (Automatik aus)")))
            zeile(m, "stumm", tr("Automatik ist aus – dieser Modus spricht nicht mit"))
            continue
        if not m.aktiv:
            spur.append(SpurEintrag(m.modus_id, "inaktiv"))
            zeile(m, "inaktiv", tr("meldet nichts"))
            continue
        angewandt, hinweis = (m, None) if m.zwingend else _wirke_fenster(m, eingang.fenster_zustand, eingang.fenster_aktion)
        if hinweis:
            spur.append(SpurEintrag(m.modus_id, hinweis))
        if angewandt.aktiv:
            wirksam.append(angewandt)
            zeile(m, "wartet", "", m.position)
        else:
            zeile(m, "fenster", hinweis or tr("durch das Fenster-Verhalten übergangen"), m.position)

    # Grenzen aller aktiven Modi
    mins = [m.min_position for m in wirksam if m.min_position is not None]
    maxs = [m.max_position for m in wirksam if m.max_position is not None]
    minimum_modi = max(mins) if mins else None  # ohne die Mindestposition aus dem Reiter „Fenster“ (der Alarm überstimmt das Fenster)
    # Bei ausgeschalteter Automatik wirkt eine Mindestposition aus dem Reiter „Fenster“ weiter
    fenster = eingang.fenster_aktion if (not eingang.automatik_an and eingang.fenster_bei_automatik_aus) else None
    if fenster is not None and fenster.aktion == "min_position" and fenster.wert is not None:
        mins.append(int(fenster.wert))
        spur.append(SpurEintrag("fenster", tr("Fenster: mindestens {wert} % (Automatik aus)", wert=fenster.wert)))
    minimum = max(mins) if mins else None
    maximum = min(maxs) if maxs else None
    # Mindestpositionen mit Vorrang (z. B. Lüftungskanal): eine kleinere Höchstposition wird angehoben
    vorrang = max((m.vorrang_min for m in wirksam if m.vorrang_min is not None), default=None)
    if vorrang is not None and maximum is not None and maximum < vorrang:
        spur.append(SpurEintrag("grenzen", tr("Höchstposition {maximum} % nicht möglich: mindestens {vorrang} % geht vor", maximum=maximum, vorrang=vorrang)))
        for m in wirksam:
            if m.max_position is not None and m.max_position < vorrang:
                zeilen[m.modus_id]["hinweis"] = tr("{max_position} % nicht möglich, eine Mindestposition von {vorrang} % geht vor", max_position=m.max_position, vorrang=vorrang)
        maximum = vorrang

    wetter = next((m for m in wirksam if m.zwingend and m.position is not None), None)
    if alarm is not None and alarm.weicht_wetter and wetter is not None:
        ergebnis = _zwingende_entscheidung(wetter, eingang, zeilen, spur)
        ergebnis.gesperrt = True  # der Alarm gilt weiter: auch Hauptschalter und Sperren halten das Einfahren nicht auf
        ergebnis.grund += tr(" (geht vor Alarm „{name}“)", name=alarm.name)
        return ergebnis

    if alarm is not None:
        fenster_alarm = None if alarm.ueberstimmt_fenster else eingang.fenster_aktion
        ergebnis = _alarm_entscheidung(alarm, eingang, wirksam, zeilen, spur, minimum_modi, maximum, fenster_alarm, vorrang)
        ergebnis.sperren = sperren
        return ergebnis

    zwingend = next((m for m in wirksam if m.zwingend and m.position is not None), None)
    if zwingend is not None:
        return _zwingende_entscheidung(zwingend, eingang, zeilen, spur)

    # Zum Zurückholen der aktuellen Position zählen Grenzen unter der Handbedienung nicht, als Ziel gelten sie weiter
    halte_mins = [m.min_position for m in wirksam if m.min_position is not None and not m.grenzen_nur_ziel]
    halte_maxs = [m.max_position for m in wirksam if m.max_position is not None and not m.grenzen_nur_ziel]
    if vorrang is not None:
        halte_maxs = [max(x, vorrang) for x in halte_maxs]
    if fenster is not None and fenster.aktion == "min_position" and fenster.wert is not None:
        halte_mins.append(int(fenster.wert))

    # Gewinner: erster aktiver Modus mit Position oder Pause
    gewinner = next((m for m in wirksam if m.position is not None or m.pausiert), None)
    position: int | None
    if gewinner is not None and gewinner.pausiert and gewinner.position is None:
        position, grund, gewinner_id = None, f"{gewinner.name or gewinner.modus_id}: {tr('Pause')}", gewinner.modus_id
        spur.append(SpurEintrag(gewinner.modus_id, tr("Gewinner: Pause ohne Position")))
    elif gewinner is not None:
        position = int(gewinner.position)  # type: ignore[arg-type]
        gewinner_id = gewinner.modus_id
        grund = gewinner.grund or f"{gewinner.name or gewinner.modus_id}: {position} %"
        spur.append(SpurEintrag(gewinner.modus_id, tr("Gewinner: {position} %", position=position)))
    elif fenster is not None and fenster.aktion == "position" and fenster.wert is not None:
        position = int(fenster.wert)
        gewinner_id = "fenster"
        grund = tr("Fenster ({zustand}): {position} % (Automatik aus)", zustand=tr(eingang.fenster_zustand), position=position)
        spur.append(SpurEintrag("fenster", tr("Gewinner (Automatik aus): {position} %", position=position)))
    elif eingang.automatik_an:
        position = int(eingang.standardposition)
        gewinner_id, grund = None, tr("Standardposition {position} %", position=position)
        spur.append(SpurEintrag("standard", tr("Standardposition {position} %", position=position)))
    else:
        position, gewinner_id, grund = None, None, tr("Automatik aus: nichts zu tun")
        spur.append(SpurEintrag("standard", tr("Automatik aus - keine Fahrt")))

    # Diagnose: wer hat gewonnen, wer wurde überstimmt, wer meldet nur Grenzen
    gewinner_name = (gewinner.name or gewinner.modus_id) if gewinner is not None else None
    for m in wirksam:
        z = zeilen[m.modus_id]
        if gewinner is not None and m.modus_id == gewinner.modus_id:
            z["status"], z["text"] = "gewinner", (tr("Pause ohne Position") if position is None else tr("Gewinner: {position} %", position=m.position))
        elif m.position is not None or m.pausiert:
            z["status"], z["text"] = "ueberstimmt", tr("will {position} %, überstimmt von „{gewinner_name}“", position=m.position, gewinner_name=gewinner_name) if gewinner_name else tr("will {position} %", position=m.position)
        else:
            grenzen = ", ".join(
                x for x in (f"min {m.min_position} %" if m.min_position is not None else "", f"max {m.max_position} %" if m.max_position is not None else "") if x
            )
            z["status"], z["text"] = "grenzen", tr("meldet keine Position") + (tr(", nur Grenzen: {grenzen}", grenzen=grenzen) if grenzen else "")

    # Grenzen anwenden; ohne Fahrwunsch nur, wenn die aktuelle Position verletzt
    if position is not None:
        begrenzt = _begrenze(position, minimum, maximum)
        if begrenzt != position:
            grund += tr(" (begrenzt auf {begrenzt} %)", begrenzt=begrenzt)
            position = begrenzt
    elif eingang.aktuelle_position is not None:
        begrenzt = _begrenze(
            int(eingang.aktuelle_position), max(halte_mins) if halte_mins else None,
            min(halte_maxs) if halte_maxs else None,
        )
        if begrenzt != int(eingang.aktuelle_position):
            position = begrenzt
            grund += tr(" - Grenze hält {begrenzt} %", begrenzt=begrenzt)

    return Entscheidung(
        position=position,
        gewinner=gewinner_id,
        grund=grund,
        min_position=minimum,
        max_position=maximum,
        spur=spur,
        zeilen=[zeilen[m.modus_id] for m in eingang.meldungen if m.modus_id in zeilen],
        sperren=sperren,
        lamellen=(gewinner.lamellen if gewinner is not None else fenster.lamellen if gewinner_id == "fenster" else None)
        if position is not None else None,
    )


def _zwingende_entscheidung(
    sieger: ModusMeldung, eingang: ArbiterEingang, zeilen: dict[str, dict], spur: list[SpurEintrag],
) -> Entscheidung:
    """Wetterschutz der Markise: seine Position gilt ohne Rücksicht auf Reihenfolge, Grenzen, Sperren und Fenster."""
    position = int(sieger.position)  # type: ignore[arg-type]
    spur.append(SpurEintrag(sieger.modus_id, tr("Gewinner: {position} % (Wetterschutz geht allem vor)", position=position)))
    for modus_id, z in zeilen.items():
        if modus_id == sieger.modus_id:
            z["status"], z["text"] = "gewinner", tr("Gewinner: {position} %", position=position)
        elif z["status"] in ("wartet", "sperre"):
            z["status"], z["text"] = "ueberstimmt", tr("gilt nicht, „{modus_id}“ geht vor", modus_id=sieger.name or sieger.modus_id)
    return Entscheidung(
        position=position,
        gewinner=sieger.modus_id,
        grund=sieger.grund or f"{sieger.name or sieger.modus_id}: {position} %",
        spur=spur,
        zeilen=[zeilen[m.modus_id] for m in eingang.meldungen if m.modus_id in zeilen],
        zwingend=True,
    )


def _alarm_entscheidung(
    alarm: AlarmWirkung, eingang: ArbiterEingang, wirksam: list[ModusMeldung], zeilen: dict[str, dict],
    spur: list[SpurEintrag], minimum: int | None, maximum: int | None, fenster: FensterAktion | None = None,
    vorrang: int | None = None,
) -> Entscheidung:
    """Der Alarm überstimmt alle Modi; Grenzen einer Grenze/Sperre und die Fenster-Einstellung des Rollladens gelten
    weiter, außer der Alarm ist so eingestellt, dass er sie überstimmt (``fenster`` ist dann ``None``)."""
    wirkt_min = None if alarm.ueberstimmt_min else minimum
    wirkt_max = None if alarm.ueberstimmt_max else maximum
    ziel = int(alarm.position)
    fenster_text = ""
    lamellen = alarm.lamellen
    if fenster is not None and fenster.wert is not None:  # offenes Fenster, Alarm überstimmt es nicht
        if fenster.aktion == "position":
            lamellen = fenster.lamellen
            ziel, fenster_text = int(fenster.wert), tr(" – Fenster {zustand}: feste Position {wert} %", zustand=tr(eingang.fenster_zustand), wert=int(fenster.wert))
        elif fenster.aktion == "min_position":
            wirkt_min = max(int(fenster.wert), wirkt_min if wirkt_min is not None else 0)
            fenster_text = tr(" – Fenster {zustand}: nicht unter {wert} %", zustand=tr(eingang.fenster_zustand), wert=int(fenster.wert))
    if vorrang is not None and not alarm.zwingend:  # schützt den Rollladen, auch beim Alarm
        wirkt_min = max(vorrang, wirkt_min if wirkt_min is not None else 0)
        if wirkt_max is not None and wirkt_max < vorrang:
            wirkt_max = vorrang
    position = _begrenze(ziel, wirkt_min, wirkt_max)
    grund = tr("Alarm „{name}“: {position} %{fenster_text}", name=alarm.name, position=alarm.position, fenster_text=fenster_text)
    if position != int(alarm.position):
        grund += tr(" (begrenzt auf {position} %)", position=position)
    spur.append(SpurEintrag("alarm", tr("Alarm „{name}“ aktiv – überstimmt alle Modi, Position {position} %", name=alarm.name, position=position)))
    for m in wirksam:
        z = zeilen[m.modus_id]
        if m.position is not None or m.pausiert:
            z["status"], z["text"] = "ueberstimmt", tr("überstimmt vom Alarm „{name}“", name=alarm.name)
        else:
            ueberstimmt = (m.min_position is not None and alarm.ueberstimmt_min) or (m.max_position is not None and alarm.ueberstimmt_max)
            z["status"] = "grenzen"
            z["text"] = tr("Grenze wird vom Alarm überstimmt") if ueberstimmt else tr("Grenze gilt auch beim Alarm")
    alarmzeile = {
        "id": "alarm", "name": tr("Alarm „{name}“", name=alarm.name), "status": "gewinner",
        "text": tr("Gewinner: {position} %", position=position), "position": position, "grund": grund,
    }
    return Entscheidung(
        position=position,
        gewinner="alarm",
        grund=grund,
        min_position=wirkt_min,
        max_position=wirkt_max,
        gesperrt=True,
        zwingend=alarm.zwingend,
        lamellen=lamellen,
        spur=spur,
        zeilen=[alarmzeile, *(zeilen[m.modus_id] for m in eingang.meldungen if m.modus_id in zeilen)],
    )
