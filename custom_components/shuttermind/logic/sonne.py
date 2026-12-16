"""Sonnenereignisse und Sonnenstand (aus Standort und Datum).

Gerechnet wird mit der Bibliothek ``astral``, die Home Assistant mitbringt. Die Schluessel der
Ereignisse und ihre Winkel sind eigene Festlegungen; keine Abhaengigkeit von Home Assistant.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from enum import Enum

from astral import Observer, SunDirection
from astral import sun as astral_sonne


class Seite(Enum):
    """Tageszeit-Seite eines Ereignisses."""

    MORGEN = "morgen"
    MITTE = "mitte"
    ABEND = "abend"
    NACHT = "nacht"


@dataclass(frozen=True)
class Ereignis:
    """Beschreibung eines Sonnenereignisses."""

    schluessel: str
    name: str
    winkel: float | None  # Sonnenhoehe in Grad; None bei Sonderfaellen (nadir, solarNoon)
    seite: Seite


# Reihenfolge = Reihenfolge in der UI-Auswahl (Nacht, Morgen, Mitte, Abend)
EREIGNISSE: tuple[Ereignis, ...] = (
    Ereignis("nadir", "Tiefster Sonnenstand (Mitternacht)", None, Seite.NACHT),
    Ereignis("astronomicalDawn", "Astronomische Morgendämmerung", -18.0, Seite.MORGEN),
    Ereignis("nauticalDawn", "Nautische Morgendämmerung", -12.0, Seite.MORGEN),
    Ereignis("blueHourDawnStart", "Blaue Stunde Beginn (Morgen)", -8.0, Seite.MORGEN),
    Ereignis("civilDawn", "Bürgerliche Morgendämmerung", -6.0, Seite.MORGEN),
    Ereignis("blueHourDawnEnd", "Blaue Stunde Ende (Morgen)", -4.0, Seite.MORGEN),
    Ereignis("goldenHourDawnStart", "Goldene Stunde Beginn (Morgen)", -1.0, Seite.MORGEN),
    Ereignis("sunriseStart", "Sonnenaufgang Beginn", -0.833, Seite.MORGEN),
    Ereignis("sunriseEnd", "Sonnenaufgang Ende", -0.3, Seite.MORGEN),
    Ereignis("goldenHourDawnEnd", "Goldene Stunde Ende (Morgen)", 6.0, Seite.MORGEN),
    Ereignis("solarNoon", "Sonnenhöchststand", None, Seite.MITTE),
    Ereignis("goldenHourDuskStart", "Goldene Stunde Beginn (Abend)", 6.0, Seite.ABEND),
    Ereignis("sunsetStart", "Sonnenuntergang Beginn", -0.3, Seite.ABEND),
    Ereignis("sunsetEnd", "Sonnenuntergang Ende", -0.833, Seite.ABEND),
    Ereignis("goldenHourDuskEnd", "Goldene Stunde Ende (Abend)", -1.0, Seite.ABEND),
    Ereignis("blueHourDuskStart", "Blaue Stunde Beginn (Abend)", -4.0, Seite.ABEND),
    Ereignis("civilDusk", "Bürgerliche Abenddämmerung", -6.0, Seite.ABEND),
    Ereignis("blueHourDuskEnd", "Blaue Stunde Ende (Abend)", -8.0, Seite.ABEND),
    Ereignis("nauticalDusk", "Nautische Abenddämmerung", -12.0, Seite.ABEND),
    Ereignis("astronomicalDusk", "Astronomische Abenddämmerung", -18.0, Seite.ABEND),
)

EREIGNIS_SCHLUESSEL: tuple[str, ...] = tuple(e.schluessel for e in EREIGNISSE)
_NACH_SCHLUESSEL: dict[str, Ereignis] = {e.schluessel: e for e in EREIGNISSE}


def ereignis(schluessel: str) -> Ereignis:
    """Ereignis-Beschreibung zum Schluessel (KeyError bei unbekanntem Schluessel)."""
    return _NACH_SCHLUESSEL[schluessel]


# --- Berechnung mit astral ----------------------------------------------------


def _ohne_brechung(winkel: float) -> float:
    """Winkel so vorverschieben, dass ``astral`` ihn als wahre Sonnenhoehe trifft.

    ``astral`` rechnet bei Zeitpunkten die Lichtbrechung immer dazu. Unsere Winkel meinen die wahre
    Hoehe (bei Auf- und Untergang ist die Brechung schon enthalten), sonst zaehlte sie doppelt.
    """
    zenit = 90.0 - winkel
    for _ in range(8):
        zenit = 90.0 - winkel - astral_sonne.refraction_at_zenith(zenit)
    return 90.0 - zenit


_ASTRAL_WINKEL: dict[str, float] = {
    e.schluessel: _ohne_brechung(e.winkel) for e in EREIGNISSE if e.winkel is not None
}


def sonnenstand(zeit: datetime, breitengrad: float, laengengrad: float) -> tuple[float, float]:
    """Sonnenstand zu einem Zeitpunkt: (Hoehe in Grad ueber dem Horizont, Richtung in Grad).

    Die Richtung wird wie bei Kompass und Fensterausrichtung von Norden im Uhrzeigersinn
    gemessen (0 = Nord, 90 = Ost, 180 = Sued, 270 = West). Ohne Lichtbrechung, passend zu den
    Sonnenereignissen oben.
    """
    ort = Observer(latitude=breitengrad, longitude=laengengrad)
    utc = zeit.astimezone(UTC)  # astral nimmt sonst den oertlichen Kalendertag zur UTC-Uhrzeit
    hoehe = astral_sonne.elevation(ort, utc, with_refraction=False)
    return hoehe, astral_sonne.azimuth(ort, utc) % 360.0


def ereignis_zeiten(
    tag: date,
    breitengrad: float,
    laengengrad: float,
    zeitzone: tzinfo,
) -> dict[str, datetime | None]:
    """Alle Ereignisse eines Kalendertags (Schluessel -> Zeitpunkt oder None).

    ``None``: Das Ereignis findet an diesem Tag/Ort nicht statt (z. B. astronomische
    Daemmerung im Sommer, Polartag/-nacht).
    """
    ort = Observer(latitude=breitengrad, longitude=laengengrad)
    # astral zaehlt in UTC-Tagen: weit oestlich oder westlich den Tag waehlen, dessen Mittag oertlich auf ``tag`` faellt
    rechentag = tag + (tag - astral_sonne.noon(ort, tag, tzinfo=zeitzone).date())
    mittag = astral_sonne.noon(ort, rechentag, tzinfo=zeitzone)
    ergebnis: dict[str, datetime | None] = {}
    for e in EREIGNISSE:
        if e.schluessel == "solarNoon":
            ergebnis[e.schluessel] = mittag
        elif e.schluessel == "nadir":
            ergebnis[e.schluessel] = (mittag.astimezone(UTC) - timedelta(hours=12)).astimezone(zeitzone)
        else:
            richtung = SunDirection.RISING if e.seite is Seite.MORGEN else SunDirection.SETTING
            try:
                ergebnis[e.schluessel] = astral_sonne.time_at_elevation(
                    ort, _ASTRAL_WINKEL[e.schluessel], rechentag, richtung, tzinfo=zeitzone
                )
            except ValueError:  # die Sonne erreicht diese Hoehe nicht
                ergebnis[e.schluessel] = None
    return ergebnis


def ereignis_zeit(
    schluessel: str,
    tag: date,
    breitengrad: float,
    laengengrad: float,
    zeitzone: tzinfo,
) -> datetime | None:
    """Zeitpunkt eines einzelnen Ereignisses (KeyError bei unbekanntem Schluessel)."""
    _NACH_SCHLUESSEL[schluessel]  # Schluessel pruefen
    return ereignis_zeiten(tag, breitengrad, laengengrad, zeitzone)[schluessel]


def ereignisse_umgebung(
    tag: date,
    breitengrad: float,
    laengengrad: float,
    zeitzone: tzinfo,
) -> dict[date, dict[str, datetime | None]]:
    """Ereignisse fuer Vortag, Tag und Folgetag (fuer Zeitfenster ueber Mitternacht)."""
    return {
        tag + timedelta(days=versatz): ereignis_zeiten(
            tag + timedelta(days=versatz), breitengrad, laengengrad, zeitzone
        )
        for versatz in (-1, 0, 1)
    }
