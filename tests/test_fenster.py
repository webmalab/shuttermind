"""Tests der Fensterzustand-Auswertung."""
from datetime import UTC, datetime, timedelta

from custom_components.shuttermind.logic.fenster import (
    GESCHLOSSEN,
    FensterTracker,
    bestimme_zustand,
    normalisiere,
)
from custom_components.shuttermind.logic.modell import (
    Bedingung,
    Fensterzustand,
    Kontakt,
)

T0 = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)


def sek(n: float) -> datetime:
    return T0 + timedelta(seconds=n)


def _buero(offen_s=0, zu_s=0) -> FensterTracker:
    return FensterTracker(
        kontakte=[Kontakt("fenster", "Fenster", "binary_sensor.f")],
        zustaende=[Fensterzustand("offen", "Offen", bedingungen=[Bedingung("fenster", "offen")])],
        offen_s=offen_s,
        zu_s=zu_s,
    )


def _schlafzimmer(**kw) -> FensterTracker:
    return FensterTracker(
        kontakte=[
            Kontakt("griff", "Türgriff", "sensor.griff", "griff"),
            Kontakt("f1", "Flügel 1", "binary_sensor.f1"),
            Kontakt("f2", "Flügel 2", "binary_sensor.f2"),
        ],
        zustaende=[
            Fensterzustand("ganz_offen", "Tür ganz offen", "und",
                           [Bedingung("f1", "offen"), Bedingung("f2", "offen")]),
            Fensterzustand("fluegel1", "Flügel 1 offen", "und", [Bedingung("f1", "offen")]),
            Fensterzustand("fluegel2", "Flügel 2 offen", "und", [Bedingung("f2", "offen")]),
            Fensterzustand("gekippt", "Gekippt", "und", [Bedingung("griff", "gekippt")]),
            Fensterzustand("griff_offen", "Nur Griff offen", "und", [Bedingung("griff", "offen")]),
        ],
        **kw,
    )


def test_normalisiere():
    assert normalisiere("kontakt", "on") == "offen"
    assert normalisiere("kontakt", "off") == "zu"
    assert normalisiere("kontakt", "open") == "offen"
    assert normalisiere("kontakt", "closed") == "zu"
    assert normalisiere("griff", "tilted") == "gekippt"
    assert normalisiere("griff", "gekippt") == "gekippt"
    assert normalisiere("kontakt", "tilted") is None  # Kontakt kennt kein gekippt
    assert normalisiere("kontakt", "unavailable") is None
    assert normalisiere("kontakt", "unknown") is None
    assert normalisiere("kontakt", None) is None
    assert normalisiere("kontakt", "quatsch") is None


def test_buero_offen_und_zu_ohne_entprellung():
    t = _buero()
    assert t.aktualisiere(sek(0), {"fenster": "off"}) == GESCHLOSSEN
    assert t.aktualisiere(sek(1), {"fenster": "on"}) == "offen"
    assert t.aktualisiere(sek(2), {"fenster": "off"}) == GESCHLOSSEN


def test_regelliste_erster_treffer_gewinnt():
    t = _schlafzimmer()
    z = t.zustaende
    assert bestimme_zustand(z, {"f1": "offen", "f2": "offen", "griff": "gekippt"}) == "ganz_offen"
    assert bestimme_zustand(z, {"f1": "offen", "f2": "zu", "griff": "gekippt"}) == "fluegel1"
    assert bestimme_zustand(z, {"f1": "zu", "f2": "offen"}) == "fluegel2"
    assert bestimme_zustand(z, {"f1": "zu", "f2": "zu", "griff": "gekippt"}) == "gekippt"
    assert bestimme_zustand(z, {"f1": "zu", "f2": "zu", "griff": "offen"}) == "griff_offen"
    assert bestimme_zustand(z, {"f1": "zu", "f2": "zu", "griff": "zu"}) == GESCHLOSSEN


def test_prioritaet_laesst_sich_umkehren():
    t = _schlafzimmer()
    umgekehrt = list(reversed(t.zustaende))
    werte = {"f1": "offen", "f2": "offen", "griff": "gekippt"}
    assert bestimme_zustand(umgekehrt, werte) == "gekippt"


def test_oder_verknuepfung():
    z = [Fensterzustand("irgendwas", "Irgendwas", "oder",
                        [Bedingung("f1", "offen"), Bedingung("f2", "offen")])]
    assert bestimme_zustand(z, {"f1": "zu", "f2": "offen"}) == "irgendwas"
    assert bestimme_zustand(z, {"f1": "zu", "f2": "zu"}) == GESCHLOSSEN


def test_schlafzimmer_mit_roh_zustaenden():
    t = _schlafzimmer()
    roh = {"griff": "tilted", "f1": "off", "f2": "off"}
    assert t.aktualisiere(sek(0), roh) == "gekippt"
    assert t.aktualisiere(sek(1), {"f1": "on", "f2": "on"}) == "ganz_offen"


