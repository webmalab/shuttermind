"""Tests: Zeitpunkt auswerten und Jahreszeit bestimmen."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.jahreszeit import (
    SOMMER,
    WINTER,
    bestimme_jahreszeit,
)
from custom_components.shuttermind.logic.modell import Zeitpunkt
from custom_components.shuttermind.logic.sonne import ereignis_zeiten
from custom_components.shuttermind.logic.zeitpunkt import (
    loese_zeitpunkt,
    zufallsversatz_min,
)

TZ = ZoneInfo("Europe/Berlin")
BERLIN = (52.52, 13.405)
TAG = date(2026, 11, 27)


def _ereignisse(tag=TAG):
    return ereignis_zeiten(tag, BERLIN[0], BERLIN[1], TZ)


# --- Zeitpunkt ---------------------------------------------------------------------


def test_uhrzeit():
    z = loese_zeitpunkt(Zeitpunkt("uhrzeit", "00:00"), TAG, _ereignisse(), TZ)
    assert z == datetime(2026, 11, 27, 0, 0, tzinfo=TZ)


def test_sonnenereignis_und_versatz():
    e = _ereignisse()
    basis = loese_zeitpunkt(Zeitpunkt("sonne", "blueHourDuskStart"), TAG, e, TZ)
    assert basis == e["blueHourDuskStart"]
    plus = loese_zeitpunkt(Zeitpunkt("sonne", "blueHourDuskStart", 30), TAG, e, TZ)
    minus = loese_zeitpunkt(Zeitpunkt("sonne", "blueHourDuskStart", -15), TAG, e, TZ)
    assert plus - basis == timedelta(minutes=30)
    assert basis - minus == timedelta(minutes=15)


def test_fruehestens_spaetestens():
    e = _ereignisse(date(2026, 6, 21))  # Sommer: Sonnenaufgang sehr früh
    tag = date(2026, 6, 21)
    frueh = loese_zeitpunkt(Zeitpunkt("sonne", "sunriseStart", fruehestens="07:30"), tag, e, TZ)
    assert frueh == datetime(2026, 6, 21, 7, 30, tzinfo=TZ)
    spaet = loese_zeitpunkt(Zeitpunkt("sonne", "sunsetEnd", spaetestens="20:00"), tag, e, TZ)
    assert spaet == datetime(2026, 6, 21, 20, 0, tzinfo=TZ)
    unveraendert = loese_zeitpunkt(Zeitpunkt("sonne", "solarNoon", fruehestens="07:30", spaetestens="20:00"), tag, e, TZ)
    assert unveraendert == e["solarNoon"]


def test_ereignis_existiert_nicht_ergibt_none():
    e = _ereignisse(date(2026, 6, 21))
    assert loese_zeitpunkt(Zeitpunkt("sonne", "astronomicalDawn"), date(2026, 6, 21), e, TZ) is None


def test_zufallsversatz_ist_stabil_und_begrenzt():
    werte = {zufallsversatz_min("buero|zeit", date(2026, 1, 1) + timedelta(days=i), 10) for i in range(200)}
    assert min(werte) >= -10 and max(werte) <= 10
    assert len(werte) > 5  # verteilt sich wirklich
    assert zufallsversatz_min("a", TAG, 10) == zufallsversatz_min("a", TAG, 10)
    assert zufallsversatz_min("a", TAG, 0) == 0
    assert zufallsversatz_min("a", TAG, 10) != zufallsversatz_min("b", TAG, 10) or True  # darf gleich sein


def test_zufallsversatz_wirkt_im_zeitpunkt_und_bleibt_gleich():
    zp = Zeitpunkt("uhrzeit", "20:00", zufall_min=10)
    a = loese_zeitpunkt(zp, TAG, {}, TZ, schluessel="buero|zeit")
    b = loese_zeitpunkt(zp, TAG, {}, TZ, schluessel="buero|zeit")
    assert a == b
    assert abs((a - datetime(2026, 11, 27, 20, 0, tzinfo=TZ)).total_seconds()) <= 600


def test_zeitpunkt_pruefung_zufall():
    assert Zeitpunkt("uhrzeit", "20:00", zufall_min=10).pruefe() == []
    assert Zeitpunkt("uhrzeit", "20:00", zufall_min=500).pruefe() != []
    assert Zeitpunkt.aus_dict(Zeitpunkt("uhrzeit", "20:00", zufall_min=7).zu_dict()).zufall_min == 7


# --- Jahreszeit -----------------------------------------------------------------------


def test_lange_tage_sommer_kurze_winter():
    assert bestimme_jahreszeit(tageslaenge_h=16).wert == SOMMER
    assert bestimme_jahreszeit(tageslaenge_h=8.2).wert == WINTER
    assert bestimme_jahreszeit(tageslaenge_h=14.5).wert == SOMMER  # Grenze zählt zum Sommer
    assert bestimme_jahreszeit(tageslaenge_h=9.5).wert == WINTER  # Grenze zählt zum Winter


def test_uebergangszeit_entscheidet_die_temperatur():
    assert bestimme_jahreszeit(tageslaenge_h=12, temperatur_7_tage=18).wert == SOMMER
    assert bestimme_jahreszeit(tageslaenge_h=12, temperatur_7_tage=15).wert == SOMMER
    assert bestimme_jahreszeit(tageslaenge_h=12, temperatur_7_tage=9).wert == WINTER


def test_fallback_winter_wenn_nichts_berechenbar():
    j = bestimme_jahreszeit()
    assert j.wert == WINTER and j.ist_fallback
    j = bestimme_jahreszeit(tageslaenge_h=12)
    assert j.wert == WINTER and j.ist_fallback and "Temperatur fehlt" in j.grund


def test_feste_einstellung():
    assert bestimme_jahreszeit("sommer", tageslaenge_h=8).wert == SOMMER
    assert bestimme_jahreszeit("winter", tageslaenge_h=16).wert == WINTER


def test_ueber_entitaet():
    assert bestimme_jahreszeit("entitaet", entitaet_zustand="on").wert == SOMMER
    assert bestimme_jahreszeit("entitaet", entitaet_zustand="winter").wert == WINTER
    j = bestimme_jahreszeit("entitaet", entitaet_zustand="unavailable", tageslaenge_h=16)
    assert j.wert == SOMMER and j.ist_fallback  # unbrauchbare Entität -> automatisch, als Fallback markiert


def test_schwellen_einstellbar():
    assert bestimme_jahreszeit(tageslaenge_h=13, sommer_ab_h=13).wert == SOMMER
    assert bestimme_jahreszeit(tageslaenge_h=12, temperatur_7_tage=10, temperatur_schwelle=8).wert == SOMMER


def test_echte_tageslaenge_berlin():
    tag_nov, tag_jun = date(2026, 11, 27), date(2026, 6, 21)
    e_nov, e_jun = _ereignisse(tag_nov), _ereignisse(tag_jun)
    laenge_nov = (e_nov["sunsetEnd"] - e_nov["sunriseStart"]).total_seconds() / 3600
    laenge_jun = (e_jun["sunsetEnd"] - e_jun["sunriseStart"]).total_seconds() / 3600
    assert bestimme_jahreszeit(tageslaenge_h=laenge_nov).wert == WINTER
    assert bestimme_jahreszeit(tageslaenge_h=laenge_jun).wert == SOMMER


# --- Ohne die Bibliothek „holidays“ darf nichts ausfallen --------------------------------------------


def test_ohne_holidays_zaehlen_nur_wochenenden_und_nichts_stuerzt_ab(monkeypatch):
    import sys
    from datetime import date

    from custom_components.shuttermind.logic import tagesart as modul
    from custom_components.shuttermind.logic.sonderzeitraum import feiertage_des_jahres

    warnungen: list[str] = []
    monkeypatch.setattr(modul._LOGGER, "warning", lambda text, *a, **k: warnungen.append(text))
    modul._feiertage.cache_clear()
    monkeypatch.setitem(sys.modules, "holidays", None)  # import holidays -> ImportError
    try:
        assert modul.tagesart(date(2026, 12, 25)) == modul.WERKTAG  # Freitag, Feiertag unbekannt
        assert modul.tagesart(date(2026, 12, 26)) == modul.FREI  # Samstag
        assert modul.feiertag_name(date(2026, 12, 25)) is None
        assert feiertage_des_jahres(2026) == {}
        assert any("holidays" in w for w in warnungen)
    finally:
        modul._feiertage.cache_clear()
