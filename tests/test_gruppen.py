"""Gruppen: reine Logik."""
from datetime import datetime, timedelta

from custom_components.shuttermind.logic.gruppen import (
    SAMMEL_S,
    Staffel,
    gruppe_von,
    lies_gruppen,
    mit_gruppenregeln,
    pruefe_gruppe,
    sicheres_ziel,
)
from custom_components.shuttermind.logic.modell import FensterAktion

REGEL = {"id": "frost", "typ": "begrenzer", "name": "Frost", "einstellungen": {"art": "sperre"}}


def _gruppen(**extra):
    return lies_gruppen([{"id": "dach", "name": "Dach", "rollladen": ["a", "b"], "regeln": [REGEL], **extra}])


def _ids(daten):
    return [m["id"] for m in daten["modi"]]


def test_unbrauchbares_wird_uebergangen():
    assert lies_gruppen(None) == []
    assert lies_gruppen([1, {"name": "ohne id"}]) == []
    g = lies_gruppen([{"id": "x", "staffelung_s": "viel", "rollladen": 5, "regeln": [{"typ": "zeit", "id": "z"}]}])[0]
    assert (g.staffelung_s, g.rollladen, g.regeln) == (0.0, [], [])


def test_regel_steht_ganz_oben_und_laesst_sich_verschieben_oder_abschalten():
    daten = {"modi": [{"id": "m", "typ": "manuell"}, {"id": "z", "typ": "zeit"}]}
    assert _ids(mit_gruppenregeln(daten, _gruppen(), "a")) == ["g_dach_frost", "m", "z"]
    assert mit_gruppenregeln(daten, _gruppen(), "fremd") is daten
    for abweichung, erwartet in (
        ({"nach": "z"}, ["m", "z", "g_dach_frost"]), ({"nach": ""}, ["g_dach_frost", "m", "z"]),
        ({"nach": "m"}, ["m", "g_dach_frost", "z"]), ({"nach": "weg"}, ["g_dach_frost", "m", "z"]),
        ({"aus": True}, ["m", "z"]),
    ):
        mit = {**daten, "gruppen_regeln": {"g_dach_frost": abweichung}}
        assert _ids(mit_gruppenregeln(mit, _gruppen(), "a")) == erwartet
    ohne_manuell = {"modi": [{"id": "z", "typ": "zeit"}]}
    assert _ids(mit_gruppenregeln(ohne_manuell, _gruppen(), "a")) == ["g_dach_frost", "z"]


ZWEI = [{"id": "dach", "name": "Dach", "rollladen": ["a"], "regeln": [
    REGEL, {"id": "hitze", "typ": "begrenzer", "name": "Hitze", "einstellungen": {"art": "sperre"}}]},
    {"id": "sued", "name": "Süd", "rollladen": ["a"], "regeln": [
        {"id": "sturm", "typ": "begrenzer", "name": "Sturm", "einstellungen": {"art": "sperre"}}]}]


def test_regeln_lassen_sich_hinter_andere_gruppenregeln_setzen():
    daten = {"modi": [{"id": "m", "typ": "manuell"}, {"id": "z", "typ": "zeit"}]}
    g = lies_gruppen(ZWEI)
    assert _ids(mit_gruppenregeln(daten, g, "a")) == ["g_dach_frost", "g_dach_hitze", "g_sued_sturm", "m", "z"]
    # frei gemischt: Sturm ganz oben, dann m, Hitze, z, Frost (Kette über Regeln aus zwei Gruppen)
    mit = {**daten, "gruppen_regeln": {
        "g_sued_sturm": {"nach": ""}, "g_dach_hitze": {"nach": "m"}, "g_dach_frost": {"nach": "z"}}}
    assert _ids(mit_gruppenregeln(mit, g, "a")) == ["g_sued_sturm", "m", "g_dach_hitze", "z", "g_dach_frost"]
    kette = {**daten, "gruppen_regeln": {
        "g_dach_frost": {"nach": "z"}, "g_sued_sturm": {"nach": "g_dach_frost"}, "g_dach_hitze": {"nach": "g_sued_sturm"}}}
    assert _ids(mit_gruppenregeln(kette, g, "a")) == ["m", "z", "g_dach_frost", "g_sued_sturm", "g_dach_hitze"]


