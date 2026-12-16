"""Tests des Arbiters."""
from custom_components.shuttermind.logic.arbiter import (
    ArbiterEingang,
    ModusMeldung,
    entscheide,
)
from custom_components.shuttermind.logic.modell import (
    FensterAktion,
    FensterVerhalten,
)

OFFEN_100 = FensterVerhalten(standard=FensterAktion("position", 100))
POS_100 = FensterAktion("position", 100)


def _m(modus_id, **kw):
    kw.setdefault("name", modus_id)
    return ModusMeldung(modus_id, **kw)


def _buero(meldungen, **kw):
    """Büro: alle Modi fahren bei offenem Fenster auf 100 %, Fenster-Modus meldet 100 bei offen."""
    for m in meldungen:
        m.fenster_verhalten = OFFEN_100
    kw.setdefault("fenster_aktion", None)
    return ArbiterEingang(meldungen=meldungen, **kw)


# --- Büro-Szenarien ----------------------------------------------------------


def test_buero_1_abends_zeit_will_zu_fenster_offen_bleibt_100():
    e = entscheide(_buero([_m("zeit", aktiv=True, position=0)], fenster_zustand="offen",
                          fenster_aktion=POS_100))
    assert e.position == 100 and e.gewinner == "zeit"


def test_buero_2_hitzeschutz_fenster_offen_100():
    e = entscheide(_buero([_m("hitzeschutz", aktiv=True, position=5)], fenster_zustand="offen",
                          fenster_aktion=POS_100))
    assert e.position == 100


def test_buero_3_wandschalter_zu_bei_offenem_fenster_bleibt_100():
    e = entscheide(_buero([_m("manuell", aktiv=True, position=0, automatik_gesteuert=False)],
                          fenster_zustand="offen", fenster_aktion=POS_100))
    assert e.position == 100


def test_buero_4_nichts_aktiv_bei_eingeschalteter_automatik_gilt_die_standardposition():
    """Pausieren alle Modi, gilt die Standardposition – nicht die Fenster-Position."""
    e = entscheide(_buero([_m("zeit"), _m("hitzeschutz")], fenster_zustand="offen",
                          fenster_aktion=POS_100, standardposition=50))
    assert e.position == 50 and e.gewinner is None


def test_fenster_zu_zeit_gewinnt_normal():
    e = entscheide(_buero([_m("zeit", aktiv=True, position=0)]))
    assert e.position == 0 and e.gewinner == "zeit"


# --- Reihenfolge, Standardposition, Automatik ------------------------------


def test_prioritaet_oberster_aktiver_gewinnt():
    e = entscheide(ArbiterEingang([_m("manuell", aktiv=True, position=30),
                                   _m("zeit", aktiv=True, position=0)]))
    assert e.position == 30 and e.gewinner == "manuell"


def test_keiner_aktiv_automatik_an_standardposition():
    e = entscheide(ArbiterEingang([_m("zeit")], standardposition=80))
    assert e.position == 80 and e.gewinner is None


def test_keiner_aktiv_automatik_aus_nichts_fahren():
    e = entscheide(ArbiterEingang([_m("zeit")], automatik_an=False))
    assert e.position is None


def test_automatik_aus_macht_automatik_modi_stumm_manuell_nicht():
    meldungen = [
        _m("manuell", aktiv=True, position=40, automatik_gesteuert=False),
        _m("zeit", aktiv=True, position=0),
    ]
    assert entscheide(ArbiterEingang(meldungen, automatik_an=False)).position == 40
    nur_zeit = [_m("zeit", aktiv=True, position=0)]
    assert entscheide(ArbiterEingang(nur_zeit, automatik_an=False)).position is None


def test_pause_ohne_position_faehrt_nichts_und_blockiert_darunter():
    e = entscheide(ArbiterEingang([_m("manuell", aktiv=True, pausiert=True),
                                   _m("zeit", aktiv=True, position=0)], aktuelle_position=55))
    assert e.position is None and e.gewinner == "manuell"


# --- Fenster-Verhalten pro Modus --------------------------------------------


