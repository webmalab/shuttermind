"""Wetterwarnungen: Stichwörter, NINA mit getrenntem Überschrift-Sensor, Textsensoren."""
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.shuttermind import warnquellen
from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.warnungen import (
    ARTEN,
    stichwort_fuer,
    treffer,
    woerter,
)
from custom_components.shuttermind.logic.wetterschutz import (
    WetterEingaben,
    WetterschutzEinstellungen,
    WetterZustand,
    bewerte,
)
from custom_components.shuttermind.verwaltung import pruefe_zentrale

from .test_manuell import _id, _weiter, beobachte
from .test_wetterschutz import JETZT, _start


def test_stichwoerter_mit_komma_als_wortteil_kurze_nur_als_ganzes_wort():
    assert woerter(" Sturm, Orkan ,, ") == ["sturm", "orkan"] and woerter(None) == []
    assert treffer(["Amtliche WARNUNG vor STURMBÖEN"], "Sturm, Orkan") == "Amtliche WARNUNG vor STURMBÖEN"
    assert treffer(["nichts", "Warnung vor ORKANBÖEN"], "Sturm, Orkan") == "Warnung vor ORKANBÖEN"
    assert treffer(["Warnung vor UV-Strahlung"], "UV") and not treffer(["Warnung vor Unwetter: Gluvwein"], "UV")
    assert treffer(["Warnung vor Hagel"], "") is None and treffer([], "Hagel") is None


def test_vorgaben_passen_zu_amtlichen_ueberschriften_und_sind_aenderbar():
    texte = {
        "sturm": "Amtliche WARNUNG vor ORKANBÖEN", "gewitter": "Amtliche UNWETTERWARNUNG vor SCHWEREM GEWITTER",
        "regen": "Amtliche WARNUNG vor ERGIEBIGEM DAUERREGEN", "frost": "Amtliche WARNUNG vor STRENGEM FROST",
        "glaette": "Amtliche WARNUNG vor MARKANTER GLÄTTE", "schnee": "Amtliche WARNUNG vor SCHNEEVERWEHUNG",
        "hitze": "Amtliche WARNUNG vor HITZE", "uv": "Amtliche WARNUNG vor erhöhter UV-Intensität", "hagel": "Gewitter mit HAGEL",
    }
    assert set(texte) == set(ARTEN)
    for art, text in texte.items():
        assert treffer([text], stichwort_fuer(art, {})), art
    optionen = {"wetter_stichwoerter": {"sturm": "Windböen", "frost": " , "}, "wetter_stichwort": "Graupel"}
    assert [stichwort_fuer(a, optionen) for a in ("sturm", "frost", "hagel")] == ["Windböen", "Frost", "Graupel"]
    assert pruefe_zentrale(optionen) == [] and pruefe_zentrale({"wetter_stichwoerter": ["x"]})


def _nur(art, **kw):
    return WetterschutzEinstellungen.aus_dict({"ausloeser": [{"art": art, "aktiv": True, "freigeben_nach_min": 0, **kw}]})


def test_auch_bei_warnung_loest_aus_und_endet_erst_wenn_beide_ruhe_geben():
    e, z = _nur("sturm", bei_warnung=True), WetterZustand()
    warn = {"sturm": "Warnung vor STURMBÖEN"}
    erg = bewerte(e, z, JETZT, WetterEingaben(boeen=10, warnungen=warn))
    assert erg.aktiv and "STURMBÖEN" in erg.grund
    assert bewerte(e, z, JETZT, WetterEingaben(boeen=60, warnungen={"sturm": ""})).aktiv  # Messwert hält weiter
    assert bewerte(e, z, JETZT, WetterEingaben(boeen=10, warnungen={"sturm": None})).aktiv  # Warnquelle weg: nichts ändern
    assert bewerte(e, z, JETZT, WetterEingaben(boeen=None, warnungen={"sturm": ""})).aktiv  # Messsensor weg: nichts ändern
    assert not bewerte(e, z, JETZT, WetterEingaben(boeen=10, warnungen={"sturm": ""})).aktiv