def test_abgeschaltete_regel_haelt_ihren_platz_fuer_nachfolger():
    daten = {"modi": [{"id": "m", "typ": "manuell"}, {"id": "z", "typ": "zeit"}], "gruppen_regeln": {
        "g_dach_frost": {"nach": "m", "aus": True}, "g_dach_hitze": {"nach": "g_dach_frost"}, "g_sued_sturm": {"aus": True}}}
    assert _ids(mit_gruppenregeln(daten, lies_gruppen(ZWEI), "a")) == ["m", "g_dach_hitze", "z"]
    alle_aus = {**daten, "gruppen_regeln": {k: {"aus": True} for k in ("g_dach_frost", "g_dach_hitze", "g_sued_sturm")}}
    assert mit_gruppenregeln(alle_aus, lies_gruppen(ZWEI), "a") is alle_aus


def test_ring_und_selbstbezug_landen_oben():
    daten = {"modi": [{"id": "m", "typ": "manuell"}], "gruppen_regeln": {
        "g_dach_frost": {"nach": "g_dach_hitze"}, "g_dach_hitze": {"nach": "g_dach_frost"},
        "g_sued_sturm": {"nach": "g_sued_sturm"}}}
    assert _ids(mit_gruppenregeln(daten, lies_gruppen(ZWEI), "a")) == ["g_dach_frost", "g_dach_hitze", "g_sued_sturm", "m"]


def test_pruefung():
    gut = {"name": "OG", "rollladen": [], "staffelung_s": 3, "regeln": []}
    assert pruefe_gruppe(gut, _gruppen()) == []
    assert pruefe_gruppe({**gut, "name": " dach "}, _gruppen())
    assert pruefe_gruppe({**gut, "name": ""}, [])
    assert pruefe_gruppe({**gut, "staffelung_s": 61}, [])
    assert pruefe_gruppe({**gut, "regeln": [{"id": "z", "typ": "zeit"}]}, [])
    assert pruefe_gruppe({**gut, "regeln": [REGEL, REGEL]}, [])


def test_fenster_begrenzt_nur_das_zufahren():
    assert sicheres_ziel(0, None) == 0
    assert sicheres_ziel(0, FensterAktion("position", 100)) == 100
    assert sicheres_ziel(0, FensterAktion("min_position", 30)) == 30


def test_staffel():
    gruppen = _gruppen(staffelung_s=5)
    staffel, t = Staffel(), datetime(2026, 1, 1, 12)
    runde = t + timedelta(seconds=SAMMEL_S)
    # beide melden sich zur Runde an und warten bis zu ihrem Ende
    assert staffel.warte_bis("a", gruppen, t) == runde
    assert staffel.warte_bis("b", gruppen, t) == runde
    assert staffel.warte_bis("a", gruppen, runde) is None  # der Erste fährt
    spaeter = staffel.warte_bis("b", gruppen, runde)
    assert spaeter == runde + timedelta(seconds=5)
    assert staffel.warte_bis("b", gruppen, runde + timedelta(seconds=2)) == spaeter  # Platz bleibt
    assert staffel.warte_bis("b", gruppen, spaeter) is None
    assert staffel.warte_bis("fremd", gruppen, t) is None
    assert staffel.warte_bis("a", _gruppen(), t) is None  # ohne versetztes Fahren
    # viel später: neue Runde
    neu = t + timedelta(minutes=5)
    assert staffel.warte_bis("a", gruppen, neu) == neu + timedelta(seconds=SAMMEL_S)


def test_staffel_haelt_die_reihenfolge_der_gruppe_ein():
    gruppen = lies_gruppen([{"id": "eg", "name": "EG", "rollladen": ["c", "a", "b"], "staffelung_s": 10}])
    staffel, t = Staffel(), datetime(2026, 1, 1, 12)
    runde = t + timedelta(seconds=SAMMEL_S)
    for rid in ("a", "b", "c"):  # rechnen in anderer Reihenfolge
        assert staffel.warte_bis(rid, gruppen, t) == runde
    # „b“ ruft zuerst wieder an, bekommt aber den dritten Platz
    assert staffel.warte_bis("b", gruppen, runde) == runde + timedelta(seconds=20)
    assert staffel.warte_bis("a", gruppen, runde) == runde + timedelta(seconds=10)
    assert staffel.warte_bis("c", gruppen, runde) is None


