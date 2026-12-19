# ruff: noqa: F811
"""Reparaturen: fehlende/deaktivierte Entitäten melden, Ersatz wählen, Umbenennungen nachziehen."""
from datetime import timedelta

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.entitaeten_pruefung import (
    DEAKTIVIERT,
    FEHLT,
    probleme,
    verwendungen,
)
from custom_components.shuttermind.repairs import async_create_fix_flow

from .test_manuell import COVER, start  # noqa: F401
from .test_manuell import _daten as _daten_ohne_fahrverhalten


def _daten(**kw):
    """Testdaten mit vollständigen Antriebswerten (sonst meldet sich zusätzlich der Hinweis dazu)."""
    d = _daten_ohne_fahrverhalten(**kw)
    d["cover"] = {**d["cover"], "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"}
    return d

KONTAKT = "binary_sensor.buero_fenster"

# --- reine Logik ---------------------------------------------------------------------------


def test_verwendungen_nennen_zentrale_und_rollladen_mit_art():
    v = verwendungen(
        {"lux_entity": "sensor.lux"},
        [("Büro OG", {"cover": {"entity_id": "cover.b"}, "kontakte": [{"name": "Fenster", "entity_id": "binary_sensor.f"}]}),
         ("Küche", {"cover": {"entity_id": "cover.k"}, "sperr_entity": "sensor.lux"})],
    )
    assert v["sensor.lux"] == ["Zentrale: Lux-Sensor", "Küche: Sperr-Entität"]
    assert v["binary_sensor.f"] == ["Büro OG: Kontakt „Fenster“"]
    assert v["cover.b"] == ["Büro OG: Rollladen"]


def test_probleme_fehlt_deaktiviert_und_yaml_ohne_register():
    benutzt = ["a.weg", "a.aus", "a.da", "a.yaml"]
    assert probleme(benutzt, {"a.aus": True, "a.da": False}, {"a.da", "a.yaml"}) == {"a.weg": FEHLT, "a.aus": DEAKTIVIERT}


# --- Ende-zu-Ende ---------------------------------------------------------------------------------


def _mit_kontakt(entity_id=KONTAKT):
    d = _daten(ende=[])
    d["kontakte"] = [{"id": "fenster", "name": "Fenster", "entity_id": entity_id}]
    return d


async def _warte(hass, freezer, sekunden=10):
    jetzt = dt_util.utcnow() + timedelta(seconds=sekunden)
    freezer.move_to(jetzt)
    async_fire_time_changed(hass, jetzt)
    await hass.async_block_till_done()


def _hinweise(hass):
    return {iid: i for (dom, iid), i in ir.async_get(hass).issues.items() if dom == DOMAIN}


async def test_fehlende_entitaet_erscheint_unter_reparaturen_und_verschwindet_wieder(hass, freezer, start):
    await start(_mit_kontakt())
    await _warte(hass, freezer)
    (hinweis,) = _hinweise(hass).values()
    assert hinweis.translation_key == "entitaet_fehlt" and hinweis.is_fixable
    assert hinweis.translation_placeholders == {"entity": KONTAKT, "orte": "- Büro OG: Kontakt „Fenster“"}
    hass.states.async_set(KONTAKT, "off")
    await _warte(hass, freezer, 31 * 60)  # nächste regelmäßige Prüfung
    assert _hinweise(hass) == {}


async def test_deaktivierte_entitaet_wird_gemeldet(hass, freezer, start):
    register = er.async_get(hass)
    register.async_get_or_create("binary_sensor", "test", "f1", suggested_object_id="buero_fenster",
                                 disabled_by=er.RegistryEntryDisabler.USER)
    await start(_mit_kontakt())
    await _warte(hass, freezer)
    (hinweis,) = _hinweise(hass).values()
    assert hinweis.translation_key == "entitaet_deaktiviert"


