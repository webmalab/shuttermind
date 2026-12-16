"""Tests der Fahrbefehl-Planung."""
from datetime import UTC, datetime, timedelta

from custom_components.shuttermind.logic.ausgabe import plane_fahrbefehl

JETZT = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)


def test_kein_ziel_kein_befehl():
    assert plane_fahrbefehl(None, JETZT).befehl is None


def test_dienste_open_close_set_position():
    assert plane_fahrbefehl(100, JETZT, aktuell=0).befehl.dienst == "open"
    assert plane_fahrbefehl(0, JETZT, aktuell=100).befehl.dienst == "close"
    b = plane_fahrbefehl(40, JETZT, aktuell=100).befehl
    assert (b.dienst, b.position) == ("set_position", 40)


def test_ziel_unveraendert_wird_nicht_erneut_gesendet():
    p = plane_fahrbefehl(40, JETZT, aktuell=None, letztes_ziel=40)
    assert p.befehl is None and p.grund == "Ziel unverändert"


def test_position_bereits_erreicht():
    assert plane_fahrbefehl(40, JETZT, aktuell=40).befehl is None


def test_kleine_aenderung_wird_ignoriert_endpositionen_nicht():
    assert plane_fahrbefehl(41, JETZT, aktuell=40, mindest_aenderung=2).befehl is None
    assert plane_fahrbefehl(100, JETZT, aktuell=99, mindest_aenderung=2).befehl.dienst == "open"
    assert plane_fahrbefehl(0, JETZT, aktuell=1, mindest_aenderung=2).befehl.dienst == "close"


def test_mindestabstand_liefert_wiederholzeitpunkt():
    letzter = JETZT - timedelta(seconds=20)
    p = plane_fahrbefehl(40, JETZT, aktuell=100, letzter_befehl=letzter, mindest_abstand_s=60)
    assert p.befehl is None
    assert p.wiederholen_um == letzter + timedelta(seconds=60)
    spaeter = JETZT + timedelta(seconds=40)
    assert plane_fahrbefehl(40, spaeter, aktuell=100, letzter_befehl=letzter,
                            mindest_abstand_s=60).befehl is not None


def test_alarm_ist_von_drosselung_ausgenommen():
    letzter = JETZT - timedelta(seconds=1)
    p = plane_fahrbefehl(100, JETZT, aktuell=99, letztes_ziel=100, letzter_befehl=letzter,
                         mindest_abstand_s=600, ausnahme=True)
    assert p.befehl is not None and p.befehl.dienst == "open"


def test_invertiert_dreht_richtung():
    b = plane_fahrbefehl(100, JETZT, aktuell=100, invertiert=True).befehl
    assert b.dienst == "close" and b.ziel == 0
    b = plane_fahrbefehl(30, JETZT, aktuell=0, invertiert=True).befehl
    assert (b.dienst, b.position) == ("set_position", 70)


def test_ohne_position_nur_open_close_mit_schwelle():
    assert plane_fahrbefehl(60, JETZT, aktuell=0, hat_position=False).befehl.dienst == "open"
    assert plane_fahrbefehl(40, JETZT, aktuell=100, hat_position=False).befehl.dienst == "close"
    assert plane_fahrbefehl(30, JETZT, aktuell=0, hat_position=False, schwelle_oeffnen=20).befehl.dienst == "open"
