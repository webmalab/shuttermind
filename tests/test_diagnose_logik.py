"""Lesbare Diagnose (Panel): Auffälligkeiten und Text, reine Logik."""
from custom_components.shuttermind.logic.diagnose import (
    FEHLER,
    INFO,
    STANDARD_VERALTET_H,
    WARNUNG,
    bericht_text,
    dauer_text,
    entitaet_problem,
    gesamt_auffaelligkeiten,
    rollladen_auffaelligkeiten,
    veraltet_grenze_h,
)


def test_grenze_faellt_bei_unsinn_auf_den_standard_zurueck():
    assert veraltet_grenze_h(None) == STANDARD_VERALTET_H
    assert veraltet_grenze_h("abc") == STANDARD_VERALTET_H
    assert veraltet_grenze_h(-3) == STANDARD_VERALTET_H
    assert veraltet_grenze_h(float("nan")) == STANDARD_VERALTET_H
    assert veraltet_grenze_h(0) == 0  # aus
    assert veraltet_grenze_h("12") == 12
    assert veraltet_grenze_h(10_000) == 720


def test_dauer_text():
    assert dauer_text(30) == "weniger als 1 Min."
    assert dauer_text(5 * 60) == "5 Min."
    assert dauer_text(3 * 3600 + 59) == "3 Std."
    assert dauer_text(47 * 3600) == "47 Std."
    assert dauer_text(3 * 86400) == "3 Tagen"


def test_entitaet_problem():
    ok = {"entity_id": "sensor.lux", "zustand": "300", "alter_s": 60}
    assert entitaet_problem(ok, 24) is None
    assert entitaet_problem({**ok, "zustand": None}, 24).stufe == FEHLER
    assert entitaet_problem({**ok, "zustand": None, "deaktiviert": True}, 24).text == "ist deaktiviert"
    assert entitaet_problem({**ok, "zustand": "unavailable"}, 24).stufe == WARNUNG
    assert "unbekannt" in entitaet_problem({**ok, "zustand": "unknown"}, 24).text
    alt = {**ok, "alter_s": 25 * 3600}
    assert entitaet_problem(alt, 24).text == "meldet sich seit 25 Std. nicht"
    assert entitaet_problem(alt, 0) is None  # aus
    # Kontakte und Cover melden sich zu Recht lange nicht
    assert entitaet_problem({**alt, "entity_id": "binary_sensor.fenster"}, 24) is None
    assert entitaet_problem({**alt, "entity_id": "cover.buero"}, 24) is None


def test_rollladen_auffaelligkeiten_wichtigste_zuerst():
    liste = rollladen_auffaelligkeiten({
        "entitaeten": [
            {"entity_id": "cover.buero", "name": "Büro", "verwendung": ["Rollladen"], "zustand": "open", "alter_s": 10},
            {"entity_id": "binary_sensor.f", "name": "Fenster", "verwendung": ["Kontakt „Fenster“"], "zustand": None},
        ],
        "fahrverhalten_offen": ["Stopp möglich"],
        "fahrzeiten_fehlen": True,
        "testbetrieb": True,
        "automatik_an": False,
        "manuell_bis": "15:30",
        "motorschutz": {"min": 4, "gefahren_min": 4.5},
        "blockaden": [{"zeit": "10.12. 08:00:00", "text": "Ziel 0 %, stehen geblieben bei 20 %"}],
        "hinweise": ["Zeit verdeckt Hitzeschutz"],
        "warnungen": ["Frost wirkt nicht: „Temp“ ist nicht verfügbar"],
        "antriebstest_laeuft": True,
        "test_bis": "16:00",
        "hauptschalter_an": True,
        "gesperrt_durch": None,
    }, 24)
    stufen = [a.stufe for a in liste]
    assert stufen == sorted(stufen, key=[FEHLER, WARNUNG, INFO].index)
    texte = [a.text for a in liste]
    assert texte[0] == "Kontakt „Fenster“ „Fenster“ fehlt in Home Assistant"
    assert any("Antriebswerte unvollständig (Stopp möglich)" in t for t in texte)
    assert any(t.startswith("1 Fahrt(en) nicht angekommen, zuletzt: Ziel 0 %") for t in texte)
    assert any("Motorschutz: 4.5 von 4 Min." in t for t in texte)
    assert any(t == "Hinweis zu den Einstellungen: Zeit verdeckt Hitzeschutz" for t in texte)
    assert "Probebetrieb ist an: Shuttermind rechnet, fährt aber nicht" in texte
    assert "Manuelle Pause bis 15:30" in texte
    assert "Messfahrt läuft" in texte
    assert "Ein Modus ist zum Testen festgehalten bis 16:00" in texte
    assert not any("Büro" in t for t in texte), "das Cover ist in Ordnung"


