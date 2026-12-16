"""Plausibilitätshinweise (reine Logik)."""
import copy
import re

from custom_components.shuttermind.logic.plausibel import Hinweis, pruefe, sichtbar
from custom_components.shuttermind.logic.sprache import setze_sprache

COVER = "cover.test"
VOLL = {"entity_id": COVER, "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"}
OFFEN = {"entity_id": COVER, "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"}  # Fahrstatus offen


def _modus(mid, typ, name=None, **einstellungen):
    return {"id": mid, "typ": typ, "name": name or mid.capitalize(), "einstellungen": einstellungen}


def _zeit(mid="zeit", auffahren=True, **extra):
    plan = {
        "aktiv": True,
        "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "21:00"}, "position": 0},
        "auffahren": {"aktiv": auffahren, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}, "position": 100},
    }
    plan.update(extra)
    return _modus(mid, "zeit", plaene={"sommer": plan, "winter": copy.deepcopy(plan)})


def _daten(*modi, **extra):
    return {"name": "Test", "cover": dict(VOLL), "testbetrieb": False, "modi": list(modi), **extra}


def _arten(hinweise):
    return [(h.art, h.modus_id) for h in hinweise]


def test_ohne_auffaelligkeiten_keine_hinweise():
    assert pruefe(_daten(_modus("manuell", "manuell"), _zeit())) == []


def test_unter_einem_zeitmodus_mit_auffahren_kommt_nichts_zum_zug():
    hinweise = pruefe(_daten(_zeit(), _modus("hitze", "hitzeschutz", "Hitzeschutz", lux_entity="sensor.l",
                                                aussentemp_entity="sensor.a", innen_temp_entity="sensor.i")))
    assert _arten(hinweise) == [("verdeckt", "hitze")]
    assert "„Hitzeschutz“ kommt nie zum Zug" in hinweise[0].text and "„Zeit“ ausgeschaltet ist" in hinweise[0].text


def test_ohne_auffahren_meldet_der_zeitmodus_tagsueber_nichts():
    hinweise = pruefe(_daten(_zeit(auffahren=False), _modus("sonder", "sonderzeitraum")))
    assert hinweise == []


def test_nur_eine_jahreszeit_zaehlt_bei_fester_jahreszeit():
    zeit = _zeit()
    zeit["einstellungen"]["plaene"]["winter"] = {**zeit["einstellungen"]["plaene"]["winter"], "auffahren": {"aktiv": False}}
    zeit["einstellungen"]["jahreszeit_modus"] = "sommer"
    assert _arten(pruefe(_daten(zeit, _modus("sonder", "sonderzeitraum")))) == [("verdeckt", "sonder")]
    zeit["einstellungen"]["jahreszeit_modus"] = "automatisch"
    assert pruefe(_daten(zeit, _modus("sonder", "sonderzeitraum"))) == []


def test_manuell_unter_dem_zeitmodus_haelt_nicht():
    hinweise = pruefe(_daten(_zeit(), _modus("manuell", "manuell")))
    assert _arten(hinweise) == [("verdeckt", "manuell")]
    assert hinweise[0].text.startswith("Handbedienung hält nicht")


def test_fenster_pausieren_wird_erwaehnt():
    zeit = _zeit()
    zeit["fenster_verhalten"] = {"standard": {"aktion": "pausieren"}}
    hinweise = pruefe(_daten(zeit, _modus("sonder", "sonderzeitraum")))
    assert "am offenen Fenster pausiert" in hinweise[0].text


def test_grenzen_begrenzer_unten_wird_nicht_verdeckt():
    hinweise = pruefe(_daten(_zeit(), _modus("katze", "begrenzer", art="grenzen", min_position=20)))
    assert hinweise == []


def test_fester_begrenzer_verdeckt_nichts_er_wird_ueber_den_schalter_benutzt():
    schlaf = _modus("schlaf", "begrenzer", "Schlafen", art="fest", fest_position=0)
    assert pruefe(_daten(schlaf, _modus("sonder", "sonderzeitraum"), _zeit(auffahren=False))) == []
    # über Manuell: nur der Hinweis, dass Handbefehle abgelehnt werden (der Fall Schlafzimmer)
    hinweise = pruefe(_daten(schlaf, _modus("manuell", "manuell"), _zeit(auffahren=False)))
    assert _arten(hinweise) == [("vor_hand", "schlaf")]


