"""Stopp mitten in der Fahrt: Hand oder Hindernis? Reine Entscheidung der Probe-Fahrt."""

from custom_components.shuttermind.logic.stopp_probe import plane_probe, urteil_stopp


def test_probe_geht_in_richtung_des_ziels():
    assert plane_probe(83, 0, 5) == 78  # zufahren
    assert plane_probe(40, 100, 5) == 45  # aufmachen


def test_probe_nie_ueber_das_ziel_hinaus():
    assert plane_probe(50, 44, 10) == 44  # nur noch 6 % bis zum Ziel
    assert plane_probe(0, 100, 150) == 100


def test_keine_probe_wenn_das_ziel_nah_ist_oder_aus():
    assert plane_probe(97, 100, 5) is None  # gilt als erreicht
    assert plane_probe(50, 100, 0) is None  # Schritt 0 = aus
    assert plane_probe(50, 100, -3) is None
    assert plane_probe(None, 100, 5) is None
    assert plane_probe(50, "x", 5) is None


def test_urteil_hand_wenn_der_rollladen_der_probe_folgt():
    assert urteil_stopp(83, 78, 78) == "hand"
    assert urteil_stopp(83, 78, 80) == "hand"  # mehr als die Hälfte der Strecke
    assert urteil_stopp(40, 45, 45) == "hand"


def test_urteil_hindernis_wenn_er_sich_nicht_bewegt():
    assert urteil_stopp(83, 78, 83) == "hindernis"
    assert urteil_stopp(83, 78, 82) == "hindernis"  # weniger als die Hälfte
    assert urteil_stopp(83, 78, 88) == "hindernis"  # in die falsche Richtung
    assert urteil_stopp(40, 45, 40) == "hindernis"
    assert urteil_stopp(83, 78, 100) == "anders"  # jemand hat währenddessen zurückgefahren


def test_urteil_anders_wenn_jemand_waehrenddessen_bedient_hat():
    assert urteil_stopp(83, 78, 0) == "anders"  # deutlich über die Probe hinaus
    assert urteil_stopp(83, 78, 83 - 7.5) == "hand"  # grenzwertig noch die Probe
    assert urteil_stopp(40, 45, 100) == "anders"


def test_urteil_bei_kaputten_werten_ist_hindernis():
    assert urteil_stopp(None, 78, 78) == "hindernis"
    assert urteil_stopp(50, 50, 50) == "hindernis"