def test_ohne_auffaelligkeiten_leer_und_hauptschalter():
    assert rollladen_auffaelligkeiten({}, 24) == []
    assert rollladen_auffaelligkeiten({"motorschutz": {"min": 4, "gefahren_min": 3.9}}, 24) == []
    aus = rollladen_auffaelligkeiten({"hauptschalter_an": False, "gesperrt_durch": "Hauptschalter"}, 24)
    assert [a.text for a in aus] == ["Hauptschalter ist aus: keine automatischen Fahrten"]
    assert [a.stufe for a in gesamt_auffaelligkeiten({"hauptschalter_an": False}, 24)] == [WARNUNG]


def test_bericht_text_rollladen_und_gesamt():
    text = bericht_text({
        "art": "rollladen", "name": "Büro OG", "version": "1.0", "zeit": "10.12. 12:00:00",
        "auffaelligkeiten": [{"stufe": "warnung", "text": "Probebetrieb"}],
        "jetzt": {"Ziel": "30 %", "Automatik": True, "Fahrplan": None},
        "modi": [{"name": "Zeit", "status": "gewinnt", "position": 30, "text": "bis 18:00"}],
        "fahrverhalten": {"Fahrzeit auf": "25 s"},
        "entitaeten": [{"entity_id": "cover.buero", "verwendung": ["Rollladen"], "zustand": "open", "alter_s": 120}],
        "protokoll": [{"zeit": "10.12. 11:00:00", "text": "Fahrt auf 30 %"}],
    })
    assert text.startswith("Shuttermind-Diagnose: Büro OG (Version 1.0, 10.12. 12:00:00)")
    assert "- [Warnung] Probebetrieb" in text
    assert "- Automatik: ja" in text and "- Fahrplan: –" in text
    assert "1. Zeit: gewinnt, 30 % – bis 18:00" in text
    assert "- cover.buero (Rollladen): open, seit 2 Min." in text
    assert "Nicht angekommen\n- (nichts)" in text
    assert "- 10.12. 11:00:00 Fahrt auf 30 %" in text

    gesamt = bericht_text({
        "art": "gesamt", "version": "1.0", "home_assistant": "2026.12", "zeit": "x",
        "auffaelligkeiten": [], "allgemein": {"Hauptschalter": True},
        "rolllaeden": [{"name": "Büro OG", "status": "Zeit", "ziel": 30, "position": 40,
                        "auffaelligkeiten": [{"stufe": "fehler", "text": "Cover fehlt"}, {"stufe": "info", "text": "Probebetrieb"}]}],
        "gruppen": [{"name": "OG", "mitglieder": ["Büro OG", "Bad"]}],
        "entitaeten": [{"entity_id": "sensor.lux", "verwendung": ["Lux-Sensor"], "zustand": None}],
    })
    assert "Home Assistant 2026.12" in gesamt
    assert "Auffälligkeiten\n- keine" in gesamt
    assert "- Büro OG: Zeit (Ziel 30 %, jetzt 40 %)\n  - [Fehler] Cover fehlt\n" in gesamt
    assert "Probebetrieb" not in gesamt  # Infos nur im Bericht des Rollladens
    assert "- OG: Büro OG, Bad" in gesamt
    assert "- sensor.lux (Lux-Sensor): fehlt" in gesamt
