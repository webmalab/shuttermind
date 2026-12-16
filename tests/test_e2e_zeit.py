"""Ende-zu-Ende: Zeit-Modus im simulierten Home Assistant (Büro-Winter, fest Winter)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

COVER = "cover.buero"
TZ = ZoneInfo("Europe/Berlin")


def _daten() -> dict:
    return {
        "name": "Büro OG",
        "cover": {"entity_id": COVER, "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"},
        "standardposition": 100,
        "start_wartezeit_s": 0,
        "mindest_abstand_s": 0,
        "modi": [
            {
                "id": "zeit",
                "typ": "zeit",
                "name": "Zeit",
                "fenster_verhalten": {"standard": {"aktion": "ignorieren", "wert": None}, "pro_zustand": {}},
                "einstellungen": {
                    "jahreszeit_modus": "winter",
                    "plaene": {
                        "winter": {
                            "aktiv": True,
                            "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "20:00"}, "position": 0},
                            "auffahren": {"aktiv": False, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}},
                        }
                    },
                },
            }
        ],
    }


@pytest.fixture
async def buero(hass: HomeAssistant, freezer):
    hass.config.time_zone = "Europe/Berlin"
    freezer.move_to(datetime(2026, 11, 27, 14, 0, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        title="Shuttermind",
        data={},
        subentries_data=[
            ConfigSubentryData(
                data=_daten(), subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
                subentry_id="buero", unique_id="buero",
            )
        ],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def _weiter(hass, freezer, bis: datetime) -> None:
    freezer.move_to(bis)
    async_fire_time_changed(hass, bis)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, bis + timedelta(seconds=2))
    await hass.async_block_till_done()


def _id(hass, plattform, schluessel):
    entity_id = er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"buero_{schluessel}")
    assert entity_id, f"{plattform}.{schluessel} fehlt"
    return entity_id


async def test_modus_schalter_und_naechste_aenderung_existieren(hass, buero, freezer):
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, tzinfo=TZ))
    assert hass.states.get(_id(hass, "switch", "modus_zeit")).state == "on"
    sensor = hass.states.get(_id(hass, "sensor", "naechste_aenderung"))
    assert dt_util.parse_datetime(sensor.state).astimezone(TZ) == datetime(2026, 11, 27, 20, 0, tzinfo=TZ)
    assert attribute_intern(sensor.attributes)["was"].startswith("Zufahren")


async def test_zeit_faehrt_abends_zu_und_morgens_wieder_auf(hass, buero, freezer):
    schliessen = async_mock_service(hass, "cover", "close_cover")
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )

    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 0, tzinfo=TZ))
    assert schliessen == [] and oeffnen == []  # tagsüber nichts zu tun

    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(status.attributes)["gewinner"] == "zeit"

    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 28, 7, 1, tzinfo=TZ))
    assert len(oeffnen) == 1  # Zeit meldet nichts mehr, Standardposition 100 % übernimmt


async def test_modus_ausschalten_verhindert_zufahren(hass, buero, freezer):
    schliessen = async_mock_service(hass, "cover", "close_cover")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_zeit")}, blocking=True
    )
    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 0, tzinfo=TZ))
    assert schliessen == []


async def test_automatik_aus_macht_zeit_stumm(hass, buero, freezer):
    schliessen = async_mock_service(hass, "cover", "close_cover")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True
    )
    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 0, tzinfo=TZ))
    assert schliessen == []


async def test_alternative_position_mit_ruhezeit_bedingung(hass, freezer):
    """Balkon-Melder muss 10 Minuten ruhig sein, dann gilt die alternative Zufahr-Position."""
    hass.config.time_zone = "Europe/Berlin"
    freezer.move_to(datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set("binary_sensor.balkon", "on")  # Bewegung
    daten = _daten()
    einst = daten["modi"][0]["einstellungen"]
    einst["plaene"]["winter"]["zufahren"]["alternative_position"] = 50
    einst["alternative_bedingung"] = {
        "verknuepfung": "und",
        "konditionen": [
            {"id": "balkon", "entity_id": "binary_sensor.balkon", "art": "binaer",
             "erwartet": "off", "mindestdauer_min": 10}
        ],
    }
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
            subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    schliessen = async_mock_service(hass, "cover", "close_cover")
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )

    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 0, tzinfo=TZ))
    assert len(schliessen) == 1 and setze == []  # Bewegung auf dem Balkon: normal zu (0 %)

    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    hass.states.async_set("binary_sensor.balkon", "off")  # Ruhe beginnt um 21:00
    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 5, tzinfo=TZ))
    assert setze == []  # erst 5 Minuten ruhig

    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 11, tzinfo=TZ))
    assert len(setze) == 1 and setze[0].data["position"] == 50

    # Bewegung hebt die Alternative sofort wieder auf: zurück auf 0 %
    hass.states.async_set(COVER, "open", {"current_position": 50, "supported_features": 15})
    hass.states.async_set("binary_sensor.balkon", "on")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 15, tzinfo=TZ))
    assert len(schliessen) == 2


async def test_sonderzeitraum_haelt_abends_offen_bis_mitternacht(hass, freezer):
    """Weihnachten: ab 1. Advent 16:00 bis Mitternacht offen halten; danach übernimmt Zeit (zu)."""
    hass.config.time_zone = "Europe/Berlin"
    freezer.move_to(datetime(2026, 11, 29, 14, 0, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    daten = _daten()
    daten["modi"].insert(0, {
        "id": "weihnachten", "typ": "sonderzeitraum", "name": "Weihnachten",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren", "wert": None}, "pro_zustand": {}},
        "einstellungen": {
            "start": {"art": "termin", "wert": "advent1"},
            "ende": {"art": "termin", "wert": "dreikoenige"},
            "jaehrlich": True,
            "von": {"art": "uhrzeit", "wert": "16:00"},
            "bis": {"art": "uhrzeit", "wert": "00:00"},
            "position": 100,
        },
    })
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
            subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    schliessen = async_mock_service(hass, "cover", "close_cover")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True
    )

    # 1. Advent, 21:00: Zeit würde schon zufahren (ab 20:00), der Sonderzeitraum hält offen
    await _weiter(hass, freezer, datetime(2026, 11, 29, 21, 0, tzinfo=TZ))
    assert schliessen == []
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(status.attributes)["gewinner"] == "weihnachten"

    # Mitternacht: Sonderzeitraum endet, Zeit-Modus übernimmt -> zu
    await _weiter(hass, freezer, datetime(2026, 11, 30, 0, 1, tzinfo=TZ))
    assert len(schliessen) == 1
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "zeit"


async def test_einmaliger_sonderzeitraum_schaltet_sich_nach_dem_ende_aus(hass, freezer):
    hass.config.time_zone = "Europe/Berlin"
    freezer.move_to(datetime(2026, 7, 10, 12, 0, tzinfo=TZ))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    daten = _daten()
    daten["modi"] = [{
        "id": "urlaub", "typ": "sonderzeitraum", "name": "Urlaub",
        "einstellungen": {
            "start": {"art": "datum", "wert": "2026-07-01"}, "ende": {"art": "datum", "wert": "2026-07-14"},
            "jaehrlich": False,
            "von": {"art": "uhrzeit", "wert": "10:00"}, "bis": {"art": "uhrzeit", "wert": "18:00"},
            "position": 0,
        },
    }]
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
            subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, datetime(2026, 7, 10, 12, 0, tzinfo=TZ))
    schalter = _id(hass, "switch", "modus_urlaub")
    assert hass.states.get(schalter).state == "on"

    await _weiter(hass, freezer, datetime(2026, 7, 15, 12, 0, tzinfo=TZ))
    assert hass.states.get(schalter).state == "off"
