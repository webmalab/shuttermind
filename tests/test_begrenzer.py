# ruff: noqa: F811
"""Grenze/Sperre: Mindest-, Höchst- und feste Position (inkl. Schlafmodus-Fall), Bedingung."""
from datetime import datetime

import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.shuttermind.logic.arbiter import Sperre, blockierende_sperren
from custom_components.shuttermind.logic.begrenzer import BegrenzerEinstellungen
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import Rollladen

from .test_manuell import COVER, TZ, _id, _weiter, start  # noqa: F401

KATZE = "binary_sensor.katze_draussen"


def beobachte(hass, dienst):
    """Ohne Manuell-Modus lädt die Cover-Plattform nicht: die Cover-Dienste werden nur gemockt."""
    return async_mock_service(hass, "cover", dienst)


def _t(tag, stunde, minute=0):
    return datetime(2026, 11, tag, stunde, minute, tzinfo=TZ)


# --- reine Logik ---------------------------------------------------------------------------


def test_standard_ist_leer_und_ohne_wirkung():
    e = BegrenzerEinstellungen.aus_dict({})
    assert e.hat_wirkung is False and e.pruefe() == []
    assert e.beschreibung() == ""


def test_rundreise_und_beschreibung_je_art():
    grenzen = BegrenzerEinstellungen.aus_dict({"art": "grenzen", "min_position": 15, "max_position": 60})
    assert grenzen.hat_wirkung is True
    assert grenzen.beschreibung() == "mindestens 15 % offen, höchstens 60 % offen"
    fest = BegrenzerEinstellungen.aus_dict({"art": "fest", "fest_position": 20})
    assert fest.beschreibung() == "fährt auf 20 % und hält sie"
    for e in (grenzen, fest):
        assert BegrenzerEinstellungen.aus_dict(e.zu_dict()).zu_dict() == e.zu_dict()


def test_entweder_fest_oder_grenzen_die_andere_art_wirkt_nicht():
    fest = BegrenzerEinstellungen.aus_dict({"art": "fest", "fest_position": 90, "min_position": 10, "max_position": 50})
    assert (fest.wirk_fest, fest.wirk_min, fest.wirk_max) == (90, None, None)
    grenzen = BegrenzerEinstellungen.aus_dict({"art": "grenzen", "fest_position": 90, "min_position": 10, "max_position": 50})
    assert (grenzen.wirk_fest, grenzen.wirk_min, grenzen.wirk_max) == (None, 10, 50)
    assert BegrenzerEinstellungen.aus_dict({"art": "fest"}).hat_wirkung is False  # ohne Position keine Wirkung


def test_aeltere_einstellungen_ohne_art_bekommen_sie_zugeordnet():
    assert BegrenzerEinstellungen.aus_dict({"fest_position": 20}).art == "fest"
    assert BegrenzerEinstellungen.aus_dict({"min_position": 20}).art == "grenzen"
    assert BegrenzerEinstellungen.aus_dict({}).art == "grenzen"


def test_pruefung_auf_deutsch():
    assert any("Mindestposition muss" in f for f in BegrenzerEinstellungen(min_position=150).pruefe())
    assert any("Höchstposition muss" in f for f in BegrenzerEinstellungen(max_position=-1).pruefe())
    assert any("Feste Position muss" in f for f in BegrenzerEinstellungen(art="fest", fest_position=101).pruefe())
    assert any("Art muss" in f for f in BegrenzerEinstellungen(art="beides").pruefe())
    # die Positionen der nicht gewählten Art werden nicht geprüft (sie wirken nicht)
    assert BegrenzerEinstellungen(art="fest", fest_position=20, min_position=70, max_position=40).pruefe() == []
    assert any("nicht über der Höchstposition" in f for f in BegrenzerEinstellungen(min_position=70, max_position=40).pruefe())
    assert BegrenzerEinstellungen(min_position=30, max_position=30).pruefe() == []  # gleich ist erlaubt
    rollladen = Rollladen.aus_dict({
        "name": "X", "cover": {"entity_id": "cover.x"},
        "modi": [{"id": "b", "typ": "begrenzer", "name": "Grenze/Sperre", "einstellungen": {"min_position": 70, "max_position": 40}}],
    })
    assert any("Grenze/Sperre" in f and "Höchstposition" in f for f in rollladen.pruefe())


# --- Ende-zu-Ende ---------------------------------------------------------------------------------------


def _bedingung(erwartet="on"):
    return {"verknuepfung": "und", "konditionen": [{"id": "katze", "entity_id": KATZE, "art": "binaer", "erwartet": erwartet}]}