def test_modus_ueber_manuell_lehnt_handbefehle_ab():
    schlaf = _modus("schlaf", "begrenzer", "Schlafen", art="fest", fest_position=0,
                    bedingung={"konditionen": [{"id": "k", "art": "zustand", "entity_id": "input_boolean.s"}]})
    hinweise = pruefe(_daten(schlaf, _modus("manuell", "manuell", "Manuell")))
    assert _arten(hinweise) == [("vor_hand", "schlaf")]
    assert "werden Handbefehle abgelehnt" in hinweise[0].text


def test_wetterschutz_und_aufhebbarer_schlummermodus_ueber_manuell_sind_gewollt():
    wetter = _modus("wetter", "wetterschutz", ausloeser=[{"art": "sturm", "aktiv": True}], boeen_entity="sensor.b")
    schlummer = _modus("schlummer", "schlummer")
    assert pruefe(_daten(wetter, schlummer, _modus("manuell", "manuell"))) == []
    schlummer["einstellungen"]["aufheben_bei_manuell"] = False
    assert _arten(pruefe(_daten(wetter, schlummer, _modus("manuell", "manuell")))) == [("vor_hand", "schlummer")]


def test_verdeckte_manuell_meldet_keinen_zusaetzlichen_vorrang():
    assert _arten(pruefe(_daten(_zeit(), _modus("manuell", "manuell")))) == [("verdeckt", "manuell")]


def test_ausgeschaltete_modi_zaehlen_nicht():
    zeit = {**_zeit(), "aktiv": False}
    assert pruefe(_daten(zeit, _modus("manuell", "manuell"))) == []


def test_begrenzer_ohne_wirkung():
    leer = _modus("b1", "begrenzer", art="grenzen", min_position=0, max_position=100)
    fest = _modus("b2", "begrenzer", art="fest")
    hinweise = pruefe(_daten(leer, fest))
    assert _arten(hinweise) == [("begrenzer", "b1"), ("begrenzer", "b2")]
    assert "begrenzt nichts" in hinweise[0].text and "keine feste Position" in hinweise[1].text


def test_begrenzer_widersprechen_sich():
    hoch = _modus("hoch", "begrenzer", "Hoch", art="grenzen", max_position=30)
    tief = _modus("tief", "begrenzer", "Tief", art="grenzen", min_position=50)
    hinweise = pruefe(_daten(hoch, tief))
    assert _arten(hinweise) == [("begrenzer", "hoch")]
    assert "es gilt höchstens 30 %" in hinweise[0].text
    tief["einstellungen"]["min_vorrang"] = True  # „geht vor“: so gewollt (z. B. Lüftungskanal)
    assert pruefe(_daten(hoch, tief)) == []
    tief["einstellungen"]["min_vorrang"] = False
    tief["einstellungen"]["min_position"] = 30
    assert pruefe(_daten(hoch, tief)) == []


def test_hitzeschutz_ohne_sensoren():
    hitze = _modus("hitze", "hitzeschutz", "Hitze")
    hinweise = pruefe(_daten(hitze))
    assert _arten(hinweise) == [("quelle", "hitze")]
    assert "Helligkeitssensor, Außentemperatur und Innentemperatur fehlen" in hinweise[0].text
    zentral = {"lux_entity": "sensor.lux", "aussentemperatur_entity": "sensor.aussen"}
    assert "Innentemperatur fehlt " in pruefe(_daten(hitze), zentral)[0].text
    hitze["einstellungen"]["innen_temp_entity"] = "sensor.innen"
    assert pruefe(_daten(hitze), zentral) == []