def test_auch_bei_warnung_ohne_messsensor_und_ohne_haken():
    ohne = frozenset({"sturm"})
    e, z = _nur("sturm", bei_warnung=True), WetterZustand()
    assert bewerte(e, z, JETZT, WetterEingaben(warnungen={"sturm": "Orkan"}, ohne_sensor=ohne)).aktiv
    assert not bewerte(e, z, JETZT, WetterEingaben(warnungen={"sturm": ""}, ohne_sensor=ohne)).aktiv
    assert not bewerte(_nur("sturm"), WetterZustand(), JETZT, WetterEingaben(boeen=10, warnungen={"sturm": "Orkan"})).aktiv
    assert WetterschutzEinstellungen.aus_dict({"ausloeser": [{"art": "hagel", "bei_warnung": True}]}).ausloeser[0].bei_warnung is False


async def test_sturmwarnung_faehrt_wenn_der_haken_gesetzt_ist(hass, freezer):
    oeffnen = beobachte(hass, "close_cover")
    eintrag = await _start(hass, freezer, {"ausloeser": [{"art": "sturm", "aktiv": True, "position": 0, "bei_warnung": True}]})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert oeffnen == []
    hass.states.async_set("binary_sensor.warnung_1", "on", {"headline": "Amtliche WARNUNG vor STURMBÖEN"})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    assert len(oeffnen) == 1
    status = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    assert status["gewinner"] == "wetter" and "STURMBÖEN" in status["grund"]
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_warnsensoren_je_art_an_der_zentrale(hass, freezer):
    eintrag = await _start(hass, freezer, {"ausloeser": []})
    registry = er.async_get(hass)

    def stand(art):
        return hass.states.get(registry.async_get_entity_id("binary_sensor", DOMAIN, f"{eintrag.entry_id}_warnung_{art}"))

    assert stand("frost").state == "off" and attribute_intern(stand("frost").attributes)["friendly_name"] == "Shuttermind Warnung Frost"
    hass.states.async_set("binary_sensor.warnung_1", "on", {"headline": "Amtliche WARNUNG vor STRENGEM FROST"})
    await hass.async_block_till_done()
    assert stand("frost").state == "on" and stand("sturm").state == "off"
    assert attribute_intern(stand("frost").attributes)["meldungen"] == ["Amtliche WARNUNG vor STRENGEM FROST"]
    hass.states.async_set("binary_sensor.warnung_1", "unavailable")
    await hass.async_block_till_done()
    assert stand("frost").state == "unavailable"
    # ohne zentrale Warnsensoren verschwinden sie wieder
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, "wetter_warn_entities": []})
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("binary_sensor", DOMAIN, f"{eintrag.entry_id}_warnung_frost") is None
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_geaendertes_stichwort_und_eigene_warnsensoren_wirken_auf_den_wetterschutz(hass, freezer):
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set("binary_sensor.eigene", "off")
    einst = {"ausloeser": [{"art": "sturm", "aktiv": True, "position": 0, "bei_warnung": True}], "warn_entities": ["binary_sensor.eigene"]}
    eintrag = await _start(hass, freezer, einst)
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, "wetter_stichwoerter": {"sturm": "Windböen"}})
    await hass.async_block_till_done()
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    # der zentrale Warnsensor zählt für diesen Rollladen nicht: er hat eigene
    hass.states.async_set("binary_sensor.warnung_1", "on", {"headline": "Warnung vor WINDBÖEN"})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    assert schliessen == []
    hass.states.async_set("binary_sensor.warnung_1", "off")
    hass.states.async_set("binary_sensor.eigene", "on", {"headline": "Warnung vor WINDBÖEN"})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=40))
    assert len(schliessen) == 1
    # die Sensoren an der Zentrale werten nur die zentralen Warnsensoren aus
    zentral = er.async_get(hass).async_get_entity_id("binary_sensor", DOMAIN, f"{eintrag.entry_id}_warnung_sturm")
    assert hass.states.get(zentral).state == "off"
    await hass.config_entries.async_unload(eintrag.entry_id)


