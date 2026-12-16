"""Tests der Sonnenereignis-Berechnung."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.shuttermind.logic.sonne import (
    EREIGNIS_SCHLUESSEL,
    EREIGNISSE,
    Seite,
    ereignis,
    ereignis_zeit,
    ereignis_zeiten,
    sonnenstand,
)

BERLIN = (52.52, 13.405)
TROMSOE = (69.65, 18.96)
TZ = ZoneInfo("Europe/Berlin")


def _zeiten(tag: date, ort=BERLIN):
    return ereignis_zeiten(tag, ort[0], ort[1], TZ)


def test_alle_ereignisse_der_alten_liste_vorhanden():
    erwartet = {
        "nadir", "astronomicalDawn", "nauticalDawn", "blueHourDawnStart", "civilDawn",
        "blueHourDawnEnd", "goldenHourDawnStart", "sunriseStart", "sunriseEnd",
        "goldenHourDawnEnd", "solarNoon", "goldenHourDuskStart", "sunsetStart",
        "sunsetEnd", "goldenHourDuskEnd", "blueHourDuskStart", "blueHourDuskEnd",
        "civilDusk", "nauticalDusk", "astronomicalDusk",
    }
    assert set(EREIGNIS_SCHLUESSEL) == erwartet
    assert len(EREIGNIS_SCHLUESSEL) == len(set(EREIGNIS_SCHLUESSEL))


def test_berlin_ende_november_plausibel():
    z = _zeiten(date(2026, 11, 27))
    aufgang, untergang = z["sunriseStart"], z["sunsetEnd"]
    assert aufgang is not None and untergang is not None
    # Berlin 27.11.: Aufgang ca. 07:47, Untergang ca. 15:59 (MEZ), Tageslaenge ca. 8 h 12 min
    assert aufgang.hour == 7 and 45 <= aufgang.minute <= 53
    assert (15, 57) <= (untergang.hour, untergang.minute) <= (16, 3)
    laenge = (untergang - aufgang).total_seconds() / 60
    assert 8 * 60 + 8 <= laenge <= 8 * 60 + 16
    assert aufgang.tzinfo is not None


def test_reihenfolge_morgen_und_abend_aufsteigend():
    z = _zeiten(date(2026, 3, 20))
    morgen = [e.schluessel for e in EREIGNISSE if e.seite is Seite.MORGEN]
    abend = [e.schluessel for e in EREIGNISSE if e.seite is Seite.ABEND]
    for gruppe in (morgen, abend):
        zeiten = [z[k] for k in gruppe]
        assert all(t is not None for t in zeiten)
        assert zeiten == sorted(zeiten), gruppe
    assert z[morgen[-1]] < z["solarNoon"] < z[abend[0]]


def test_nadir_liegt_um_mitternacht():
    t = ereignis_zeit("nadir", date(2026, 11, 27), *BERLIN, TZ)
    assert t is not None
    mitternacht = datetime(2026, 11, 27, 0, 0, tzinfo=TZ)
    assert abs((t - mitternacht).total_seconds()) < 3 * 3600


def test_ereignis_faellt_aus_wenn_sonne_nie_so_tief_steht():
    # Berlin Mitte Juni: Sonne sinkt nicht unter ca. -14 Grad -> keine astronomische Daemmerung
    assert ereignis_zeit("astronomicalDawn", date(2026, 6, 21), *BERLIN, TZ) is None
    assert ereignis_zeit("astronomicalDusk", date(2026, 6, 21), *BERLIN, TZ) is None
    assert ereignis_zeit("sunriseStart", date(2026, 6, 21), *BERLIN, TZ) is not None


def test_polartag_und_polarnacht_ohne_absturz():
    sommer = _zeiten(date(2026, 6, 21), TROMSOE)
    winter = _zeiten(date(2026, 12, 21), TROMSOE)
    assert sommer["sunriseStart"] is None and sommer["sunsetEnd"] is None
    assert winter["sunriseStart"] is None and winter["sunsetEnd"] is None


def test_unbekannter_schluessel():
    with pytest.raises(KeyError):
        ereignis_zeit("gibtsNicht", date(2026, 1, 1), *BERLIN, TZ)


# --- Sonnenstand (Hoehe und Richtung) ---------------------------------------------------------


def test_sonnenstand_plausible_werte():
    zone = ZoneInfo("Europe/Berlin")
    tag = datetime(2026, 6, 21).date()
    mittag = ereignis_zeiten(tag, 52.52, 13.405, zone)["solarNoon"]
    hoehe, azimut = sonnenstand(mittag, 52.52, 13.405)
    assert abs(hoehe - (90 - 52.52 + 23.44)) < 0.5  # Sonnenhöchststand zur Sonnenwende
    assert abs(azimut - 180) < 1.0  # genau im Süden
    nacht = sonnenstand(datetime(2026, 12, 21, 0, 0, tzinfo=zone), 52.52, 13.405)
    assert nacht[0] < -10  # Sonne weit unter dem Horizont
    morgens = sonnenstand(datetime(2026, 6, 21, 7, 0, tzinfo=zone), 52.52, 13.405)
    abends = sonnenstand(datetime(2026, 6, 21, 19, 0, tzinfo=zone), 52.52, 13.405)
    assert 60 < morgens[1] < 120 and 240 < abends[1] < 300  # Osten morgens, Westen abends


@pytest.mark.parametrize("tag", [date(2026, 1, 15), date(2026, 3, 20), date(2026, 6, 21), date(2026, 9, 23)])
def test_zum_ereignis_steht_die_sonne_im_genannten_winkel(tag):
    """Faellt auf, wenn die Lichtbrechung doppelt zaehlt (Auf- und Untergang laegen Minuten daneben)."""
    for schluessel, zeit in ereignis_zeiten(tag, 49.0, 11.0, TZ).items():
        winkel = ereignis(schluessel).winkel
        if winkel is None or zeit is None:
            continue
        assert abs(sonnenstand(zeit, 49.0, 11.0)[0] - winkel) < 0.25, (schluessel, zeit)


@pytest.mark.parametrize(("tag", "schluessel", "bisher"), [
    (date(2026, 1, 15), "sunriseStart", (8, 6)),
    (date(2026, 6, 21), "civilDawn", (4, 30)),
    (date(2026, 8, 15), "civilDusk", (21, 10)),
    (date(2026, 9, 23), "sunsetEnd", (19, 15)),
    (date(2026, 12, 21), "sunsetEnd", (16, 22)),
])
def test_zeiten_nahe_am_frueheren_verfahren(tag, schluessel, bisher):
    """Der Wechsel auf astral darf bestehende Einstellungen nur um wenige Minuten verschieben."""
    zeit = ereignis_zeit(schluessel, tag, 49.0, 11.0, TZ)
    erwartet = datetime(tag.year, tag.month, tag.day, *bisher, tzinfo=TZ)
    assert abs((zeit - erwartet).total_seconds()) < 4 * 60


@pytest.mark.parametrize(("breite", "laenge", "zone"), [
    (1.87, -157.4, "Pacific/Kiritimati"),  # UTC+14 bei westlicher Laenge
    (-36.85, 174.76, "Pacific/Auckland"),
    (21.3, -157.85, "Pacific/Honolulu"),
])
def test_ereignisse_gehoeren_zum_verlangten_kalendertag(breite, laenge, zone):
    tag = date(2026, 3, 20)
    zeiten = ereignis_zeiten(tag, breite, laenge, ZoneInfo(zone))
    for schluessel in ("sunriseStart", "solarNoon", "sunsetEnd"):
        assert zeiten[schluessel].date() == tag, (schluessel, zeiten[schluessel])
