"""Ende-zu-Ende: Zeit-Modus faehrt nach der Helligkeit (zentraler Lux-Sensor, Haltedauer)."""
from datetime import datetime

from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_e2e_zeit import COVER, TZ, _daten, _id, _weiter

LUX = "sensor.lux"


def _um(tag, stunde, minute=0):
    return datetime(2026, 11, tag, stunde, minute, tzinfo=TZ)


async def test_schliesst_bei_dunkelheit_und_oeffnet_bei_helligkeit(hass, freezer):
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = 52.52, 13.405
    freezer.move_to(_um(27, 14))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set(LUX, "900")
    daten = _daten()
    plan = daten["modi"][0]["einstellungen"]["plaene"]["winter"]
    plan["zufahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": "20"}
    plan["auffahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": 40}
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"lux_entity": LUX},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    schliessen = async_mock_service(hass, "cover", "close_cover")
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "testbetrieb")}, blocking=True)

    await _weiter(hass, freezer, _um(27, 14, 1))
    sensor = hass.states.get(_id(hass, "sensor", "naechste_aenderung"))
    assert attribute_intern(sensor.attributes)["ohne_uhrzeit"] is True
    assert attribute_intern(sensor.attributes)["was"] == "Zufahren bei unter 20 Lux (Zeit)"

    hass.states.async_set(LUX, "5")
    await _weiter(hass, freezer, _um(27, 16))
    assert schliessen == [], "Haltedauer laeuft erst"
    await _weiter(hass, freezer, _um(27, 16, 6))
    assert len(schliessen) == 1

    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    hass.states.async_set(LUX, "300")  # Licht am Abend oeffnet nicht wieder
    await _weiter(hass, freezer, _um(27, 17))
    await _weiter(hass, freezer, _um(27, 17, 10))
    assert oeffnen == []

    hass.states.async_set(LUX, "1")
    await _weiter(hass, freezer, _um(28, 6))
    hass.states.async_set(LUX, "80")
    await _weiter(hass, freezer, _um(28, 8))
    await _weiter(hass, freezer, _um(28, 8, 6))
    assert len(oeffnen) == 1
    assert len(schliessen) == 1


async def test_abends_eingestellt_und_nach_reset_faehrt_nichts_auf(hass, freezer):
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = 52.52, 13.405
    freezer.move_to(_um(27, 20))
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    hass.states.async_set(LUX, "1")
    daten = _daten()
    daten["testbetrieb"] = False
    plan = daten["modi"][0]["einstellungen"]["plaene"]["winter"]
    plan["zufahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": "20"}
    plan["auffahren"] = {"aktiv": True, "zeitpunkt": {"art": "helligkeit", "wert": "40"}, "position": 100}
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"lux_entity": LUX},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    for minute in (1, 6, 12):
        await _weiter(hass, freezer, _um(27, 20, minute))
    assert oeffnen == []
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    for minute in (15, 21, 27):
        await _weiter(hass, freezer, _um(27, 20, minute))
    assert oeffnen == []


async def test_naechste_aenderung_nennt_auch_das_fruehere_warten_auf_helligkeit(hass, freezer):
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = 52.52, 13.405
    freezer.move_to(_um(27, 14))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set(LUX, "900")
    daten = _daten()
    nach_uhr = _daten()["modi"][0] | {"id": "zeit2", "name": "Abend"}
    daten["modi"][0]["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": "20"}
    daten["modi"].append(nach_uhr)
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"lux_entity": LUX},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _um(27, 14, 1))
    was = attribute_intern(hass.states.get(_id(hass, "sensor", "naechste_aenderung")).attributes)["was"]
    assert was.endswith("früher möglich: Zufahren bei unter 20 Lux (Zeit)"), was


async def test_frueher_moeglich_nur_wenn_das_fenster_vorher_beginnt(hass, freezer):
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = 52.52, 13.405
    freezer.move_to(_um(27, 8))
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set(LUX, "900")
    daten = _daten()
    uhr = _daten()["modi"][0] | {"id": "zeit2", "name": "Mittag"}
    uhr["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"] = {"art": "uhrzeit", "wert": "11:00"}
    uhr["einstellungen"]["plaene"]["winter"]["auffahren"] = {"aktiv": False, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}}
    daten["modi"][0]["einstellungen"]["plaene"]["winter"]["zufahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": "20"}
    daten["modi"].append(uhr)
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"lux_entity": LUX},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero")],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _um(27, 8, 1))
    sensor = hass.states.get(_id(hass, "sensor", "naechste_aenderung"))
    assert "(Mittag)" in attribute_intern(sensor.attributes)["was"] and "früher möglich" not in attribute_intern(sensor.attributes)["was"], attribute_intern(sensor.attributes)["was"]