def test_staffel_wer_nach_der_runde_kommt_reiht_sich_hinten_an():
    gruppen = lies_gruppen([{"id": "eg", "name": "EG", "rollladen": ["a", "b"], "staffelung_s": 10}])
    staffel, t = Staffel(), datetime(2026, 1, 1, 12)
    runde = t + timedelta(seconds=SAMMEL_S)
    assert staffel.warte_bis("b", gruppen, t) == runde
    assert staffel.warte_bis("b", gruppen, runde) is None
    spaeter = runde + timedelta(seconds=3)
    assert staffel.warte_bis("a", gruppen, spaeter) == spaeter + timedelta(seconds=SAMMEL_S)
    assert staffel.warte_bis("a", gruppen, spaeter + timedelta(seconds=SAMMEL_S)) == runde + timedelta(seconds=10)


def test_kaputte_regel_wird_uebergangen():
    kaputt = {"id": "x", "typ": "begrenzer", "einstellungen": {"art": "unsinn"}, "fenster_verhalten": 5}
    assert [r["id"] for r in _gruppen(regeln=[kaputt, REGEL])[0].regeln] == ["frost"]


def test_staffel_zaehlt_ab_der_tatsaechlichen_fahrt():
    gruppen = _gruppen(staffelung_s=20)
    staffel, t0 = Staffel(), datetime(2026, 1, 1, 12)
    runde = t0 + timedelta(seconds=SAMMEL_S)
    staffel.warte_bis("a", gruppen, t0)
    staffel.warte_bis("b", gruppen, t0)
    assert staffel.warte_bis("a", gruppen, runde) is None
    assert staffel.warte_bis("b", gruppen, runde) == runde + timedelta(seconds=20)
    spaet = runde + timedelta(seconds=35)
    assert staffel.warte_bis("b", gruppen, spaet) is None
    # danach wieder „a“: neue Runde, Abstand ab der tatsächlichen Fahrt von „b“
    assert staffel.warte_bis("a", gruppen, spaet + timedelta(seconds=1)) == spaet + timedelta(seconds=1 + SAMMEL_S)
    assert staffel.warte_bis("a", gruppen, spaet + timedelta(seconds=1 + SAMMEL_S)) == spaet + timedelta(seconds=20)


ZEIT = {"id": "abend", "typ": "zeit", "name": "Abend", "fenster_verhalten": {
    "standard": {"aktion": "pausieren"}, "pro_zustand": {"gekippt": {"aktion": "ignorieren"}}},
    "einstellungen": {"plaene": {"winter": {
        "aktiv": True,
        "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "20:00", "versatz_min": 5}, "position": 10},
        "auffahren": {"aktiv": True, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}, "position": 100,
                      "frei": {"art": "spaeter", "zeitpunkt": {"art": "uhrzeit", "wert": "09:00"}}},
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {"offen": {"aktion": "pausieren"}}},
    }}}}
SCHLUMMER = {"id": "nacht", "typ": "schlummer", "name": "Nacht", "einstellungen": {"plaene": {
    "winter": {"aktiv": True, "zeitpunkte": [{"art": "uhrzeit", "wert": "19:00"}], "position": 0}}}}


def _vorlagen():
    return lies_gruppen([{"id": "schlummer", "name": "Kinder", "rollladen": ["a"], "regeln": [ZEIT, SCHLUMMER]}])


def test_zeit_und_schlummer_als_vorlage_ohne_fensterzustaende():
    g = _vorlagen()[0]
    assert [r["typ"] for r in g.regeln] == ["zeit", "schlummer"]
    assert g.regeln[0]["fenster_verhalten"] == {"standard": {"aktion": "pausieren"}, "pro_zustand": {}}
    assert g.regeln[0]["einstellungen"]["plaene"]["winter"]["fenster_verhalten"]["pro_zustand"] == {}
    assert ZEIT["fenster_verhalten"]["pro_zustand"], "das Original bleibt unverändert"
    assert lies_gruppen([{"id": "x", "regeln": [{"id": "m", "typ": "manuell", "name": "M"}]}])[0].regeln == []
    assert pruefe_gruppe({"name": "X", "rollladen": [], "regeln": [ZEIT, SCHLUMMER]}, []) == []
    assert "nur Grenze/Sperre, Zeit- und Schlummermodus" in " ".join(
        pruefe_gruppe({"name": "X", "rollladen": [], "regeln": [{"id": "m", "typ": "manuell", "name": "M"}]}, []))