def test_ausgefallene_warnquelle_haelt_den_schutz_auch_ohne_messsensor():
    e, z, ohne = _nur("sturm", bei_warnung=True), WetterZustand(), frozenset({"sturm"})
    assert bewerte(e, z, JETZT, WetterEingaben(warnungen={"sturm": "Orkan"}, ohne_sensor=ohne)).aktiv
    assert bewerte(e, z, JETZT + timedelta(hours=5), WetterEingaben(warnungen={"sturm": None}, ohne_sensor=ohne)).aktiv


@pytest.mark.parametrize("weg", ["zuruecksetzen", "modus_aus"])
async def test_schutz_laesst_sich_bei_ausgefallenem_sensor_von_hand_beenden(hass, freezer, weg):
    einst = {"ausloeser": [{"art": "sturm", "aktiv": True, "position": 0}]}
    eintrag = await _start(hass, freezer, einst)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    hass.states.async_set("sensor.boeen", "80")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    hass.states.async_set("sensor.boeen", "unavailable")
    await _weiter(hass, freezer, JETZT + timedelta(hours=1))
    gewinner = lambda: attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"]
    assert gewinner() == "wetter"
    koordinator = next(iter(eintrag.runtime_data.values()))
    if weg == "zuruecksetzen":
        await koordinator.async_reset()
    else:
        await koordinator.async_setze_modus("wetter", False)
    await _weiter(hass, freezer, JETZT + timedelta(hours=1, seconds=30))
    assert gewinner() != "wetter"
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_eingetragene_nina_ueberschrift_zaehlt_wie_ihr_warnsensor(hass):
    _nina(hass)
    hass.states.async_set(NINA, "off")
    hass.states.async_set(KOPF, "unavailable")  # so meldet NINA ohne Warnung
    assert warnquellen.lies(hass, KOPF) == (False, [])
    assert set(warnquellen.beobachtete(hass, [KOPF])) == {KOPF, NINA}
    hass.states.async_set(NINA, "on")
    hass.states.async_set(KOPF, "Warnung vor STURMBÖEN")
    assert warnquellen.passende(hass, [KOPF], "Sturm") == ["Warnung vor STURMBÖEN"]
    hass.states.async_set("sensor.warntext", "unknown")
    assert warnquellen.lies(hass, "sensor.warntext") == (False, [])
    hass.states.async_set("sensor.warntext", "unavailable")
    assert warnquellen.lies(hass, "sensor.warntext") == (None, [])


def test_panel_zeigt_dieselben_vorgabe_stichwoerter():
    panel = (Path(__file__).parents[1] / "custom_components" / DOMAIN / "frontend" / "panel.js").read_text(encoding="utf-8")
    for art, (name, vorgabe, _) in ARTEN.items():
        assert art == "hagel" or f'["{art}", "{name}", "{vorgabe}"]' in panel, art


async def test_unsicher_ohne_ueberschrift_ist_unbekannt_und_nicht_keine_warnung(hass):
    _nina(hass)
    andere = "binary_sensor.andere"
    hass.states.async_set(andere, "off")
    hass.states.async_set(NINA, "on", {"id": "mow.1"})
    hass.states.async_set(KOPF, "unavailable")
    assert warnquellen.passende(hass, [NINA, andere], "Sturm") is None
    assert warnquellen.passende(hass, [KOPF], "Sturm") is None
    hass.states.async_set(andere, "on", {"headline": "STURMBÖEN"})  # eine andere Quelle weiß es: das gilt
    assert warnquellen.passende(hass, [NINA, andere], "Sturm") == ["STURMBÖEN"]
    hass.states.async_set(andere, "off")
    hass.states.async_set(KOPF, "Warnung vor FROST")
    assert warnquellen.passende(hass, [NINA, andere], "Sturm") == []
    # ein Warnsensor ohne NINA darf ohne Text „an“ sein
    hass.states.async_set("binary_sensor.eigener", "on")
    assert warnquellen.passende(hass, ["binary_sensor.eigener"], "Sturm") == []
    assert warnquellen.zuordnung(hass) == {NINA: {"ueberschrift": KOPF, "deaktiviert": False}}
    er.async_get(hass).async_update_entity(KOPF, disabled_by=er.RegistryEntryDisabler.USER)
    assert warnquellen.zuordnung(hass)[NINA]["deaktiviert"] is True