def _daten(begrenzer: dict, oberhalb_von_zeit=False):
    zeit = {
        "id": "zeit", "typ": "zeit", "name": "Zeit",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {
            "jahreszeit_modus": "winter",
            "plaene": {"winter": {
                "aktiv": True,
                "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "20:00"}, "position": 0},
                "auffahren": {"aktiv": False, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}},
            }},
        },
    }
    begr = {
        "id": "begr", "typ": "begrenzer", "name": "Grenze/Sperre",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": begrenzer,
    }
    return {
        "name": "Büro OG", "cover": {"entity_id": COVER}, "standardposition": 100,
        "start_wartezeit_s": 0, "mindest_abstand_s": 0, "testbetrieb": False,
        "modi": [begr, zeit] if oberhalb_von_zeit else [zeit, begr],
    }


def _ziele(setze, oeffnen=(), schliessen=()):
    return [a.data["position"] for a in setze] + [100] * len(list(oeffnen)) + [0] * len(list(schliessen))


async def test_feste_position_schlafmodus_haelt_und_schalter_aus_gibt_frei(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    await start(_daten({"fest_position": 20}, oberhalb_von_zeit=True))
    assert [a.data["position"] for a in setze] == [20]  # Schalter ist an: fährt auf 20 %
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "begr"
    hass.states.async_set(COVER, "open", {"current_position": 20, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 22))  # Zeit würde zufahren – der Schlafmodus steht darüber und hält
    assert [a.data["position"] for a in setze] == [20] and schliessen == []
    schalter = _id(hass, "switch", "modus_begr")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 22, 5))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "zeit"
    assert len(schliessen) == 1  # danach entscheidet der Rest (Zeit: zu seit 20:00)