def test_anpassungen_je_rollladen():
    daten = {"modi": [], "gruppen_regeln": {
        "g_schlummer_abend": {"position_zu": 0, "position_auf": 80, "versatz_min": -15},
        "g_schlummer_nacht": {"position_zu": 30, "versatz_min": 10}}}
    zeit, schlummer = mit_gruppenregeln(daten, _vorlagen(), "a")["modi"]
    w = zeit["einstellungen"]["plaene"]["winter"]
    assert (w["zufahren"]["position"], w["auffahren"]["position"]) == (0, 80)
    assert w["zufahren"]["zeitpunkt"]["versatz_min"] == -10, "zum vorhandenen Versatz addiert"
    assert w["auffahren"]["zeitpunkt"]["versatz_min"] == -15
    assert w["auffahren"]["frei"]["zeitpunkt"]["versatz_min"] == -15
    k = schlummer["einstellungen"]["plaene"]["winter"]
    assert (k["position"], k["zeitpunkte"][0]["versatz_min"]) == (30, 10)
    assert ZEIT["einstellungen"]["plaene"]["winter"]["zufahren"]["position"] == 10, "Vorlage unverändert"


def test_unbrauchbare_anpassungen_gelten_als_leer():
    for a in ({"position_zu": 150}, {"position_zu": "0"}, {"position_zu": True}, {"versatz_min": 9999}, {}):
        zeit = mit_gruppenregeln({"modi": [], "gruppen_regeln": {"g_schlummer_abend": a}}, _vorlagen(), "a")["modi"][0]
        assert zeit["einstellungen"]["plaene"]["winter"]["zufahren"]["position"] == 10
        assert zeit["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"]["versatz_min"] == 5
    sperre = mit_gruppenregeln({"modi": [], "gruppen_regeln": {"g_dach_frost": {"position_zu": 0}}}, _gruppen(), "a")
    assert sperre["modi"][0] == {**REGEL, "id": "g_dach_frost"}, "Grenze/Sperre werden nicht angepasst"


def test_fehlender_zeitpunkt_bleibt_fehlend_und_versatz_ist_begrenzt():
    ohne = {**ZEIT, "einstellungen": {"plaene": {"winter": {
        "aktiv": True, "zufahren": {"position": 10}, "auffahren": {"aktiv": False, "position": 100}}}}}
    g = lies_gruppen([{"id": "schlummer", "rollladen": ["a"], "regeln": [ohne]}])
    zeit = mit_gruppenregeln({"modi": [], "gruppen_regeln": {"g_schlummer_abend": {"position_zu": 0, "versatz_min": 30}}},
                             g, "a")["modi"][0]
    w = zeit["einstellungen"]["plaene"]["winter"]
    assert "zeitpunkt" not in w["zufahren"] and "zeitpunkt" not in w["auffahren"], "Vorgabe gilt weiter, kein None"
    assert w["zufahren"]["position"] == 0
    weit = {**ZEIT, "einstellungen": {"plaene": {"winter": {
        **ZEIT["einstellungen"]["plaene"]["winter"],
        "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "20:00", "versatz_min": 700}, "position": 10}}}}}
    g = lies_gruppen([{"id": "schlummer", "rollladen": ["a"], "regeln": [weit]}])
    zeit = mit_gruppenregeln({"modi": [], "gruppen_regeln": {"g_schlummer_abend": {"versatz_min": 60}}}, g, "a")["modi"][0]
    assert zeit["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"]["versatz_min"] == 720
    halb = mit_gruppenregeln({"modi": [], "gruppen_regeln": {"g_schlummer_abend": {"position_zu": 2.5}}}, _vorlagen(), "a")
    assert halb["modi"][0]["einstellungen"]["plaene"]["winter"]["zufahren"]["position"] == 3, "rundet wie das Panel"


def test_gruppe_von_findet_die_herkunft_eines_modus():
    gruppen = lies_gruppen([{"id": "dach", "name": "Dach", "rollladen": ["a"], "regeln": [REGEL]}])
    assert gruppe_von(gruppen, "g_dach_frost").id == "dach"
    assert gruppe_von(gruppen, "zeit") is None
    assert gruppe_von(gruppen, "g_dach_gibtsnicht") is None


def test_hat_platz_erst_nach_der_sammelrunde():
    gruppen = _gruppen(staffelung_s=5)
    staffel, t = Staffel(), datetime(2026, 1, 1, 12)
    runde = t + timedelta(seconds=SAMMEL_S)
    staffel.warte_bis("a", gruppen, t)
    staffel.warte_bis("b", gruppen, t)
    assert not staffel.hat_platz("b")
    staffel.warte_bis("b", gruppen, runde)
    assert staffel.hat_platz("b")
