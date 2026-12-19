"""Eingespielter und geladener Stand: Anzeige und Neustart-Hinweis."""

from custom_components.shuttermind.logic.stand import bewerte_stand, lese_stand


def test_lese_stand_gueltig_und_kaputt():
    assert lese_stand('{"commit": "abc1234", "zeit": "2026-12-19T22:00", "python": "h1", "x": 1}') == {
        "commit": "abc1234", "zeit": "2026-12-19T22:00", "python": "h1"}
    for kaputt in (None, "", "kein json", "[1]", "{}", '{"commit": ""}'):
        assert lese_stand(kaputt) is None


def test_ohne_datei_nichts_anzeigen():
    assert bewerte_stand(None, None) == {"commit": None, "laeuft": None, "neustart": False}
    assert bewerte_stand({"commit": "a", "python": "p"}, None)["neustart"] is False


def test_gleicher_python_stand_kein_neustart_auch_bei_neuem_commit():
    geladen = {"commit": "aaa", "python": "p1"}
    platte = {"commit": "bbb", "python": "p1"}  # nur Panel oder Doku geändert
    assert bewerte_stand(geladen, platte) == {"commit": "bbb", "laeuft": "bbb", "neustart": False}


def test_anderer_python_stand_verlangt_neustart():
    geladen = {"commit": "aaa", "python": "p1"}
    platte = {"commit": "bbb", "python": "p2"}
    assert bewerte_stand(geladen, platte) == {"commit": "bbb", "laeuft": "aaa", "neustart": True}


def test_datei_kam_nach_dem_start_dazu():
    assert bewerte_stand(None, {"commit": "bbb", "python": "p2"}) == {"commit": "bbb", "laeuft": None, "neustart": True}


def test_stand_datei_wird_gelesen_und_fehlt_ohne_fehler(tmp_path, monkeypatch):
    from custom_components.shuttermind import verwaltung

    monkeypatch.setattr(verwaltung, "_STAND_DATEI", tmp_path / "stand.json")
    assert verwaltung._stand_lesen() is None  # fremde Installation: keine Datei
    (tmp_path / "stand.json").write_text('{"commit": "abc1234", "zeit": "z", "python": "h"}', encoding="utf-8")
    assert verwaltung._stand_lesen() == {"commit": "abc1234", "zeit": "z", "python": "h"}
