# ruff: noqa: F811
"""Motorschutz: Fahrzeit je Stunde begrenzen, nur die Automatik wird gebremst."""
from datetime import datetime, timedelta

import pytest

from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import Rollladen
from custom_components.shuttermind.logic.motorschutz import fahrdauer_s, gesperrt_bis

from .test_manuell import COVER, _daten, _id, _weiter, beobachte, start  # noqa: F401
from .test_schlummer_e2e import _t

T = datetime(2026, 11, 27, 12, 0)


@pytest.mark.parametrize(("position", "ziel", "dauer"), [
    (100, 0, 30), (0, 100, 40), (50, 0, 15), (0, 25, 10), (None, 0, 30), (None, 100, 40), (0, 0, 0),
])
def test_fahrdauer_aus_strecke_und_fahrzeit(position, ziel, dauer):
    assert fahrdauer_s(position, ziel, 40, 30) == dauer


def test_ohne_gemessene_fahrzeit_45_sekunden():
    assert fahrdauer_s(100, 0, None, None) == 45


def test_sperre_endet_wenn_genug_alte_fahrten_aus_der_stunde_fallen():
    fahrten = [(T + timedelta(minutes=m), 45.0) for m in range(13)]  # 585 s
    jetzt = T + timedelta(minutes=13)
    assert gesperrt_bis(fahrten, jetzt, 10, 15) is None
    assert gesperrt_bis(fahrten, jetzt, 10, 45) == T + timedelta(hours=1)
    assert gesperrt_bis(fahrten, jetzt, 10, 90) == T + timedelta(hours=1, minutes=1)
    assert gesperrt_bis(fahrten, jetzt, 0, 90) is None  # aus
    assert gesperrt_bis(fahrten, T + timedelta(hours=2), 10, 90) is None
    assert gesperrt_bis([], T, 1, 300) is None  # eine einzelne lange Fahrt geht immer


def test_vorgabe_zehn_minuten_und_pruefung():
    r = Rollladen.aus_dict({"name": "X", "cover": {"entity_id": COVER}})
    assert r.motorschutz_min == 10
    assert Rollladen.aus_dict({"name": "X", "cover": {"entity_id": COVER}, "motorschutz_min": 90}).pruefe()


def _ms(minuten):
    return {**_daten(), "motorschutz_min": minuten}  # Zeit-Modus fährt um 20:00 zu (45 s)


async def _hand(hass, position):
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": position}, blocking=True)
    await hass.async_block_till_done()


def _status(hass):
    return attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)


async def test_automatik_wartet_und_faehrt_danach(hass, freezer, start):
    await start(_ms(1))
    schliessen = beobachte(hass, "close_cover")
    setzen = beobachte(hass, "set_cover_position")
    await _weiter(hass, freezer, _t(27, 19, 30))
    await _hand(hass, 0)  # 45 s verbraucht; die Hand wird nie gebremst
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    await _hand(hass, 0)
    assert len(setzen) == 2
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "pause_beenden")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert schliessen == []
    assert _status(hass)["sperre_blockiert"].startswith("Motorschutz bis")
    assert _status(hass)["sperre_art"] == "motorschutz"
    await _weiter(hass, freezer, _t(27, 20, 31))
    assert len(schliessen) == 1 and _status(hass)["sperre_blockiert"] is None


async def test_wiederholungen_der_fahrtkontrolle_warten_auch(hass, freezer, start):
    await start(_ms(1))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1
    hass.states.async_set(COVER, "open", {"current_position": 88, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 20, 4))
    assert len(schliessen) == 1  # 45 s + 40 s wären zu viel
    await _weiter(hass, freezer, _t(27, 21, 2))
    assert len(schliessen) == 2


async def test_aus_bei_null(hass, freezer, start):
    await start(_ms(0))
    setzen = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 19, 30))
    for _ in range(20):
        await _hand(hass, 0)
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "pause_beenden")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(setzen) == 20 and len(schliessen) == 1


async def test_oeffnen_bei_offenem_fenster_wird_nie_gebremst(hass, freezer, start):
    """Aussperrschutz: auch bei aufgebrauchter Fahrzeit fährt der Rollladen für die offene Tür auf."""
    daten = _ms(1)
    daten["kontakte"] = [{"id": "f", "name": "Tür", "entity_id": "binary_sensor.tuer", "typ": "kontakt"}]
    daten["fensterzustaende"] = [{"id": "offen", "name": "Offen", "verknuepfung": "und",
                                  "bedingungen": [{"kontakt_id": "f", "ist": "offen"}],
                                  "verhalten": {"aktion": "position", "wert": 100}}]
    for m in daten["modi"]:
        m["fenster_verhalten"] = {"standard": {"aktion": "standard"}, "pro_zustand": {}}
    hass.states.async_set("binary_sensor.tuer", "off")
    await start(daten)
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))  # Zeit fährt zu: 45 s verbraucht
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 20, 3))
    hass.states.async_set("binary_sensor.tuer", "on")
    await _weiter(hass, freezer, _t(27, 20, 4))
    assert len(oeffnen) == 1
    assert _status(hass)["sperre_blockiert"] is None



