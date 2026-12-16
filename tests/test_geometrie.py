"""Fenstergeometrie und Verschattung (Hitzeschutz): reine Rechnung."""
import math
import random

from custom_components.shuttermind.logic.geometrie import (
    Bereich,
    Geometrie,
    Verschattung,
    _lage,
    einfallswinkel_cos,
    pruefe_sonne,
    verschattet_dach,
    verschattet_einfach,
    verschattet_horizont,
)

SUED = 180


def test_einfallswinkel_senkrechtes_suedfenster():
    assert einfallswinkel_cos(0, 180, SUED, 90) > 0.999  # Sonne genau von vorne
    assert abs(einfallswinkel_cos(60, 180, SUED, 90) - 0.5) < 1e-9  # hohe Sonne: flacher Einfall
    assert einfallswinkel_cos(30, 0, SUED, 90) < 0  # Sonne im Norden: hinter dem Fenster
    assert abs(einfallswinkel_cos(30, 90, SUED, 90)) < 1e-9  # streift genau von der Seite


def test_dachfenster_wird_von_der_hohen_sonne_getroffen():
    assert einfallswinkel_cos(60, 180, SUED, 25) > 0.9


def test_einstrahlung_braucht_mindest_kosinus_und_sonne_ueber_horizont():
    geo = Geometrie(ausrichtung=SUED, min_einstrahlung=0.1)
    assert pruefe_sonne(geo, 30, 180).einstrahlung is True
    assert pruefe_sonne(geo, 30, 268).einstrahlung is False  # Streiflicht
    assert pruefe_sonne(geo, -5, 180).einstrahlung is False
    assert pruefe_sonne(Geometrie(), 30, 180).einstrahlung is None  # ohne Ausrichtung nicht geprüft


def test_einfaches_vordach():
    assert verschattet_einfach(_lage(70, 180, SUED, 90), 1.0, 0.5)  # Grenzwinkel ca. 63 Grad
    assert not verschattet_einfach(_lage(30, 180, SUED, 90), 1.0, 0.5)
    assert not verschattet_einfach(_lage(30, 0, SUED, 90), 1.0, 0.5)  # Sonne hinter dem Fenster


def _referenz_dach(lage, h, t, beta, fa, db, fb, schritte=3000):
    """Unabhängige Nachrechnung durch Abtasten."""
    if lage.normal <= 0:
        return False
    k = math.tan(math.radians(beta))
    halb = db / 2
    r, q = lage.hoch / lage.normal, lage.seitlich / lage.normal

    def kante(s0):
        vorher = None
        for i in range(schritte + 1):
            d = t * i / schritte
            s = s0 + q * d
            if abs(s - fa) > halb:
                vorher = None
                continue
            f = r * d - (h - k * abs(s - fa))
            if f == 0 and d > 0:
                return True
            if vorher is not None and (vorher < 0 < f or vorher > 0 > f):
                return True
            vorher = f
        return False

    n = 40
    return all(kante(-fb / 2 + fb * j / n) for j in range(n + 1))


def test_dach_stimmt_mit_numerischer_nachrechnung_ueberein():
    zufall = random.Random(7)
    verschattet = frei = 0
    for _ in range(120):
        hoehe, azimut = zufall.uniform(5, 80), zufall.uniform(90, 270)
        lage = _lage(hoehe, azimut, SUED, 90)
        h, t, beta = zufall.uniform(0.8, 2.5), zufall.uniform(0.3, 1.5), zufall.uniform(10, 50)
        fa, db, fb = zufall.uniform(-1, 1), zufall.uniform(2, 6), zufall.uniform(0.5, 2)
        erwartet = _referenz_dach(lage, h, t, beta, fa, db, fb)
        assert verschattet_dach(lage, h, t, beta, fa, db, fb) == erwartet, (hoehe, azimut, h, t, beta, fa, db, fb)
        verschattet += erwartet
        frei += not erwartet
    assert verschattet > 10 and frei > 10  # der Test prüft wirklich beide Seiten