async def test_reparatur_traegt_den_ersatz_ueberall_ein(hass, freezer, start):
    eintrag = await start(_mit_kontakt())
    await _warte(hass, freezer)
    (iid, hinweis), = _hinweise(hass).items()
    hass.states.async_set("binary_sensor.neu", "off")
    flow = await async_create_fix_flow(hass, iid, hinweis.data)
    flow.hass = hass
    form = await flow.async_step_init()
    assert form["step_id"] == "ersetzen" and form["description_placeholders"]["entity"] == KONTAKT
    ergebnis = await flow.async_step_ersetzen({"neu": "binary_sensor.neu"})
    assert ergebnis["type"] == "create_entry"
    await hass.async_block_till_done()
    (sub,) = eintrag.subentries.values()
    assert sub.data["kontakte"][0]["entity_id"] == "binary_sensor.neu"
    k = next(iter(eintrag.runtime_data.values()))
    assert any(f"{KONTAKT} → binary_sensor.neu" in p["text"] for p in k.protokoll)
    await _warte(hass, freezer)
    assert _hinweise(hass) == {}


async def test_umbenanntes_cover_wird_nachgezogen_und_bleibt_derselbe_antrieb(hass, freezer, start):
    register = er.async_get(hass)
    register.async_get_or_create("cover", "test", "c1", suggested_object_id="buero")
    eintrag = await start(_daten(ende=[]))
    k = next(iter(eintrag.runtime_data.values()))
    k.letztes_ziel = 42  # am Antrieb gefahren
    await k._speichern()

    register.async_update_entity(COVER, new_entity_id="cover.buero_neu")
    hass.states.async_set("cover.buero_neu", "open", {"current_position": 100, "supported_features": 15})
    await hass.async_block_till_done()

    (sub,) = eintrag.subentries.values()
    assert sub.data["cover"]["entity_id"] == "cover.buero_neu"
    k = next(iter(eintrag.runtime_data.values()))
    assert k.rollladen.cover.entity_id == "cover.buero_neu"
    assert k.letztes_ziel == 42  # nicht als anderer Antrieb verworfen
    assert any("Entität umbenannt: cover.buero → cover.buero_neu" in p["text"] for p in k.protokoll)


# --- Plausibilitätshinweise -------------------------------------------------------------------


def _plausibel(hass):
    return {iid: i for iid, i in _hinweise(hass).items() if i.translation_key == "plausibel"}


async def test_plausibilitaet_unter_reparaturen_mit_ausblenden(hass, freezer, start):
    eintrag = await start(_daten(ende=[]))
    await _warte(hass, freezer)
    assert _plausibel(hass) == {}
    k = next(iter(eintrag.runtime_data.values()))
    await k.async_setze_testbetrieb(True)  # sofort nachgezogen, ohne auf die nächste Prüfung zu warten
    await hass.async_block_till_done()
    (iid, hinweis), = _plausibel(hass).items()
    assert hinweis.translation_placeholders["rollladen"] == "Büro OG"
    assert "Probebetrieb ist an" in hinweis.translation_placeholders["text"]

    flow = await async_create_fix_flow(hass, iid, hinweis.data)
    flow.hass = hass
    form = await flow.async_step_init()
    assert form["step_id"] == "ausblenden" and form["description_placeholders"]["rollladen"] == "Büro OG"
    assert (await flow.async_step_ausblenden({}))["type"] == "create_entry"
    await hass.async_block_till_done()
    assert _plausibel(hass) == {}
    zentrale = hass.data[DOMAIN][eintrag.entry_id]
    assert zentrale.ausgeblendet[k.subentry.subentry_id] == {"testbetrieb": hinweis.translation_placeholders["text"]}

    await k.async_setze_testbetrieb(False)
    await hass.async_block_till_done()
    assert _plausibel(hass) == {}


async def test_vorrang_vor_manuell_wird_gemeldet(hass, freezer, start):
    d = _daten(ende=[])
    d["modi"].insert(0, {"id": "schlaf", "typ": "begrenzer", "name": "Schlafen",
                         "einstellungen": {"art": "fest", "fest_position": 0,
                                           "bedingung": {"konditionen": [{"id": "k", "art": "zustand",
                                                                          "entity_id": "input_boolean.schlaf"}]}}})
    await start(d)
    await _warte(hass, freezer)
    (hinweis,) = _plausibel(hass).values()
    assert "„Schlafen“ steht über „Manuell“" in hinweis.translation_placeholders["text"]