def test_wetterschutz_ohne_ausloeser_oder_quelle():
    ohne = _modus("wetter", "wetterschutz", "Wetter")
    assert "keinen eingeschalteten Auslöser" in pruefe(_daten(ohne))[0].text
    sturm = _modus("wetter", "wetterschutz", "Wetter", ausloeser=[{"art": "sturm", "aktiv": True}, {"art": "hagel", "aktiv": True}])
    text = pruefe(_daten(sturm))[0].text
    assert "Sturm" in text and "Hagel" in text
    # Hagel kommt auch aus den Warnsensoren, Sturm nur mit „auch bei Warnung“
    assert "Hagel" not in pruefe(_daten(sturm), {"wetter_warn_entities": ["sensor.nina"]})[0].text
    sturm["einstellungen"]["ausloeser"][0]["bei_warnung"] = True
    assert pruefe(_daten(sturm), {"wetter_warn_entities": ["sensor.nina"]}) == []
    assert pruefe(_daten(sturm), {"wetter_boeen_entity": "sensor.b", "wetter_hagel_entity": "binary_sensor.h"}) == []


def test_helligkeit_als_zeitpunkt_braucht_einen_sensor():
    zeit = _zeit(auffahren=False)
    zeit["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": "50"}
    assert _arten(pruefe(_daten(zeit))) == [("quelle", "zeit")]
    assert pruefe(_daten(zeit), {"lux_entity": "sensor.lux"}) == []


def test_kontakt_ohne_fensterzustand():
    daten = _daten(
        kontakte=[{"id": "k1", "name": "Links", "entity_id": "binary_sensor.l"},
                  {"id": "k2", "name": "Rechts", "entity_id": "binary_sensor.r"}],
        fensterzustaende=[{"id": "offen", "name": "Offen", "bedingungen": [{"kontakt_id": "k1", "ist": "offen"}]}],
    )
    hinweise = pruefe(daten)
    assert [(h.art, h.schluessel) for h in hinweise] == [("quelle", "kontakt:k2")]
    daten["fensterzustaende"] = []
    assert pruefe(daten) == []  # ohne eigene Zustände zählt jeder Kontakt


def test_widerspruechliche_zeitpunkte():
    zeit = _zeit()
    zeit["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"] = {
        "art": "sonne", "wert": "sunset", "fruehestens": "22:00", "spaetestens": "21:00",
    }
    zeit["einstellungen"]["plaene"]["sommer"]["auffahren"]["zeitpunkt"] = {"art": "uhrzeit", "wert": "21:00"}
    texte = [h.text for h in pruefe(_daten(zeit)) if h.art == "zeitpunkt"]
    assert len(texte) == 1
    assert "Winter, Zufahren: „frühestens 22:00“ liegt nach „spätestens 21:00“" in texte[0]
    assert "Sommer: Auf- und Zufahren sind beide um 21:00 Uhr" in texte[0]


def test_hitzeschutz_mit_leerem_zeitfenster():
    hitze = _modus("hitze", "hitzeschutz", "Hitze", lux_entity="sensor.l", aussentemp_entity="sensor.a",
                   innen_temp_entity="sensor.i", aktiv_von={"art": "uhrzeit", "wert": "18:00"},
                   aktiv_bis={"art": "uhrzeit", "wert": "10:00"})
    assert _arten(pruefe(_daten(hitze))) == [("zeitpunkt", "hitze")]


def test_testbetrieb_gespeichert_oder_laufend():
    assert _arten(pruefe(_daten(testbetrieb=True))) == [("testbetrieb", None)]
    assert pruefe(_daten(testbetrieb=True), testbetrieb=False) == []
    assert _arten(pruefe(_daten(), testbetrieb=True)) == [("testbetrieb", None)]


def test_zwischenpositionen_ohne_positionsfahrt():
    hitze = _modus("hitze", "hitzeschutz", "Hitze", position=20, lux_entity="sensor.l",
                   aussentemp_entity="sensor.a", innen_temp_entity="sensor.i")
    daten = _daten(hitze, standardposition=100, cover={**VOLL, "position": None})
    assert _ohne(pruefe(daten)) == []  # offen und unbekannt: kein Hinweis
    assert _ohne(pruefe(daten, hat_position=True)) == []
    hinweise = _ohne(pruefe(daten, hat_position=False))
    assert _arten(hinweise) == [("zwischenposition", None)] and "Hitze 20 %" in hinweise[0].text
    daten["cover"]["position"] = "nein"
    assert _arten(pruefe(daten, hat_position=True)) == [("zwischenposition", None)]
    daten["cover"]["position"] = "ja"
    assert pruefe(daten, hat_position=False) == []


def test_unlesbare_daten_ergeben_keine_hinweise():
    assert pruefe({"modi": "kaputt"}) == []
    assert pruefe(_daten(_modus("zeit", "zeit", plaene="kaputt"))) == []


