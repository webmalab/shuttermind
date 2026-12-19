"""Tests des Konfigurations-Datenmodells."""
from custom_components.shuttermind.logic.modell import Rollladen, Zeitpunkt


def _buero() -> dict:
    """Büro OG im neuen Modell."""
    offen_100 = {"standard": {"aktion": "position", "wert": 100}}
    return {
        "name": "Büro OG",
        "cover": {"entity_id": "cover.buero_rollladen"},
        "standardposition": 100,
        "kontakte": [{"id": "fenster", "name": "Fenster", "entity_id": "binary_sensor.buero_fenster"}],
        "fensterzustaende": [
            {
                "id": "offen",
                "name": "Offen",
                "bedingungen": [{"kontakt_id": "fenster", "ist": "offen"}],
            }
        ],
        "fenster_modus": {"offen": 100},
        "modi": [
            {"id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
             "fenster_verhalten": offen_100},
            {"id": "zeit", "typ": "zeit", "name": "Zeit", "fenster_verhalten": offen_100},
            {"id": "schlummer", "typ": "schlummer", "name": "Schlummermodus", "fenster_verhalten": offen_100},
            {"id": "hitzeschutz", "typ": "hitzeschutz", "name": "Hitzeschutz",
             "fenster_verhalten": offen_100},
        ],
    }


def test_buero_ist_gueltig():
    r = Rollladen.aus_dict(_buero())
    assert r.pruefe() == []
    assert r.testbetrieb is True  # Standard: neue Rollläden fahren nicht
    assert [m.id for m in r.modi] == ["manuell", "zeit", "schlummer", "hitzeschutz"]
    assert r.modi[0].automatik_gesteuert is False
    assert r.zustands_ids() == ["offen", "geschlossen"]


def test_rundreise_dict():
    d = Rollladen.aus_dict(_buero()).zu_dict()
    assert Rollladen.aus_dict(d).zu_dict() == d


def test_standardwerte():
    r = Rollladen.aus_dict({"name": "X", "cover": {"entity_id": "cover.x"}})
    assert (r.standardposition, r.testbetrieb, r.behangtyp) == (100, True, "rollladen")
    assert r.pruefe() == []


def test_pflichtfelder_und_cover():
    r = Rollladen.aus_dict({"name": " ", "cover": {"entity_id": "light.x"}, "standardposition": 150})
    fehler = r.pruefe()
    assert any("Name" in t for t in fehler)
    assert any("Typ „cover“" in t for t in fehler)
    assert any("Standardposition" in t for t in fehler)


def test_kontakte_und_zustaende_pruefen():
    d = _buero()
    d["kontakte"].append({"id": "fenster", "name": "doppelt", "entity_id": "binary_sensor.b"})
    d["fensterzustaende"][0]["bedingungen"].append({"kontakt_id": "fenster", "ist": "gekippt"})
    d["fensterzustaende"].append({"id": "x", "name": "Ohne Kontakt", "bedingungen": [
        {"kontakt_id": "gibtsnicht", "ist": "offen"}]})
    fehler = Rollladen.aus_dict(d).pruefe()
    assert any("mehrfach" in t for t in fehler)
    assert any("nicht möglich" in t for t in fehler)  # gekippt nur bei Türgriff
    assert any("existiert nicht" in t for t in fehler)


def test_schlafzimmer_mit_tuergriff_und_zwei_fluegeln():
    d = {
        "name": "Schlafzimmer OG",
        "cover": {"entity_id": "cover.schlafzimmer"},
        "kontakte": [
            {"id": "griff", "name": "Türgriff", "entity_id": "sensor.griff", "typ": "griff"},
            {"id": "fluegel1", "name": "Flügel 1", "entity_id": "binary_sensor.f1"},
            {"id": "fluegel2", "name": "Flügel 2", "entity_id": "binary_sensor.f2"},
        ],
        "fensterzustaende": [
            {"id": "ganz_offen", "name": "Tür ganz offen", "verknuepfung": "und", "bedingungen": [
                {"kontakt_id": "fluegel1", "ist": "offen"}, {"kontakt_id": "fluegel2", "ist": "offen"}]},
            {"id": "gekippt", "name": "Gekippt", "bedingungen": [
                {"kontakt_id": "griff", "ist": "gekippt"}]},
        ],
        "fenster_modus": {"ganz_offen": 100, "gekippt": None},
    }
    r = Rollladen.aus_dict(d)
    assert r.pruefe() == []
    assert r.zustands_ids() == ["ganz_offen", "gekippt", "geschlossen"]


