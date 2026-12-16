"""Manuelle Pause: endet beim Sonnenereignis oder bei der nächsten Fahrt der Automatik."""
# ruff: noqa: F811
from datetime import datetime, timedelta

from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.manuell import (
    ManuellEinstellungen,
    berechne_pause_ende,
    neue_fahrt,
)

from .test_manuell import COVER, TZ, _daten, _ereignisse, _id, _weiter, beobachte, start  # noqa: F401
from .test_schlummer_e2e import _daten as _schlummer_daten
from .test_sonder_karte import _mit_sonderzeitraum

# --- reine Logik --------------------------------------------------------------------------------


def test_einstellung_standard_sonne_und_pruefung():
    assert ManuellEinstellungen.aus_dict({}).ende_art == "sonne"
    e = ManuellEinstellungen.aus_dict({"ende_art": "naechste_fahrt"})
    assert e.pruefe() == [] and ManuellEinstellungen.aus_dict(e.zu_dict()).ende_art == "naechste_fahrt"
    assert any("unbekannte Art" in f for f in ManuellEinstellungen.aus_dict({"ende_art": "x"}).pruefe())


def test_hoechstdauer_gilt_bei_naechster_fahrt_ohne_sonnenereignisse():
    jetzt = datetime(2026, 11, 27, 14, 30, tzinfo=TZ)
    einst = ManuellEinstellungen(ende_art="naechste_fahrt", max_stunden=5)
    bis, grund = berechne_pause_ende(einst, jetzt, _ereignisse, TZ)
    assert bis == jetzt + timedelta(hours=5) and "nächste Fahrt" in grund
    # der Schalter am Gerät übersteuert die Einstellung
    bis, grund = berechne_pause_ende(einst, jetzt, _ereignisse, TZ, "sonne")
    assert grund == "Sonnenuntergang Ende"


def test_nur_ein_neu_aktivierter_gewinner_beendet_die_pause():
    merk = {"hitze": 5}
    assert neue_fahrt(merk, {"hitze": 5}, "hitze") is False  # schon vorher aktiv: fährt nicht zurück
    assert neue_fahrt(merk, {"hitze": 5}, None) is False  # nur Standardposition
    assert neue_fahrt(merk, {"hitze": 5, "zeit": 0}, "zeit") is True  # neu aktiv
    merk = {"zeit": 100}
    assert neue_fahrt(merk, {"zeit": 0}, "zeit") is True  # gleicher Modus, neue Position
    merk = {"hitze": 5}
    assert neue_fahrt(merk, {}, None) is False and merk == {}  # entspannt ...
    assert neue_fahrt(merk, {"hitze": 5}, "hitze") is True  # ... und wieder neu aktiv: zählt
    merk = {"zeit": 0}
    # ein aktiver, aber schon vorher aktiver Modus übernimmt, weil ein höherer endet: keine neue Fahrt
    assert neue_fahrt(merk, {"zeit": 0}, "zeit") is False


# --- Ende zu Ende -------------------------------------------------------------------------------


def _texte(hass):
    return [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]


async def test_naechste_fahrt_beendet_die_pause_erst_wenn_der_zeit_modus_umschaltet(hass, freezer, start):
    daten = _daten(ende=[], max_stunden=12)
    daten["modi"][0]["einstellungen"]["ende_art"] = "naechste_fahrt"
    eintrag = await start(daten)
    auswahl = _id(hass, "select", "pause_art")
    assert hass.states.get(auswahl).state == "next_move"
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})  # von Hand
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 10, tzinfo=TZ))
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state not in ("unknown", "unavailable")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 17, 0, tzinfo=TZ))  # Sonnenuntergang: zählt hier nicht
    assert schliessen == []
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))  # Zeit-Modus schaltet auf 0 %
    assert len(schliessen) == 1
    assert any("nächste Fahrt der Automatik" in t for t in _texte(hass))
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_schalter_am_geraet_stellt_die_art_um_und_ueberlebt_neuladen(hass, freezer, start):
    eintrag = await start(_daten())
    auswahl = _id(hass, "select", "pause_art")
    assert hass.states.get(auswahl).state == "sun_event"
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await hass.async_block_till_done()
    await hass.services.async_call(
        "select", "select_option", {"entity_id": auswahl, "option": "next_move"}, blocking=True
    )
    koordinator = eintrag.runtime_data["buero"]
    assert koordinator.pause_art == "naechste_fahrt" and "nächste Fahrt" in koordinator.manuell_grund
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 5, tzinfo=TZ))
    assert eintrag.runtime_data["buero"].pause_art == "naechste_fahrt"
    assert hass.states.get(auswahl).state == "next_move"
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_latch_wird_auch_bei_naechster_fahrt_von_hand_aufgehoben(hass, freezer, start):
    daten = _schlummer_daten()
    daten["modi"][0]["einstellungen"]["ende_art"] = "naechste_fahrt"
    await start(daten)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    latch = _id(hass, "sensor", "schlummer_latch")
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 5, tzinfo=TZ))
    assert hass.states.get(latch).state == "set"
    hass.states.async_set(COVER, "open", {"current_position": 40, "supported_features": 15})  # von Hand
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert hass.states.get(latch).state == "clear"


