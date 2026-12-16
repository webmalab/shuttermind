# ruff: noqa: F811
"""Diagnose-Datei: Inhalt je Rollladen, Schwärzen, JSON-fähig."""
import json
import re

from homeassistant.helpers.json import ExtendedJSONEncoder

from custom_components.shuttermind.diagnostics import async_get_config_entry_diagnostics
from custom_components.shuttermind.verwaltung import VERSION

from .test_manuell import COVER, _daten, start  # noqa: F401


async def test_diagnose_enthaelt_einstellungen_entscheidung_zustand_und_entitaeten(hass, freezer, start):
    eintrag = await start(_daten(ende=[]))
    hass.states.async_set("binary_sensor.fremd", "on", {"user_id": "geheim"})
    daten = await async_get_config_entry_diagnostics(hass, eintrag)
    json.dumps(daten, cls=ExtendedJSONEncoder)  # muss sich als Datei schreiben lassen

    assert daten["version"] == VERSION
    assert daten["zentrale"]["hauptschalter_an"] is True
    (r,) = daten["rolllaeden"].values()
    assert r["name"] == "Büro OG"
    assert r["einstellungen"]["cover"]["entity_id"] == COVER
    assert r["entscheidung"]["grund"] and r["status"]
    assert "manuell_bis" in r["zustand"] and "protokoll" not in r["zustand"]
    assert r["entitaeten"][COVER]["zustand"] == "open"
    assert r["entitaeten"][COVER]["verwendung"] == ["Rollladen"]
    assert r["entitaeten"][COVER]["attribute"]["current_position"] == 100
    assert isinstance(r["protokoll"], list)


async def test_diagnose_schwaerzt_persoenliches(hass, freezer, start):
    eintrag = await start(_daten(ende=[]))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15, "user_id": "abc"})
    daten = await async_get_config_entry_diagnostics(hass, eintrag)
    (r,) = daten["rolllaeden"].values()
    assert r["entitaeten"][COVER]["attribute"]["user_id"] == "**REDACTED**"


async def test_lesbare_diagnose_ueber_websocket(hass, hass_ws_client):
    from homeassistant.config_entries import ConfigSubentryData
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN

    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0},
        subentries_data=[ConfigSubentryData(
            data=_daten(ende=[]), subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "shuttermind/diagnose", "rollladen_id": "buero", "voll": True})
    antwort = await ws.receive_json()
    assert antwort["success"], antwort
    b = antwort["result"]["bericht"]
    assert b["art"] == "rollladen" and b["name"] == "Büro OG" and b["version"] == VERSION
    assert b["jetzt"]["Position"] == "100 %"
    assert any(e["entity_id"] == COVER and e["zustand"] == "open" for e in b["entitaeten"])
    assert any("Fahrverhalten unvollständig" in a["text"] for a in b["auffaelligkeiten"])
    assert b["text"].startswith("Shuttermind-Diagnose: Büro OG")
    assert list(antwort["result"]["datei"]["rolllaeden"]) == ["buero"]

    hass.states.async_set(COVER, "unavailable", {})
    await ws.send_json({"id": 2, "type": "shuttermind/diagnose", "rollladen_id": "buero"})
    b = (await ws.receive_json())["result"]["bericht"]
    assert b["auffaelligkeiten"][0]["stufe"] in ("fehler", "warnung")
    assert any("„" in a["text"] and "nicht verfügbar" in a["text"] for a in b["auffaelligkeiten"])

    await ws.send_json({"id": 3, "type": "shuttermind/diagnose"})
    g = (await ws.receive_json())["result"]["bericht"]
    assert g["art"] == "gesamt"
    assert [r["name"] for r in g["rolllaeden"]] == ["Büro OG"]
    assert g["rolllaeden"][0]["warnungen"] >= 1
    assert g["allgemein"]["Sonnenaufgang"] and g["allgemein"]["Hauptschalter"] is True
    assert "Shuttermind-Diagnose: alle Rollläden" in g["text"]

    await ws.send_json({"id": 4, "type": "shuttermind/diagnose", "rollladen_id": "gibtsnicht"})
    assert not (await ws.receive_json())["success"]
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_diagnose_am_geraet_nur_dieser_rollladen(hass, freezer, start):
    from homeassistant.helpers import device_registry as dr

    from custom_components.shuttermind.const import DOMAIN
    from custom_components.shuttermind.diagnostics import async_get_device_diagnostics

    eintrag = await start(_daten(ende=[]))
    (geraet,) = [d for d in dr.async_entries_for_config_entry(dr.async_get(hass), eintrag.entry_id)
                 if (DOMAIN, "buero") in d.identifiers]
    daten = await async_get_device_diagnostics(hass, eintrag, geraet)
    assert list(daten["rolllaeden"]) == ["buero"]
    assert "andere_eintraege" not in daten and "zentrale" in daten


async def test_diagnosebericht_auf_englisch(hass, hass_ws_client, echte_systemsprache):
    from homeassistant.config_entries import ConfigSubentryData
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN

    hass.config.language = "en"
    hass.states.async_set(COVER, "unavailable", {})
    daten = _daten(ende=[])
    daten["name"] = "Office"
    daten["modi"][0]["name"], daten["modi"][1]["name"] = "Hand", "Times"
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Office", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    ws = await hass_ws_client(hass)
    texte = []
    for nr, anfrage in enumerate(({"rollladen_id": "buero"}, {}), 1):
        await ws.send_json({"id": nr, "type": "shuttermind/diagnose", **anfrage})
        texte.append((await ws.receive_json())["result"]["bericht"]["text"])
    assert texte[0].startswith("Shuttermind diagnosis: Office (version "), texte[0]
    assert "Findings" in texte[0] and "is unavailable" in texte[0] and "Movement behaviour" in texte[0]
    assert "Main switch" in texte[1]
    deutsch = re.compile(r"[äöüÄÖÜß„]|\b(der|die|das|und|nicht|ist|mit|kein|keine|Uhr|aus|zu|seit|fehlt|ja|nein)\b")
    assert not [z for t in texte for z in t.splitlines() if deutsch.search(z)], texte
    await hass.config_entries.async_unload(eintrag.entry_id)
