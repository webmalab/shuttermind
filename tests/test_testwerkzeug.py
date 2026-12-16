# ruff: noqa: F811
"""Testwerkzeug: Modus 30 Minuten festhalten und Schlummermodus-Latch setzen (Select, Knopf, Aktionen)."""
import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_schlummer_e2e import (  # noqa: F401
    _daten,
    _id,
    _latch,
    _protokoll,
    _t,
    _weiter,
    _zu,
    beobachte,
    start,
)


def _auswahl(hass):
    return _id(hass, "select", "test_modus")


async def _waehle(hass, option):
    await hass.services.async_call(
        "select", "select_option", {"entity_id": _auswahl(hass), "option": option}, blocking=True
    )
    await hass.async_block_till_done()


async def test_modus_festhalten_faehrt_wirklich_und_endet_nach_30_minuten(hass, freezer, start):
    await start(_daten(zeit=True))
    schliessen = beobachte(hass, "close_cover")
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 14))  # Nachmittag: Zeit-Modus hat nichts zu tun
    assert schliessen == []
    _zu(hass, 100)

    await _waehle(hass, "Schlummermodus")  # Position 0, obwohl der Auslöser erst um 20:00 kommt
    await _weiter(hass, freezer, _t(27, 14, 1))
    assert len(schliessen) == 1
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(status.attributes)["gewinner"] == "schlummer" and "TEST" in attribute_intern(status.attributes)["grund"]
    assert hass.states.get(_auswahl(hass)).state == "Schlummermodus"
    assert _latch(hass).state == "clear"  # der Test setzt keinen Latch
    assert "30 Minuten" in attribute_intern(hass.states.get(_auswahl(hass)).attributes)["hinweis"]
    assert hass.states.get(_id(hass, "sensor", "test_bis")).state != "unknown"
    assert "Ende des Tests" in attribute_intern(hass.states.get(_id(hass, "sensor", "naechste_aenderung")).attributes)["was"]

    _zu(hass, 0)
    await _weiter(hass, freezer, _t(27, 14, 29))
    assert hass.states.get(_auswahl(hass)).state == "Schlummermodus"
    await _weiter(hass, freezer, _t(27, 14, 32))  # 30 Minuten um: normale Automatik
    assert hass.states.get(_auswahl(hass)).state == "off"
    assert hass.states.get(_id(hass, "sensor", "test_bis")).state == "unknown"
    assert len(oeffnen) == 1  # Standardposition 100 uebernimmt wieder


async def test_festhalten_gilt_auch_bei_ausgeschalteter_automatik_und_ueberstimmt_hoehere_modi(hass, freezer, start):
    await start(_daten(sonder=("00:00", "23:59"), zeit=True))  # Sonderzeitraum (oben) haelt 100 %
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 14))
    _zu(hass, 100)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True
    )
    await _waehle(hass, "Schlummermodus")
    await _weiter(hass, freezer, _t(27, 14, 2))
    assert len(schliessen) == 1


async def test_aktion_mit_position_und_beenden(hass, freezer, start):
    await start(_daten(zeit=True))
    positionen = beobachte(hass, "set_cover_position")
    await _weiter(hass, freezer, _t(27, 14))
    _zu(hass, 100)
    await hass.services.async_call(
        DOMAIN, "test_mode", {"entity_id": _auswahl(hass), "mode": "zeit", "position": 40}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 14, 1))
    assert positionen and positionen[-1].data["position"] == 40
    await hass.services.async_call(DOMAIN, "test_mode", {"entity_id": _auswahl(hass)}, blocking=True)
    assert hass.states.get(_auswahl(hass)).state == "off"


async def test_unbekannter_modus_wird_abgelehnt(hass, freezer, start):
    await start(_daten())
    await _weiter(hass, freezer, _t(27, 14))
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "test_mode", {"entity_id": _auswahl(hass), "mode": "gibt-es-nicht"}, blocking=True
        )


async def test_reset_beendet_den_test(hass, freezer, start):
    await start(_daten(zeit=True))
    await _weiter(hass, freezer, _t(27, 14))
    await _waehle(hass, "Zeit")
    assert hass.states.get(_auswahl(hass)).state == "Zeit"
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(_auswahl(hass)).state == "off"


