"""Sichern und Wiederherstellen: Vorschau, Auswahl, Zuordnung auf anderem System, Rückweg."""
import json

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.sicherung import (
    ersetze_entitaeten,
    finde_entitaeten,
    pruefe_datei,
)
from custom_components.shuttermind.sicherung import (
    erstelle,
    fuehre_aus,
    plane,
    rueckgaengig,
)


def _daten(name="Büro", cover="cover.buero", **kw):
    return {
        "name": name, "cover": {"entity_id": cover, "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"}, "standardposition": 100, "start_wartezeit_s": 0,
        "kontakte": [{"id": "k", "name": "Fenster", "entity_id": "binary_sensor.fenster", "typ": "kontakt"}],
        "modi": [{"id": "hitze", "typ": "hitzeschutz", "name": "Hitzeschutz",
                  "einstellungen": {"innen_temp_entity": "sensor.innen"}}],
        **kw,
    }


async def _start(hass, rollladen=None, optionen=None):
    for e in ("cover.buero", "cover.neu", "binary_sensor.fenster", "binary_sensor.anders", "sensor.innen", "sensor.lux"):
        hass.states.async_set(e, "closed")
    rollladen = {"buero": _daten()} if rollladen is None else rollladen
    eintrag = MockConfigEntry(
        domain=DOMAIN, data={}, minor_version=2, options={"lux_entity": "sensor.lux"} if optionen is None else optionen,
        subentries_data=[
            ConfigSubentryData(data=d, subentry_type=SUBENTRY_ROLLLADEN, title=d["name"], subentry_id=i, unique_id=i)
            for i, d in rollladen.items()
        ],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def _sicherung(hass, eintrag):
    return json.loads(json.dumps(await erstelle(hass, eintrag)))  # wie über die Datei


def test_entitaeten_finden_und_ersetzen():
    daten = {**_daten(sperr_entity="input_boolean.sperre"), "x": {"warn_entities": ["binary_sensor.a", "binary_sensor.b"]}}
    gefunden = dict(finde_entitaeten(daten))
    assert gefunden["cover.buero"] == "Rollladen" and gefunden["binary_sensor.fenster"] == "Kontakt „Fenster“"
    neu = ersetze_entitaeten(daten, {"cover.buero": "cover.x", "input_boolean.sperre": None, "binary_sensor.a": None})
    assert neu["cover"]["entity_id"] == "cover.x" and neu["sperr_entity"] is None
    assert neu["x"]["warn_entities"] == ["binary_sensor.b"] and daten["cover"]["entity_id"] == "cover.buero"


def test_fremde_und_neuere_dateien_werden_abgelehnt():
    gut = {"art": "shuttermind_sicherung", "format": 1, "version": "0.39.0", "zentral": {}, "rollladen": []}
    assert pruefe_datei(gut, "0.39.0") == []
    assert pruefe_datei({"foo": 1}, "0.39.0")
    assert pruefe_datei({**gut, "version": "0.40.0"}, "0.39.0")
    assert pruefe_datei({**gut, "rollladen": [{"id": "a"}]}, "0.39.0")


async def test_wiederherstellen_mit_auswahl_behaelt_testbetrieb_und_laesst_rest_stehen(hass):
    eintrag = await _start(hass, {"buero": _daten(), "bad": _daten("Bad", "cover.neu")})
    datei = await _sicherung(hass, eintrag)
    koordinator = eintrag.runtime_data["buero"]
    await koordinator.async_setze_testbetrieb(False)
    for sid in ("buero", "bad"):
        sub = eintrag.subentries[sid]
        hass.config_entries.async_update_subentry(eintrag, sub, data={**sub.data, "standardposition": 40})
        await hass.async_block_till_done()
    hass.config_entries.async_update_entry(eintrag, options={})
    await hass.async_block_till_done()

    plan = await plane(hass, eintrag, datei, {"zentral": False, "rollladen": ["buero"]}, {})
    assert plan["ok"] and not plan["entitaeten"] and not plan["anderes_system"]
    assert [(p["id"], p["aktion"]) for p in plan["rollladen"]] == [("buero", "ueberschrieben")]
    await fuehre_aus(hass, eintrag, plan)
    await hass.async_block_till_done()
    assert eintrag.subentries["buero"].data["standardposition"] == 100
    assert eintrag.subentries["bad"].data["standardposition"] == 40 and dict(eintrag.options) == {}
    assert eintrag.runtime_data["buero"].testbetrieb is False

    assert await rueckgaengig(hass, eintrag)
    await hass.async_block_till_done()
    assert eintrag.subentries["buero"].data["standardposition"] == 40
    assert not await rueckgaengig(hass, eintrag)


async def test_geloeschter_rollladen_kommt_mit_kennung_und_entitaetsnamen_im_testbetrieb_zurueck(hass):
    eintrag = await _start(hass)
    await eintrag.runtime_data["buero"].async_setze_testbetrieb(False)
    datei = await _sicherung(hass, eintrag)
    registry = er.async_get(hass)
    vorher = {e.entity_id for e in er.async_entries_for_config_entry(registry, eintrag.entry_id)}
    hass.config_entries.async_remove_subentry(eintrag, "buero")
    await hass.async_block_till_done()

    plan = await plane(hass, eintrag, datei, None, {})
    assert plan["ok"] and plan["rollladen"][0]["aktion"] == "neu"
    await fuehre_aus(hass, eintrag, plan)
    await hass.async_block_till_done()
    assert eintrag.runtime_data["buero"].testbetrieb is True
    assert {e.entity_id for e in er.async_entries_for_config_entry(registry, eintrag.entry_id)} == vorher


async def test_anderes_system_verlangt_zuordnung_und_schaltet_testbetrieb_ein(hass):
    quelle = await _start(hass, optionen={
        "lux_entity": "sensor.lux",
        "alarme": [{"id": "a", "name": "Rauch", "entity_id": "binary_sensor.fenster", "position": 100, "rollladen": ["alt"]}],
    }, rollladen={"alt": _daten()})
    datei = await _sicherung(hass, quelle)
    datei["system"] = "ein-anderes"
    # hier gibt es für denselben Antrieb schon einen Rollladen unter anderer Kennung
    hass.config_entries.async_remove_subentry(quelle, "alt")
    await hass.async_block_till_done()
    hass.config_entries.async_add_subentry(quelle, _sub("hier", _daten("Hier", "cover.neu", testbetrieb=False)))
    await hass.async_block_till_done()
    await quelle.runtime_data["hier"].async_setze_testbetrieb(False)

    plan = await plane(hass, quelle, datei, None, {})
    assert plan["anderes_system"] and not plan["ok"]
    assert set(plan["offen"]) == {"cover.buero", "binary_sensor.fenster", "sensor.innen", "sensor.lux"}

    zuordnung = {
        "cover.buero": "cover.neu", "binary_sensor.fenster": "binary_sensor.anders",
        "sensor.innen": None, "sensor.lux": "sensor.lux",
    }
    plan = await plane(hass, quelle, datei, None, zuordnung)
    assert plan["ok"], plan["fehler"]
    assert plan["rollladen"][0]["aktion"] == "ueberschrieben"
    await fuehre_aus(hass, quelle, plan)
    await hass.async_block_till_done()
    daten = quelle.subentries["hier"].data
    assert list(quelle.subentries) == ["hier"]
    assert daten["kontakte"][0]["entity_id"] == "binary_sensor.anders"
    assert quelle.runtime_data["hier"].testbetrieb is True
    assert quelle.options["alarme"][0]["rollladen"] == ["hier"]
    assert await rueckgaengig(hass, quelle)
    await hass.async_block_till_done()
    assert quelle.runtime_data["hier"].testbetrieb is False


def _sub(sid, daten):
    from homeassistant.config_entries import ConfigSubentry

    return ConfigSubentry(data=daten, subentry_type=SUBENTRY_ROLLLADEN, title=daten["name"], subentry_id=sid, unique_id=sid)


async def test_pflicht_entitaet_weglassen_und_doppelter_antrieb_sind_fehler(hass):
    eintrag = await _start(hass, {"buero": _daten(), "bad": _daten("Bad", "cover.neu")})
    datei = await _sicherung(hass, eintrag)
    datei["system"] = "ein-anderes"
    alle = {"binary_sensor.fenster": "binary_sensor.fenster", "sensor.innen": "sensor.innen", "sensor.lux": "sensor.lux"}

    plan = await plane(hass, eintrag, datei, None, {**alle, "cover.buero": None, "cover.neu": "cover.neu"})
    assert not plan["ok"] and any("Büro" in f and "Rollladen-Entität" in f for f in plan["fehler"])
    plan = await plane(hass, eintrag, datei, None, {**alle, "cover.buero": "cover.neu", "cover.neu": "cover.neu"})
    assert not plan["ok"] and any("cover.neu" in f for f in plan["fehler"])


async def test_fehlende_entitaet_auf_demselben_system_darf_stehen_bleiben(hass):
    eintrag = await _start(hass)
    datei = await _sicherung(hass, eintrag)
    hass.states.async_remove("sensor.innen")
    plan = await plane(hass, eintrag, datei, None, {})
    assert plan["ok"] and [e["entity_id"] for e in plan["entitaeten"]] == ["sensor.innen"]


async def test_alarm_ohne_entitaet_wird_nicht_still_entfernt_und_folgt_dem_rollladen(hass):
    eintrag = await _start(hass, optionen={
        "alarme": [{"id": "a", "name": "Rauch", "entity_id": "binary_sensor.fenster", "position": 100, "rollladen": ["alt"]}],
    }, rollladen={"hier": _daten()})
    datei = await _sicherung(hass, eintrag)
    datei["system"] = "ein-anderes"
    datei["rollladen"][0]["id"] = "alt"
    nur_zentral = {"zentral": True, "rollladen": []}

    plan = await plane(hass, eintrag, datei, nur_zentral, {"binary_sensor.fenster": None})
    assert not plan["ok"] and any("Rauch" in f for f in plan["fehler"])
    plan = await plane(hass, eintrag, datei, nur_zentral, {"binary_sensor.fenster": "binary_sensor.anders"})
    assert plan["ok"], plan["fehler"]
    assert plan["_zentral"]["alarme"][0]["rollladen"] == ["hier"]


@pytest.mark.parametrize("kennung", ["zentrale", "vor_wiederherstellen", "../x", "a/b", ""])
def test_ungueltige_kennungen_werden_abgelehnt(kennung):
    datei = {"art": "shuttermind_sicherung", "format": 1, "version": "0.39.0", "zentral": {}, "rollladen": [{"id": kennung, "daten": {}}]}
    assert pruefe_datei(datei, "0.39.1")


async def test_zweiter_lauf_ohne_aenderung_behaelt_den_rueckweg(hass):
    eintrag = await _start(hass)
    datei = await _sicherung(hass, eintrag)
    sub = eintrag.subentries["buero"]
    hass.config_entries.async_update_subentry(eintrag, sub, data={**sub.data, "standardposition": 40})
    hass.config_entries.async_update_entry(eintrag, options={})
    await hass.async_block_till_done()
    assert await fuehre_aus(hass, eintrag, await plane(hass, eintrag, datei, None, {}))
    assert not await fuehre_aus(hass, eintrag, await plane(hass, eintrag, datei, None, {}))
    # selbst eingeschalteter/ausgeschalteter Testbetrieb bleibt beim Rückgängig auf demselben System
    await eintrag.runtime_data["buero"].async_setze_testbetrieb(False)
    assert await rueckgaengig(hass, eintrag)
    await hass.async_block_till_done()
    assert eintrag.subentries["buero"].data["standardposition"] == 40 and dict(eintrag.options) == {}
    assert eintrag.runtime_data["buero"].testbetrieb is False


async def test_alarm_auf_nicht_gefundenen_rollladen_wird_gemeldet_und_art_geprueft(hass):
    eintrag = await _start(hass, optionen={
        "alarme": [{"id": "a", "name": "Rauch", "entity_id": "binary_sensor.fenster", "position": 100, "rollladen": ["alt"]}],
    }, rollladen={"hier": _daten()})
    datei = await _sicherung(hass, eintrag)
    datei["system"] = "ein-anderes"
    datei["rollladen"] = [{"id": "alt", "daten": _daten("Altbau", "cover.altes")}]
    plan = await plane(hass, eintrag, datei, {"zentral": True, "rollladen": []}, {"binary_sensor.fenster": "binary_sensor.anders"})
    assert plan["ok"] and any("Altbau" in h for h in plan["hinweise"])
    plan = await plane(hass, eintrag, datei, {"zentral": True, "rollladen": []}, {"binary_sensor.fenster": "sensor.lux"})
    assert not plan["ok"]


async def test_entitaeten_tauschen(hass):
    daten = {"a": {"entity_id": "cover.a"}, "b": {"entity_id": "cover.b"}}
    neu = ersetze_entitaeten(daten, {"cover.a": "cover.b", "cover.b": "cover.a"})
    assert (neu["a"]["entity_id"], neu["b"]["entity_id"]) == ("cover.b", "cover.a")


async def test_speichern_mit_testbetrieb_ein_ueberlebt_das_neuladen(hass, hass_ws_client):
    eintrag = await _start(hass)
    await eintrag.runtime_data["buero"].async_setze_testbetrieb(False)
    client = await hass_ws_client(hass)
    daten = {**eintrag.subentries["buero"].data, "cover": {"entity_id": "cover.neu"}}
    await client.send_json({"id": 1, "type": f"{DOMAIN}/speichern", "rollladen_id": "buero", "daten": daten, "testbetrieb_ein": True})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    assert eintrag.runtime_data["buero"].testbetrieb is True


async def test_alte_sicherung_mit_unpassendem_fahrverhalten_wird_gelockert_und_testbetrieb_geht_an(hass):
    """Fahrstatus „nein“ ohne Fahrzeiten passt nicht zu den Pflichten."""
    eintrag = await _start(hass)
    datei = await _sicherung(hass, eintrag)
    alt = datei["rollladen"][0]["daten"]
    alt["cover"] = {**alt["cover"], "fahrstatus": "nein", "fahrzeit_auf_s": None, "fahrzeit_zu_s": None, "meldeverzoegerung_s": None}
    await eintrag.runtime_data["buero"].async_setze_testbetrieb(False)

    plan = await plane(hass, eintrag, datei, {"zentral": False, "rollladen": ["buero"]}, {})
    assert plan["ok"], plan
    assert any("Büro" in h and "Antriebstest" in h for h in plan["hinweise"])
    await fuehre_aus(hass, eintrag, plan)
    await hass.async_block_till_done()
    assert eintrag.subentries["buero"].data["cover"]["fahrstatus"] is None
    assert eintrag.runtime_data["buero"].testbetrieb is True

    # Rückgängig: der alte Stand kommt zurück, der Schalter wird wieder wie vorher gesetzt
    assert await rueckgaengig(hass, eintrag)
    await hass.async_block_till_done()
    assert eintrag.subentries["buero"].data["cover"]["fahrstatus"] == "ja"
    assert eintrag.runtime_data["buero"].testbetrieb is False


def test_vorabversionen_werden_gelesen_und_richtig_eingeordnet():
    datei = {"art": "shuttermind_sicherung", "format": 1, "version": "1.0.0", "zentral": {}, "rollladen": []}
    assert pruefe_datei(datei, "1.1.0b1") == []
    beta = {**datei, "version": "1.1.0b1"}
    assert pruefe_datei(beta, "1.1.0b1") == []
    assert pruefe_datei(beta, "1.1.0b2") == []
    assert pruefe_datei(beta, "1.1.0") == []
    assert "1.1.0b1" in pruefe_datei(beta, "1.0.0")[0]
    assert "1.1.0" in pruefe_datei({**datei, "version": "1.1.0"}, "1.1.0b1")[0]
    assert pruefe_datei({**datei, "version": "neu"}, "1.0.0")
