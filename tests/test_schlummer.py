"""Schlummermodus: reine Logik (Auslöser, Gültigkeit, Latch-Zustand, Protokoll)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.modell import Rollladen, Zeitpunkt
from custom_components.shuttermind.logic.schlummer import (
    PROTOKOLL_LAENGE,
    SchlummerEinstellungen,
    SchlummerPlan,
    SchlummerZustand,
    ausloeser_gueltig,
    ende_zeitpunkt,
    gueltig_bis,
    letzter_ausloeser,
    naechster_ausloeser,
)
from custom_components.shuttermind.logic.sonne import ereignis_zeiten

TZ = ZoneInfo("Europe/Berlin")


def _ereignisse(tag):
    return ereignis_zeiten(tag, 52.52, 13.405, TZ)


def _t(tag, stunde, minute=0):
    return datetime(2026, 11, tag, stunde, minute, tzinfo=TZ)


def test_standardwerte_und_rundreise():
    e = SchlummerEinstellungen.aus_dict({})
    assert e.sommer.zeitpunkte[0].wert == "blueHourDawnStart"
    assert e.winter.zeitpunkte[0].wert == "blueHourDuskStart"
    assert e.gueltig_bis == "goldenHourDawnEnd" and e.ende is None and e.aufheben_bei_manuell is True
    assert e.pruefe() == []
    assert SchlummerEinstellungen.aus_dict(e.zu_dict()).zu_dict() == e.zu_dict()


def test_pruefung_meldet_fehler_auf_deutsch():
    e = SchlummerEinstellungen.aus_dict({"plaene": {"winter": {"zeitpunkte": [], "position": 150}}, "gueltig_bis": "x"})
    texte = " | ".join(e.pruefe())
    assert "Position muss zwischen 0 und 100" in texte
    assert "mindestens ein Zufahr-Zeitpunkt" in texte
    assert "unbekanntes Sonnenereignis" in texte
    # ausgeschalteter Plan braucht keinen Zeitpunkt
    ok = SchlummerEinstellungen.aus_dict({"plaene": {"winter": {"aktiv": False, "zeitpunkte": []}}})
    assert ok.pruefe() == []


def test_modus_pruefer_ist_angemeldet():
    rollladen = Rollladen.aus_dict({
        "name": "K", "cover": {"entity_id": "cover.k"},
        "modi": [{"id": "schlummer", "typ": "schlummer", "name": "Schlummermodus", "einstellungen": {"gueltig_bis": "gibts_nicht"}}],
    })
    assert any("Gültig bis" in f for f in rollladen.pruefe())


def test_letzter_und_naechster_ausloeser():
    plan = SchlummerPlan(zeitpunkte=[Zeitpunkt(art="uhrzeit", wert="20:00")])
    assert letzter_ausloeser(plan, _t(27, 14), _ereignisse, TZ) == _t(26, 20)
    assert letzter_ausloeser(plan, _t(27, 21), _ereignisse, TZ) == _t(27, 20)
    assert naechster_ausloeser(plan, _t(27, 14), _ereignisse, TZ) == _t(27, 20)
    assert letzter_ausloeser(SchlummerPlan(aktiv=False, zeitpunkte=plan.zeitpunkte), _t(27, 21), _ereignisse, TZ) is None


def test_mehrere_zeitpunkte_je_jahreszeit():
    plan = SchlummerPlan(zeitpunkte=[Zeitpunkt(art="uhrzeit", wert="05:00"), Zeitpunkt(art="uhrzeit", wert="21:00")])
    assert letzter_ausloeser(plan, _t(27, 12), _ereignisse, TZ) == _t(27, 5)
    assert letzter_ausloeser(plan, _t(27, 22), _ereignisse, TZ) == _t(27, 21)
    assert naechster_ausloeser(plan, _t(27, 12), _ereignisse, TZ) == _t(27, 21)


def test_abend_ausloeser_gilt_bis_goldene_stunde_ende_am_morgen():
    einst = SchlummerEinstellungen()
    abend = _t(27, 17)
    morgen = _ereignisse(datetime(2026, 11, 28).date())["goldenHourDawnEnd"]
    assert gueltig_bis(abend, einst.gueltig_bis, _ereignisse, TZ) == morgen
    assert ausloeser_gueltig(abend, _t(27, 23), einst, _ereignisse, TZ)  # Nacht
    assert ausloeser_gueltig(abend, _t(28, 7), einst, _ereignisse, TZ)  # früher Morgen
    assert not ausloeser_gueltig(abend, _t(28, 10), einst, _ereignisse, TZ)  # nach der Goldenen Stunde verfallen
    assert not ausloeser_gueltig(abend, _t(28, 13), einst, _ereignisse, TZ)
    # einstellbar: bis zum Sonnenhöchststand
    mittag = SchlummerEinstellungen(gueltig_bis="solarNoon")
    assert ausloeser_gueltig(abend, _t(28, 10), mittag, _ereignisse, TZ)
    assert not ausloeser_gueltig(abend, _t(28, 13), mittag, _ereignisse, TZ)
    assert not ausloeser_gueltig(abend, _t(27, 16), einst, _ereignisse, TZ)  # noch nicht eingetreten
    assert not ausloeser_gueltig(None, _t(27, 23), einst, _ereignisse, TZ)


def test_frueh_ausloeser_gilt_bis_zur_goldenen_stunde_am_selben_morgen():
    einst = SchlummerEinstellungen()
    frueh = _t(27, 4)
    assert ausloeser_gueltig(frueh, _t(27, 7), einst, _ereignisse, TZ)
    assert not ausloeser_gueltig(frueh, _t(27, 10), einst, _ereignisse, TZ)
    assert not ausloeser_gueltig(frueh, _t(27, 13), einst, _ereignisse, TZ)  # Neustart am Nachmittag: nicht rückwirkend


def test_verbrauchter_ausloeser_setzt_nicht_neu():
    einst = SchlummerEinstellungen()
    abend = _t(27, 17)
    assert not ausloeser_gueltig(abend, _t(27, 23), einst, _ereignisse, TZ, verbraucht_ab=abend)
    naechster = _t(28, 17)
    assert ausloeser_gueltig(naechster, _t(28, 20), einst, _ereignisse, TZ, verbraucht_ab=abend)


def test_automatisches_ende():
    einst = SchlummerEinstellungen(ende=Zeitpunkt(art="uhrzeit", wert="08:00"))
    assert ende_zeitpunkt(einst, _t(27, 17), _ereignisse, TZ) == _t(28, 8)
    assert ende_zeitpunkt(einst, _t(28, 6), _ereignisse, TZ) == _t(28, 8)
    assert ende_zeitpunkt(SchlummerEinstellungen(), _t(27, 17), _ereignisse, TZ) is None


def test_zustand_setzen_aufheben_protokoll_und_rundreise():
    z = SchlummerZustand()
    jetzt = _t(27, 20)
    assert z.hebe_auf(jetzt, "nichts da") is False and z.protokoll == []
    z.setze(jetzt, _t(27, 17), 0)
    assert z.latch.position == 0
    assert z.hebe_auf(jetzt + timedelta(hours=1), "Handbedienung", verbrauchen=True) is True
    assert z.latch is None and z.verbraucht_ab == _t(27, 17)
    assert [p["ereignis"] for p in z.protokoll] == ["gesetzt", "aufgehoben"]
    assert z.protokoll[1]["grund"] == "Handbedienung"
    kopie = SchlummerZustand.aus_dict(z.zu_dict())
    assert kopie.zu_dict() == z.zu_dict()


def test_reset_vergisst_alles_und_protokolliert():
    z = SchlummerZustand()
    z.setze(_t(27, 20), _t(27, 17), 0)
    z.verbraucht_ab = _t(26, 17)
    z.war_gewinner = True
    z.vergiss_alles(_t(27, 21), "Reset")
    assert z.latch is None and z.verbraucht_ab is None and z.war_gewinner is False
    assert z.protokoll[-1] == {"zeit": _t(27, 21).isoformat(), "ereignis": "aufgehoben", "grund": "Reset"}


def test_protokoll_ist_begrenzt():
    z = SchlummerZustand()
    for i in range(PROTOKOLL_LAENGE + 10):
        z.logge(_t(27, 12), "gesetzt", f"Grund {i}")
    assert len(z.protokoll) == PROTOKOLL_LAENGE
    assert z.protokoll[-1]["grund"] == f"Grund {PROTOKOLL_LAENGE + 9}"


def test_sommer_wie_winter_kopiert_den_winter_plan():
    d = SchlummerEinstellungen().zu_dict()
    d["plaene"]["winter"]["zeitpunkte"] = [{"art": "uhrzeit", "wert": "21:15"}]
    d["sommer_wie_winter"] = True
    e = SchlummerEinstellungen.aus_dict(d)
    assert e.sommer.zu_dict() == e.winter.zu_dict()
    assert e.zu_dict()["sommer_wie_winter"] is True