def test_fenster_pausieren_modus_faellt_weg():
    zeit = _m("zeit", aktiv=True, position=0,
              fenster_verhalten=FensterVerhalten(standard=FensterAktion("pausieren")))
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="offen", standardposition=100))
    assert e.position == 100 and e.gewinner is None


def test_fenster_ignorieren_modus_faehrt_trotz_offenem_fenster():
    schlummer = _m("schlummer", aktiv=True, position=0,
                fenster_verhalten=FensterVerhalten(standard=FensterAktion("ignorieren")))
    e = entscheide(ArbiterEingang([schlummer], fenster_zustand="offen"))
    assert e.position == 0


def test_fenster_mindestposition_wird_zur_untergrenze():
    zeit = _m("zeit", aktiv=True, position=0,
              fenster_verhalten=FensterVerhalten(standard=FensterAktion("min_position", 50)))
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="offen"))
    assert e.position == 50 and e.min_position == 50


def test_fenster_pro_zustand_ueberschreibt_standard():
    verhalten = FensterVerhalten(
        standard=FensterAktion("position", 100),
        pro_zustand={"gekippt": FensterAktion("ignorieren")},
    )
    zeit = _m("zeit", aktiv=True, position=0, fenster_verhalten=verhalten)
    assert entscheide(ArbiterEingang([zeit], fenster_zustand="gekippt")).position == 0
    assert entscheide(ArbiterEingang([zeit], fenster_zustand="ganz_offen")).position == 100


def test_fenster_position_gilt_auch_fuer_pause_ohne_position():
    manuell = _m("manuell", aktiv=True, pausiert=True, automatik_gesteuert=False,
                 fenster_verhalten=OFFEN_100)
    e = entscheide(ArbiterEingang([manuell], fenster_zustand="offen"))
    assert e.position == 100


def test_nichts_aendern_laesst_den_modus_weiter_fahren():
    zeit = _m("zeit", aktiv=True, position=0,
              fenster_verhalten=FensterVerhalten(standard=FensterAktion("ignorieren")))
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="offen", fenster_aktion=POS_100))
    assert e.position == 0 and e.gewinner == "zeit"


def test_standard_uebernimmt_die_einstellung_aus_dem_reiter_fenster():
    zeit = _m("zeit", aktiv=True, position=0, fenster_verhalten=FensterVerhalten(standard=FensterAktion("standard")))
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="offen", fenster_aktion=FensterAktion("position", 50)))
    assert (e.position, e.gewinner) == (50, "zeit")
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="offen", fenster_aktion=FensterAktion("min_position", 40)))
    assert e.position == 40 and "mindestens 40" in " ".join(s.status for s in e.spur)
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="geschlossen", fenster_aktion=None))
    assert e.position == 0  # Fenster zu: keine Wirkung


def test_standard_ohne_einstellung_im_reiter_fenster_aendert_nichts():
    zeit = _m("zeit", aktiv=True, position=0, fenster_verhalten=FensterVerhalten(standard=FensterAktion("standard")))
    assert entscheide(ArbiterEingang([zeit], fenster_zustand="gekippt", fenster_aktion=None)).position == 0


def test_ausnahme_je_zustand_ueberstimmt_den_standard_des_modus():
    fv = FensterVerhalten(standard=FensterAktion("standard"),
                          pro_zustand={"gekippt": FensterAktion("min_position", 40)})
    zeit = _m("zeit", aktiv=True, position=0, fenster_verhalten=fv)
    e = entscheide(ArbiterEingang([zeit], fenster_zustand="gekippt", fenster_aktion=POS_100))
    assert e.position == 40  # die Ausnahme gilt, nicht die 100 aus dem Reiter „Fenster“


def test_automatik_aus_feste_fenster_position_wirkt_trotzdem():
    e = entscheide(ArbiterEingang([_m("zeit")], fenster_zustand="offen", fenster_aktion=POS_100, automatik_an=False))
    assert e.position == 100 and e.gewinner == "fenster"


def test_automatik_aus_fenster_position_laesst_sich_abschalten():
    e = entscheide(ArbiterEingang([_m("zeit")], fenster_zustand="offen", fenster_aktion=POS_100,
                                  automatik_an=False, fenster_bei_automatik_aus=False))
    assert e.position is None


