"""Tests des Sonderzeitraums (Weihnachten und Co.)."""
from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.modell import Rollladen, Zeitpunkt
from custom_components.shuttermind.logic.sonderzeitraum import (
    TERMINE,
    SonderzeitraumEinstellungen,
    Tag,
    feiertage_des_jahres,
    ostersonntag,
    werte_sonderzeitraum_aus,
)
from custom_components.shuttermind.logic.sonne import ereignis_zeiten

TZ = ZoneInfo("Europe/Berlin")


@lru_cache(maxsize=64)
def _ereignisse(tag: date):
    return ereignis_zeiten(tag, 52.52, 13.405, TZ)


def _um(tag: date, stunde: int, minute: int = 0) -> datetime:
    return datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=TZ)


def _weihnachten(**kw) -> SonderzeitraumEinstellungen:
    """Ab 1. Advent bis 6. Januar: 16:00 bis Mitternacht offen halten (100 %)."""
    return SonderzeitraumEinstellungen(
        start=Tag("termin", "advent1"), ende=Tag("termin", "dreikoenige"),
        von=Zeitpunkt("uhrzeit", "16:00"), bis=Zeitpunkt("uhrzeit", "00:00"), position=100, **kw,
    )


def _auswerten(einst, jetzt):
    return werte_sonderzeitraum_aus(einst, jetzt, _ereignisse, TZ, "DE", "NW", "buero")


# --- Termine ----------------------------------------------------------------------------


def test_ostern_bekannte_jahre():
    assert ostersonntag(2024) == date(2024, 3, 31)
    assert ostersonntag(2025) == date(2025, 4, 20)
    assert ostersonntag(2026) == date(2026, 4, 5)


def test_advent_termine():
    assert TERMINE["advent1"][1](2026) == date(2026, 11, 29)  # Sonntag
    assert TERMINE["advent4"][1](2026) == date(2026, 12, 20)
    assert TERMINE["advent4"][1](2023) == date(2023, 12, 24)  # Heiligabend ist 4. Advent
    assert TERMINE["advent1"][1](2025) == date(2025, 11, 30)
    for jahr in range(2020, 2035):
        assert TERMINE["advent1"][1](jahr).weekday() == 6


def test_weitere_termine():
    assert TERMINE["karfreitag"][1](2026) == date(2026, 4, 3)
    assert TERMINE["pfingstmontag"][1](2026) == date(2026, 5, 25)
    assert TERMINE["himmelfahrt"][1](2026) == date(2026, 5, 14)
    assert TERMINE["silvester"][1](2026) == date(2026, 12, 31)


def test_feiertage_der_bibliothek_auf_deutsch():
    f = feiertage_des_jahres(2026, "DE", "NW")
    assert f["Erster Weihnachtstag"] == date(2026, 12, 25)
    assert f["Fronleichnam"] == date(2026, 6, 4)  # NW ja
    assert "Fronleichnam" not in feiertage_des_jahres(2026, "DE", "BE")  # Berlin nein
    assert feiertage_des_jahres(2026, "XX") == {}


def test_tag_im_jahr_mit_versatz_und_feiertag():
    assert Tag("termin", "silvester", -1).im_jahr(2026) == date(2026, 12, 30)
    assert Tag("datum", "03-15").im_jahr(2027) == date(2027, 3, 15)
    assert Tag("datum", "2026-07-01").im_jahr(2026) == date(2026, 7, 1)
    assert Tag("datum", "2026-07-01").im_jahr(2027) is None  # volles Datum gilt nur 2026
    assert Tag("feiertag", "Karfreitag").im_jahr(2026, "DE", "NW") == date(2026, 4, 3)
    assert Tag("feiertag", "Gibts nicht").im_jahr(2026, "DE", "NW") is None
    assert Tag("datum", "02-30").im_jahr(2026) is None


def test_tag_pruefung():
    assert Tag("termin", "advent1").pruefe("T") == []
    assert Tag("termin", "nixda").pruefe("T") != []
    assert Tag("datum", "13-45").pruefe("T") != []
    assert Tag("datum", "12-24").pruefe("T") == []
    assert Tag("datum", "kaputt").pruefe("T") != []
    assert Tag("feiertag", "").pruefe("T") != []
    assert Tag("termin", "advent1", 500).pruefe("T") != []


