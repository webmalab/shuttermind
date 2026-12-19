"""Tests des Zeit-Modus (Büro und Erweiterungen)."""
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.modell import Zeitpunkt
from custom_components.shuttermind.logic.sonne import ereignis_zeiten
from custom_components.shuttermind.logic.tagesart import (
    FREI,
    WERKTAG,
    feiertag_name,
    tagesart,
)
from custom_components.shuttermind.logic.zeit import (
    Auffahren,
    Plan,
    ZeitEinstellungen,
    Zufahren,
    werte_zeit_aus,
)

TZ = ZoneInfo("Europe/Berlin")
BERLIN = (52.52, 13.405)


@lru_cache(maxsize=64)
def _ereignisse(tag: date):
    return ereignis_zeiten(tag, BERLIN[0], BERLIN[1], TZ)


def _tagesart(tag: date) -> str:
    return tagesart(tag, "DE", "BE")


def _buero() -> ZeitEinstellungen:
    """Büro: Winter zu ab blueHourDuskStart (0 %), auf ab goldenHourDawnEnd (ohne aktives Auffahren), Sommer aus."""
    return ZeitEinstellungen(
        sommer=Plan(aktiv=False),
        winter=Plan(
            zufahren=Zufahren(Zeitpunkt("sonne", "blueHourDuskStart"), 0),
            auffahren=Auffahren(aktiv=False, zeitpunkt=Zeitpunkt("sonne", "goldenHourDawnEnd")),
        ),
    )


def _um(tag: date, stunde: int, minute: int = 0) -> datetime:
    return datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=TZ)


def _auswerten(einst, jetzt, jahreszeit="winter", alternative=False):
    return werte_zeit_aus(einst, jetzt, jahreszeit, _ereignisse, _tagesart, TZ, alternative, "buero")


# --- Tagesart ---------------------------------------------------------------------


def test_tagesart_wochenende_und_feiertag():
    assert tagesart(date(2026, 11, 27)) == WERKTAG  # Freitag
    assert tagesart(date(2026, 11, 28)) == FREI  # Samstag
    assert tagesart(date(2026, 12, 25)) == FREI  # 1. Weihnachtstag (Freitag)
    assert tagesart(date(2026, 1, 1)) == FREI
    assert feiertag_name(date(2026, 12, 25), "DE", "BE") is not None


def test_tagesart_bundeslandabhaengig_und_ueberstimmung():
    # Reformationstag (31.10.) ist nur in manchen Bundesländern frei: Brandenburg ja, Berlin nein
    assert tagesart(date(2026, 10, 30)) == WERKTAG  # Freitag, kein Feiertag
    assert tagesart(date(2025, 10, 31), "DE", "BB") == FREI
    assert tagesart(date(2025, 10, 31), "DE", "BE") == WERKTAG
    assert tagesart(date(2026, 11, 28), ueberstimmung=True) == WERKTAG
    assert tagesart(date(2026, 11, 27), ueberstimmung=False) == FREI


def test_tagesart_unbekanntes_land_stuerzt_nicht_ab():
    assert tagesart(date(2026, 11, 27), "XX", "YY") == WERKTAG
    assert tagesart(date(2026, 11, 28), "XX", "YY") == FREI


# --- Büro-Winter -----------------------------------------------------------------


def test_abends_nach_blauer_stunde_zu():
    tag = date(2026, 11, 27)
    zu_um = _ereignisse(tag)["blueHourDuskStart"]
    vorher = _auswerten(_buero(), zu_um - timedelta(minutes=5))
    assert vorher.aktiv is False  # tagsüber nichts melden
    nachher = _auswerten(_buero(), _um(tag, 20))
    assert nachher.aktiv and nachher.position == 0 and nachher.phase == "zu"


def test_nach_mitternacht_bleibt_zu():
    nacht = _auswerten(_buero(), _um(date(2026, 11, 28), 3))
    assert nacht.aktiv and nacht.position == 0


def test_morgens_nach_goldener_stunde_inaktiv():
    morgens = _auswerten(_buero(), _um(date(2026, 11, 28), 10))
    assert morgens.aktiv is False and morgens.phase == "auf"
    assert "Standardposition" in morgens.grund


def test_morgens_vor_goldener_stunde_noch_zu():
    frueh = _auswerten(_buero(), _um(date(2026, 11, 28), 7))
    assert frueh.aktiv and frueh.position == 0


def test_sommer_plan_aus_buero_meldet_nie():
    for stunde in (3, 12, 23):
        assert _auswerten(_buero(), _um(date(2026, 6, 21), stunde), "sommer").aktiv is False


def test_naechste_aenderung():
    tag = date(2026, 11, 27)
    mittag = _auswerten(_buero(), _um(tag, 12))
    assert mittag.naechste_aenderung == _ereignisse(tag)["blueHourDuskStart"]
    assert mittag.naechste_aenderung_text == "Zufahren"
    nachts = _auswerten(_buero(), _um(tag, 20))
    assert nachts.naechste_aenderung == _ereignisse(date(2026, 11, 28))["goldenHourDawnEnd"]
    assert nachts.naechste_aenderung_text == "Auffahren"


