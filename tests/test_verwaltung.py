"""Tests der WebSocket-Schnittstelle fuer das Verwaltungs-Panel."""
import copy
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN, VOR_VEROEFFENTLICHUNG
from custom_components.shuttermind.logic.ansicht import ist_beta
from custom_components.shuttermind.verwaltung import VERSION

BUERO = {
    "name": "Büro OG",
    "cover": {"entity_id": "cover.buero", "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"},
    "standardposition": 100,
    "start_wartezeit_s": 0,
    "kontakte": [{"id": "fenster", "name": "Fenster", "entity_id": "binary_sensor.buero_fenster"}],
    "fensterzustaende": [
        {"id": "offen", "name": "Offen", "bedingungen": [{"kontakt_id": "fenster", "ist": "offen"}]}
    ],
    "fenster_modus": {"offen": 100},
}


@pytest.fixture
async def zentrale(hass: HomeAssistant) -> MockConfigEntry:
    eintrag = MockConfigEntry(domain=DOMAIN, title="Shuttermind", data={})
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def _befehl(client, typ: str, **felder):
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **felder})
    return await client.receive_json()


async def test_info_liefert_formularwerte_und_sonnenzeiten(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "info")
    assert antwort["success"]
    info = antwort["result"]
    assert "rollladen" in info["behangtypen"]
    assert "ignorieren" in info["fenster_aktionen"]
    assert len(info["sonnenereignisse"]) == 20
    assert {"schluessel", "name", "winkel", "zeit"} <= set(info["sonnenereignisse"][0])


async def test_anlegen_aendern_loeschen(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)

    assert (await _befehl(client, "liste"))["result"]["rollladen"] == []

    antwort = await _befehl(client, "speichern", daten=BUERO)
    assert antwort["success"] and antwort["result"]["ok"] is True
    rollladen_id = antwort["result"]["id"]
    await hass.async_block_till_done()
    assert len(zentrale.subentries) == 1

    liste = (await _befehl(client, "liste"))["result"]["rollladen"]
    assert liste[0]["id"] == rollladen_id
    assert liste[0]["daten"]["name"] == "Büro OG"

    geaendert = copy.deepcopy(BUERO)
    geaendert["standardposition"] = 60
    antwort = await _befehl(client, "speichern", rollladen_id=rollladen_id, daten=geaendert)
    assert antwort["result"]["ok"] is True
    await hass.async_block_till_done()
    assert zentrale.subentries[rollladen_id].data["standardposition"] == 60

    antwort = await _befehl(client, "loeschen", rollladen_id=rollladen_id)
    assert antwort["result"]["ok"] is True
    await hass.async_block_till_done()
    assert len(zentrale.subentries) == 0


async def test_liste_meldet_ob_die_fahrmeldung_gesehen_wurde(hass, hass_ws_client, zentrale):
    hass.states.async_set("cover.buero", "open", {"current_position": 100, "supported_features": 15})
    client = await hass_ws_client(hass)
    await _befehl(client, "speichern", daten=BUERO)
    await hass.async_block_till_done()
    assert (await _befehl(client, "liste"))["result"]["rollladen"][0]["fahrstatus_gesehen"] is False

    hass.states.async_set("cover.buero", "closing", {"current_position": 90, "supported_features": 15})
    await hass.async_block_till_done()
    assert (await _befehl(client, "liste"))["result"]["rollladen"][0]["fahrstatus_gesehen"] is True


