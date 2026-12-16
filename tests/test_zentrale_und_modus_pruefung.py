"""Tests: Zentrale-Einstellungen über die Schnittstelle und Prüfung der Modus-Einstellungen."""
import copy

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.modell import Rollladen
from custom_components.shuttermind.verwaltung import pruefe_zentrale


def _rollladen_mit_zeit(einstellungen: dict) -> dict:
    return {
        "name": "Büro",
        "cover": {"entity_id": "cover.buero"},
        "modi": [{"id": "zeit", "typ": "zeit", "name": "Zeit", "einstellungen": einstellungen}],
    }


def test_modus_einstellungen_werden_beim_rollladen_geprueft():
    gut = {"jahreszeit_modus": "winter", "plaene": {"winter": {"zufahren": {"position": 0}}}}
    assert Rollladen.aus_dict(_rollladen_mit_zeit(gut)).pruefe() == []
    schlecht = copy.deepcopy(gut)
    schlecht["plaene"]["winter"]["zufahren"]["position"] = 150
    fehler = Rollladen.aus_dict(_rollladen_mit_zeit(schlecht)).pruefe()
    assert any("Zufahr-Position" in t and "Zeit" in t for t in fehler)


def test_kaputte_modus_einstellungen_stuerzen_nicht_ab():
    fehler = Rollladen.aus_dict(_rollladen_mit_zeit({"plaene": "quatsch"})).pruefe()
    assert fehler  # Fehlermeldung statt Absturz


def test_zentrale_pruefung():
    assert pruefe_zentrale({"land": "DE", "bundesland": "NW", "aussentemperatur_entity": "sensor.aussen"}) == []
    assert pruefe_zentrale({}) == []
    assert pruefe_zentrale({"land": "Deutschland"}) != []
    assert pruefe_zentrale({"aussentemperatur_entity": "kaputt"}) != []
    assert pruefe_zentrale({"jahreszeit": {"sommer_ab_h": 30}}) != []
    assert pruefe_zentrale({"jahreszeit": {"sommer_ab_h": 9, "winter_bis_h": 10}}) != []
    assert pruefe_zentrale({"jahreszeit": {"temperatur_schwelle": 15, "sommer_ab_h": 14.5, "winter_bis_h": 9.5}}) == []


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


async def test_zentrale_lesen_und_speichern(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    assert (await _befehl(client, "zentrale"))["result"]["einstellungen"] == {}

    neu = {"land": "DE", "bundesland": "NW", "aussentemperatur_entity": "sensor.aussen",
           "jahreszeit": {"sommer_ab_h": 14.5, "winter_bis_h": 9.5, "temperatur_schwelle": 15}}
    antwort = await _befehl(client, "zentrale_speichern", einstellungen=neu)
    assert antwort["result"]["ok"] is True
    await hass.async_block_till_done()
    assert zentrale.options["bundesland"] == "NW"
    assert (await _befehl(client, "zentrale"))["result"]["einstellungen"]["bundesland"] == "NW"


async def test_zentrale_ungueltig_wird_nicht_gespeichert(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    antwort = await _befehl(client, "zentrale_speichern", einstellungen={"land": "Deutschland"})
    assert antwort["result"]["ok"] is False and antwort["result"]["fehler"]
    assert dict(zentrale.options) == {}


async def test_info_enthaelt_bundeslaender(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    info = (await _befehl(client, "info"))["result"]
    codes = {b["code"] for b in info["bundeslaender"]}
    assert {"NW", "BY", "BE"} <= codes and len(codes) == 16


async def test_info_enthaelt_termine_und_feiertage(hass, hass_ws_client, zentrale):
    client = await hass_ws_client(hass)
    await _befehl(client, "zentrale_speichern", einstellungen={"land": "DE", "bundesland": "NW"})
    await hass.async_block_till_done()
    info = (await _befehl(client, "info"))["result"]
    schluessel = {t["schluessel"] for t in info["termine"]}
    assert {"advent1", "silvester", "ostersonntag", "dreikoenige"} <= schluessel
    assert "Erster Weihnachtstag" in info["feiertage"]
    assert "Fronleichnam" in info["feiertage"]  # NW


def test_zentrale_fahrbefehl_einstellungen_pruefen():
    assert pruefe_zentrale({"mindestabstand_global_s": 1, "verifikation_s": 90, "verifikation_versuche": 2}) == []
    assert pruefe_zentrale({"mindestabstand_global_s": 20}) != []
    assert pruefe_zentrale({"verifikation_s": -1}) != []
    assert pruefe_zentrale({"verifikation_versuche": 9}) != []
    assert pruefe_zentrale({"verifikation_s": True}) != []


def test_sperr_entitaet_wird_geprueft():
    daten = {"name": "B", "cover": {"entity_id": "cover.b"}, "sperr_entity": "input_boolean.putzen"}
    assert Rollladen.aus_dict(daten).pruefe() == []
    daten["sperr_entity"] = "kaputt"
    assert any("Sperr-Entität" in t for t in Rollladen.aus_dict(daten).pruefe())
    daten["sperr_entity"] = ""
    assert Rollladen.aus_dict(daten).pruefe() == []


def test_wetterstation_der_zentrale_wird_geprueft():
    from custom_components.shuttermind.verwaltung import pruefe_zentrale

    assert pruefe_zentrale({"lux_entity": "sensor.lux"}) == []
    assert pruefe_zentrale({"lux_entity": None}) == []
    assert "Lux: ungültige Entität" in " | ".join(pruefe_zentrale({"lux_entity": "kaputt"}))
    # alte Angaben zur Bewölkung (vor 0.28) stören nicht mehr, werden aber nicht geprüft
    assert pruefe_zentrale({"lux_entity": "sensor.lux", "bewoelkung_entity": "weather.zuhause", "bewoelkung_max_alter_min": 90}) == []