def test_dach_unplausible_neigung_verschattet_nicht():
    assert not verschattet_dach(_lage(60, 180, SUED, 90), 1.5, 1, 90, 0, 4, 1)
    assert not verschattet_dach(_lage(60, 180, SUED, 90), 1.5, 1, -5, 0, 4, 1)


def test_horizont_bereiche_auch_ueber_nord():
    b = [Bereich(100, 130, 20), Bereich(330, 20, 35)]
    assert verschattet_horizont(110, 15, b) is b[0]
    assert verschattet_horizont(110, 25, b) is None  # Sonne darüber
    assert verschattet_horizont(140, 5, b) is None  # anderer Richtungsbereich
    assert verschattet_horizont(350, 30, b) is b[1] and verschattet_horizont(10, 30, b) is b[1]
    assert verschattet_horizont(180, 30, b) is None


def test_mehrere_verschattungen_kombinieren_ein_treffer_genuegt():
    geo = Geometrie(ausrichtung=SUED, verschattungen=[
        Verschattung(typ="einfach", name="Vordach", hoehe=1.0, tiefe=0.5),
        Verschattung(typ="horizont", name="Nachbarhaus", bereiche=[Bereich(120, 150, 30)]),
    ])
    p = pruefe_sonne(geo, 70, 180)
    assert p.verschattet and p.verschatter == "Vordach"
    p = pruefe_sonne(geo, 20, 135)
    assert p.verschattet and p.verschatter == "Nachbarhaus"
    p = pruefe_sonne(geo, 40, 135)
    assert p.einstrahlung and not p.verschattet and p.verschatter is None


def test_horizont_wirkt_auch_ohne_fensterrichtung():
    geo = Geometrie(verschattungen=[Verschattung(typ="horizont", bereiche=[Bereich(120, 150, 30)])])
    p = pruefe_sonne(geo, 20, 135)
    assert p.einstrahlung is None and p.verschattet and p.verschatter == "Horizont"


def test_scheint_nicht_aufs_fenster_dann_keine_verschattung_gemeldet():
    geo = Geometrie(ausrichtung=SUED, verschattungen=[Verschattung(typ="horizont", bereiche=[Bereich(0, 360, 90)])])
    p = pruefe_sonne(geo, 30, 0)
    assert p.einstrahlung is False and not p.verschattet


def test_pruefung_der_einstellungen():
    assert Geometrie().pruefe() == []
    f = Geometrie(ausrichtung=SUED, neigung=95, fensterbreite=-1, min_einstrahlung=2).pruefe()
    assert len(f) == 3
    f = Geometrie(verschattungen=[Verschattung(typ="einfach", hoehe=1, tiefe=1)]).pruefe()
    assert any("Ausrichtung" in t for t in f)
    f = Geometrie(ausrichtung=0, verschattungen=[
        Verschattung(typ="einfach"), Verschattung(typ="dach", first_hoehe=2), Verschattung(typ="horizont"),
        Verschattung(typ="horizont", bereiche=[Bereich(0, 400, 120)]), Verschattung(typ="quatsch")]).pruefe()
    assert len(f) >= 9
    assert Geometrie(ausrichtung=212, neigung=25, verschattungen=[
        Verschattung(typ="dach", first_hoehe=2, ueberstand=1, dach_neigung=30, dach_breite=4),
        Verschattung(typ="horizont", bereiche=[Bereich(100, 130, 20)])]).pruefe() == []


def test_roundtrip():
    geo = Geometrie.aus_dict({"ausrichtung": 212, "verschattungen": [
        {"typ": "horizont", "bereiche": [{"von": 1, "bis": 2, "hoehe": 3}, {"von": 5, "bis": 6, "hoehe": 7}]}]})
    assert Geometrie.aus_dict(geo.zu_dict()).zu_dict() == geo.zu_dict()
    assert len(geo.verschattungen[0].bereiche) == 2
