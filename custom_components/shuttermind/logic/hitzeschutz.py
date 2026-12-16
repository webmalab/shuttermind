"""Hitzeschutz: fährt bei starker Sonne und Hitze auf eine niedrige Position.

Ablauf:
1. Die Sonne muss über dem Horizont stehen (nachts wird der Zustand zurückgesetzt). Ist eine
   Fensterausrichtung angegeben, muss sie außerdem aufs Fenster scheinen und darf nicht
   verschattet sein (``logic/geometrie.py``). Außerdem muss die Sonne mindestens so hoch stehen wie
   „Mindest-Sonnenhöhe morgens“ (Sonne östlich der Südrichtung) bzw. „… abends“ (westlich) und – wenn
   eingestellt – die Uhrzeit im Zeitfenster „aktiv von … bis …“ liegen. Trifft das *nicht* zu, zählt es wie
   „zu dunkel“: ein zugefahrener Hitzeschutz entspannt erst nach der Entspann-Verzögerung (kein Flattern).
2. **Klarheit:** Aus der Sonnenhöhe wird geschätzt, wie hell es bei klarem Himmel wäre
   (``klarhimmel_lux``, Haurwitz). Die gemessene Helligkeit geteilt durch diesen Wert ist die Klarheit in
   Prozent. Die Schwellen „zufahren ab“ / „entspannen unter“ gelten in Prozent und wandern damit stetig mit
   der Sonnenhöhe – es gibt keine Stufen, an denen die Schwelle springt (das ließ den Rollladen am Abend
   hin- und herfahren). Ein „Sensor-Faktor“ gleicht die Abweichung des eigenen Sensors aus.
3. Zugefahren wird, wenn die Klarheit **ununterbrochen** über „zufahren ab“ liegt **und** die Innen- **und**
   die Außentemperatur über ihren Schwellen liegen – nach Ablauf der Verzögerung.
4. Entspannt wird, wenn die Klarheit **ununterbrochen** unter „entspannen unter“ liegt, nach Ablauf der
   (getrennten) Verzögerung. Der Hitzeschutz fährt nie von selbst auf: beim Entspannen meldet er
   nichts mehr, dann entscheidet der nächste Modus bzw. die Standardposition.
   Mit „nie weiter auffahren“ (``nie_auffahren``) meldet er höchstens die aktuelle Position: steht der
   Rollladen schon tiefer, bleibt er dort (der Hitzeschutz bleibt aktiv und hält ihn).
5. Direkt nach einem Neustart gilt für ein kurzes Fenster eine verkürzte Verzögerung.

Fehlen Lux oder eine Temperatur, wird nichts getan (kein Raten). Reines Python, keine
Home-Assistant-Importe.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .geometrie import Geometrie
from .modell import MODUS_PRUEFER, Zeitpunkt, _entity_fehler, _ist_zahl
from .sprache import tr

PROTOKOLL_LAENGE = 30
LICHTAUSBEUTE = 110.0  # lm/W: Globalstrahlung (W/m²) -> Beleuchtungsstärke (lx), grob für Tageslicht


def klarhimmel_lux(sonnenhoehe: float) -> float:
    """Erwartete Helligkeit (Lux, waagerecht) bei klarem Himmel zu einer Sonnenhöhe (Grad).

    Globalstrahlung nach Haurwitz (1945): ``1098 · sin(h) · exp(-0,057 / sin(h))`` W/m²; stetig und
    monoton in der Sonnenhöhe. Eine Näherung (Jahreszeit und Höhenlage sind nicht berücksichtigt, Abweichung
    meist unter 10 %) – der Sensor-Faktor der Einstellungen gleicht den Rest aus.
    """
    if sonnenhoehe <= 0:
        return 0.0
    s = math.sin(math.radians(sonnenhoehe))
    return 1098.0 * s * math.exp(-0.057 / s) * LICHTAUSBEUTE


@dataclass
class HitzeschutzEinstellungen:
    position: int = 5
    lamellen: int | None = None  # nur Jalousie; None = Einstellung des Geräts
    nie_auffahren: bool = False  # nur beschatten, was offen ist (Vergleich mit der tatsächlichen Position)
    innen_temp_entity: str | None = None
    schwelle_innen: float = 22
    schwelle_aussen: float = 20
    # Temperatur-Hysterese (optional, None = aus): zugefahren bleibt der Hitzeschutz, bis eine der Temperaturen unter
    # ihren Haltewert fällt (muss unter der Zufahr-Schwelle liegen); dann wird wie bei „zu dunkel“ nach der
    # Entspann-Verzögerung entspannt.
    halten_innen: float | None = None
    halten_aussen: float | None = None
    zu_klarheit: float = 65  # Prozent: ab hier (ununterbrochen) zufahren
    auf_klarheit: float = 45  # Prozent: darunter (ununterbrochen) entspannen
    sensor_faktor: float = 100  # Prozent: so viel vom Modell misst der Sensor bei klarem Himmel
    min_hoehe_morgens: float = 5  # Grad; darunter ist der Hitzeschutz vormittags nicht aktiv
    min_hoehe_abends: float = 5  # Grad; dasselbe nachmittags/abends (Sonne westlich der Südrichtung)
    aktiv_von: Zeitpunkt | None = None  # optionales Zeitfenster (Uhrzeit oder Sonnenereignis)
    aktiv_bis: Zeitpunkt | None = None
    verzoegerung_zu_min: float = 5
    verzoegerung_auf_min: float = 5
    startup_fenster_min: float = 10
    startup_verzoegerung_min: float = 0
    geometrie: Geometrie = field(default_factory=Geometrie)
    # Wetterstation dieses Rollladens: leer = zentrale Wetterstation
    lux_entity: str | None = None
    aussentemp_entity: str | None = None

    @classmethod
    def aus_dict(cls, d: dict[str, Any]) -> HitzeschutzEinstellungen:
        def zeitpunkt(wert: Any) -> Zeitpunkt | None:
            return Zeitpunkt.aus_dict(wert) if isinstance(wert, dict) else None

        # alte Angaben (Regelliste, Bewölkung) werden bewusst ignoriert; leere zentrale Werte = Vorgabe
        d = {k: v for k, v in d.items() if not (v is None and k in ("sensor_faktor", "startup_fenster_min", "startup_verzoegerung_min"))}
        return cls(
            position=d.get("position", 5),
            lamellen=d.get("lamellen"),
            nie_auffahren=bool(d.get("nie_auffahren", False)),
            innen_temp_entity=d.get("innen_temp_entity") or None,
            schwelle_innen=d.get("schwelle_innen", 22),
            schwelle_aussen=d.get("schwelle_aussen", 20),
            halten_innen=d.get("halten_innen"),
            halten_aussen=d.get("halten_aussen"),
            zu_klarheit=d.get("zu_klarheit", 65),
            auf_klarheit=d.get("auf_klarheit", 45),
            sensor_faktor=d.get("sensor_faktor", 100),
            min_hoehe_morgens=d.get("min_hoehe_morgens", 5),
            min_hoehe_abends=d.get("min_hoehe_abends", 5),
            aktiv_von=zeitpunkt(d.get("aktiv_von")),
            aktiv_bis=zeitpunkt(d.get("aktiv_bis")),
            verzoegerung_zu_min=d.get("verzoegerung_zu_min", 5),
            verzoegerung_auf_min=d.get("verzoegerung_auf_min", 5),
            startup_fenster_min=d.get("startup_fenster_min", 10),
            startup_verzoegerung_min=d.get("startup_verzoegerung_min", 0),
            geometrie=Geometrie.aus_dict(d.get("geometrie")),
            lux_entity=d.get("lux_entity") or None,
            aussentemp_entity=d.get("aussentemp_entity") or None,
        )

    def zu_dict(self) -> dict[str, Any]:
        return {
            "position": self.position,
            "lamellen": self.lamellen,
            "nie_auffahren": self.nie_auffahren,
            "innen_temp_entity": self.innen_temp_entity,
            "schwelle_innen": self.schwelle_innen,
            "schwelle_aussen": self.schwelle_aussen,
            "halten_innen": self.halten_innen,
            "halten_aussen": self.halten_aussen,
            "zu_klarheit": self.zu_klarheit,
            "auf_klarheit": self.auf_klarheit,
            "sensor_faktor": self.sensor_faktor,
            "min_hoehe_morgens": self.min_hoehe_morgens,
            "min_hoehe_abends": self.min_hoehe_abends,
            "aktiv_von": self.aktiv_von.zu_dict() if self.aktiv_von else None,
            "aktiv_bis": self.aktiv_bis.zu_dict() if self.aktiv_bis else None,
            "verzoegerung_zu_min": self.verzoegerung_zu_min,
            "verzoegerung_auf_min": self.verzoegerung_auf_min,
            "startup_fenster_min": self.startup_fenster_min,
            "startup_verzoegerung_min": self.startup_verzoegerung_min,
            "geometrie": self.geometrie.zu_dict(),
            "lux_entity": self.lux_entity,
            "aussentemp_entity": self.aussentemp_entity,
        }

    def pruefe(self) -> list[str]:
        f: list[str] = []
        if self.lamellen is not None and not _ist_zahl(self.lamellen, 0, 100):
            f.append(tr("Hitzeschutz: Lamellen müssen zwischen 0 und 100 liegen"))
        if not _ist_zahl(self.position, 0, 100):
            f.append(tr("Hitzeschutz: Position muss zwischen 0 und 100 liegen"))
        for name, wert in ((tr("Innentemperatur-Schwelle"), self.schwelle_innen), (tr("Außentemperatur-Schwelle"), self.schwelle_aussen)):
            if not _ist_zahl(wert, -50, 80):
                f.append(tr("Hitzeschutz: {name} muss zwischen -50 und 80 °C liegen", name=name))
        for name, halten, schwelle in (
            (tr("Innentemperatur"), self.halten_innen, self.schwelle_innen),
            (tr("Außentemperatur"), self.halten_aussen, self.schwelle_aussen),
        ):
            if halten is None:
                continue
            if not _ist_zahl(halten, -50, 80):
                f.append(tr("Hitzeschutz: Haltewert {name} muss zwischen -50 und 80 °C liegen", name=name))
            elif _ist_zahl(schwelle, -50, 80) and halten >= schwelle:
                f.append(tr("Hitzeschutz: Haltewert {name} muss unter der Zufahr-Schwelle liegen (Hysterese)", name=name))
        for name, wert in ((tr("Zufahren ab"), self.zu_klarheit), (tr("Entspannen unter"), self.auf_klarheit)):
            if not _ist_zahl(wert, 1, 300):
                f.append(tr("Hitzeschutz: „{name}“ (Klarheit) muss zwischen 1 und 300 Prozent liegen", name=name))
        if (
            _ist_zahl(self.zu_klarheit, 1, 300) and _ist_zahl(self.auf_klarheit, 1, 300)
            and self.zu_klarheit <= self.auf_klarheit
        ):
            f.append(tr("Hitzeschutz: „Zufahren ab“ muss größer sein als „Entspannen unter“ (Hysterese)"))
        if not _ist_zahl(self.sensor_faktor, 10, 1000):
            f.append(tr("Hitzeschutz: Sensor-Faktor muss zwischen 10 und 1000 Prozent liegen"))
        for name, wert in (("morgens", self.min_hoehe_morgens), ("abends", self.min_hoehe_abends)):
            if not _ist_zahl(wert, 0, 89):
                f.append(tr("Hitzeschutz: Mindest-Sonnenhöhe {name} muss zwischen 0 und 89 Grad liegen", name=name))
        for zp, name in ((self.aktiv_von, tr("Aktiv ab")), (self.aktiv_bis, tr("Aktiv bis"))):
            if zp is not None:
                f += zp.pruefe(tr("Hitzeschutz: {name}", name=name))
        for name, wert in (
            (tr("Verzögerung Zufahren"), self.verzoegerung_zu_min), (tr("Verzögerung Entspannen"), self.verzoegerung_auf_min),
            (tr("Startup-Fenster"), self.startup_fenster_min), (tr("Startup-Verzögerung"), self.startup_verzoegerung_min),
        ):
            if not _ist_zahl(wert, 0, 1440):
                f.append(tr("Hitzeschutz: {name} muss zwischen 0 und 1440 Minuten liegen", name=name))
        for wert, name in (
            (self.innen_temp_entity, tr("Innentemperatur")), (self.lux_entity, tr("Lux (eigene)")),
            (self.aussentemp_entity, tr("Außentemperatur (eigene)")),
        ):
            if wert is not None:
                f += _entity_fehler(wert, tr("Hitzeschutz: {name}", name=name))
        f += [tr("Hitzeschutz: {t}", t=t) for t in self.geometrie.pruefe()]
        return f

    def klar_lux(self, sonnenhoehe: float) -> float:
        """Erwartete Helligkeit bei klarem Himmel für *diesen* Sensor (mit Sensor-Faktor)."""
        return klarhimmel_lux(sonnenhoehe) * self.sensor_faktor / 100


# --- Zustand und Bewertung ---------------------------------------------------------------------


@dataclass
class HitzeZustand:
    """Gemerkter Zustand (kommt in den HA-Store)."""

    ueber_seit: datetime | None = None  # seit wann liegt die Klarheit ununterbrochen über „zufahren ab“
    unter_seit: datetime | None = None  # seit wann liegt die Klarheit ununterbrochen unter „entspannen unter“
    zugefahren: bool = False
    protokoll: list[dict[str, str]] = field(default_factory=list)

    def logge(self, jetzt: datetime, ereignis: str, grund: str) -> None:
        self.protokoll.append({"zeit": jetzt.isoformat(), "ereignis": ereignis, "grund": grund})
        del self.protokoll[:-PROTOKOLL_LAENGE]

    def zu_dict(self) -> dict[str, Any]:
        return {
            "ueber_seit": self.ueber_seit.isoformat() if self.ueber_seit else None,
            "unter_seit": self.unter_seit.isoformat() if self.unter_seit else None,
            "zugefahren": self.zugefahren,
            "protokoll": list(self.protokoll),
        }

    @classmethod
    def aus_dict(cls, d: dict[str, Any] | None) -> HitzeZustand:
        d = d or {}
        return cls(
            ueber_seit=datetime.fromisoformat(d["ueber_seit"]) if d.get("ueber_seit") else None,
            unter_seit=datetime.fromisoformat(d["unter_seit"]) if d.get("unter_seit") else None,
            zugefahren=bool(d.get("zugefahren", False)),
            protokoll=[dict(p) for p in d.get("protokoll", [])],
        )

    def vergiss_alles(self, jetzt: datetime, grund: str) -> None:
        if self.zugefahren:
            self.logge(jetzt, "entspannt", grund)
        self.ueber_seit = self.unter_seit = None
        self.zugefahren = False


@dataclass
class HitzeEingaben:
    lux: float | None = None
    innen: float | None = None
    aussen: float | None = None
    sonnenhoehe: float | None = None
    startup_seit: datetime | None = None
    einstrahlung: bool | None = None  # scheint die Sonne aufs Fenster? None = nicht geprüft
    verschattet: bool = False  # Sonne scheint aufs Fenster, wird aber verdeckt
    verschatter: str | None = None  # Name der Verschattung, die greift
    einstrahlung_cos: float | None = None  # Einfallswinkel-Kosinus (zur Anzeige)
    sonnenrichtung: float | None = None  # Richtung der Sonne von Norden; < 180 = vormittags, sonst nachmittags
    zeit_von: datetime | None = None  # Zeitfenster „aktiv von …“ heute (None = ohne Grenze)
    zeit_bis: datetime | None = None
    position: int | None = None  # wo der Rollladen gerade steht (None = unbekannt)


@dataclass
class HitzeErgebnis:
    aktiv: bool
    position: int | None
    # zugefahren | wartet_zu | entspannt_bald | bereit | nacht | keine_sonne | verschattet | zu_tief
    # | ausserhalb_zeit | daten
    status: str
    grund: str
    naechster: datetime | None = None  # wann neu bewertet werden soll (Ablauf einer Verzögerung)
    # zur Anzeige (Sensor, Panel): gesetzt, sobald die Sonne über dem Horizont steht
    klarheit: float | None = None  # gemessene Helligkeit in Prozent der erwarteten bei klarem Himmel
    lux_klar: float | None = None  # erwartete Helligkeit bei klarem Himmel (mit Sensor-Faktor)
    schwelle_zu_lux: float | None = None  # „zufahren ab“ in Lux bei der aktuellen Sonnenhöhe
    schwelle_auf_lux: float | None = None  # „entspannen unter“ in Lux bei der aktuellen Sonnenhöhe


def _min(dauer: float) -> timedelta:
    return timedelta(minutes=dauer)


def bewerte(
    einst: HitzeschutzEinstellungen,
    zustand: HitzeZustand,
    jetzt: datetime,
    ein: HitzeEingaben,
) -> HitzeErgebnis:
    """Bewertet den Hitzeschutz und aktualisiert dabei ``zustand`` (Timer, zugefahren, Protokoll)."""
    ergebnis = _bewerte(einst, zustand, jetzt, ein)
    if einst.nie_auffahren and ergebnis.aktiv and ein.position is not None and ein.position < ergebnis.position:
        ergebnis.position = int(ein.position)
        ergebnis.grund += tr(" – Rollladen steht schon tiefer, bleibt auf {position} % (nie weiter auffahren)", position=ergebnis.position)
    if ein.sonnenhoehe is not None and ein.sonnenhoehe > 0:
        klar = einst.klar_lux(ein.sonnenhoehe)
        ergebnis.lux_klar = klar
        ergebnis.schwelle_zu_lux = klar * einst.zu_klarheit / 100
        ergebnis.schwelle_auf_lux = klar * einst.auf_klarheit / 100
        if ein.lux is not None and klar > 0:
            ergebnis.klarheit = ein.lux / klar * 100
    return ergebnis


def _bewerte(
    einst: HitzeschutzEinstellungen,
    zustand: HitzeZustand,
    jetzt: datetime,
    ein: HitzeEingaben,
) -> HitzeErgebnis:
    def aus(status: str, grund: str) -> HitzeErgebnis:
        return HitzeErgebnis(False, None, status, grund)

    def startphase() -> bool:
        return (
            ein.startup_seit is not None and ein.startup_seit <= jetzt
            and jetzt - ein.startup_seit < _min(einst.startup_fenster_min)
        )

    def ohne_wirkung(status: str, grund: str) -> HitzeErgebnis:
        """Keine Wirkung möglich (keine Sonne, zu tief, außerhalb des Zeitfensters …): wie „zu dunkel“ behandeln,
        damit der Hitzeschutz nicht flattert – ein zugefahrener entspannt erst nach der Entspann-Verzögerung."""
        zustand.ueber_seit = None
        if not zustand.zugefahren:
            zustand.unter_seit = None
            return aus(status, grund)
        verz_auf = _min(einst.startup_verzoegerung_min if startphase() else einst.verzoegerung_auf_min)
        zustand.unter_seit = zustand.unter_seit or jetzt
        if jetzt - zustand.unter_seit >= verz_auf:
            zustand.zugefahren = False
            zustand.logge(jetzt, "entspannt", grund)
            return aus(status, grund)
        return HitzeErgebnis(
            True, int(einst.position), "entspannt_bald",
            tr("Hitzeschutz: zugefahren auf {position} % – {grund}; entspannt nach Ablauf der Verzögerung", position=einst.position, grund=grund),
            zustand.unter_seit + verz_auf,
        )

    if ein.sonnenhoehe is None:
        return aus("daten", tr("Sonnenstand nicht berechenbar"))
    if ein.sonnenhoehe <= 0:
        # Nacht: ein Zustand vom Vortag soll am Morgen nicht fälschlich weiter zufahren
        if zustand.zugefahren:
            zustand.logge(jetzt, "entspannt", tr("Sonne unter dem Horizont"))
        zustand.zugefahren = False
        zustand.ueber_seit = zustand.unter_seit = None
        return aus("nacht", tr("Sonne steht unter dem Horizont"))
    if ein.einstrahlung is False or ein.verschattet:
        # Keine direkte Sonne aufs Fenster
        if ein.verschattet and ein.einstrahlung is not False:
            return ohne_wirkung("verschattet", tr("Die Sonne ist verschattet ({verschatter})", verschatter=ein.verschatter))
        return ohne_wirkung("keine_sonne", tr("Die Sonne scheint nicht aufs Fenster"))
    abends = ein.sonnenrichtung is not None and ein.sonnenrichtung >= 180
    mindestens = einst.min_hoehe_abends if abends else einst.min_hoehe_morgens
    if ein.sonnenhoehe < mindestens:
        return ohne_wirkung(
            "zu_tief",
            tr("Die Sonne steht zu tief ({hoehe}° < {mindestens}° {wann})", hoehe=f"{ein.sonnenhoehe:.1f}", mindestens=f"{mindestens:g}",
               wann=tr("abends") if abends else tr("morgens")),
        )
    if (ein.zeit_von is not None and jetzt < ein.zeit_von) or (ein.zeit_bis is not None and jetzt > ein.zeit_bis):
        return ohne_wirkung("ausserhalb_zeit", tr("Außerhalb des eingestellten Zeitfensters"))

    if ein.lux is None:
        return aus("daten", tr("Lux nicht verfügbar"))
    fehlend = [name for name, wert in ((tr("Innentemperatur"), ein.innen), (tr("Außentemperatur"), ein.aussen)) if wert is None]
    if fehlend:
        return aus("daten", tr("{fehlend} nicht verfügbar – beide Temperaturen werden gebraucht", fehlend=f" {tr('und')} ".join(fehlend)))

    klar = einst.klar_lux(ein.sonnenhoehe)
    klarheit = ein.lux / klar * 100
    # Temperatur-Hysterese: zu kühl zum Halten (nur im zugefahrenen Zustand), zählt wie „zu dunkel“
    kuehl = zustand.zugefahren and (
        (einst.halten_innen is not None and ein.innen < einst.halten_innen)
        or (einst.halten_aussen is not None and ein.aussen < einst.halten_aussen)
    )
    ueber = klarheit >= einst.zu_klarheit and not kuehl
    unter = klarheit < einst.auf_klarheit or kuehl
    if ueber:
        zustand.ueber_seit = zustand.ueber_seit or jetzt
        zustand.unter_seit = None
    elif unter:
        zustand.unter_seit = zustand.unter_seit or jetzt
        zustand.ueber_seit = None
    else:  # Zwischenbereich der Hysterese: keine Richtung liegt ununterbrochen an
        zustand.ueber_seit = zustand.unter_seit = None

    temp_ok = ein.innen > einst.schwelle_innen and ein.aussen > einst.schwelle_aussen
    verz_zu = _min(einst.startup_verzoegerung_min if startphase() else einst.verzoegerung_zu_min)
    verz_auf = _min(einst.startup_verzoegerung_min if startphase() else einst.verzoegerung_auf_min)

    lux_text = (
        tr("{lux} lx = {klarheit} % Klarheit (klar wären {klar} lx; zu ab {zu_klarheit} %, auf unter {auf_klarheit} %)", lux=f"{ein.lux:g}", klarheit=f"{klarheit:.0f}", klar=f"{klar:.0f}", zu_klarheit=f"{einst.zu_klarheit:g}", auf_klarheit=f"{einst.auf_klarheit:g}")
    )
    if not zustand.zugefahren and ueber and temp_ok and jetzt - zustand.ueber_seit >= verz_zu:
        zustand.zugefahren = True
        zustand.logge(jetzt, "zugefahren", tr("{lux_text}, innen {innen} °C, außen {aussen} °C", lux_text=lux_text, innen=f"{ein.innen:g}", aussen=f"{ein.aussen:g}"))
    elif zustand.zugefahren and unter and jetzt - zustand.unter_seit >= verz_auf:
        zustand.zugefahren = False
        zustand.logge(jetzt, "entspannt", tr("zu kühl zum Halten (innen {innen} °C, außen {aussen} °C)", innen=f"{ein.innen:g}", aussen=f"{ein.aussen:g}") if kuehl else lux_text)

    if zustand.zugefahren:
        naechster = zustand.unter_seit + verz_auf if zustand.unter_seit else None
        status = "entspannt_bald" if naechster else "zugefahren"
        grund = tr("Hitzeschutz: zugefahren auf {position} % ({lux_text})", position=einst.position, lux_text=lux_text)
        if naechster:
            grund += (
                tr(" – entspannt, wenn es bis zum Ablauf der Verzögerung zu kühl bleibt") if kuehl
                else tr(" – entspannt, wenn es bis zum Ablauf der Verzögerung dunkel genug bleibt")
            )
        return HitzeErgebnis(True, int(einst.position), status, grund, naechster)

    if ueber and temp_ok:
        naechster = zustand.ueber_seit + verz_zu
        return HitzeErgebnis(False, None, "wartet_zu", tr("Hitzeschutz wartet auf Ablauf der Verzögerung ({lux_text})", lux_text=lux_text), naechster)
    if ueber:
        return aus(
            "bereit",
            tr("Zu hell ({lux_text}), aber die Temperaturen liegen nicht beide über ihren Schwellen (innen {innen}/{schwelle_innen} °C, außen {aussen}/{schwelle_aussen} °C)", lux_text=lux_text, innen=f"{ein.innen:g}", schwelle_innen=f"{einst.schwelle_innen:g}", aussen=f"{ein.aussen:g}", schwelle_aussen=f"{einst.schwelle_aussen:g}"),
        )
    return aus("bereit", tr("Nicht hell genug ({lux_text})", lux_text=lux_text))


MODUS_PRUEFER["hitzeschutz"] = lambda einstellungen: HitzeschutzEinstellungen.aus_dict(einstellungen).pruefe()