# --- Beispiel Weihnachten ------------------------------------------------------


def test_vor_dem_ersten_advent_nichts():
    r = _auswerten(_weihnachten(), _um(date(2026, 11, 28), 20))  # Samstag vor dem 1. Advent
    assert r.aktiv is False


def test_ab_erstem_advent_abends_offen_halten():
    r = _auswerten(_weihnachten(), _um(date(2026, 11, 29), 20))
    assert r.aktiv and r.position == 100 and r.phase == "fenster"
    assert r.naechste_aenderung == _um(date(2026, 11, 30), 0)  # Fenster endet um Mitternacht


def test_vor_16_uhr_und_nach_mitternacht_inaktiv():
    assert _auswerten(_weihnachten(), _um(date(2026, 12, 5), 15, 59)).aktiv is False
    assert _auswerten(_weihnachten(), _um(date(2026, 12, 5), 16, 0)).aktiv is True
    assert _auswerten(_weihnachten(), _um(date(2026, 12, 6), 0, 0)).aktiv is False  # ab 0:00 übernehmen Zeit/Schlummer
    assert _auswerten(_weihnachten(), _um(date(2026, 12, 6), 3)).aktiv is False


def test_ueber_den_jahreswechsel_bis_dreikoenige():
    assert _auswerten(_weihnachten(), _um(date(2026, 12, 31), 23)).aktiv is True
    assert _auswerten(_weihnachten(), _um(date(2027, 1, 6), 18)).aktiv is True
    assert _auswerten(_weihnachten(), _um(date(2027, 1, 7), 18)).aktiv is False  # Zeitraum vorbei
    assert _auswerten(_weihnachten(), _um(date(2027, 1, 3), 18)).aktiv is True


def test_naechste_aenderung_vor_dem_zeitraum():
    r = _auswerten(_weihnachten(), _um(date(2026, 11, 20), 12))
    assert r.aktiv is False
    assert r.naechste_aenderung == _um(date(2026, 11, 29), 16)
    assert r.naechste_aenderung_text == "Sonderzeitraum beginnt"


def test_naechste_aenderung_im_sommer_ist_naechster_advent():
    r = _auswerten(_weihnachten(), _um(date(2027, 7, 1), 12))
    assert r.aktiv is False and r.naechste_aenderung == _um(date(2027, 11, 28), 16)


# --- Fenster ueber Mitternacht, Sonnenereignisse ----------------------------------------------


def test_fenster_ueber_mitternacht_gehoert_zum_starttag():
    einst = SonderzeitraumEinstellungen(
        start=Tag("datum", "12-24"), ende=Tag("datum", "12-24"),
        von=Zeitpunkt("uhrzeit", "22:00"), bis=Zeitpunkt("uhrzeit", "06:00"), position=0,
    )
    assert _auswerten(einst, _um(date(2026, 12, 24), 23)).aktiv is True
    assert _auswerten(einst, _um(date(2026, 12, 25), 5)).aktiv is True  # nach Mitternacht, Fenster vom 24.
    assert _auswerten(einst, _um(date(2026, 12, 25), 7)).aktiv is False
    assert _auswerten(einst, _um(date(2026, 12, 23), 23)).aktiv is False


def test_fenster_mit_sonnenereignis():
    einst = SonderzeitraumEinstellungen(
        start=Tag("datum", "12-01"), ende=Tag("datum", "12-31"),
        von=Zeitpunkt("sonne", "blueHourDuskStart"), bis=Zeitpunkt("uhrzeit", "23:30"), position=40,
    )
    tag = date(2026, 12, 10)
    beginn = _ereignisse(tag)["blueHourDuskStart"]
    assert _auswerten(einst, beginn).aktiv is True
    assert _auswerten(einst, _um(tag, 12)).aktiv is False


