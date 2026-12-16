"""Ignorierzeit: eingefrorene Bedingung, ignorierte Ereignisse zählen auch danach nicht."""
from datetime import UTC, datetime, timedelta

from custom_components.shuttermind.logic.begrenzer import BegrenzerEinstellungen
from custom_components.shuttermind.logic.kondition import Kondition, KonditionsTracker

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)


def _s(sekunden):
    return T0 + timedelta(seconds=sekunden)


def test_zustand_bleibt_eingefroren():
    t = KonditionsTracker(Kondition("k", "binary_sensor.x"))
    assert t.aktualisiere(T0, "on") is True
    assert t.aktualisiere(_s(5), "off", ignorieren=True) is True
    assert t.aktualisiere(_s(60), "off") is False


def test_ereignis_aus_der_ignorierzeit_zaehlt_nicht():
    t = KonditionsTracker(Kondition("k", "event.x", art="ereignis", mindestalter_min=10))
    alt = (T0 - timedelta(hours=1)).isoformat()
    assert t.aktualisiere(T0, alt) is True
    neu = _s(5).isoformat()
    assert t.aktualisiere(_s(5), neu, ignorieren=True) is True
    assert t.aktualisiere(_s(60), neu) is True  # keine neue Ruhezeit
    assert t.aktualisiere(_s(90), _s(80).isoformat()) is False  # ein späteres Ereignis zählt wieder


def test_einstellung_wird_gelesen_und_geprueft():
    assert BegrenzerEinstellungen.aus_dict({}).ignorieren_s == 0
    assert BegrenzerEinstellungen.aus_dict({"ignorieren_s": 30}).zu_dict()["ignorieren_s"] == 30
    assert BegrenzerEinstellungen.aus_dict({"ignorieren_s": -1}).pruefe()


def test_ruhezeit_beginnt_nicht_in_der_eingefrorenen_zeit():
    t = KonditionsTracker(Kondition("k", "binary_sensor.x", mindestdauer_min=10))
    assert t.aktualisiere(T0, "off") is False
    t.aktualisiere(_s(5), "on", ignorieren=True, geaendert=_s(5))
    t.aktualisiere(_s(60), "on", geaendert=_s(5))
    assert t.seit == _s(60)
