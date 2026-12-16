"""Gemeinsame Test-Einstellungen."""
import sys

import pytest

if sys.platform == "win32":
    # Unter Windows legt asyncio beim Start ein Socket-Paar an, das die Socket-Sperre
    # der HA-Testumgebung blockiert. Sperre nur lokal unter Windows abschalten
    # (unter Linux/CI bleibt sie aktiv).
    import pytest_socket

    pytest_socket.disable_socket = lambda *args, **kwargs: None


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Custom Integrations in der Testumgebung zulassen."""
    yield


@pytest.fixture(autouse=True)
def deutsche_texte(monkeypatch, request):
    """Die Test-Instanz von Home Assistant steht auf Englisch, die Tests erwarten deutsche Texte.

    Wer die Systemsprache wirklich auswerten lassen will, fordert ``echte_systemsprache`` an.
    """
    import custom_components.shuttermind as integration
    from custom_components.shuttermind.logic import sprache

    if "echte_systemsprache" not in request.fixturenames:
        monkeypatch.setattr(integration, "setze_sprache", lambda _: sprache.setze_sprache("de"))
    sprache.setze_sprache("de")
    yield
    sprache.setze_sprache("de")


@pytest.fixture
def hass(hass, request):
    """Die Test-Instanz auf Deutsch, damit Entitätsnamen und -kennungen deutsch sind (außer ``echte_systemsprache``)."""
    if "echte_systemsprache" not in request.fixturenames:
        hass.config.language = "de"
    yield hass
    from custom_components.shuttermind.logic.bezeichner import ATTRIBUTE

    for zustand in hass.states.async_all():
        if any(k.startswith("shuttermind_") for k in zustand.attributes):
            assert not set(zustand.attributes) & set(ATTRIBUTE) - {"shuttermind_position"}, zustand.entity_id


@pytest.fixture
def echte_systemsprache():
    """Die Texte folgen der Sprache der Test-Instanz (siehe ``deutsche_texte``)."""


@pytest.fixture(autouse=True)
def protokoll_ordner(tmp_path, monkeypatch):
    """Das lange Protokoll schreibt in einen Temp-Ordner, nicht in die Testumgebung."""
    from custom_components.shuttermind import protokollbuch

    ordner = tmp_path / "shuttermind_protokoll"
    monkeypatch.setattr(protokollbuch, "ordner_fuer", lambda hass: ordner)
    return ordner