async def test_latch_setzen_knopf_und_danach_aufheben(hass, freezer, start):
    await start(_daten(zeit=True))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 14))  # Nachmittag: ohne Test kein Latch
    _zu(hass, 100)
    assert _latch(hass).state == "clear"

    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, "button", "latch_setzen")}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 14, 1))
    assert _latch(hass).state == "set"
    assert _protokoll(hass)[0]["grund"] == "Testweise gesetzt"
    assert len(schliessen) == 1  # der Schlummermodus faehrt zu (Position 0)

    # und das Aufheben laesst sich nun testen
    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, "button", "latch_aufheben")}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 14, 5))
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["ereignis"] == "aufgehoben"


async def test_latch_setzen_per_aktion_mit_position(hass, freezer, start):
    await start(_daten())
    await _weiter(hass, freezer, _t(27, 14))
    await hass.services.async_call(
        DOMAIN, "test_set_latch", {"entity_id": _auswahl(hass), "position": 30}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 14, 1))
    assert attribute_intern(_latch(hass).attributes)["position"] == 30


# --- Vorschau: was gilt zu einer anderen Uhrzeit? --------------------------------------------------


async def _vorschau(hass, koord, tag, stunde, minute=0, fenster="geschlossen"):
    from custom_components.shuttermind.koordinator import RollladenKoordinator  # noqa: F401

    return koord.vorschau(_t(tag, stunde, minute), fenster)


def _koordinator(hass):
    eintrag = hass.config_entries.async_entries(DOMAIN)[0]
    return next(iter(eintrag.runtime_data.values()))


async def test_vorschau_zeigt_zeit_modus_und_verlauf_ohne_zu_fahren(hass, freezer, start):
    await start(_daten(zeit=True))
    schliessen = beobachte(hass, "close_cover")
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 12))
    koord = _koordinator(hass)

    nachts = await _vorschau(hass, koord, 28, 3)
    assert nachts["ergebnis"]["position"] == 0 and nachts["ergebnis"]["gewinner"] in ("zeit", "schlummer")
    mittags = await _vorschau(hass, koord, 28, 12)
    assert mittags["ergebnis"]["position"] == 100 and mittags["ergebnis"]["gewinner"] == "zeit"
    assert mittags["ergebnis"]["spur"] and mittags["zeitpunkt"].startswith("28.11.2026 12:00")
    # der Verlauf nennt die Wechsel des Tages (zu bis 07:00, auf, abends zu)
    zeiten = [v["zeit"] for v in mittags["verlauf"]]
    assert zeiten[0] == "00:00" and "07:00" in zeiten and "20:00" in zeiten
    assert schliessen == [] and oeffnen == []  # nichts gefahren
    assert _latch(hass).state == "clear"  # und kein Latch gesetzt


async def test_vorschau_fuehrt_den_latch_im_tagesverlauf_mit(hass, freezer, start):
    await start(_daten(zeit=True, ausloeser="20:00"))
    await _weiter(hass, freezer, _t(27, 12))
    koord = _koordinator(hass)
    spaet = await _vorschau(hass, koord, 27, 23)
    assert spaet["ergebnis"]["gewinner"] == "schlummer" and spaet["ergebnis"]["position"] == 0
    # der Latch hält auch nach 07:00 am Folgetag nicht in der Vorschau eines anderen Tages (anderer Tag = neu)
    fruehabend = await _vorschau(hass, koord, 27, 19)
    assert fruehabend["ergebnis"]["gewinner"] == "zeit"


async def test_vorschau_mit_fensterzustand(hass, freezer, start):
    await start(_daten(zeit=True))
    await _weiter(hass, freezer, _t(27, 12))
    mit_fenster = _koordinator(hass).vorschau(_t(28, 12), "offen")
    assert mit_fenster["ergebnis"]["spur"]


async def test_naechste_aenderung_ist_leer_wenn_die_automatik_aus_ist(hass, freezer, start):
    await start(_daten(zeit=True))
    await _weiter(hass, freezer, _t(27, 12))
    assert hass.states.get(_id(hass, "sensor", "naechste_aenderung")).state != "unknown"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 12, 5))
    assert hass.states.get(_id(hass, "sensor", "naechste_aenderung")).state == "unknown"
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 12, 10))
    assert hass.states.get(_id(hass, "sensor", "naechste_aenderung")).state != "unknown"