async def test_hagelschutz_bleibt_wenn_die_ueberschrift_verschwindet(hass, freezer):
    _nina(hass)
    hass.states.async_set(NINA, "off")
    hass.states.async_set("binary_sensor.hagel", "off")
    einst = {"ausloeser": [{"art": "hagel", "aktiv": True, "position": 0, "freigeben_nach_min": 0}],
             "warn_entities": [NINA], "hagel_entity": "binary_sensor.hagel"}
    eintrag = await _start(hass, freezer, einst)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    hass.states.async_set(KOPF, "Gewitter mit HAGEL")
    hass.states.async_set(NINA, "on")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    gewinner = lambda: attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"]
    assert gewinner() == "wetter"
    hass.states.async_set(KOPF, "unavailable")
    await _weiter(hass, freezer, JETZT + timedelta(minutes=5))
    assert gewinner() == "wetter"
    hass.states.async_set(NINA, "off")
    await _weiter(hass, freezer, JETZT + timedelta(minutes=6))
    assert gewinner() != "wetter"
    await hass.config_entries.async_unload(eintrag.entry_id)


NINA = "binary_sensor.warnung_musterstadt_1"
KOPF = "sensor.musterstadt_uberschrift_1"


def _nina(hass):
    registry = er.async_get(hass)
    registry.async_get_or_create("binary_sensor", "nina", "ort-1", suggested_object_id="warnung_musterstadt_1")
    registry.async_get_or_create("sensor", "nina", "ort-1-headline", suggested_object_id="musterstadt_uberschrift_1")


async def test_nina_ohne_attribute_die_ueberschrift_kommt_vom_nachbarsensor(hass, freezer):
    """So liefert NINA heute: der Warnsensor hat nur „id“, der Text steht in der Überschrift."""
    _nina(hass)
    hass.states.async_set(NINA, "off")
    hass.states.async_set(KOPF, "unknown")
    schliessen = beobachte(hass, "close_cover")
    einst = {"ausloeser": [{"art": "hagel", "aktiv": True, "position": 0}], "warn_entities": [NINA]}
    eintrag = await _start(hass, freezer, einst)
    assert warnquellen.beobachtete(hass, [NINA]) == [NINA, KOPF]
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    hass.states.async_set(NINA, "on", {"id": "mow.1"})
    hass.states.async_set(KOPF, "Amtliche WARNUNG vor MARKANTER GLÄTTE")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    assert schliessen == []
    # nur die Überschrift ändert sich: auch darauf wird reagiert
    hass.states.async_set(KOPF, "Amtliche WARNUNG vor SCHWEREM GEWITTER mit HAGEL")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=40))
    assert len(schliessen) == 1
    status = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    assert status["gewinner"] == "wetter" and "mit HAGEL" in status["grund"]
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_textsensor_als_warnsensor(hass, freezer):
    """Auch ein Sensor, dessen Zustand der Warntext ist (oder die Anzahl samt Text-Attributen), geht."""
    hass.states.async_set("sensor.warntext", "")
    schliessen = beobachte(hass, "close_cover")
    einst = {"ausloeser": [{"art": "hagel", "aktiv": True, "position": 0}], "warn_entities": ["sensor.warntext"]}
    eintrag = await _start(hass, freezer, einst)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert warnquellen.lies(hass, "sensor.warntext") == (False, [])
    hass.states.async_set("sensor.anzahl", "0", {"warning_1_headline": "Hagel"})
    assert warnquellen.lies(hass, "sensor.anzahl") == (False, [])
    hass.states.async_set("sensor.anzahl", "1", {"warning_1_headline": "Warnung vor Hagel", "friendly_name": "x"})
    assert warnquellen.lies(hass, "sensor.anzahl") == (True, ["1", "Warnung vor Hagel"])
    hass.states.async_set("sensor.warntext", "Unwetterwarnung: Hagel")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    assert len(schliessen) == 1
    await hass.config_entries.async_unload(eintrag.entry_id)
