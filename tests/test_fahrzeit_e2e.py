"""Antriebstest „Nur Fahrzeiten“ (früher eigene Fahrzeit-Messung) im simulierten Home Assistant."""
# ruff: noqa: F811
from datetime import datetime, timedelta

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_manuell import (  # noqa: F401 - Fixture `start`
    COVER,
    TASTER,
    TZ,
    _daten,
    _druck,
    _id,
    _weiter,
    beobachte,
    start,
)

T = datetime(2026, 11, 27, 14, 0, tzinfo=TZ)


def _cover(hass, zustand, position):
    hass.states.async_set(COVER, zustand, {"current_position": position, "supported_features": 15})


def _koordinator(eintrag):
    return eintrag.runtime_data["buero"]


def _test(hass):
    return hass.states.get(_id(hass, "sensor", "antriebstest"))


def _vorschlaege(hass) -> dict:
    return {v["feld"]: v["wert"] for v in attribute_intern(_test(hass).attributes)["ergebnis"]["vorschlaege"]}


async def _fahrzeit(koordinator, **kw):
    await koordinator.async_antriebstest("start", umfang="fahrzeit", **kw)


async def test_nur_fahrzeiten_aus_den_meldungen_schlaegt_nur_die_zeiten_vor(hass, freezer, start):
    eintrag = await start(_daten())
    schliessen, oeffnen = beobachte(hass, "close_cover"), beobachte(hass, "open_cover")
    koordinator = _koordinator(eintrag)

    await _fahrzeit(koordinator, durchlaeufe=1)
    await hass.async_block_till_done()
    assert len(schliessen) == 1 and oeffnen == []  # steht ganz offen: es geht gleich mit „zu“ los
    assert _test(hass).state == "running" and attribute_intern(_test(hass).attributes)["umfang"] == "fahrzeit"

    _cover(hass, "closing", 100)  # Cover meldet die Fahrt, die Position aber erst am Ende
    await _weiter(hass, freezer, T + timedelta(seconds=20))
    _cover(hass, "closed", 0)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, T + timedelta(seconds=26))  # Ruhezeit nach der Ankunft
    assert len(oeffnen) == 1
    assert attribute_intern(_test(hass).attributes)["messwerte"]["zu"] == [20.0]

    _cover(hass, "opening", 0)
    await _weiter(hass, freezer, T + timedelta(seconds=47))
    _cover(hass, "open", 100)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, T + timedelta(seconds=53))

    assert _test(hass).state == "done"
    assert _vorschlaege(hass) == {"fahrzeit_zu_s": 22, "fahrzeit_auf_s": 24}  # nur die Zeiten, kein Fahrstatus
    assert "fahrzeit_zu_s" not in eintrag.subentries["buero"].data["cover"], "übernommen wird erst im Panel"
    # keine falsche Handbedienung durch die Meldungen
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    await hass.config_entries.async_unload(eintrag.entry_id)  # keine liegengebliebenen Timer


