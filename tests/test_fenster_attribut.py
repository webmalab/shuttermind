# ruff: noqa: F811
"""Der Fenster-Sensor sagt der Karte, ob es überhaupt einen Kontakt gibt."""
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_manuell import _daten, _id, start  # noqa: F401


async def test_ohne_kontakt_meldet_der_fenstersensor_das(hass, start):
    await start(_daten())
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "fensterzustand")).attributes)["hat_kontakt"] is False


async def test_mit_kontakt(hass, start):
    daten = _daten()
    daten["kontakte"] = [{"id": "f", "name": "Fenster", "entity_id": "binary_sensor.fenster", "typ": "kontakt"}]
    await start(daten)
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "fensterzustand")).attributes)["hat_kontakt"] is True