def test_modi_pruefen():
    d = _buero()
    d["modi"][1]["typ"] = "unbekannt"
    d["modi"][2]["fenster_verhalten"] = {
        "standard": {"aktion": "position", "wert": 120},
        "pro_zustand": {"nixda": {"aktion": "pausieren"}},
    }
    d["modi"][3]["id"] = "manuell"
    fehler = Rollladen.aus_dict(d).pruefe()
    assert any("unbekannter Typ" in t for t in fehler)
    assert any("zwischen 0 und 100" in t for t in fehler)
    assert any("unbekannter Fensterzustand" in t for t in fehler)
    assert any("mehrfach" in t for t in fehler)


def test_fenster_einstellung_wird_geprueft():
    d = _buero()
    d["fensterzustaende"][0]["verhalten"] = {"aktion": "position", "wert": 130}
    d["fenster_standard"] = {"aktion": "pausieren"}
    fehler = Rollladen.aus_dict(d).pruefe()
    assert any("zwischen 0 und 100" in t for t in fehler)
    assert any("hier sind nur „Feste Position“" in t for t in fehler)


def test_fenster_einstellung_nichts_aendern_laesst_sich_speichern():
    d = _buero()
    d["fensterzustaende"][0]["verhalten"] = {"aktion": "ignorieren", "wert": None}
    d["fenster_standard"] = {"aktion": "ignorieren"}
    assert Rollladen.aus_dict(d).pruefe() == []


def test_alter_fenster_modus_wandert_in_den_zustand():
    d = _buero()
    d["fenster_modus"] = {"offen": 70}
    r = Rollladen.aus_dict(d)
    assert r.fensterzustaende[0].verhalten.aktion == "position" and r.fensterzustaende[0].verhalten.wert == 70
    assert "fenster_modus" not in r.zu_dict()
    assert Rollladen.aus_dict(r.zu_dict()).fensterzustaende[0].verhalten.wert == 70


def test_fenster_aktion_je_zustand():
    d = _buero()
    d["fensterzustaende"][0]["verhalten"] = {"aktion": "min_position", "wert": 40}
    r = Rollladen.aus_dict(d)
    assert r.fenster_aktion("geschlossen") is None
    assert r.fenster_aktion(r.fensterzustaende[0].id).wert == 40
    assert r.fenster_aktion("geoeffnet") == r.fenster_standard  # ohne eigene Zustaende gilt der Standard
    assert r.fenster_standard.aktion == "position" and r.fenster_standard.wert == 100
    assert r.fenster_bei_automatik_aus is True


def test_zeitpunkt():
    assert Zeitpunkt("sonne", "blueHourDuskStart", 30).pruefe() == []
    assert Zeitpunkt("uhrzeit", "00:00").pruefe() == []
    assert Zeitpunkt("uhrzeit", "24:00").pruefe() != []
    assert Zeitpunkt("sonne", "gibtsNicht").pruefe() != []
    assert Zeitpunkt("sonne", "civilDusk", 5000).pruefe() != []
    assert Zeitpunkt("uhrzeit", "08:00", spaetestens="9:00").pruefe() != []
    assert Zeitpunkt("xyz", "08:00").pruefe() != []
    assert Zeitpunkt.aus_dict(Zeitpunkt("sonne", "civilDawn", -10, "05:00").zu_dict()) == Zeitpunkt(
        "sonne", "civilDawn", -10, "05:00"
    )


def test_leere_position_nur_dort_erlaubt_wo_sie_nicht_wirkt():
    d = _buero()
    d["modi"] = [
        {"id": "schlummer", "typ": "schlummer", "name": "Kinder", "einstellungen": {"plaene": {
            "sommer": {"aktiv": False, "zeitpunkte": [], "position": None},
            "winter": {"aktiv": True, "zeitpunkte": [{"art": "sonne", "wert": "blueHourDuskEnd"}], "position": 0},
        }}},
        {"id": "wetter", "typ": "wetterschutz", "name": "Wetter", "einstellungen": {
            "ausloeser": [{"art": "hagel", "aktiv": False, "position": None}]}},
    ]
    assert Rollladen.aus_dict(d).pruefe() == []
    d["modi"][0]["einstellungen"]["plaene"]["winter"]["position"] = None
    d["modi"][1]["einstellungen"]["ausloeser"][0]["aktiv"] = True
    fehler = Rollladen.aus_dict(d).pruefe()
    assert any("Winter: Position" in t for t in fehler) and any("Hagel: Position" in t for t in fehler)
    d = _buero()
    d["standardposition"] = None
    assert any("Standardposition" in t for t in Rollladen.aus_dict(d).pruefe())


def test_leere_allgemeine_fensterposition_zaehlt_nur_ohne_eigene_zustaende():
    d = _buero()
    d["fenster_standard"] = {"aktion": "position", "wert": None}
    assert Rollladen.aus_dict(d).pruefe() == []
    d["fensterzustaende"] = []
    assert any("Bei offenem Fenster" in t for t in Rollladen.aus_dict(d).pruefe())