def test_automatik_aus_mindestposition_begrenzt_weiter():
    e = entscheide(ArbiterEingang([_m("zeit")], fenster_zustand="gekippt", automatik_an=False,
                                  fenster_aktion=FensterAktion("min_position", 40), aktuelle_position=10))
    assert e.position == 40 and e.min_position == 40
    e = entscheide(ArbiterEingang([_m("zeit")], fenster_zustand="gekippt", automatik_an=False,
                                  fenster_aktion=FensterAktion("min_position", 40), aktuelle_position=80))
    assert e.position is None  # nur begrenzen, nichts fahren


# --- Grenzen ------------------------------------------------------------------


def test_begrenzer_min_hebt_position_an_und_gewinnt_nie():
    e = entscheide(ArbiterEingang([_m("klima", aktiv=True, min_position=38),
                                   _m("zeit", aktiv=True, position=0)]))
    assert e.position == 38 and e.gewinner == "zeit"


def test_begrenzer_max_deckelt():
    e = entscheide(ArbiterEingang([_m("katze", aktiv=True, max_position=70),
                                   _m("zeit", aktiv=True, position=100)]))
    assert e.position == 70


def test_min_groesser_max_gewinnt_max():
    meldungen = [_m("fenstergrenze", aktiv=True, min_position=50),
                 _m("katze", aktiv=True, max_position=30),
                 _m("zeit", aktiv=True, position=0)]
    e = entscheide(ArbiterEingang(meldungen))
    assert e.position == 30 and e.min_position == 50 and e.max_position == 30


def test_mehrere_mins_groesster_zaehlt_mehrere_max_kleinster():
    meldungen = [_m("a", aktiv=True, min_position=20), _m("b", aktiv=True, min_position=40),
                 _m("c", aktiv=True, max_position=90), _m("d", aktiv=True, max_position=60)]
    e = entscheide(ArbiterEingang(meldungen, standardposition=100))
    assert (e.min_position, e.max_position, e.position) == (40, 60, 60)


def test_grenze_haelt_aktuelle_position_ohne_fahrwunsch():
    meldungen = [_m("katze", aktiv=True, max_position=70, automatik_gesteuert=False)]
    e = entscheide(ArbiterEingang(meldungen, automatik_an=False, aktuelle_position=100))
    assert e.position == 70
    e2 = entscheide(ArbiterEingang(meldungen, automatik_an=False, aktuelle_position=40))
    assert e2.position is None


def test_automatik_aus_stumme_begrenzer_zaehlen_nicht_unstumme_schon():
    stumm = _m("katze", aktiv=True, max_position=70, automatik_gesteuert=True)
    immer = _m("klima", aktiv=True, min_position=38, automatik_gesteuert=False)
    e = entscheide(ArbiterEingang([stumm, immer], automatik_an=False, aktuelle_position=10))
    assert e.max_position is None and e.min_position == 38 and e.position == 38


# --- Alarm ----------------------------------------------------------------------


def test_alarm_ueberstimmt_alles_inklusive_grenzen():
    meldungen = [_m("katze", aktiv=True, max_position=30), _m("zeit", aktiv=True, position=0)]
    e = entscheide(ArbiterEingang(meldungen, alarm_aktiv=True, automatik_an=False))
    assert e.position == 100 and e.gesperrt and e.gewinner == "alarm"


# --- Spur ----------------------------------------------------------------------


def test_spur_zeigt_status_jedes_modus():
    zeit = _m("zeit", aktiv=True, position=0,
              fenster_verhalten=FensterVerhalten(standard=FensterAktion("pausieren")))
    e = entscheide(ArbiterEingang([zeit, _m("schlummer")], fenster_zustand="offen"))
    status = {s.modus_id: s.status for s in e.spur}
    assert "pausiert" in status["zeit"] and status["schlummer"] == "inaktiv"


# --- Diagnose: eine Zeile je Modus ------------------------------------------------------------------


def _zeilen(e):
    return {z["id"]: z for z in e.zeilen}