def test_nicht_verfuegbarer_kontakt_behaelt_letzten_wert():
    t = _buero()
    t.aktualisiere(sek(0), {"fenster": "on"})
    assert t.aktualisiere(sek(1), {"fenster": "unavailable"}) == "offen"
    assert t.aktualisiere(sek(2), {"fenster": "unknown"}) == "offen"
    assert t.aktualisiere(sek(3), {"fenster": "off"}) == GESCHLOSSEN


def test_start_mit_unbekanntem_kontakt_ist_geschlossen():
    t = _buero()
    assert t.aktualisiere(sek(0), {"fenster": "unavailable"}) == GESCHLOSSEN


def test_entprellung_oeffnen_erst_nach_5s():
    t = _buero(offen_s=5, zu_s=10)
    t.aktualisiere(sek(0), {"fenster": "off"})  # Start gilt sofort
    assert t.aktualisiere(sek(1), {"fenster": "on"}) == GESCHLOSSEN
    assert t.naechster_wechsel() == sek(6)
    assert t.pruefe_zeit(sek(5.9)) == GESCHLOSSEN
    assert t.pruefe_zeit(sek(6)) == "offen"
    assert t.naechster_wechsel() is None


def test_entprellung_schliessen_erst_nach_10s():
    t = _buero(offen_s=5, zu_s=10)
    t.aktualisiere(sek(0), {"fenster": "on"})
    assert t.zustand == "offen"
    assert t.aktualisiere(sek(100), {"fenster": "off"}) == "offen"
    assert t.pruefe_zeit(sek(109)) == "offen"
    assert t.pruefe_zeit(sek(110)) == GESCHLOSSEN


def test_flattern_setzt_wartezeit_zurueck():
    t = _buero(offen_s=5)
    t.aktualisiere(sek(0), {"fenster": "off"})
    t.aktualisiere(sek(1), {"fenster": "on"})
    assert t.aktualisiere(sek(4), {"fenster": "off"}) == GESCHLOSSEN  # zurueck, Kandidat weg
    assert t.naechster_wechsel() is None
    t.aktualisiere(sek(5), {"fenster": "on"})
    assert t.pruefe_zeit(sek(9)) == GESCHLOSSEN  # Wartezeit beginnt neu bei 5
    assert t.pruefe_zeit(sek(10)) == "offen"


def test_wechsel_zwischen_offenen_zustaenden_nutzt_offen_wartezeit():
    t = _schlafzimmer(offen_s=5, zu_s=10)
    t.aktualisiere(sek(0), {"griff": "tilted", "f1": "off", "f2": "off"})
    assert t.zustand == "gekippt"
    t.aktualisiere(sek(10), {"f1": "on", "f2": "on"})
    assert t.zustand == "gekippt"
    assert t.pruefe_zeit(sek(15)) == "ganz_offen"


def test_speichern_und_laden_ueberlebt_neustart():
    t = _buero(offen_s=5)
    t.aktualisiere(sek(0), {"fenster": "off"})
    t.aktualisiere(sek(1), {"fenster": "on"})
    gespeichert = t.zu_dict()

    neu = _buero(offen_s=5)
    neu.lade(gespeichert)
    assert neu.zustand == GESCHLOSSEN and neu.naechster_wechsel() == sek(6)
    assert neu.pruefe_zeit(sek(6)) == "offen"


def test_ohne_eigene_zustaende_gilt_geoeffnet_sobald_ein_kontakt_offen_oder_gekippt_meldet():
    from custom_components.shuttermind.logic.modell import GEOEFFNET

    assert bestimme_zustand([], {"a": "zu", "b": "zu"}) == GESCHLOSSEN
    assert bestimme_zustand([], {"a": "zu", "b": "offen"}) == GEOEFFNET
    assert bestimme_zustand([], {"a": "gekippt"}) == GEOEFFNET
    assert bestimme_zustand([], {}) == GESCHLOSSEN
    # mit eigenen Zustaenden gilt nur, was sie beschreiben
    zustaende = [Fensterzustand("offen", "Offen", bedingungen=[Bedingung("a", "offen")])]
    assert bestimme_zustand(zustaende, {"a": "gekippt"}) == GESCHLOSSEN


def test_geoeffnet_wird_wie_ein_offener_zustand_entprellt():
    from custom_components.shuttermind.logic.modell import GEOEFFNET

    t = FensterTracker(kontakte=[Kontakt("a", "A", "binary_sensor.a")], zustaende=[], offen_s=10, zu_s=0)
    assert t.aktualisiere(sek(0), {"a": "off"}) == GESCHLOSSEN
    assert t.aktualisiere(sek(1), {"a": "on"}) == GESCHLOSSEN  # noch nicht lange genug offen
    assert t.aktualisiere(sek(12), {"a": "on"}) == GEOEFFNET