async def test_ungueltiges_wird_nicht_gespeichert(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    kaputt = copy.deepcopy(BUERO)
    kaputt["standardposition"] = 250
    kaputt["cover"]["entity_id"] = "light.lampe"
    antwort = await _befehl(client, "speichern", daten=kaputt)
    assert antwort["success"] and antwort["result"]["ok"] is False
    assert any("Standardposition" in f for f in antwort["result"]["fehler"])
    assert len(zentrale.subentries) == 0


async def test_zweimal_gleicher_name_bekommt_eindeutige_kennung(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    await _befehl(client, "speichern", daten=BUERO)
    await _befehl(client, "speichern", daten=BUERO)
    await hass.async_block_till_done()
    kennungen = sorted(s.unique_id for s in zentrale.subentries.values())
    assert kennungen == ["buero_og", "buero_og_2"]


async def test_unbekannte_id(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "speichern", rollladen_id="gibtsnicht", daten=BUERO)
    assert antwort["success"] is False
    antwort = await _befehl(client, "loeschen", rollladen_id="gibtsnicht")
    assert antwort["success"] is False


async def test_testwerkzeug_per_websocket(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    daten = copy.deepcopy(BUERO) | {
        "modi": [
            {
                "id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
                "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
                "einstellungen": {"ende_ereignisse": [], "max_stunden": 12},
            }
        ]
    }
    angelegt = await _befehl(client, "speichern", daten=daten)
    assert angelegt["success"] and angelegt["result"]["ok"]
    rid = angelegt["result"]["id"]
    await hass.async_block_till_done()

    antwort = await _befehl(client, "test", rollladen_id=rid, aktion="modus", modus_id="manuell")
    assert antwort["result"]["ok"] and antwort["result"]["modus"] == "Manuell" and antwort["result"]["test_bis"]

    fehler = await _befehl(client, "test", rollladen_id=rid, aktion="modus", modus_id="gibt-es-nicht")
    assert fehler["result"]["ok"] is False

    kein_latch = await _befehl(client, "test", rollladen_id=rid, aktion="latch")
    assert kein_latch["result"]["ok"] is False  # kein Schlummermodus

    vorschau = await _befehl(client, "vorschau", rollladen_id=rid, datum="2026-11-28", zeit="12:00")
    assert vorschau["result"]["ok"] and vorschau["result"]["verlauf"] and vorschau["result"]["ergebnis"]["spur"]
    falsch = await _befehl(client, "vorschau", rollladen_id=rid, datum="kaputt", zeit="12:00")
    assert falsch["result"]["ok"] is False

    ende = await _befehl(client, "test", rollladen_id=rid, aktion="ende")
    assert ende["result"]["ok"] and ende["result"]["test_bis"] is None

    unbekannt = await _befehl(client, "test", rollladen_id="gibt-es-nicht", aktion="ende")
    assert unbekannt["result"]["ok"] is False


async def test_sonnenverlauf_rechnet_mit_dem_entwurf(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "sonnenverlauf", geometrie={"ausrichtung": 180, "neigung": 90})
    assert antwort["success"]
    erg = antwort["result"]
    assert erg["bahnen"][0]["name"] == "Heute" and len(erg["bahnen"]) == 4
    assert len(erg["gitter"]) == 30 and len(erg["gitter"][0]) == 120
    assert erg["ausrichtung"] == 180


async def test_helligkeitsverlauf_liefert_kurve_und_ohne_verlauf_keine_messwerte(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "helligkeitsverlauf", einstellungen={"sensor_faktor": 80, "lux_entity": "sensor.lux"})
    assert antwort["success"]
    erg = antwort["result"]
    assert erg["lux_entity"] == "sensor.lux" and erg["gemessen"] is None  # Recorder ist in dieser Testumgebung nicht geladen
    assert erg["jetzt"] >= 0 and erg["schritt"] == 10
    assert erg["punkte"] and erg["aktiv"] and erg["hinweis"] is None


async def test_helligkeitsverlauf_leere_oder_halbe_eingaben_stuerzen_nicht_ab(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    # leere Zahlenfelder (None) fallen auf die Vorgaben zurück
    antwort = await _befehl(client, "helligkeitsverlauf", einstellungen={"sensor_faktor": None, "min_hoehe_morgens": None})
    assert antwort["success"] and antwort["result"]["punkte"] and antwort["result"]["hinweis"] is None
    # halb getippte Uhrzeit: Hinweis statt Fehler
    antwort = await _befehl(
        client, "helligkeitsverlauf", einstellungen={"aktiv_von": {"art": "uhrzeit", "wert": ""}, "lux_entity": "sensor.lux"}
    )
    assert antwort["success"]
    assert antwort["result"]["punkte"] == [] and "unvollständig" in antwort["result"]["hinweis"]
    assert antwort["result"]["lux_entity"] == "sensor.lux"


def test_verlaufswerte_nur_zahlen_und_cover_positionen(monkeypatch):
    from datetime import timedelta
    from types import SimpleNamespace

    from homeassistant.components.recorder import history

    from custom_components.shuttermind.logic.helligkeitsverlauf import (
        mittel_je_zeitraum,
    )
    from custom_components.shuttermind.verwaltung import (
        _cover_positionen,
        _verlaufswerte,
    )

    zone = ZoneInfo("Europe/Berlin")
    beginn = datetime(2026, 6, 21, 0, 0, tzinfo=zone)

    def zustand(minute, wert, **attr):
        return SimpleNamespace(
            state=wert, attributes=attr, last_updated=(beginn + timedelta(minutes=minute)).astimezone(ZoneInfo("UTC"))
        )

    fake = {
        "sensor.lux": [zustand(601, "1000"), zustand(609, "3000"), zustand(615, "unavailable"), zustand(620, "500")],
        "cover.a": [zustand(0, "closed"), zustand(300, "open", current_position=100), zustand(301, "open", current_position=100),
                    zustand(700, "open", current_position=5)],
    }
    monkeypatch.setattr(history, "get_significant_states", lambda hass, b, e, ids, *a, **k: {i: fake[i] for i in ids})
    werte = _verlaufswerte(None, ["sensor.lux"], beginn, beginn + timedelta(hours=12))["sensor.lux"]
    assert [w[1] for w in werte] == [1000, 3000, None, 500]  # „unavailable“ = nicht verfügbar
    assert mittel_je_zeitraum(werte, zone) == [[600, 2000], [620, 500]]
    assert _cover_positionen(None, "cover.a", beginn, beginn + timedelta(hours=12)) == [[0, 0.0], [300, 100.0], [700, 5.0]]


def test_simuliere_spielt_den_hitzeschutz_mit_den_damaligen_messwerten_nach():
    from datetime import date, timedelta

    from custom_components.shuttermind.logic.helligkeitsverlauf import simuliere
    from custom_components.shuttermind.logic.hitzeschutz import HitzeschutzEinstellungen

    zone = ZoneInfo("Europe/Berlin")
    tag = date(2026, 6, 21)
    start = datetime(2026, 6, 21, 0, 0, tzinfo=zone)
    einst = HitzeschutzEinstellungen(verzoegerung_zu_min=5, verzoegerung_auf_min=5)
    # Mittagshelligkeit hoch, ab 15:00 Wolken (fast dunkel); Innen- und Außentemperatur dauerhaft warm
    lux = [(start + timedelta(hours=6), 2000.0), (start + timedelta(hours=11), 90000.0), (start + timedelta(hours=15), 300.0)]
    warm = [(start, 28.0)]
    spannen = simuliere(einst, lux, warm, warm, 52.5, 13.4, zone, tag, start + timedelta(days=1))
    assert len(spannen) == 1
    von, bis = spannen[0]
    assert "11:00" < von <= "11:15" and "15:00" <= bis <= "15:10"  # Verzögerung beim Zufahren und beim Entspannen
    # kalt: nie zugefahren; ohne Messwerte: nichts
    assert simuliere(einst, lux, [(start, 15.0)], warm, 52.5, 13.4, zone, tag, start + timedelta(days=1)) == []
    assert simuliere(einst, [], warm, warm, 52.5, 13.4, zone, tag, start + timedelta(days=1)) == []


async def test_helligkeitsverlauf_nimmt_zentrale_entitaeten(hass, hass_ws_client, zentrale):
    hass.config_entries.async_update_entry(zentrale, options={**zentrale.options, "lux_entity": "sensor.zentral_lux"})
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "helligkeitsverlauf", einstellungen={})
    assert antwort["result"]["lux_entity"] == "sensor.zentral_lux"
    eigener = await _befehl(client, "helligkeitsverlauf", einstellungen={"lux_entity": "sensor.eigen"})
    assert eigener["result"]["lux_entity"] == "sensor.eigen"


def test_simuliere_ohne_temperaturen_faehrt_nie_zu_und_ausgefallener_sensor_entspannt():
    from datetime import date, timedelta

    from custom_components.shuttermind.logic.helligkeitsverlauf import (
        mittel_je_zeitraum,
        simuliere,
    )
    from custom_components.shuttermind.logic.hitzeschutz import HitzeschutzEinstellungen

    zone = ZoneInfo("Europe/Berlin")
    tag = date(2026, 6, 21)
    start = datetime(2026, 6, 21, 0, 0, tzinfo=zone)
    einst = HitzeschutzEinstellungen(verzoegerung_zu_min=5, verzoegerung_auf_min=5)
    hell = [(start + timedelta(hours=11), 90000.0)]
    warm = [(start, 28.0)]
    ende = start + timedelta(days=1)
    assert simuliere(einst, hell, [], [], 52.5, 13.4, zone, tag, ende) == []  # wie im echten Betrieb
    # Lux-Sensor fällt von 12:00 bis 13:00 aus: dort wird entspannt, danach wieder zugefahren
    mit_ausfall = [*hell, (start + timedelta(hours=12), None), (start + timedelta(hours=13), 90000.0)]
    spannen = simuliere(einst, mit_ausfall, warm, warm, 52.5, 13.4, zone, tag, ende)
    assert len(spannen) >= 2 and spannen[0][1] <= "12:10" and spannen[1][0] >= "13:00"
    assert mittel_je_zeitraum([(start + timedelta(minutes=605), None), (start + timedelta(minutes=606), 10.0)], zone) == [[600, 10]]


async def test_helligkeitsverlauf_vergangener_tag(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "helligkeitsverlauf", einstellungen={}, tage_zurueck=3, cover_entity="cover.x")
    erg = antwort["result"]
    assert erg["tage_zurueck"] == 3 and erg["jetzt"] is None  # keine „jetzt“-Linie an einem vergangenen Tag
    assert erg["datum"] < datetime.now().date().isoformat() and erg["punkte"]
    zu_weit = await _befehl(client, "helligkeitsverlauf", einstellungen={}, tage_zurueck=99)
    assert not zu_weit["success"]


async def test_info_meldet_die_ansicht(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    a = (await _befehl(client, "info"))["result"]["ansicht"]
    assert a == {"beta": ist_beta(VERSION, VOR_VEROEFFENTLICHUNG), "experte": False, "experimentell_gewaehlt": False, "experimentell": False}
    # alte „Entwicklerfunktionen“ (bis 0.66) schalten beides ein, wirksam nur in der Beta
    hass.config_entries.async_update_entry(zentrale, options={**zentrale.options, "entwicklerfunktionen": True})
    assert (await _befehl(client, "info"))["result"]["ansicht"]["experimentell"] is ist_beta(VERSION, VOR_VEROEFFENTLICHUNG)
    hass.config_entries.async_update_entry(
        zentrale, options={**zentrale.options, "expertenmodus": True, "experimentell": False}
    )
    a = (await _befehl(client, "info"))["result"]["ansicht"]
    assert a["experte"] is True and a["experimentell"] is False


async def test_liste_nennt_die_entitaeten_aus_der_registry(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    await _befehl(client, "speichern", daten={
        "name": "Büro OG", "cover": {"entity_id": "cover.buero"}, "standardposition": 100, "modi": [],
    })
    await hass.async_block_till_done()
    liste = (await _befehl(client, "liste"))["result"]["rollladen"]
    assert liste and "entitaeten" in liste[0]
    if liste[0]["entitaeten"]:  # sobald die Entitäten angelegt sind: echte IDs, auch nach einer Umbenennung gültig
        assert liste[0]["entitaeten"]["testbetrieb"].startswith("switch.")
        assert liste[0]["entitaeten"]["status"].startswith("sensor.")


async def test_abweichung_waehrend_des_ladens_und_unbekanntes_anfahren(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "abweichung", rollladen_id="gibtesnicht")
    assert antwort["result"] == {"warten": True, "abweichung": None}
    assert not (await _befehl(client, "anfahren", rollladen_id="gibtesnicht"))["success"]

    rollladen_id = (await _befehl(client, "speichern", daten=BUERO))["result"]["id"]
    await hass.async_block_till_done()
    antwort = await _befehl(client, "abweichung", rollladen_id=rollladen_id)
    assert antwort["success"] and antwort["result"]["warten"] is False


async def test_protokoll_befehl_prueft_zeitraum_und_liefert_eintraege(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    heute = datetime.now().date().isoformat()
    antwort = await _befehl(client, "protokoll", von=heute, bis=heute, suche="x", maximal=10)
    assert antwort["success"], antwort
    assert antwort["result"] == {"eintraege": [], "abgeschnitten": False, "aufbewahrung": 30}
    antwort = await _befehl(client, "protokoll", von="2024-01-01", bis=heute)
    assert antwort["error"]["code"] == "zeitraum"
    antwort = await _befehl(client, "protokoll", von="kein Datum", bis=heute)
    assert not antwort["success"]


async def test_plausibel_fuer_entwurf_und_ausblenden(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    rid = (await _befehl(client, "speichern", daten={**BUERO, "testbetrieb": True}))["result"]["id"]
    await hass.async_block_till_done()
    # gespeicherter Stand: Probebetrieb an (neue Rollläden starten im Probebetrieb)
    hinweise = (await _befehl(client, "plausibel", rollladen_id=rid))["result"]["hinweise"]
    assert [(h["art"], h["ausgeblendet"]) for h in hinweise] == [("testbetrieb", False)]
    assert (await _befehl(client, "liste"))["result"]["rollladen"][0]["hinweise"] == 1

    # Entwurf: eine Grenze/Sperre ohne Wirkung kommt dazu, ohne zu speichern
    entwurf = {**BUERO, "modi": [{"id": "b", "typ": "begrenzer", "name": "Leer", "einstellungen": {"art": "grenzen"}}]}
    arten = [h["art"] for h in (await _befehl(client, "plausibel", rollladen_id=rid, daten=entwurf))["result"]["hinweise"]]
    assert arten == ["begrenzer", "testbetrieb"]
    # neuer Rollladen ohne ID: der gespeicherte Probebetrieb des Entwurfs zählt
    assert (await _befehl(client, "plausibel", daten={**entwurf, "testbetrieb": False}))["result"]["hinweise"][0]["art"] == "begrenzer"

    text = hinweise[0]["text"]
    antwort = await _befehl(client, "hinweis_ausblenden", rollladen_id=rid, schluessel="testbetrieb", text=text)
    assert antwort["result"]["ok"] is True
    hinweise = (await _befehl(client, "plausibel", rollladen_id=rid))["result"]["hinweise"]
    assert hinweise[0]["ausgeblendet"] is True
    assert (await _befehl(client, "liste"))["result"]["rollladen"][0]["hinweise"] == 0

    await _befehl(client, "hinweis_ausblenden", rollladen_id=rid, schluessel="testbetrieb")
    assert (await _befehl(client, "plausibel", rollladen_id=rid))["result"]["hinweise"][0]["ausgeblendet"] is False
    antwort = await _befehl(client, "hinweis_ausblenden", rollladen_id="gibtsnicht", schluessel="x", text="y")
    assert antwort["error"]["code"] == "unbekannt"


async def test_neuer_rollladen_mit_offenem_fahrverhalten_nur_im_testbetrieb(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    neu = copy.deepcopy(BUERO)
    neu["cover"] = {"entity_id": "cover.buero"}
    antwort = await _befehl(client, "speichern", daten={**neu, "testbetrieb": False})
    assert antwort["result"]["ok"] is False and "Probebetrieb" in antwort["result"]["fehler"][0]
    assert len(zentrale.subentries) == 0
    antwort = await _befehl(client, "speichern", daten={**neu, "testbetrieb": True})
    assert antwort["result"]["ok"] is True