def test_verzoegerung_der_rueckmeldung():
    assert Rollladen.aus_dict({"name": "X", "cover": {"entity_id": "cover.x"}}).cover.meldeverzoegerung_s is None
    gut = Rollladen.aus_dict({"name": "X", "cover": {"entity_id": "cover.x", "meldeverzoegerung_s": 30}})
    assert gut.cover.meldeverzoegerung_s == 30 and gut.pruefe() == []
    for falsch in (-1, 301, "viel"):
        r = Rollladen.aus_dict({"name": "X", "cover": {"entity_id": "cover.x", "meldeverzoegerung_s": falsch}})
        assert any("Verzögerung der Rückmeldung" in t for t in r.pruefe()), falsch


# --- Antriebswerte leer, bis die Messfahrt es füllt ---------------------------------------

def _mit_cover(**cover) -> Rollladen:
    d = _buero()
    d["cover"] = {"entity_id": "cover.buero_rollladen", **cover}
    return Rollladen.aus_dict(d)


def test_fahrverhalten_startet_leer_und_auto_gilt_als_offen():
    assert _mit_cover().fahrverhalten_offen() == [
        "Meldet „öffnet/schließt“", "Position anfahrbar", "Stopp möglich", "Art der Bedienung",
    ]
    alt = _mit_cover(fahrstatus="auto", position="auto", stopp="ja", handbedienung="rueckmeldung")
    assert alt.cover.fahrstatus is None and alt.cover.position is None
    assert alt.fahrverhalten_offen() == ["Meldet „öffnet/schließt“", "Position anfahrbar"]
    assert alt.pruefe() == []  # offen ist kein Fehler, nur ein Hinweis


def test_ohne_fahrstatus_sind_fahrzeiten_und_verzoegerung_pflicht():
    fehler = _mit_cover(fahrstatus="nein").pruefe()
    assert any("„Fahrzeit auf“ und „Fahrzeit zu“" in f for f in fehler)
    assert any("Verzögerung der Rückmeldung" in f for f in fehler)
    mit = _mit_cover(fahrstatus="nein", fahrzeit_auf_s=30, fahrzeit_zu_s=28, meldeverzoegerung_s=0)
    assert mit.pruefe() == []  # 0 ist erlaubt (meldet sofort)
    assert _mit_cover(fahrstatus="ja").pruefe() == []


def test_ohne_position_keine_zwischenwerte():
    d = _buero()
    d["cover"] = {"entity_id": "cover.buero_rollladen", "position": "nein"}
    d["standardposition"] = 40
    fehler = Rollladen.aus_dict(d).pruefe()
    assert any("keine Position anfahren" in f and "40 %" in f for f in fehler)
    d["standardposition"] = 100
    assert not any("40 %" in f for f in Rollladen.aus_dict(d).pruefe())


def test_lockern_setzt_position_nein_mit_zwischenwerten_auf_offen():
    """Ältere Sicherung mit „Position anfahrbar: nein“, aber Zwischenwerten."""
    r = Rollladen.aus_dict({"name": "X", "cover": {"entity_id": "cover.x", "position": "nein", "fahrstatus": "ja"},
                            "standardposition": 60})
    assert r.lockere_fahrverhalten() == ["Position anfahrbar"] and r.cover.position is None
    ok = Rollladen.aus_dict({"name": "X", "cover": {"entity_id": "cover.x", "position": "nein", "fahrstatus": "ja"},
                             "standardposition": 100})
    assert ok.lockere_fahrverhalten() == [] and ok.cover.position == "nein"


def test_gespeicherte_bedienung_bleibt_nach_der_umbenennung_erhalten():
    """2026-12-18: Nur die Beschriftung der Handbedienung ist neu; die gespeicherten Werte gelten unverändert."""
    assert _mit_cover(handbedienung="befehle").cover.handbedienung == "befehle"
    assert _mit_cover(handbedienung="rueckmeldung").cover.handbedienung == "rueckmeldung"
    assert _mit_cover(handbedienung="").cover.handbedienung is None
    assert _mit_cover(handbedienung="befehle").pruefe() == []
    assert _mit_cover(handbedienung="irgendwas").pruefe(), "ein unbekannter Wert wird weiter beanstandet"


def test_diagnose_zeigt_die_neue_beschriftung():
    from custom_components.shuttermind.diagnosebericht import _FAEHIGKEIT

    assert (_FAEHIGKEIT["befehle"], _FAEHIGKEIT["rueckmeldung"]) == ("Nur über Home Assistant", "Auch am Antrieb selbst")
