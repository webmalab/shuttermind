"""Geschätzte Position während der Fahrt: reine Rechnung."""
from datetime import datetime, timedelta

from custom_components.shuttermind.logic.fahrschaetzung import Fahrt, schaetze

T0 = datetime(2026, 1, 1, 12)
FAHRT = Fahrt(start=100, gemeldet=100, ziel=0, beginn=T0, dauer_s=20)


def test_verlauf_ziel_und_ende():
    for sekunden, erwartet in ((0, 100), (5, 75), (10, 50), (20, 0), (29, 0), (30, None)):
        assert schaetze(FAHRT, 100, T0 + timedelta(seconds=sekunden)) == erwartet


def test_echte_meldung_geht_vor_und_ohne_position_wird_nichts_erfunden():
    mitte = T0 + timedelta(seconds=10)
    assert schaetze(FAHRT, 80, mitte) is None
    assert schaetze(FAHRT, None, mitte) is None


def test_angehaltene_fahrt_bleibt_bis_der_antrieb_neues_meldet():
    steht = Fahrt(start=50, gemeldet=100, ziel=50, beginn=T0, dauer_s=0.1, haelt=True)
    assert schaetze(steht, 100, T0 + timedelta(minutes=10)) == 50
    assert schaetze(steht, 40, T0 + timedelta(minutes=10)) is None