def test_sonnenereignis_fehlt_ergibt_inaktiv():
    einst = SonderzeitraumEinstellungen(
        start=Tag("datum", "06-01"), ende=Tag("datum", "06-30"),
        von=Zeitpunkt("sonne", "astronomicalDusk"), bis=Zeitpunkt("uhrzeit", "23:59"),
    )
    assert _auswerten(einst, _um(date(2026, 6, 21), 23, 30)).aktiv is False  # im Juni gibt es das nicht


# --- Einmalig / jaehrlich -------------------------------------------------------------------------


def test_einmalig_laeuft_ab_und_meldet_abgelaufen():
    einst = SonderzeitraumEinstellungen(
        start=Tag("datum", "2026-07-01"), ende=Tag("datum", "2026-07-14"), jaehrlich=False,
        von=Zeitpunkt("uhrzeit", "10:00"), bis=Zeitpunkt("uhrzeit", "18:00"), position=0,
    )
    assert _auswerten(einst, _um(date(2026, 7, 5), 12)).aktiv is True
    vor = _auswerten(einst, _um(date(2026, 6, 20), 12))
    assert vor.aktiv is False and vor.abgelaufen is False
    nach = _auswerten(einst, _um(date(2026, 7, 15), 12))
    assert nach.aktiv is False and nach.abgelaufen is True


def test_jaehrlich_wiederholt_sich():
    einst = SonderzeitraumEinstellungen(
        start=Tag("datum", "07-01"), ende=Tag("datum", "07-14"), jaehrlich=True,
        von=Zeitpunkt("uhrzeit", "10:00"), bis=Zeitpunkt("uhrzeit", "18:00"), position=0,
    )
    assert _auswerten(einst, _um(date(2026, 7, 5), 12)).aktiv is True
    assert _auswerten(einst, _um(date(2031, 7, 5), 12)).aktiv is True
    assert _auswerten(einst, _um(date(2031, 7, 15), 12)).abgelaufen is False


# --- Einstellungen ---------------------------------------------------------------------------------


def test_einstellungen_rundreise_pruefung_und_modus_register():
    einst = _weihnachten()
    daten = einst.zu_dict()
    assert SonderzeitraumEinstellungen.aus_dict(daten).zu_dict() == daten
    assert einst.pruefe() == []
    einst.position = 120
    einst.von = Zeitpunkt("uhrzeit", "25:00")
    assert len(einst.pruefe()) == 2
    rollladen = {
        "name": "Büro", "cover": {"entity_id": "cover.buero"},
        "modi": [{"id": "weihnachten", "typ": "sonderzeitraum", "name": "Weihnachten", "einstellungen": daten}],
    }
    assert Rollladen.aus_dict(rollladen).pruefe() == []
    rollladen["modi"][0]["einstellungen"] = {**daten, "position": 999}
    assert any("Position" in t for t in Rollladen.aus_dict(rollladen).pruefe())


def test_ist_im_zeitraum_zaehlt_nur_das_datum_nicht_die_uhrzeit():
    from custom_components.shuttermind.logic.sonderzeitraum import ist_im_zeitraum

    einst = _weihnachten()  # 1. Advent (2026: 29.11.) bis 6. Januar
    assert not ist_im_zeitraum(einst, date(2026, 11, 28), "DE", "NW")
    assert ist_im_zeitraum(einst, date(2026, 11, 29), "DE", "NW")  # erster Tag, auch wenn das Fenster erst 16:00 beginnt
    assert ist_im_zeitraum(einst, date(2026, 12, 24), "DE", "NW")
    assert ist_im_zeitraum(einst, date(2027, 1, 6), "DE", "NW")  # über den Jahreswechsel
    assert not ist_im_zeitraum(einst, date(2027, 1, 7), "DE", "NW")
    assert not ist_im_zeitraum(einst, date(2026, 7, 1), "DE", "NW")


def test_karte_nur_im_zeitraum_ist_einstellung_mit_standard_an():
    assert SonderzeitraumEinstellungen.aus_dict({}).karte_nur_im_zeitraum is True
    aus = SonderzeitraumEinstellungen.aus_dict({"karte_nur_im_zeitraum": False})
    assert aus.karte_nur_im_zeitraum is False
    assert SonderzeitraumEinstellungen.aus_dict(aus.zu_dict()).karte_nur_im_zeitraum is False
