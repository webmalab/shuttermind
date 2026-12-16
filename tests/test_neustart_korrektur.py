"""Positionskorrektur nach Neustart: das Cover steht anders als beim letzten Fahrbefehl -> neu anfahren."""
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import CoreState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import Rollladen

from .test_manuell import BREITE, COVER, LAENGE, TZ, _daten, _id, _weiter, beobachte

STORE = f"{DOMAIN}_buero"
JETZT = datetime(2026, 11, 27, 21, 0, tzinfo=TZ)  # abends: der Zeit-Modus will zu (0 %)


def test_einstellung_wird_gelesen_und_geprueft():
    assert Rollladen.aus_dict({"name": "x", "cover": {"entity_id": COVER}}).neustart_korrektur_prozent == 8
    r = Rollladen.aus_dict({"name": "x", "cover": {"entity_id": COVER}, "neustart_korrektur_prozent": 150})
    assert any("neustart_korrektur_prozent" in f for f in r.pruefe())
    assert Rollladen.aus_dict(r.zu_dict()).neustart_korrektur_prozent == 150


async def _start_nach_neustart(hass, freezer, hass_storage, cover_zustand, cover_pos, letztes_ziel=0, neustart=True,
                               **daten_zusatz):
    """Startet die Integration so, als wäre Home Assistant neu gestartet worden (gemerktes Ziel im Store)."""
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = BREITE, LAENGE
    freezer.move_to(JETZT)
    hass_storage.setdefault(STORE, {"version": 1, "minor_version": 1, "key": STORE, "data": {"letztes_ziel": letztes_ziel}})
    hass.states.async_set(COVER, cover_zustand, {"current_position": cover_pos, "supported_features": 15})
    daten = {**_daten(), **daten_zusatz}
    hass.set_state(CoreState.starting if neustart else CoreState.running)
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def test_cover_steht_nach_dem_neustart_woanders_wird_neu_angefahren(hass, freezer, hass_storage):
    schliessen = beobachte(hass, "close_cover")
    # zuletzt auf 0 % gefahren, jetzt meldet das Cover 100 % (z. B. Stromausfall, Antrieb hat falsch wiederhergestellt)
    eintrag = await _start_nach_neustart(hass, freezer, hass_storage, "open", 100)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert len(schliessen) == 1
    texte = [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]
    assert any(t.startswith("Positionskorrektur nach Neustart:") and "100 %" in t for t in texte)
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_kleine_abweichung_und_stimmende_position_loesen_keine_fahrt_aus(hass, freezer, hass_storage):
    schliessen = beobachte(hass, "close_cover")
    positionen = beobachte(hass, "set_cover_position")
    eintrag = await _start_nach_neustart(hass, freezer, hass_storage, "closed", 5)  # 5 % <= 8 %: Toleranz
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert schliessen == [] and positionen == []
    texte = [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]
    assert not any("Positionskorrektur" in t for t in texte)
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_korrektur_aus_bei_100_prozent(hass, freezer, hass_storage):
    schliessen = beobachte(hass, "close_cover")
    eintrag = await _start_nach_neustart(hass, freezer, hass_storage, "open", 100, neustart_korrektur_prozent=100)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert schliessen == []  # „Ziel unverändert“: es bleibt beim gemerkten Ziel
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_nicht_verfuegbares_cover_wird_abgewartet_und_dann_korrigiert(hass, freezer, hass_storage):
    schliessen = beobachte(hass, "close_cover")
    eintrag = await _start_nach_neustart(hass, freezer, hass_storage, "unavailable", 100)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert schliessen == []
    koordinator = eintrag.runtime_data["buero"]
    assert koordinator.fahrplan is not None and "wartet nach dem Neustart" in koordinator.fahrplan.grund
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    await hass.async_block_till_done()
    await _weiter(hass, freezer, JETZT + timedelta(seconds=40))
    assert len(schliessen) == 1
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_nach_antriebswechsel_gilt_das_gemerkte_ziel_des_alten_antriebs_nicht(hass, freezer, hass_storage):
    schliessen = beobachte(hass, "close_cover")
    # Korrektur aus: mit gemerktem Ziel 0 % würde nicht gefahren („Ziel unverändert“) – es stammt aber vom alten Antrieb
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = BREITE, LAENGE
    freezer.move_to(JETZT)
    hass_storage[STORE] = {"version": 1, "minor_version": 1, "key": STORE, "data": {"letztes_ziel": 0, "cover": "cover.alt"}}
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0},
        subentries_data=[ConfigSubentryData(
            data={**_daten(), "neustart_korrektur_prozent": 100}, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG",
            subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert len(schliessen) == 1
    await hass.config_entries.async_unload(eintrag.entry_id)
    assert hass_storage[STORE]["data"]["cover"] == COVER


async def test_pausen_im_alten_speicherformat_lassen_den_start_nicht_scheitern(hass, freezer, hass_storage):
    """Früher gespeichert: „zeit_pause_hell“ als Liste: Fallback statt Absturz."""
    hass_storage[STORE] = {"version": 1, "minor_version": 1, "key": STORE,
                           "data": {"zeit_pause_hell": ["zeit"], "zeit_pause": {"zeit": "2026-11-27T10:00:00+00:00"}}}
    eintrag = await _start_nach_neustart(hass, freezer, hass_storage, "open", 100, letztes_ziel=None)
    koordinator = next(iter(eintrag.runtime_data.values()))
    assert koordinator.zeit_pause_hell == {}


async def test_neuladen_oder_speichern_korrigiert_nicht(hass, freezer, hass_storage):
    schliessen = beobachte(hass, "close_cover")
    eintrag = await _start_nach_neustart(hass, freezer, hass_storage, "open", 100, neustart=False)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert schliessen == []  # von Hand verstellt: nach dem Neuladen bleibt es so
    await hass.config_entries.async_unload(eintrag.entry_id)
