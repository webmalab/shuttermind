"""Tests des Bedingungsbausteins."""
from datetime import UTC, datetime, timedelta

from custom_components.shuttermind.logic.kondition import (
    GruppenTracker,
    Kondition,
    KonditionsGruppe,
    KonditionsTracker,
    roh_erfuellt,
)

T0 = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)


def min_(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


def _k(**kw):
    kw.setdefault("id", "k1")
    kw.setdefault("entity_id", "binary_sensor.x")
    return Kondition(**kw)


# --- Rohauswertung ----------------------------------------------------------------


def test_binaer_erwartet_on_und_off():
    an, aus = _k(erwartet="on"), _k(erwartet="off")
    assert roh_erfuellt(an, "on", T0) is True and roh_erfuellt(an, "off", T0) is False
    assert roh_erfuellt(aus, "off", T0) is True and roh_erfuellt(aus, "on", T0) is False
    assert roh_erfuellt(an, "unavailable", T0) is None
    assert roh_erfuellt(an, None, T0) is None
    assert roh_erfuellt(an, "quatsch", T0) is None


def test_zahl_ueber_mit_hysterese():
    k = _k(art="zahl", richtung="ueber", schwelle=25, freigabe=20)
    assert roh_erfuellt(k, "26", T0, None) is True
    assert roh_erfuellt(k, "22", T0, True) is True  # zwischen 20 und 25: gehalten
    assert roh_erfuellt(k, "22", T0, False) is False
    assert roh_erfuellt(k, "19.9", T0, True) is False
    assert roh_erfuellt(k, "26,5", T0, None) is True  # Komma
    assert roh_erfuellt(k, "abc", T0) is None


def test_zahl_unter_mit_hysterese():
    k = _k(art="zahl", richtung="unter", schwelle=0, freigabe=3)  # Frost: an unter 0, aus über 3
    assert roh_erfuellt(k, "-1", T0, None) is True
    assert roh_erfuellt(k, "2", T0, True) is True
    assert roh_erfuellt(k, "2", T0, False) is False
    assert roh_erfuellt(k, "4", T0, True) is False


def test_text_ohne_gross_kleinschreibung():
    k = _k(art="text", zustaende=["sunny", "Partlycloudy"])
    assert roh_erfuellt(k, "SUNNY", T0) is True
    assert roh_erfuellt(k, "partlycloudy", T0) is True
    assert roh_erfuellt(k, "rainy", T0) is False


def test_ereignis_mindestalter():
    k = _k(art="ereignis", mindestalter_min=10, entity_id="event.taster")
    zeitpunkt = (T0 - timedelta(minutes=12)).isoformat()
    assert roh_erfuellt(k, zeitpunkt, T0) is True
    assert roh_erfuellt(k, (T0 - timedelta(minutes=3)).isoformat(), T0) is False
    assert roh_erfuellt(k, "unknown", T0) is True  # noch nie ausgelöst
    assert roh_erfuellt(k, "unavailable", T0) is None
    assert roh_erfuellt(k, "kein datum", T0) is None


# --- Zeitverhalten ----------------------------------------------------------------


def test_mindestdauer_balkon_ruhezeit():
    """Bewegungsmelder auf dem Balkon: Begrenzung erst, wenn er 10 Minuten 'aus' war."""
    t = KonditionsTracker(_k(erwartet="off", mindestdauer_min=10))
    assert t.aktualisiere(min_(0), "on") is False  # Bewegung
    assert t.aktualisiere(min_(1), "off") is False  # Ruhe beginnt
    assert t.naechster_wechsel() == min_(11)
    assert t.pruefe_zeit(min_(10.9)) is False
    assert t.pruefe_zeit(min_(11)) is True
    # Bewegung hebt sofort auf (Verzögerung aus = 0)
    assert t.aktualisiere(min_(20), "on") is False
    # Ruhezeit beginnt danach von vorn
    t.aktualisiere(min_(21), "off")
    assert t.pruefe_zeit(min_(30)) is False
    assert t.pruefe_zeit(min_(31)) is True


def test_verzoegerung_aus_nachlauf():
    t = KonditionsTracker(_k(verzoegerung_aus_min=5))
    assert t.aktualisiere(min_(0), "on") is True
    assert t.aktualisiere(min_(1), "off") is True  # Nachlauf
    assert t.naechster_wechsel() == min_(6)
    assert t.pruefe_zeit(min_(5.5)) is True
    assert t.pruefe_zeit(min_(6)) is False


def test_ausfall_standard_nicht_erfuellt():
    t = KonditionsTracker(_k(erwartet="off"))
    assert t.aktualisiere(min_(0), "off") is True
    assert t.aktualisiere(min_(1), "unavailable") is False  # Sensor weg: Grenze/Sperre gilt nicht


def test_ausfall_erfuellt_wenn_gewuenscht():
    t = KonditionsTracker(_k(bei_ausfall="erfuellt"))
    assert t.aktualisiere(min_(0), "unavailable") is True


def test_ignorierzeit_haelt_den_alten_zustand():
    t = KonditionsTracker(_k(erwartet="off"))
    t.aktualisiere(min_(0), "off")
    assert t.wirksam is True
    # Eigene Fahrt löst den Sensor aus: wird ignoriert, Bedingung bleibt erfüllt
    assert t.aktualisiere(min_(1), "on", ignorieren=True) is True
    # Nach der Ignorierzeit zählt der aktuelle Zustand
    assert t.aktualisiere(min_(2), "on", ignorieren=False) is False


def test_hysterese_ueber_zeit_im_tracker():
    t = KonditionsTracker(_k(art="zahl", richtung="ueber", schwelle=25, freigabe=20))
    assert t.aktualisiere(min_(0), "26") is True
    assert t.aktualisiere(min_(1), "22") is True
    assert t.aktualisiere(min_(2), "19") is False
    assert t.aktualisiere(min_(3), "22") is False  # zwischen den Schwellen: bleibt aus


# --- Gruppe -----------------------------------------------------------------------


def _gruppe(verknuepfung):
    return KonditionsGruppe(
        verknuepfung,
        [
            _k(id="melder", entity_id="binary_sensor.melder", erwartet="off", mindestdauer_min=10),
            _k(id="tuer", entity_id="binary_sensor.tuer", erwartet="off"),
        ],
    )


def test_gruppe_und():
    g = GruppenTracker(_gruppe("und"))
    z = {"binary_sensor.melder": "off", "binary_sensor.tuer": "off"}
    assert g.aktualisiere(min_(0), z) is False  # Ruhezeit läuft noch
    assert g.pruefe_zeit(min_(10)) is True
    z["binary_sensor.tuer"] = "on"
    assert g.aktualisiere(min_(11), z) is False


def test_gruppe_oder():
    g = GruppenTracker(_gruppe("oder"))
    z = {"binary_sensor.melder": "on", "binary_sensor.tuer": "off"}
    assert g.aktualisiere(min_(0), z) is True  # Tür allein genügt


def test_gruppe_naechster_wechsel_und_speichern():
    g = GruppenTracker(_gruppe("und"))
    g.aktualisiere(min_(0), {"binary_sensor.melder": "off", "binary_sensor.tuer": "off"})
    assert g.naechster_wechsel() == min_(10)
    neu = GruppenTracker(_gruppe("und"))
    neu.lade(g.zu_dict())
    assert neu.naechster_wechsel() == min_(10)
    assert neu.pruefe_zeit(min_(10)) is True


# --- Modell/Prüfung ---------------------------------------------------------------------


def test_pruefung_gueltige_und_ungueltige_konditionen():
    assert _k(art="zahl", schwelle=25, freigabe=20).pruefe() == []
    assert _k(art="zahl").pruefe() != []  # Schwelle fehlt
    assert _k(art="zahl", richtung="ueber", schwelle=20, freigabe=25).pruefe() != []
    assert _k(art="zahl", richtung="unter", schwelle=0, freigabe=-3).pruefe() != []
    assert _k(art="text").pruefe() != []
    assert _k(entity_id="kaputt").pruefe() != []
    assert _k(mindestdauer_min=-1).pruefe() != []
    assert _k(art="xyz").pruefe() != []


def test_gruppen_pruefung_und_rundreise():
    g = _gruppe("und")
    assert g.pruefe() == []
    assert KonditionsGruppe.aus_dict(g.zu_dict()).zu_dict() == g.zu_dict()
    assert KonditionsGruppe("und", []).pruefe() != []
    doppelt = KonditionsGruppe("und", [_k(id="a"), _k(id="a")])
    assert any("mehrfach" in t for t in doppelt.pruefe())
    assert KonditionsGruppe.aus_dict(None) is None
    assert KonditionsGruppe.aus_dict({}) is None


def test_ruhezeit_zaehlt_ab_echter_aenderung_auch_nach_neustart():
    """Nach einem Neustart weiß der Tracker nichts, die Entität war aber schon 30 Minuten aus."""
    t = KonditionsTracker(_k(erwartet="off", mindestdauer_min=10))
    wirksam = t.aktualisiere(min_(100), "off", geaendert=min_(70))
    assert wirksam is True  # 30 Minuten Ruhe seit der echten Änderung


def test_verspaetete_berechnung_verliert_keine_ruhezeit():
    t = KonditionsTracker(_k(erwartet="off", mindestdauer_min=10))
    t.aktualisiere(min_(0), "on", geaendert=min_(-50))
    # Sensor ging um Minute 1 auf 'off', die Berechnung läuft erst bei Minute 5
    assert t.aktualisiere(min_(5), "off", geaendert=min_(1)) is False
    assert t.naechster_wechsel() == min_(11)
