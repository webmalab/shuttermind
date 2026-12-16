"""Der Modus-Schalter eines Sonderzeitraums sagt den Karten, ob der Zeitraum gerade gilt."""
# ruff: noqa: F811
from datetime import datetime

from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_manuell import TZ, _daten, _id, _weiter, start  # noqa: F401 - Fixture `start` wiederverwenden


def _mit_sonderzeitraum(**einst) -> dict:
    daten = _daten(ende=[])
    daten["modi"].append({
        "id": "weihnachten", "typ": "sonderzeitraum", "name": "Weihnachten",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {
            "start": {"art": "termin", "wert": "advent1"}, "ende": {"art": "termin", "wert": "dreikoenige"},
            "von": {"art": "uhrzeit", "wert": "16:00"}, "bis": {"art": "uhrzeit", "wert": "00:00"}, "position": 100,
            **einst,
        },
    })
    return daten


async def test_schalter_meldet_ob_der_zeitraum_gilt(hass, freezer, start):
    await start(_mit_sonderzeitraum())  # 27.11.2026: vor dem 1. Advent (29.11.)
    a = attribute_intern(hass.states.get(_id(hass, "switch", "modus_weihnachten")).attributes)
    assert a["shuttermind_karte_nur_im_zeitraum"] is True and a["shuttermind_im_zeitraum"] is False

    await _weiter(hass, freezer, datetime(2026, 11, 29, 10, 0, tzinfo=TZ))  # 1. Advent, Fenster beginnt erst 16:00
    a = attribute_intern(hass.states.get(_id(hass, "switch", "modus_weihnachten")).attributes)
    assert a["shuttermind_im_zeitraum"] is True

    await _weiter(hass, freezer, datetime(2027, 1, 7, 10, 0, tzinfo=TZ))
    assert attribute_intern(hass.states.get(_id(hass, "switch", "modus_weihnachten")).attributes)["shuttermind_im_zeitraum"] is False


async def test_option_aus_die_karte_zeigt_den_modus_immer(hass, start):
    await start(_mit_sonderzeitraum(karte_nur_im_zeitraum=False))
    a = attribute_intern(hass.states.get(_id(hass, "switch", "modus_weihnachten")).attributes)
    assert a["shuttermind_karte_nur_im_zeitraum"] is False


async def test_andere_modi_haben_die_attribute_nicht(hass, start):
    await start(_mit_sonderzeitraum())
    a = attribute_intern(hass.states.get(_id(hass, "switch", "modus_zeit")).attributes)
    assert "shuttermind_im_zeitraum" not in a and "shuttermind_karte_nur_im_zeitraum" not in a