def _koordinator(hass):
    return next(iter(hass.config_entries.async_entries("shuttermind"))).runtime_data["buero"]


async def _fernbedienung(hass, freezer, bis, von_pos, nach_pos):
    """Bewegung ohne Befehl über Home Assistant: nur die Rückmeldungen des Antriebs."""
    hass.states.async_set(COVER, "closing" if nach_pos < von_pos else "opening",
                          {"current_position": von_pos, "supported_features": 15})
    await hass.async_block_till_done()
    hass.states.async_set(COVER, "closed" if nach_pos == 0 else "open",
                          {"current_position": nach_pos, "supported_features": 15})
    await _weiter(hass, freezer, bis)


async def test_fernbedienung_zaehlt_nach_der_gemeldeten_strecke(hass, freezer, start):
    """Fahrten mit Fernbedienung oder Schalter direkt am Antrieb zählen mit (bei „Rückmeldungen“)."""
    await start(_ms(1))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 19, 30))
    await _fernbedienung(hass, freezer, _t(27, 19, 31), 100, 0)  # 45 s
    await _fernbedienung(hass, freezer, _t(27, 19, 32), 0, 50)  # halbe Strecke: 22,5 s
    assert [round(d, 1) for _, d in _koordinator(hass)._fahrten] == [45.0, 22.5]
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "pause_beenden")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert schliessen == [] and _status(hass)["sperre_blockiert"].startswith("Motorschutz bis")


async def test_befehl_ueber_home_assistant_zaehlt_nicht_doppelt(hass, freezer, start):
    await start(_ms(10))
    await _weiter(hass, freezer, _t(27, 19, 30))
    await _hand(hass, 0)  # Befehl über das Raum-Cover: zählt einmal
    await _fernbedienung(hass, freezer, _t(27, 19, 31), 100, 0)  # das sind nur seine Rückmeldungen
    assert len(_koordinator(hass)._fahrten) == 1


async def test_bei_handbedienung_an_befehlen_zaehlen_meldungen_nicht(hass, freezer, start):
    daten = _ms(10)
    daten["cover"] = {**daten["cover"], "handbedienung": "befehle"}
    await start(daten)
    befehle = [beobachte(hass, d) for d in ("open_cover", "close_cover", "set_cover_position")]
    await _weiter(hass, freezer, _t(27, 19, 30))
    await _fernbedienung(hass, freezer, _t(27, 19, 31), 100, 0)  # könnte ein falscher Sprung sein (Velux)
    # gezählt werden nur Befehle (hier fährt die Automatik zurück), nicht die Meldung selbst
    assert len(_koordinator(hass)._fahrten) == sum(len(b) for b in befehle)


async def test_ohne_position_zaehlt_offen_zu_als_ganze_fahrt_und_nach_dem_fenster_wieder(hass, freezer, start):
    await start(_ms(10))
    k = _koordinator(hass)
    await _weiter(hass, freezer, _t(27, 19, 30))
    hass.states.async_set(COVER, "closed", {"supported_features": 3})  # ohne Position
    await _weiter(hass, freezer, _t(27, 19, 31))
    assert [d for _, d in k._fahrten] == [45.0]
    # Befehl von außen (Karte, Automation): zählt einmal, seine Meldung nicht
    hass.bus.async_fire("call_service", {"domain": "cover", "service": "open_cover", "service_data": {"entity_id": COVER}})
    await hass.async_block_till_done()
    hass.states.async_set(COVER, "open", {"supported_features": 3})
    await _weiter(hass, freezer, _t(27, 19, 32))
    assert len(k._fahrten) == 2
    await _weiter(hass, freezer, _t(27, 19, 35))  # Fenster (45 s + 30 s) vorbei: die Fernbedienung zählt wieder
    hass.states.async_set(COVER, "closed", {"supported_features": 3})
    await _weiter(hass, freezer, _t(27, 19, 36))
    assert len(k._fahrten) == 3


async def test_invertiert_nimmt_die_fahrzeit_der_richtigen_richtung(hass, freezer, start):
    daten = _ms(10)
    daten["cover"] = {**daten["cover"], "invertiert": True, "fahrzeit_auf_s": 60, "fahrzeit_zu_s": 30}
    hass.states.async_set(COVER, "open", {"current_position": 0, "supported_features": 15})
    await start(daten)
    hass.states.async_set(COVER, "open", {"current_position": 0, "supported_features": 15})
    k = _koordinator(hass)
    await _weiter(hass, freezer, _t(27, 19, 30))
    k._fahrten = []
    await _fernbedienung(hass, freezer, _t(27, 19, 31), 0, 100)  # invertiert: 0 -> 100 heißt zu
    assert [d for _, d in k._fahrten] == [30.0]