async def test_waehrend_des_tests_faehrt_die_automatik_nicht(hass, freezer, start):
    eintrag = await start(_daten())
    beobachte(hass, "close_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, stoppuhr=True, durchlaeufe=1)
    await koordinator.async_berechne()
    assert koordinator.fahrplan.befehl is None and koordinator.fahrplan.grund == "Antriebstest läuft"
    await koordinator.async_antriebstest("abbrechen")
    await koordinator.async_berechne()
    assert koordinator.fahrplan.grund != "Antriebstest läuft"  # danach arbeitet die Automatik wieder
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_stoppuhr_mit_zwei_durchlaeufen_und_pause_nimmt_die_laengste_zeit(hass, freezer, start):
    eintrag = await start(_daten())
    schliessen, oeffnen = beobachte(hass, "close_cover"), beobachte(hass, "open_cover")
    koordinator = _koordinator(eintrag)
    koordinator.zentrale.fahrdienst._abstand = lambda: 0  # kein Mindestabstand: sonst hängt der Test an der echten Zeit
    _cover(hass, "open", 40)  # nicht ganz offen: erst die Vorbereitung

    await _fahrzeit(koordinator, stoppuhr=True, pause_s=30, durchlaeufe=2)
    await hass.async_block_till_done()
    assert len(oeffnen) == 1 and _test(hass).state == "waiting_for_arrival"
    with pytest.raises(ServiceValidationError, match="Bedienung von Hand"):
        await koordinator.async_antriebstest("fertig")
    await koordinator.async_antriebstest("angekommen")  # Vorbereitung bestätigt
    await hass.async_block_till_done()
    assert len(schliessen) == 1

    t = T
    for zu, auf in ((26, 24), (25, 23.5)):
        t += timedelta(seconds=zu)
        freezer.move_to(t)
        await koordinator.async_antriebstest("angekommen")
        await hass.async_block_till_done()
        t += timedelta(seconds=auf)
        freezer.move_to(t)
        await koordinator.async_antriebstest("angekommen")
        await hass.async_block_till_done()
        if zu == 26:  # nach dem 1. Durchlauf: Pause, nichts zu bestätigen
            assert attribute_intern(_test(hass).attributes)["phase"] == "pause2" and attribute_intern(_test(hass).attributes)["phase_dauer_s"] == 30
            with pytest.raises(ServiceValidationError, match="Angekommen"):
                await koordinator.async_antriebstest("angekommen")
            t += timedelta(seconds=31)
            await _weiter(hass, freezer, t)
            assert len(schliessen) == 2

    a = attribute_intern(_test(hass).attributes)
    assert _test(hass).state == "done" and a["ergebnis"]["messwerte"] == {"zu": [26.0, 25.0], "auf": [24.0, 23.5]}
    assert _vorschlaege(hass) == {"fahrzeit_zu_s": 29, "fahrzeit_auf_s": 27}  # 26+2,6 -> 29 ; 24+2,4 -> 27
    grund = next(v["grund"] for v in a["ergebnis"]["vorschlaege"] if v["feld"] == "fahrzeit_zu_s")
    assert "längste von 2 Fahrten" in grund and "Stoppuhr" in grund


async def test_stoppuhr_zu_frueh_bestaetigt_bricht_ab(hass, freezer, start):
    eintrag = await start(_daten())
    halten = beobachte(hass, "stop_cover")
    beobachte(hass, "close_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, stoppuhr=True, durchlaeufe=1)
    freezer.move_to(T + timedelta(seconds=1))
    await koordinator.async_antriebstest("angekommen")
    await hass.async_block_till_done()
    assert _test(hass).state == "error" and "bewegt" in attribute_intern(_test(hass).attributes)["text"] and len(halten) == 1


async def test_abbrechen_stoppt_den_rollladen_und_schlaegt_nichts_vor(hass, freezer, start):
    eintrag = await start(_daten())
    halten = beobachte(hass, "stop_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, stoppuhr=True, durchlaeufe=1)
    await koordinator.async_antriebstest("abbrechen")
    await hass.async_block_till_done()
    assert len(halten) == 1 and _test(hass).state == "aborted"
    assert "fahrzeit_zu_s" not in eintrag.subentries["buero"].data["cover"]


async def test_zweiter_start_wird_abgewiesen(hass, freezer, start):
    eintrag = await start(_daten())
    beobachte(hass, "close_cover"), beobachte(hass, "open_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, durchlaeufe=1)
    with pytest.raises(ServiceValidationError, match="schon ein Test"):
        await _fahrzeit(koordinator)
    with pytest.raises(ServiceValidationError, match="Angekommen"):
        await koordinator.async_antriebstest("angekommen")  # ohne Stoppuhr nichts zu bestätigen
    await koordinator.async_antriebstest("abbrechen")
    with pytest.raises(ServiceValidationError, match="Umfang"):
        await koordinator.async_antriebstest("start", umfang="alles")


async def test_cover_ohne_meldung_bricht_ab_mit_hinweis_auf_die_stoppuhr(hass, freezer, start):
    eintrag = await start(_daten())
    beobachte(hass, "close_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, durchlaeufe=1)
    await _weiter(hass, freezer, T + timedelta(seconds=95))  # das Cover meldet nichts
    assert _test(hass).state == "error" and "Stoppuhr" in attribute_intern(_test(hass).attributes)["text"]


async def test_fahrzeiten_leeren_loescht_die_zeiten(hass, freezer, start):
    daten = _daten()
    daten["cover"] = {**daten["cover"], "fahrzeit_auf_s": 27, "fahrzeit_zu_s": 29}
    eintrag = await start(daten)
    beobachte(hass, "close_cover"), beobachte(hass, "stop_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, stoppuhr=True, durchlaeufe=1)
    with pytest.raises(ServiceValidationError, match="erst abbrechen"):
        await koordinator.async_antriebstest("fahrzeiten_leeren")
    await koordinator.async_antriebstest("abbrechen")
    await koordinator.async_antriebstest("fahrzeiten_leeren")
    await hass.async_block_till_done()
    await _weiter(hass, freezer, T + timedelta(seconds=10))
    cover = eintrag.subentries["buero"].data["cover"]
    assert cover["fahrzeit_auf_s"] is None and cover["fahrzeit_zu_s"] is None


async def test_zuruecksetzen_ohne_fahrstatus_oeffnet_den_fahrstatus_wieder(hass, freezer, start):
    """Ohne Fahrstatus sind Fahrzeiten Pflicht – nach dem Leeren wäre sonst kein Speichern mehr möglich."""
    from custom_components.shuttermind.logic.modell import Rollladen

    daten = _daten()
    daten["cover"] = {**daten["cover"], "fahrstatus": "nein", "fahrzeit_auf_s": 27, "fahrzeit_zu_s": 29,
                      "meldeverzoegerung_s": 2}
    eintrag = await start(daten)
    await _koordinator(eintrag).async_antriebstest("fahrzeiten_leeren")
    await hass.async_block_till_done()
    await _weiter(hass, freezer, T + timedelta(seconds=10))
    cover = eintrag.subentries["buero"].data["cover"]
    assert cover["fahrzeit_zu_s"] is None and cover["fahrstatus"] is None
    assert Rollladen.aus_dict(dict(eintrag.subentries["buero"].data)).pruefe() == []


async def test_handbedienung_bricht_den_test_ab_und_stoppt(hass, freezer, start):
    eintrag = await start(_daten())
    halten, oeffnen = beobachte(hass, "stop_cover"), beobachte(hass, "open_cover")
    beobachte(hass, "close_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, stoppuhr=True, durchlaeufe=1)
    await hass.async_block_till_done()
    await koordinator.async_bediene("open_cover", ziel=100)
    await hass.async_block_till_done()
    assert len(halten) == 1 and oeffnen == [] and _test(hass).state == "aborted"
    await koordinator.async_bediene("open_cover", ziel=100)  # die nächste Bedienung wirkt wieder normal
    await hass.async_block_till_done()
    assert len(oeffnen) == 1
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_wandtaster_bricht_den_test_ab(hass, freezer, start):
    for e in ("event.auf", "event.zu"):
        hass.states.async_set(e, "unknown")
    eintrag = await start(_daten(wandschalter=TASTER))
    halten, oeffnen = beobachte(hass, "stop_cover"), beobachte(hass, "open_cover")
    beobachte(hass, "close_cover")
    koordinator = _koordinator(eintrag)
    await _fahrzeit(koordinator, stoppuhr=True, durchlaeufe=1)
    await hass.async_block_till_done()
    _druck(hass, "auf")
    await hass.async_block_till_done()
    assert len(halten) == 1 and oeffnen == [] and _test(hass).state == "aborted"
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_alter_sensor_fahrzeit_messung_wird_entfernt(hass, freezer, start):
    """Die Fahrzeit-Messung ist Teil des Antriebstests; der alte Sensor verschwindet aus der Registry."""
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", DOMAIN, "buero_fahrzeit_messung", suggested_object_id="buro_og_fahrzeit_messung")
    await start(_daten())
    assert registry.async_get_entity_id("sensor", DOMAIN, "buero_fahrzeit_messung") is None