def test_diagnose_gewinner_ueberstimmte_und_inaktive_modi_stehen_in_reihenfolge():
    e = entscheide(ArbiterEingang(meldungen=[
        _m("schlummer", aktiv=False, grund="Schlummermodus: nicht in der Zeit"),
        _m("zeit", aktiv=True, position=0, grund="Zeit: abends zu"),
        _m("hitze", aktiv=True, position=5),
        _m("begrenzer", aktiv=True, min_position=20),
    ]))
    assert [z["id"] for z in e.zeilen] == ["schlummer", "zeit", "hitze", "begrenzer"]
    z = _zeilen(e)
    assert z["schlummer"]["status"] == "inaktiv" and z["schlummer"]["grund"] == "Schlummermodus: nicht in der Zeit"
    assert z["zeit"]["status"] == "gewinner" and z["zeit"]["position"] == 0 and "0 %" in z["zeit"]["text"]
    assert z["hitze"]["status"] == "ueberstimmt" and "überstimmt von „zeit“" in z["hitze"]["text"]
    assert z["begrenzer"]["status"] == "grenzen" and "min 20 %" in z["begrenzer"]["text"]


def test_diagnose_automatik_aus_stumm_und_fenster_uebergeht_modus():
    e = entscheide(ArbiterEingang(meldungen=[_m("zeit", aktiv=True, position=0)], automatik_an=False))
    assert _zeilen(e)["zeit"]["status"] == "stumm"
    ohne_automatik_schalter = _m("hand", aktiv=True, position=30, automatik_gesteuert=False)
    e = entscheide(ArbiterEingang(meldungen=[ohne_automatik_schalter], automatik_an=False))
    assert _zeilen(e)["hand"]["status"] == "gewinner"
    zu = _m("zeit", aktiv=True, position=0, fenster_verhalten=FensterVerhalten(standard=FensterAktion("position", 100)))
    e = entscheide(ArbiterEingang(meldungen=[zu], fenster_zustand="offen"))
    assert _zeilen(e)["zeit"]["status"] in ("gewinner", "fenster")  # Fenster-Verhalten wirkt auf die Position
    assert e.position == 100


def test_diagnose_pause_ohne_position_und_alarm():
    e = entscheide(ArbiterEingang(meldungen=[_m("manuell", aktiv=True, pausiert=True), _m("zeit", aktiv=True, position=0)]))
    assert _zeilen(e)["manuell"]["status"] == "gewinner" and "Pause" in _zeilen(e)["manuell"]["text"]
    assert _zeilen(e)["zeit"]["status"] == "ueberstimmt"
    assert entscheide(ArbiterEingang(meldungen=[_m("zeit", aktiv=True, position=0)], alarm_aktiv=True)).zeilen[0]["id"] == "alarm"


# --- Mindestposition mit Vorrang (Lüftungskanal gegen Katzenschutz) --------------------


def test_hoechstposition_gewinnt_ohne_vorrang():
    e = entscheide(ArbiterEingang(meldungen=[
        _m("zeit", aktiv=True, position=0), _m("klima", aktiv=True, min_position=38), _m("katze", aktiv=True, max_position=25),
    ]))
    assert e.position == 25


def test_mindestposition_mit_vorrang_geht_vor_hoechstposition():
    e = entscheide(ArbiterEingang(meldungen=[
        _m("zeit", aktiv=True, position=0), _m("klima", aktiv=True, min_position=38, vorrang_min=38),
        _m("katze", aktiv=True, max_position=25),
    ]))
    assert e.position == 38 and e.max_position == 38 and e.min_position == 38
    assert "nicht möglich" in next(z for z in e.zeilen if z["id"] == "katze")["hinweis"]


def test_vorrang_gilt_auch_beim_alarm():
    from custom_components.shuttermind.logic.arbiter import AlarmWirkung
    e = entscheide(ArbiterEingang(
        meldungen=[_m("klima", aktiv=True, min_position=38, vorrang_min=38)],
        alarm=AlarmWirkung(position=0, ueberstimmt_min=True),
    ))
    assert e.position == 38 and e.gesperrt
