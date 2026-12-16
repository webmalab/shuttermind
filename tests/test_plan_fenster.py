"""Zeit-Modus: eigenes Verhalten bei offenem Fenster je Plan (Winter / Sommer)."""
import copy
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.modell import Rollladen
from custom_components.shuttermind.logic.zeit import Plan, ZeitEinstellungen

COVER = "cover.buero"
KONTAKT = "binary_sensor.buero_fenster"
TZ = ZoneInfo("Europe/Berlin")


def _plan(fv=None):
    return {
        "aktiv": True,
        "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "20:00"}, "position": 0},
        "auffahren": {"aktiv": False, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}},
        "fenster_verhalten": fv,
    }


def _daten(jahreszeit: str, winter_fv, allgemein) -> dict:
    return {
        "name": "Büro OG",
        "cover": {"entity_id": COVER},
        "standardposition": 100,
        "start_wartezeit_s": 0,
        "mindest_abstand_s": 0,
        "testbetrieb": False,
        "kontakte": [{"id": "fenster", "name": "Fenster", "entity_id": KONTAKT}],
        "fensterzustaende": [
            {"id": "offen", "name": "Offen", "bedingungen": [{"kontakt_id": "fenster", "ist": "offen"}]}
        ],
        "modi": [
            {
                "id": "zeit", "typ": "zeit", "name": "Zeit",
                "fenster_verhalten": allgemein,
                "einstellungen": {
                    "jahreszeit_modus": jahreszeit,
                    "plaene": {"winter": _plan(winter_fv), "sommer": _plan(None)},
                },
            }
        ],
    }


PAUSIEREN = {"standard": {"aktion": "pausieren", "wert": None}, "pro_zustand": {}}
IGNORIEREN = {"standard": {"aktion": "ignorieren", "wert": None}, "pro_zustand": {}}


def test_plan_rundreise_und_pruefung():
    e = ZeitEinstellungen.aus_dict(_daten("winter", PAUSIEREN, IGNORIEREN)["modi"][0]["einstellungen"])
    assert e.winter.fenster_verhalten.standard.aktion == "pausieren"
    assert e.sommer.fenster_verhalten is None
    assert e.zu_dict()["plaene"]["winter"]["fenster_verhalten"]["standard"]["aktion"] == "pausieren"
    assert e.zu_dict()["plaene"]["sommer"]["fenster_verhalten"] is None
    assert Plan.aus_dict({}).fenster_verhalten is None


def test_plan_fenster_verhalten_wird_geprueft():
    daten = _daten("winter", {"standard": {"aktion": "position", "wert": 150}, "pro_zustand": {}}, IGNORIEREN)
    fehler = Rollladen.aus_dict(daten).pruefe()
    assert any("Winter: Fenster-Standard" in f for f in fehler)

    daten = _daten(
        "winter",
        {"standard": {"aktion": "ignorieren"}, "pro_zustand": {"gibtsnicht": {"aktion": "pausieren"}}},
        IGNORIEREN,
    )
    fehler = Rollladen.aus_dict(daten).pruefe()
    assert any("Plan winter: unbekannter Fensterzustand" in f for f in fehler)
    assert Rollladen.aus_dict(_daten("winter", PAUSIEREN, IGNORIEREN)).pruefe() == []


async def _starte(hass, freezer, daten):
    hass.config.time_zone = "Europe/Berlin"
    freezer.move_to(datetime(2026, 11, 27, 21, 0, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set(KONTAKT, "on")  # Fenster offen
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={},
        subentries_data=[
            ConfigSubentryData(
                data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
                subentry_id="buero", unique_id="buero",
            )
        ],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    for _ in range(2):
        async_fire_time_changed(hass, datetime(2026, 11, 27, 21, 0, tzinfo=TZ) + timedelta(seconds=5 * _ + 2))
        await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("winter_fv", "allgemein", "faehrt_zu"),
    [
        (PAUSIEREN, IGNORIEREN, False),  # Plan pausiert bei offenem Fenster -> kein Zufahren
        (None, IGNORIEREN, True),  # kein Plan-Verhalten -> allgemeines (ignorieren) -> Zufahren
        (IGNORIEREN, PAUSIEREN, True),  # Plan überschreibt allgemeines Pausieren
        (None, PAUSIEREN, False),  # allgemeines Pausieren gilt
    ],
)
async def test_plan_verhalten_bestimmt_zufahren(hass, freezer, winter_fv, allgemein, faehrt_zu):
    schliessen = async_mock_service(hass, "cover", "close_cover")
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await _starte(hass, freezer, _daten("winter", copy.deepcopy(winter_fv), copy.deepcopy(allgemein)))
    assert bool(schliessen or setze) is faehrt_zu


async def test_sommer_plan_nutzt_eigenes_verhalten_nicht_das_des_winters(hass, freezer):
    """Im Sommer ohne eigenes Verhalten gilt das allgemeine, auch wenn der Winter pausiert."""
    schliessen = async_mock_service(hass, "cover", "close_cover")
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await _starte(hass, freezer, _daten("sommer", PAUSIEREN, IGNORIEREN))
    # Sommer-Plan ist hier aktiv (Hilfsplan), ignoriert das offene Fenster -> fährt zu
    assert bool(schliessen or setze)


BALKON = "binary_sensor.balkon"


def _alt_daten(alt_fv):
    daten = _daten("winter", PAUSIEREN, IGNORIEREN)
    einst = daten["modi"][0]["einstellungen"]
    einst["plaene"]["winter"]["zufahren"]["alternative_position"] = 50
    einst["plaene"]["winter"]["fenster_verhalten_alternativ"] = alt_fv
    einst["alternative_bedingung"] = {
        "verknuepfung": "und",
        "konditionen": [{"id": "b", "entity_id": BALKON, "art": "binaer", "erwartet": "off"}],
    }
    return daten


def test_alternative_rundreise_und_pruefung():
    e = ZeitEinstellungen.aus_dict(_alt_daten(PAUSIEREN)["modi"][0]["einstellungen"])
    assert e.winter.fenster_verhalten_alternativ.standard.aktion == "pausieren"
    assert e.sommer.fenster_verhalten_alternativ is None
    assert e.zu_dict()["plaene"]["winter"]["fenster_verhalten_alternativ"]["standard"]["aktion"] == "pausieren"
    kaputt = _alt_daten({"standard": {"aktion": "position", "wert": 999}, "pro_zustand": {}})
    assert any("Alternative Position" in f for f in Rollladen.aus_dict(kaputt).pruefe())
    assert Rollladen.aus_dict(_alt_daten(IGNORIEREN)).pruefe() == []


@pytest.mark.parametrize(
    ("balkon", "alt_fv", "faehrt"),
    [
        ("off", IGNORIEREN, True),  # Alternative aktiv, eigenes Verhalten ignoriert das Fenster
        ("off", None, False),  # Alternative aktiv, kein eigenes -> Plan-Verhalten pausiert
        ("on", IGNORIEREN, False),  # Alternative nicht aktiv -> Plan-Verhalten pausiert
    ],
)
async def test_alternative_hat_eigenes_fenster_verhalten(hass, freezer, balkon, alt_fv, faehrt):
    schliessen = async_mock_service(hass, "cover", "close_cover")
    setze = async_mock_service(hass, "cover", "set_cover_position")
    hass.states.async_set(BALKON, balkon)
    await _starte(hass, freezer, _alt_daten(copy.deepcopy(alt_fv)))
    assert bool(schliessen or setze) is faehrt
