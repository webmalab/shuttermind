"""Positionssprünge ohne Befehl (reine Logik); Muster der Velux-Antriebe an der KLF200."""
from datetime import datetime, timedelta

from custom_components.shuttermind.logic.spruenge import (
    Sprungwaechter,
    aufbewahren,
    im_zeitraum,
)

T0 = datetime(2026, 12, 9, 10, 0, 0)


def _folge(w: Sprungwaechter, *meldungen):
    """(Sekunden ab T0, Zustand, Position, eigen) -> Treffer je Meldung."""
    return [w.meldung(T0 + timedelta(seconds=s), z, p, e) for s, z, p, e in meldungen]


def test_sprung_auf_offen_und_zurueck_wird_erkannt():
    w = Sprungwaechter()
    treffer = _folge(w, (0, "closed", 0, False), (60, "open", 100, False), (95, "closed", 0, False))
    assert treffer == [None, None, (0, 100)]


def test_echte_fahrt_mit_zwischenwert_ist_kein_sprung():
    w = Sprungwaechter()
    assert _folge(w, (0, "closed", 0, False), (10, "open", 40, False), (40, "open", 100, False), (70, "closed", 0, False)) == [None] * 4


def test_bleibt_er_dort_war_es_eine_echte_fahrt():
    w = Sprungwaechter(rueckkehr_s=90)
    assert _folge(w, (0, "closed", 0, False), (10, "open", 100, False), (200, "closed", 0, False))[-1] is None


def test_eigene_fahrt_und_fahrstatus_zaehlen_nicht():
    w = Sprungwaechter()
    assert _folge(w, (0, "closed", 0, False), (10, "open", 100, True), (40, "closed", 0, False)) == [None] * 3
    w = Sprungwaechter()
    assert _folge(w, (0, "closed", 0, False), (10, "opening", 50, False), (40, "closed", 0, False)) == [None] * 3


def test_kleine_aenderung_und_doppelte_meldung():
    w = Sprungwaechter(schwelle=20)
    assert _folge(w, (0, "open", 50, False), (10, "open", 60, False)) == [None, None]
    # Sprungwert zweimal gemeldet, dann zurück: ein Sprung
    assert _folge(w, (20, "open", 100, False), (30, "open", 100, False), (50, "open", 60, False))[-1] == (60, 100)


def test_ohne_position_wird_nichts_gezaehlt():
    w = Sprungwaechter()
    assert _folge(w, (0, "closed", None, False), (10, "open", None, False), (40, "closed", None, False)) == [None] * 3


def test_zeitraum_und_aufbewahren():
    zeiten = [T0 - timedelta(days=d) for d in (40, 10, 3, 1)]
    assert im_zeitraum(zeiten, T0, 7) == zeiten[2:]
    assert aufbewahren(zeiten, T0) == zeiten[1:]