async def test_feste_position_unterhalb_von_zeit_gewinnt_nur_wenn_zeit_nichts_will(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    await start(_daten({"fest_position": 20}))
    assert [a.data["position"] for a in setze] == [20]  # tagsüber hat Zeit keine Meinung: Grenze/Sperre gewinnt
    hass.states.async_set(COVER, "open", {"current_position": 20, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1  # Zeit (höher) gewinnt, die feste Position hält nicht dagegen
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "zeit"


async def test_mindestposition_begrenzt_jeden_modus(hass, freezer, start):
    """Katzenschutz: Zeit will zu (0 %), die Grenze/Sperre lässt nur bis 30 % zufahren – egal wo er steht."""
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    await start(_daten({"min_position": 30}))
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert schliessen == []
    assert [a.data["position"] for a in setze] == [30]


async def test_hoechstposition_begrenzt_die_standardposition(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    oeffnen = beobachte(hass, "open_cover")
    await start(_daten({"max_position": 60}))
    assert [a.data["position"] for a in setze] == [60] and oeffnen == []


async def test_art_fest_ignoriert_grenzen(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    await start(_daten({"art": "fest", "fest_position": 90, "max_position": 50}, oberhalb_von_zeit=True))
    assert [a.data["position"] for a in setze] == [90]  # die Höchstposition wirkt bei „fest“ nicht


async def test_art_grenzen_ignoriert_feste_position(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    oeffnen = beobachte(hass, "open_cover")
    await start(_daten({"art": "grenzen", "fest_position": 20, "max_position": 60}, oberhalb_von_zeit=True))
    assert [a.data["position"] for a in setze] == [60] and oeffnen == []  # nur die Höchstposition begrenzt


async def test_leerer_begrenzer_tut_nichts(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    oeffnen = beobachte(hass, "open_cover")
    await start(_daten({}))
    await _weiter(hass, freezer, _t(27, 15))
    assert setze == [] and oeffnen == []  # Rollladen steht schon auf 100 % (Standardposition)


async def test_bedingung_katze_draussen_wirkt_nur_wenn_erfuellt(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(KATZE, "off")
    await start(_daten({"min_position": 30, "bedingung": _bedingung("on")}))
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1 and setze == []  # Bedingung nicht erfüllt: Zeit schließt ganz

    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set(KATZE, "on")  # Katze draußen: Mindestposition gilt
    await _weiter(hass, freezer, _t(27, 20, 10))
    assert [a.data["position"] for a in setze] == [30]


async def test_ausfall_der_bedingungs_entitaet_hebt_die_begrenzung_auf(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(KATZE, "unavailable")
    await start(_daten({"min_position": 30, "bedingung": _bedingung("on")}))
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1 and setze == []  # Entität ausgefallen = Bedingung nicht erfüllt


async def test_schalter_aus_hebt_begrenzung_auf(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    await start(_daten({"min_position": 30}))
    schalter = _id(hass, "switch", "modus_begr")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1 and not any(a.data["position"] == 30 for a in setze)


# --- Sperre ----------------------------------------------------------------------------------------------


def test_sperre_nach_richtung():
    sperren = [Sperre("a", "Auf", "auf"), Sperre("z", "Zu", "zu", wetter_darf=True)]

    def namen(*args):
        return [s.name for s in blockierende_sperren(sperren, *args)]

    assert namen(100, 0) == ["Auf"] and namen(0, 100) == ["Zu"]
    assert namen(50, 50) == []
    assert namen(0, None) == ["Auf", "Zu"]  # Position unbekannt: jede Sperre gilt
    assert namen(0, 100, True) == [] and namen(100, 0, True) == ["Auf"]  # Wetterschutz nur, wo erlaubt
    e = BegrenzerEinstellungen.aus_dict({"art": "sperre", "sperr_richtung": "auf"})
    assert e.hat_wirkung and e.pruefe() == [] and e.beschreibung() == "sperrt Auffahren"
    assert (e.wirk_fest, e.wirk_min, e.wirk_max) == (None, None, None)
    assert BegrenzerEinstellungen.aus_dict(e.zu_dict()).zu_dict() == e.zu_dict()
    assert BegrenzerEinstellungen(art="sperre", sperr_richtung="quer").pruefe()


def _offen(hass, position):
    hass.states.async_set(COVER, "open" if position else "closed", {"current_position": position, "supported_features": 15})


async def test_sperre_haelt_fahrt_zurueck_und_holt_sie_nach_dem_ende_nach(hass, freezer, start):
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(KATZE, "on")
    await start(_daten({"art": "sperre", "bedingung": _bedingung("on")}))
    await _weiter(hass, freezer, _t(27, 20, 1))
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert schliessen == []
    assert attribute_intern(status.attributes)["sperre_blockiert"] == "Gesperrt durch Grenze/Sperre (keine Fahrt)"
    assert attribute_intern(status.attributes)["fahrplan"] == attribute_intern(status.attributes)["sperre_blockiert"]
    assert attribute_intern(status.attributes)["gewinner"] == "zeit"
    assert [z["status"] for z in attribute_intern(status.attributes)["diagnose"] if z["id"] == "begr"] == ["sperre"]
    hass.states.async_set(KATZE, "off")
    await _weiter(hass, freezer, _t(27, 20, 5))
    assert len(schliessen) == 1
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["sperren"] == []


async def test_sperre_nur_auffahren_laesst_das_zufahren_durch(hass, freezer, start):
    schliessen = beobachte(hass, "close_cover")
    await start(_daten({"art": "sperre", "sperr_richtung": "auf"}))
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["sperre_blockiert"] is None


async def test_sperre_nur_auffahren_verhindert_die_standardposition(hass, freezer, start):
    oeffnen = beobachte(hass, "open_cover")
    _offen(hass, 40)
    await start(_daten({"art": "sperre", "sperr_richtung": "auf"}))
    _offen(hass, 40)
    await _weiter(hass, freezer, _t(27, 15))
    assert oeffnen == []


async def test_sperre_gilt_auch_bei_ausfallendem_sensor_nicht(hass, freezer, start):
    schliessen = beobachte(hass, "close_cover")
    hass.states.async_set(KATZE, "unavailable")
    await start(_daten({"art": "sperre", "bedingung": _bedingung("on")}))
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1


# --- Warnung bei ausgefallenem Sensor ------------------------------------------------------------


def _warnungen(hass):
    return attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["warnungen"]


@pytest.mark.parametrize("einstellungen", [{"min_position": 30}, {"art": "sperre"}])
async def test_ausgefallener_sensor_wird_als_warnung_gemeldet(hass, freezer, start, einstellungen):
    hass.states.async_set(KATZE, "off", {"friendly_name": "Balkon Bewegung"})
    await start(_daten({**einstellungen, "bedingung": _bedingung("on")}))
    await _weiter(hass, freezer, _t(27, 15))
    assert _warnungen(hass) == []  # nicht erfüllt ist kein Ausfall
    hass.states.async_set(KATZE, "unavailable", {"friendly_name": "Balkon Bewegung"})
    await _weiter(hass, freezer, _t(27, 15, 5))
    assert _warnungen(hass) == ["Grenze/Sperre wirkt nicht: „Balkon Bewegung“ ist nicht verfügbar"]
    hass.states.async_set(KATZE, "off")
    await _weiter(hass, freezer, _t(27, 15, 10))
    assert _warnungen(hass) == []


async def test_keine_warnung_wenn_ausfall_als_erfuellt_zaehlt_oder_der_schalter_aus_ist(hass, freezer, start):
    hass.states.async_set(KATZE, "unavailable")
    bedingung = _bedingung("on")
    bedingung["konditionen"][0]["bei_ausfall"] = "erfuellt"
    await start(_daten({"min_position": 30, "bedingung": bedingung}))
    await _weiter(hass, freezer, _t(27, 15))
    assert _warnungen(hass) == []


async def test_keine_warnung_bei_ausgeschaltetem_begrenzer(hass, freezer, start):
    hass.states.async_set(KATZE, "unavailable")
    await start(_daten({"min_position": 30, "bedingung": _bedingung("on")}))
    await _weiter(hass, freezer, _t(27, 15))
    assert len(_warnungen(hass)) == 1
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_begr")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 15, 5))
    assert _warnungen(hass) == []


async def test_begrenzer_der_ausgeschaltet_angelegt_wird_wirkt_erst_nach_dem_einschalten(hass, freezer, start):
    setze = beobachte(hass, "set_cover_position")
    daten = _daten({"fest_position": 20}, oberhalb_von_zeit=True)
    next(m for m in daten["modi"] if m["id"] == "begr")["start_an"] = False
    await start(daten)
    schalter = _id(hass, "switch", "modus_begr")
    assert hass.states.get(schalter).state == "off" and setze == []
    await hass.services.async_call("switch", "turn_on", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 15))
    assert hass.states.get(schalter).state == "on"
    assert [a.data["position"] for a in setze][:1] == [20]


def test_startwert_des_schalters_ist_ohne_angabe_an():
    modus = {"id": "m", "typ": "begrenzer", "name": "M"}
    assert Rollladen.aus_dict({"name": "r", "cover": {"entity_id": "cover.x"}, "modi": [modus]}).modi[0].start_an is True


@pytest.mark.parametrize("immer", [True, False])
async def test_schalter_meldet_ob_er_in_der_karte_immer_sichtbar_ist(hass, freezer, start, immer):
    beobachte(hass, "set_cover_position")
    daten = _daten({"fest_position": 20})
    if immer:
        next(m for m in daten["modi"] if m["id"] == "begr")["karte_immer"] = True
    await start(daten)
    assert attribute_intern(hass.states.get(_id(hass, "switch", "modus_begr")).attributes)["shuttermind_karte_immer"] is immer


@pytest.mark.parametrize(("eingabe", "erwartet"), [("  Arbeitszimmer ", "Arbeitszimmer"), (None, "")])
async def test_status_meldet_den_anzeigenamen_fuer_die_karten(hass, freezer, start, eingabe, erwartet):
    beobachte(hass, "set_cover_position")
    daten = _daten({"fest_position": 20})
    if eingabe:
        daten["anzeigename"] = eingabe
    await start(daten)
    zustand = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(zustand.attributes)["shuttermind_anzeigename"] == erwartet
    assert zustand.name == "Büro OG Status"  # Gerät und Entitäten behalten den Namen


async def test_status_nennt_kurz_wer_bestimmt(hass, freezer, start):
    beobachte(hass, "set_cover_position")
    beobachte(hass, "close_cover")
    await start(_daten({"fest_position": 20}, oberhalb_von_zeit=True))
    kurz = lambda: attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["shuttermind_kurz"]
    name = next(m for m in _daten({})["modi"] if m["id"] == "begr")["name"]
    assert kurz() == name
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_begr")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 15))
    assert kurz() == "Standard"


async def test_gespeicherter_schalter_gilt_nach_dem_neuladen_vor_start_an(hass, freezer, start):
    beobachte(hass, "set_cover_position")
    daten = _daten({"fest_position": 20}, oberhalb_von_zeit=True)
    next(m for m in daten["modi"] if m["id"] == "begr")["start_an"] = False
    eintrag = await start(daten)
    schalter = _id(hass, "switch", "modus_begr")
    await hass.services.async_call("switch", "turn_on", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 15))
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(schalter).state == "on"


async def test_status_meldet_position_und_automatik_aus(hass, freezer, start):
    beobachte(hass, "set_cover_position")
    await start(_daten({"fest_position": 20}))
    hass.states.async_set(COVER, "open", {"current_position": 20, "supported_features": 15})
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 15))
    attribute = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    assert attribute["shuttermind_position"] == 20
    assert attribute["shuttermind_kurz"] == "Automatik aus"


def test_vorrang_nur_mit_mindestposition_und_rundreise():
    e = BegrenzerEinstellungen.aus_dict({"art": "grenzen", "min_position": 38, "min_vorrang": True})
    assert e.wirk_vorrang_min == 38 and BegrenzerEinstellungen.aus_dict(e.zu_dict()).min_vorrang
    assert BegrenzerEinstellungen.aus_dict({"art": "grenzen", "min_position": 38, "min_vorrang": "true"}).wirk_vorrang_min is None
    assert BegrenzerEinstellungen.aus_dict({"art": "fest", "fest_position": 10, "min_vorrang": True}).wirk_vorrang_min is None


async def test_klima_geht_vor_katzenschutz_auch_bei_handbefehlen(hass, freezer, start):
    """Schlafzimmer: Klima „nicht unter 38 %“ mit Vorrang, Katzenschutz „nicht über 25 %“."""
    setze = beobachte(hass, "set_cover_position")
    schliessen = beobachte(hass, "close_cover")
    daten = _daten({"min_position": 38, "min_vorrang": True})
    daten["modi"].append({
        "id": "katze", "typ": "begrenzer", "name": "Katzenschutz",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"art": "grenzen", "max_position": 25},
    })
    await start(daten)
    assert [a.data["position"] for a in setze] == [38]  # Standardposition 100, höchstens 25 – aber mindestens 38
    hass.states.async_set(COVER, "open", {"current_position": 38, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 20, 1))  # Zeit will zu
    assert schliessen == [] and [a.data["position"] for a in setze] == [38]
    koordinator = next(iter(hass.config_entries.async_entries("shuttermind")[0].runtime_data.values()))
    await koordinator._sende_handbefehl("close_cover", None, 0)  # Karte, Raum-Cover oder Gruppe: „Zu“
    assert schliessen == [] and setze[-1].data["position"] == 38


async def test_schlafmodus_ueber_manuell_laesst_handbefehle_gar_nicht_erst_fahren(hass, freezer, start):
    """Schlafzimmer: „Schlafen“ (fest 0 %) steht über „Manuell“ – ein „Auf“ würde sofort wieder zugefahren.
    Darum fährt der Rollladen gar nicht erst; nach dem Ausschalten von „Schlafen“ geht es wieder."""
    from homeassistant.exceptions import ServiceValidationError

    daten = _daten({"art": "fest", "fest_position": 0}, oberhalb_von_zeit=True)
    daten["modi"][0]["name"] = "Schlafen"
    daten["modi"].insert(1, {
        "id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}}, "einstellungen": {},
    })
    await start(daten)
    await _weiter(hass, freezer, _t(27, 14, 1))
    k = next(iter(hass.config_entries.async_entries("shuttermind")[0].runtime_data.values()))
    assert [p["text"] for p in k.protokoll][-1].startswith("close (Schlafen")  # Schlafen: zu
    # erst jetzt: mit „Manuell“ lädt die Cover-Plattform und ersetzt vorher angelegte Attrappen
    setze = async_mock_service(hass, "cover", "set_cover_position")
    oeffnen = async_mock_service(hass, "cover", "open_cover")
    schliessen = async_mock_service(hass, "cover", "close_cover")
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 14, 2))
    pause_vorher = hass.states.get(_id(hass, "sensor", "manuell_bis")).state
    status = hass.states.get(_id(hass, "sensor", "status"))
    assert attribute_intern(status.attributes)["hand_vorrang"] == "Schlafen geht vor – der Rollladen bleibt auf 0 %"  # für die Karte
    with pytest.raises(ServiceValidationError, match="Schlafen geht vor"):
        await k.async_bediene("open_cover", ziel=100)  # Karte oder Raum-Cover
    with pytest.raises(ServiceValidationError):
        await k.async_bediene("set_cover_position", {"position": 40}, ziel=40)
    await _weiter(hass, freezer, _t(27, 14, 3))
    assert oeffnen == [] and setze == [] and schliessen == []  # kein kurzes Auf-und-wieder-Zu
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == pause_vorher  # keine neue Pause

    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_begr")}, blocking=True)
    await _weiter(hass, freezer, _t(27, 14, 5))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["hand_vorrang"] is None
    await k.async_bediene("set_cover_position", {"position": 40}, ziel=40)
    await hass.async_block_till_done()
    assert [a.data["position"] for a in setze][-1] == 40
