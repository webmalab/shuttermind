"""Sonnenverlauf-Grafik (Hitzeschutz): reine Rechnung und Websocket."""
from datetime import datetime
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.geometrie import (
    Bereich,
    Geometrie,
    Verschattung,
)
from custom_components.shuttermind.logic.sonnenverlauf import GITTER_SCHRITT, berechne

ZONE = ZoneInfo("Europe/Berlin")
JETZT = datetime(2026, 12, 1, 12, 0, tzinfo=ZONE)
BREITE, LAENGE = 50.0, 8.0  # Mitteleuropa


def _rechne(geo):
    return berechne(geo, BREITE, LAENGE, ZONE, JETZT)


def _feld(erg, richtung, hoehe):
    return erg["gitter"][int(hoehe // GITTER_SCHRITT)][int(richtung // GITTER_SCHRITT)]


def test_vier_bahnen_mit_punkten_und_zeitspannen():
    erg = _rechne(Geometrie(ausrichtung=180))
    namen = [b["name"] for b in erg["bahnen"]]
    assert namen == ["Heute", "Sonnenwende Sommer", "Tag-und-Nachtgleiche", "Sonnenwende Winter"]
    sommer, winter = erg["bahnen"][1], erg["bahnen"][3]
    assert len(sommer["punkte"]) > len(winter["punkte"])  # langer Tag
    assert max(p[1] for p in sommer["punkte"]) > 60 > max(p[1] for p in winter["punkte"])  # Hoehe am Mittag
    assert sommer["scheint"] and sommer["frei"] == sommer["scheint"]  # nichts verschattet
    assert erg["jetzt"]["hoehe"] > 0


def test_suedfenster_gitter_und_gelbes_band():
    erg = _rechne(Geometrie(ausrichtung=180))
    assert _feld(erg, 180, 30) == "2"  # Sonne von vorne
    assert _feld(erg, 0, 30) == "0"  # hinter dem Fenster
    assert _feld(erg, 180, 0.5) == "2"  # knapp ueber dem Horizont, aber ueber dem Streiflicht


def test_horizontprofil_verdeckt_auch_ohne_ausrichtung():
    geo = Geometrie(verschattungen=[Verschattung(typ="horizont", bereiche=[Bereich(von=90, bis=150, hoehe=20)])])
    erg = _rechne(geo)
    assert _feld(erg, 120, 10) == "1"  # unter der Hoehe des Nachbarhauses
    assert _feld(erg, 120, 40) == "0"  # darueber: ohne Fenster keine Aussage
    assert _feld(erg, 200, 10) == "0"
    winter = erg["bahnen"][3]
    assert winter["scheint"]  # ohne Ausrichtung: Sonne ueber dem Horizont
    assert winter["frei"] != winter["scheint"]  # morgens im Osten verdeckt


def test_vordach_schneidet_die_hohe_sommersonne_ab():
    geo = Geometrie(ausrichtung=180, verschattungen=[Verschattung(typ="einfach", hoehe=1.0, tiefe=0.8)])
    erg = _rechne(geo)
    assert _feld(erg, 180, 70) == "1"
    assert _feld(erg, 180, 15) == "2"
    sommer = erg["bahnen"][1]
    assert sommer["frei"] != sommer["scheint"]  # mittags verschattet, morgens/abends frei
    winter = erg["bahnen"][3]
    assert winter["frei"] and winter["frei"] == winter["scheint"]  # tiefe Wintersonne kommt unters Vordach