# --- Aktives Auffahren, alternative Position ------------------------------------------


def test_aktives_auffahren_haelt_position_bis_zum_abend():
    einst = _buero()
    einst.winter.auffahren = Auffahren(aktiv=True, zeitpunkt=Zeitpunkt("uhrzeit", "08:00"), position=70)
    tag = date(2026, 11, 27)
    assert _auswerten(einst, _um(tag, 10)).position == 70
    assert _auswerten(einst, _um(tag, 22)).position == 0


def test_alternative_zufahr_position_bei_bedingung():
    einst = _buero()
    einst.winter.zufahren.alternative_position = 50
    assert _auswerten(einst, _um(date(2026, 11, 27), 20), alternative=False).position == 0
    r = _auswerten(einst, _um(date(2026, 11, 27), 20), alternative=True)
    assert r.position == 50 and "alternative" in r.grund


# --- Freie Tage --------------------------------------------------------------------------


def _mit_frei(art: str, zeit="09:00") -> ZeitEinstellungen:
    einst = ZeitEinstellungen(
        winter=Plan(
            zufahren=Zufahren(Zeitpunkt("uhrzeit", "20:00"), 0),
            auffahren=Auffahren(
                aktiv=False, zeitpunkt=Zeitpunkt("uhrzeit", "07:00"),
                frei_art=art, frei_zeitpunkt=Zeitpunkt("uhrzeit", zeit),
            ),
        )
    )
    return einst


def test_wochenende_spaeter_auffahren():
    einst = _mit_frei("spaeter", "09:00")
    sa = date(2026, 11, 28)
    assert _auswerten(einst, _um(sa, 8)).aktiv is True  # noch zu
    assert _auswerten(einst, _um(sa, 9, 30)).aktiv is False  # ab 09:00 frei
    mo = date(2026, 11, 30)
    assert _auswerten(einst, _um(mo, 6)).aktiv is True
    assert _auswerten(einst, _um(mo, 7, 30)).aktiv is False  # Werktag: 07:00


def test_wochenende_gar_nicht_auffahren_haelt_zu_bis_montag():
    einst = _mit_frei("nicht")
    fr = date(2026, 11, 27)
    assert _auswerten(einst, _um(fr, 21)).aktiv is True
    assert _auswerten(einst, _um(date(2026, 11, 28), 14)).aktiv is True  # Samstag nachmittags noch zu
    assert _auswerten(einst, _um(date(2026, 11, 29), 12)).aktiv is True  # Sonntag mittags noch zu
    assert _auswerten(einst, _um(date(2026, 11, 30), 8)).aktiv is False  # Montag früh: Werktag, 07:00 auf


def test_feiertag_wie_wochenende():
    einst = _mit_frei("spaeter", "10:00")
    weihnachten = date(2026, 12, 25)  # Freitag, Feiertag
    assert _auswerten(einst, _um(weihnachten, 9)).aktiv is True
    assert _auswerten(einst, _um(weihnachten, 11)).aktiv is False


# --- Sonderfälle ---------------------------------------------------------------------------


def test_ereignis_fehlt_modus_inaktiv():
    einst = ZeitEinstellungen(
        winter=Plan(zufahren=Zufahren(Zeitpunkt("sonne", "astronomicalDusk"), 0),
                    auffahren=Auffahren(zeitpunkt=Zeitpunkt("sonne", "astronomicalDawn")))
    )
    r = _auswerten(einst, _um(date(2026, 6, 21), 23), "winter")
    assert r.aktiv is False and r.phase == "keine"


def test_einstellungen_rundreise_und_pruefung():
    einst = _buero()
    daten = einst.zu_dict()
    assert ZeitEinstellungen.aus_dict(daten).zu_dict() == daten
    assert einst.pruefe() == []
    einst.winter.zufahren.position = 150
    einst.winter.auffahren.frei_art = "irgendwann"
    einst.jahreszeit_modus = "entitaet"
    fehler = einst.pruefe()
    assert any("Zufahr-Position" in t for t in fehler)
    assert any("freien Tagen" in t for t in fehler)
    assert any("Entität fehlt" in t for t in fehler)


def test_sommer_wie_winter_kopiert_den_winter_plan():
    d = ZeitEinstellungen().zu_dict()
    d["plaene"]["winter"]["zufahren"]["position"] = 17
    d["plaene"]["sommer"]["zufahren"]["position"] = 99
    d["sommer_wie_winter"] = True
    e = ZeitEinstellungen.aus_dict(d)
    assert e.sommer.zufahren.position == 17
    assert e.sommer.aktiv == e.winter.aktiv
    assert e.zu_dict()["sommer_wie_winter"] is True
    # nur ein echtes True schaltet es ein (kein Text „false“)
    d["sommer_wie_winter"] = "false"
    assert ZeitEinstellungen.aus_dict(d).sommer.zufahren.position == 99
    # ohne die Option bleibt der eigene Sommer-Plan
    d["sommer_wie_winter"] = False
    assert ZeitEinstellungen.aus_dict(d).sommer.zufahren.position == 99