def test_ausgeblendet_bis_sich_der_text_aendert():
    h = [Hinweis("a", "testbetrieb", "Text 1"), Hinweis("b", "testbetrieb", "Text 2")]
    assert sichtbar(h, {"a": "Text 1"}) == [h[1]]
    assert sichtbar(h, {"a": "alter Text"}) == h
    assert sichtbar(h, None) == h


def _ohne(hinweise, art="fahrverhalten"):
    return [h for h in hinweise if h.art != art]


def test_ohne_fahrstatus_fahrzeit_und_verzoegerung_kommt_der_hinweis_zur_rueckmeldung():
    daten = _daten(cover=dict(OFFEN))
    assert _arten(_ohne(pruefe(daten, meldet_fahrstatus=False))) == [("rueckmeldung", None)]
    # noch nie bewegt (unbekannt) oder meldet „öffnet/schließt“: kein Hinweis
    assert _ohne(pruefe(daten)) == [] and _ohne(pruefe(daten, meldet_fahrstatus=True)) == []
    # die Einstellung „nein“ reicht auch ohne Laufzeitwissen; „ja“ übersteuert die Beobachtung
    assert _arten(pruefe(_daten(cover={**VOLL, "fahrstatus": "nein"}))) == [("rueckmeldung", None)]
    assert pruefe(_daten(), meldet_fahrstatus=False) == []


def test_fahrzeit_verzoegerung_oder_nur_befehle_beseitigen_den_hinweis_zur_rueckmeldung():
    for cover in (
        {"fahrzeit_auf_s": 30}, {"fahrzeit_zu_s": 30}, {"meldeverzoegerung_s": 30}, {"handbedienung": "befehle"},
    ):
        assert _ohne(pruefe(_daten(cover={**OFFEN, **cover}), meldet_fahrstatus=False)) == [], cover


def test_offenes_fahrverhalten_wird_gemeldet():
    hinweise = pruefe(_daten(cover={"entity_id": COVER, "fahrstatus": "ja"}))
    assert _arten(hinweise) == [("fahrverhalten", None)]
    assert "Position anfahrbar, Stopp möglich, Handbedienung erkennen an" in hinweise[0].text
    # das frühere „automatisch“ gilt als offen
    assert _arten(pruefe(_daten(cover={**VOLL, "stopp": "auto"}))) == [("fahrverhalten", None)]
    assert pruefe(_daten()) == []


def test_wiederholte_spruenge_empfehlen_befehle():
    daten = _daten()
    assert _arten(pruefe(daten, spruenge=2)) == [("spruenge", None)]
    assert pruefe(daten, spruenge=1) == [] and pruefe(daten) == []
    # Schwelle aus der Zentrale; 0 = aus; bei „Befehlen“ kein Hinweis
    assert pruefe(daten, {"sprung_hinweis_anzahl": 3}, spruenge=2) == []
    assert pruefe(daten, {"sprung_hinweis_anzahl": 0}, spruenge=5) == []
    assert pruefe(_daten(cover={**VOLL, "handbedienung": "befehle"}), spruenge=5) == []
    text = pruefe(daten, {"sprung_hinweis_tage": 14}, spruenge=2)[0].text
    assert "14 Tagen" in text and "Befehlen in Home Assistant" in text


def test_hinweise_auf_englisch():
    setze_sprache("en")
    daten = _daten(
        _zeit(), _modus("hand", "manuell", "Hand"), _modus("hitze", "hitzeschutz", "Heat"),
        _modus("grenze", "begrenzer", "Limit"), _modus("wetter", "wetterschutz", "Weather"),
        cover={**OFFEN, "position": "nein"}, standardposition=30,
    )
    texte = [h.text for h in pruefe(daten, spruenge=99)]
    assert any(t.startswith("Manual operation does not hold: “Zeit” is above “Hand”") for t in texte), texte
    assert any("“Heat” never gets a turn" in t for t in texte)
    assert any("These values are in between: Default position 30 %" in t for t in texte), texte
    assert not [t for t in texte if re.search(r"[äöüÄÖÜß]|\b(der|die|das|und|nicht|ist|mit|Antrieb|kein)\b", t)], texte
