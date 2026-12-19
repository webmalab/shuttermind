from custom_components.shuttermind.logic.einrichtung import zentrale_offen


def test_alles_leer():
    assert zentrale_offen({}) == ["aussentemperatur", "bundesland"]
    assert zentrale_offen(None) == ["aussentemperatur", "bundesland"]


def test_vollstaendig():
    assert zentrale_offen({"aussentemperatur_entity": "sensor.a", "bundesland": "NW"}) == []


def test_nur_aussentemperatur_fehlt():
    assert zentrale_offen({"bundesland": "NW"}) == ["aussentemperatur"]


def test_bundesland_nur_in_deutschland():
    assert zentrale_offen({"aussentemperatur_entity": "sensor.a", "land": "AT"}) == []
    assert zentrale_offen({"aussentemperatur_entity": "sensor.a"}, land_vorgabe="CH") == []
    assert zentrale_offen({"aussentemperatur_entity": "sensor.a", "land": "de"}) == ["bundesland"]


def test_fehlerhafte_werte_zaehlen_als_fehlend():
    assert zentrale_offen({"aussentemperatur_entity": "  ", "bundesland": None}) == ["aussentemperatur", "bundesland"]
    assert zentrale_offen("kaputt") == ["aussentemperatur", "bundesland"]


def test_optionen_der_config_entry_sind_kein_dict():
    """Fehler: `entry.options` ist ein MappingProxyType; der Hinweis meldete alles als fehlend, obwohl es eingetragen war."""
    from types import MappingProxyType

    optionen = MappingProxyType({"aussentemperatur_entity": "sensor.a", "bundesland": "BY", "land": "DE"})
    assert zentrale_offen(optionen) == []
