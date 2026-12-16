# ruff: noqa: F811
"""Die Fahrtkontrolle arbeitet nicht gegen die Hand und schickt keinen überholten Befehl."""
from pytest_homeassistant_custom_component.common import async_mock_service

from .test_fahrtkontrolle_neuladen import _melde, _neu_laden
from .test_manuell import COVER, _daten, _id, _weiter, beobachte, start  # noqa: F401
from .test_schlummer_e2e import _t


async def _zu(hass, freezer, start, daten):
    eintrag = await start(daten)
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1
    return eintrag, schliessen


def _pause(hass):
    return hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


async def _bis(hass, freezer, *minuten, stunde=20):
    for minute in minuten:
        await _weiter(hass, freezer, _t(27, stunde, minute))


async def test_direkter_befehl_kurz_nach_dem_speichern_zaehlt(hass, freezer, start):
    daten = {**_daten(), "start_wartezeit_s": 60}
    daten["cover"]["handbedienung"] = "befehle"
    eintrag, schliessen = await _zu(hass, freezer, start, daten)
    _melde(hass, 88)
    await _neu_laden(hass, eintrag)
    await hass.services.async_call("cover", "open_cover", {"entity_id": COVER}, blocking=True)
    await hass.async_block_till_done()
    assert _pause(hass)
    await _bis(hass, freezer, 4, 7)
    assert len(schliessen) == 1


async def test_laufende_fahrt_ist_nach_dem_speichern_keine_handbedienung(hass, freezer, start):
    eintrag, _ = await _zu(hass, freezer, start, {**_daten(), "start_wartezeit_s": 60})
    hass.states.async_set(COVER, "closing", {"current_position": 80, "supported_features": 15})
    await hass.async_block_till_done()
    await _neu_laden(hass, eintrag)
    hass.states.async_set(COVER, "closing", {"current_position": 40, "supported_features": 15})
    await hass.async_block_till_done()
    assert not _pause(hass)


async def test_ueberholter_befehl_wird_nicht_nachgeschickt(hass, freezer, start):
    daten = {**_daten(), "mindest_abstand_s": 600}
    daten["modi"][1]["einstellungen"]["plaene"]["winter"]["auffahren"] = {
        "aktiv": True, "zeitpunkt": {"art": "uhrzeit", "wert": "20:01"}, "position": 100}
    await start(daten)
    schliessen, oeffnen = beobachte(hass, "close_cover"), beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 0))
    _melde(hass, 50)  # bleibt unterwegs hängen; um 20:01 will die Automatik wieder auf
    await _bis(hass, freezer, 1, 3, 5)
    assert len(schliessen) == 1
    await _bis(hass, freezer, 11, 12)
    assert len(oeffnen) == 1 and len(schliessen) == 1


async def test_bei_ausgeschalteter_automatik_keine_wiederholung(hass, freezer, start):
    _, schliessen = await _zu(hass, freezer, start, _daten())
    _melde(hass, 88)
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True)
    await _bis(hass, freezer, 4, 7)
    assert len(schliessen) == 1


async def test_nicht_verfuegbares_cover_wird_spaeter_geprueft(hass, freezer, start):
    _, schliessen = await _zu(hass, freezer, start, _daten())
    hass.states.async_set(COVER, "unavailable")
    await _bis(hass, freezer, 4)
    assert len(schliessen) == 1
    _melde(hass, 88)
    await _bis(hass, freezer, 6)
    assert len(schliessen) == 2


async def test_ohne_manuell_modus_beendet_die_hand_die_kontrolle(hass, freezer, start):
    daten = {**_daten(), "motorschutz_min": 1}  # die Wiederholung muss bis 21 Uhr warten
    daten["modi"] = [m for m in daten["modi"] if m["typ"] != "manuell"]
    async_mock_service(hass, "cover", "close_cover")  # ohne Raum-Cover gibt es den Dienst im Test sonst nicht
    _, schliessen = await _zu(hass, freezer, start, daten)
    _melde(hass, 88)
    await _bis(hass, freezer, 4, 20)
    _melde(hass, 100)  # von Hand ganz auf
    await hass.async_block_till_done()
    await _bis(hass, freezer, 2, 5, stunde=21)
    assert len(schliessen) == 1


async def test_direkter_befehl_zaehlt_auch_ohne_befehlserkennung_zum_motorschutz(hass, freezer, start):
    await start({**_daten(), "motorschutz_min": 1})
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 19, 30))
    await hass.services.async_call("cover", "close_cover", {"entity_id": COVER}, blocking=True)
    await _bis(hass, freezer, 1)
    assert len(schliessen) == 1  # nur der direkte Befehl, die Automatik wartet


async def test_befehl_an_alle_zaehlt_nur_einmal_zum_motorschutz(hass, freezer, start):
    eintrag = await start(_daten())
    k = next(iter(eintrag.runtime_data.values()))
    await _weiter(hass, freezer, _t(27, 19, 30))
    vorher = len(k._fahrten)
    await hass.services.async_call("cover", "close_cover", {"entity_id": "all"}, blocking=True)
    await hass.async_block_till_done()
    assert len(k._fahrten) == vorher + 1


async def test_cover_lange_weg_beendet_die_kontrolle(hass, freezer, start):
    _, schliessen = await _zu(hass, freezer, start, _daten())
    hass.states.async_set(COVER, "unavailable")
    for minute in range(4, 60, 4):
        await _weiter(hass, freezer, _t(27, 20, minute))
    for minute in range(0, 12, 4):
        await _weiter(hass, freezer, _t(27, 21, minute))
    _melde(hass, 88)
    await _bis(hass, freezer, 14, 18, stunde=21)
    assert len(schliessen) == 1
