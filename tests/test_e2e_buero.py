"""Ende-zu-Ende-Test im simulierten Home Assistant: Büro OG.

Von der gespeicherten Rollladen-Konfiguration über Kontakte, Arbiter und Fahrplan bis zum
Cover-Dienstaufruf; inklusive Probebetrieb und Entitäten.
"""
from datetime import timedelta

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
KONTAKT = "binary_sensor.buero_fenster"


def _buero_daten() -> dict:
    return {
        "name": "Büro OG",
        "cover": {"entity_id": COVER, "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"},
        "standardposition": 50,
        "start_wartezeit_s": 0,
        "mindest_abstand_s": 0,
        "mindest_aenderung_prozent": 2,
        "kontakte": [{"id": "fenster", "name": "Fenster", "entity_id": KONTAKT}],
        "fensterzustaende": [
            {"id": "offen", "name": "Offen", "bedingungen": [{"kontakt_id": "fenster", "ist": "offen"}],
             "verhalten": {"aktion": "position", "wert": 100}}
        ],
        # Ein Modus, der 50 % hält und bei offenem Fenster „Standard“ übernimmt (= 100 % aus dem Reiter Fenster)
        "modi": [{
            "id": "halten", "typ": "begrenzer", "name": "Halten",
            "einstellungen": {"art": "fest", "fest_position": 50},
            "fenster_verhalten": {"standard": {"aktion": "standard"}, "pro_zustand": {}},
        }],
    }


def _cover_setzen(hass: HomeAssistant, position: int) -> None:
    hass.states.async_set(
        COVER, "open" if position else "closed", {"current_position": position, "supported_features": 15}
    )


class _Zeit:
    """Hilfsmittel: Zeit in der Testumgebung vorstellen und Berechnung auslösen."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.jetzt = dt_util.utcnow()

    async def weiter(self, sekunden: float = 2) -> None:
        self.jetzt += timedelta(seconds=sekunden)
        async_fire_time_changed(self.hass, self.jetzt)
        await self.hass.async_block_till_done()


@pytest.fixture
async def buero(hass: HomeAssistant):
    _cover_setzen(hass, 50)
    hass.states.async_set(KONTAKT, "off")
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        title="Shuttermind",
        data={},
        subentries_data=[
            ConfigSubentryData(
                data=_buero_daten(),
                subentry_type=SUBENTRY_ROLLLADEN,
                title="Büro OG",
                subentry_id="buero",
                unique_id="buero",
            )
        ],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    zeit = _Zeit(hass)
    await zeit.weiter()
    return eintrag, zeit


def _entity_id(hass: HomeAssistant, plattform: str, schluessel: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"buero_{schluessel}")
    assert entity_id, f"{plattform} {schluessel} fehlt"
    return entity_id


async def test_entitaeten_werden_angelegt_und_testbetrieb_ist_an(hass, buero):
    for plattform, schluessel in (
        ("switch", "automatik"), ("switch", "testbetrieb"),
        ("sensor", "status"), ("sensor", "aktiver_modus"), ("sensor", "fensterzustand"),
    ):
        _entity_id(hass, plattform, schluessel)
    assert hass.states.get(_entity_id(hass, "switch", "testbetrieb")).state == "on"
    assert hass.states.get(_entity_id(hass, "switch", "automatik")).state == "on"
    assert hass.states.get(_entity_id(hass, "sensor", "fensterzustand")).state == "geschlossen"


async def test_testbetrieb_berechnet_aber_faehrt_nicht(hass, buero):
    _eintrag, zeit = buero
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    hass.states.async_set(KONTAKT, "on")
    await zeit.weiter()
    status = hass.states.get(_entity_id(hass, "sensor", "status"))
    assert hass.states.get(_entity_id(hass, "sensor", "fensterzustand")).state == "offen"
    assert hass.states.get(_entity_id(hass, "sensor", "aktiver_modus")).state == "halten"
    assert attribute_intern(status.attributes)["ziel_position"] == 100
    assert "Probebetrieb" in status.state
    assert oeffnen == []


async def test_fenster_auf_faehrt_hoch_und_zu_faehrt_zurueck(hass, buero):
    _eintrag, zeit = buero
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    setze = async_mock_service(hass, "cover", "set_cover_position")

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _entity_id(hass, "switch", "testbetrieb")}, blocking=True
    )
    await zeit.weiter()
    # Fenster zu, Cover steht auf 50 = Standardposition -> nichts zu tun
    assert oeffnen == [] and setze == []

    hass.states.async_set(KONTAKT, "on")
    await zeit.weiter()
    assert len(oeffnen) == 1  # „Standard“ aus dem Reiter Fenster: 100 %
    _cover_setzen(hass, 100)
    await zeit.weiter()
    assert len(oeffnen) == 1  # kein erneutes Senden

    hass.states.async_set(KONTAKT, "off")
    await zeit.weiter()
    assert len(setze) == 1 and setze[0].data["position"] == 50  # zurück auf Standardposition


async def test_automatik_aus_fenster_einstellung_wirkt_trotzdem_standard_nicht(hass, buero):
    _eintrag, zeit = buero
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    setze = async_mock_service(hass, "cover", "set_cover_position")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _entity_id(hass, "switch", "testbetrieb")}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _entity_id(hass, "switch", "automatik")}, blocking=True
    )
    _cover_setzen(hass, 20)
    await zeit.weiter()
    assert oeffnen == [] and setze == []  # Automatik aus: keine Standardposition

    hass.states.async_set(KONTAKT, "on")
    await zeit.weiter()
    assert len(oeffnen) == 1  # die Fenster-Einstellung wirkt auch bei Automatik aus (Sicherheit)


async def test_schalterzustand_bleibt_nach_neuladen_erhalten(hass, buero):
    eintrag, zeit = buero
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _entity_id(hass, "switch", "testbetrieb")}, blocking=True
    )
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await zeit.weiter()
    assert hass.states.get(_entity_id(hass, "switch", "testbetrieb")).state == "off"