async def test_geplante_fahrt_unter_manuell_wird_angezeigt_und_trifft_zu(hass, freezer, start):
    daten = _daten(ende=[], max_stunden=12)
    daten["modi"][0]["einstellungen"]["ende_art"] = "naechste_fahrt"
    assert daten["modi"][0]["typ"] == "manuell"  # der Zeit-Modus steht darunter
    eintrag = await start(daten)
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})  # von Hand
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 10, tzinfo=TZ))
    koordinator = eintrag.runtime_data["buero"]
    zeit, name = koordinator.geplante_fahrt
    assert zeit == koordinator.naechste_aenderung < koordinator.manuell_bis
    assert "beendet die Pause" in koordinator.naechste_aenderung_text
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "manuell_bis")).attributes)["naechste_fahrt_modus"] == name
    await _weiter(hass, freezer, zeit - timedelta(minutes=1))
    assert koordinator.manuell_bis is not None and schliessen == []
    await _weiter(hass, freezer, zeit + timedelta(seconds=3))  # ohne weiteren Anstoß
    assert koordinator.manuell_bis is None and len(schliessen) == 1
    assert koordinator.geplante_fahrt is None
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_bei_sonnenereignis_keine_geplante_fahrt(hass, freezer, start):
    eintrag = await start(_daten())
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 10, tzinfo=TZ))
    assert eintrag.runtime_data["buero"].geplante_fahrt is None
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_geplante_fahrt_des_schlummermodus(hass, freezer, start):
    daten = _schlummer_daten()
    daten["modi"][0]["einstellungen"]["ende_art"] = "naechste_fahrt"
    daten["modi"][0]["einstellungen"]["max_stunden"] = 12
    eintrag = await start(daten)
    koordinator = eintrag.runtime_data["buero"]
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 10, tzinfo=TZ))
    assert koordinator.geplante_fahrt is not None
    zeit = koordinator.geplante_fahrt[0]
    await _weiter(hass, freezer, zeit - timedelta(minutes=1))
    assert koordinator.manuell_bis is not None
    await _weiter(hass, freezer, zeit + timedelta(seconds=3))
    assert koordinator.manuell_bis is None
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_geplante_fahrt_des_sonderzeitraums(hass, freezer, start):
    daten = _mit_sonderzeitraum(position=30)
    daten["modi"][0]["einstellungen"].update(ende_art="naechste_fahrt", ende_ereignisse=[])
    eintrag = await start(daten)
    koordinator = eintrag.runtime_data["buero"]
    await _weiter(hass, freezer, datetime(2026, 11, 29, 10, 0, tzinfo=TZ))  # 1. Advent, Fenster ab 16:00
    hass.states.async_set(COVER, "open", {"current_position": 60, "supported_features": 15})
    await _weiter(hass, freezer, datetime(2026, 11, 29, 10, 10, tzinfo=TZ))
    zeit, name = koordinator.geplante_fahrt
    assert (zeit, name) == (datetime(2026, 11, 29, 16, 0, tzinfo=TZ), "Weihnachten")
    await _weiter(hass, freezer, zeit - timedelta(minutes=1))
    assert koordinator.manuell_bis is not None
    await _weiter(hass, freezer, zeit + timedelta(seconds=3))
    assert koordinator.manuell_bis is None
    await hass.config_entries.async_unload(eintrag.entry_id)
