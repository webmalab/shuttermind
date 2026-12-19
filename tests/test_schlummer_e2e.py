# ruff: noqa: F811
"""Schlummermodus im simulierten Home Assistant: Latch setzen, halten, aufheben, Neubewertung, Neustart."""
from datetime import datetime, timedelta

import pytest

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.bezeichner import attribute_intern

from .test_manuell import COVER, TZ, _id, _weiter, beobachte, start  # noqa: F401


def _t(tag, stunde, minute=0, monat=11):
    return datetime(2026, monat, tag, stunde, minute, tzinfo=TZ)


def _daten(ende=None, aufheben=True, sonder=None, ausloeser="20:00", zeit=False, zeit_pause=True):
    schlummer = {
        "id": "schlummer", "typ": "schlummer", "name": "Schlummermodus",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {
            "jahreszeit_modus": "winter",
            "plaene": {"winter": {"zeitpunkte": [{"art": "uhrzeit", "wert": ausloeser}], "position": 0}},
            "aufheben_bei_manuell": aufheben,
            **({"ende": {"art": "uhrzeit", "wert": ende}} if ende else {}),
        },
    }
    manuell = {
        "id": "manuell", "typ": "manuell", "name": "Manuell", "automatik_gesteuert": False,
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {"ende_ereignisse": [], "max_stunden": 12},
    }
    modi = [manuell]
    if sonder:
        von, bis = sonder
        modi.append({
            "id": "sonder", "typ": "sonderzeitraum", "name": "Sonderzeitraum",
            "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
            "einstellungen": {
                "start": {"art": "datum", "wert": "11-01", "versatz_tage": 0},
                "ende": {"art": "datum", "wert": "12-31", "versatz_tage": 0},
                "jaehrlich": True,
                "von": {"art": "uhrzeit", "wert": von}, "bis": {"art": "uhrzeit", "wert": bis}, "position": 100,
            },
        })
    modi.append(schlummer)
    if zeit:  # darunter: Zeit-Modus (zufahren 21:00, aktiv auffahren 07:00)
        modi.append({
            "id": "zeit", "typ": "zeit", "name": "Zeit",
            "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
            "einstellungen": {
                "jahreszeit_modus": "winter",
                "pause_nach_schlummer_latch": zeit_pause,
                "plaene": {"winter": {
                    "aktiv": True,
                    "zufahren": {"zeitpunkt": {"art": "uhrzeit", "wert": "21:00"}, "position": 0},
                    "auffahren": {"aktiv": True, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}, "position": 100},
                }},
            },
        })
    return {
        "name": "Büro OG", "cover": {"entity_id": COVER}, "standardposition": 100,
        "start_wartezeit_s": 0, "mindest_abstand_s": 0, "testbetrieb": False, "modi": modi,
    }


def _latch(hass):
    return hass.states.get(_id(hass, "sensor", "schlummer_latch"))


def _protokoll(hass):
    return attribute_intern(_latch(hass).attributes)["protokoll"]


def _zu(hass, position=0):
    hass.states.async_set(COVER, "closed" if position == 0 else "open", {"current_position": position, "supported_features": 15})


# --- Setzen und Halten ------------------------------------------------------------------------


async def test_ausloeser_setzt_den_latch_und_faehrt_zu(hass, freezer, start):
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    ereignisse = []
    hass.bus.async_listen(f"{DOMAIN}_slumber_latch", lambda e: ereignisse.append(e.data))
    await _weiter(hass, freezer, _t(27, 14))
    assert _latch(hass).state == "clear" and schliessen == []  # tagsüber nichts

    await _weiter(hass, freezer, _t(27, 20, 1))
    assert len(schliessen) == 1
    assert _latch(hass).state == "set"
    assert _protokoll(hass)[0]["ereignis"] == "gesetzt"
    assert ereignisse and ereignisse[0]["state"] == "set"
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["schlummer_latch"] == "gesetzt"


async def test_latch_haelt_ueber_nacht_und_tag(hass, freezer, start):
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    for zeit in (_t(28, 3), _t(28, 9), _t(28, 14), _t(28, 19)):
        await _weiter(hass, freezer, zeit)
    assert _latch(hass).state == "set"
    assert oeffnen == [] and len(schliessen) == 1  # fährt nie von selbst auf


async def test_ausloeser_gilt_nicht_rueckwirkend_am_nachmittag(hass, freezer, start):
    """Frühe Auslöser (z. B. 04:00) setzen nach einem Neustart am Nachmittag keinen Latch mehr."""
    schliessen = None
    await start(_daten(ausloeser="04:00"))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 14))
    assert _latch(hass).state == "clear" and schliessen == []


# --- Aufheben auf allen Wegen -----------------------------------------------------------------


async def test_handbedienung_hebt_latch_auf_ohne_pause_und_verbraucht_den_ausloeser(hass, freezer, start):
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(27, 20, 5))
    assert _latch(hass).state == "set"

    _zu(hass, 40)  # jemand fährt von Hand auf 40 %
    await _weiter(hass, freezer, _t(27, 20, 30))
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["ereignis"] == "aufgehoben"
    assert _protokoll(hass)[0]["grund"] == "Handbedienung (extern)"
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"  # keine Pause
    assert len(oeffnen) == 1  # der nächste Modus (hier: Standardposition) entscheidet sofort

    # derselbe Auslöser setzt den Latch in dieser Nacht nicht erneut
    _zu(hass, 100)
    await _weiter(hass, freezer, _t(27, 23))
    assert _latch(hass).state == "clear" and len(schliessen) == 1
    # am nächsten Abend gilt der nächste Auslöser wieder
    await _weiter(hass, freezer, _t(28, 20, 1))
    assert _latch(hass).state == "set" and len(schliessen) == 2


async def test_raum_cover_bedienung_hebt_latch_auf(hass, freezer, start):
    await start(_daten())
    beobachte(hass, "close_cover")
    beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(27, 20, 5))
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "open_cover", {"entity_id": raum}, blocking=True)
    await hass.async_block_till_done()
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["grund"] == "Handbedienung (raum_cover)"
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


# --- Nur ein Öffnen hebt den Latch auf --------------------------------------------------------


async def _latch_am_abend(hass, freezer, start, daten=None, position=0):
    await start(daten or _daten(zeit=True))
    oeffnen = beobachte(hass, "open_cover")
    beobachte(hass, "close_cover")
    beobachte(hass, "stop_cover")
    beobachte(hass, "set_cover_position")
    if (daten or {}).get("cover", {}).get("invertiert"):
        _zu(hass, 0)  # morgens aufgefahren: bei „invertiert“ heißt 0 offen, sonst gäbe es abends nichts zu fahren
    # Erst die Fahrtkontrolle vom Start ablaufen lassen, wie in echt: In einem einzigen Sprung bis zum Abend
    # wäre die Reihenfolge gleichzeitig fälliger Zeitgeber zufällig
    for minute in (5, 10, 15, 20):
        await _weiter(hass, freezer, _t(27, 14, minute))
    oeffnen.clear()
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass, position)
    # Wiederholungen des Schlummermodus-Befehls abwarten: sonst gälte eine Bewegung noch als eigene Fahrt
    for minute in (5, 10, 15, 20):
        await _weiter(hass, freezer, _t(27, 20, minute))
    assert _latch(hass).state == "set"
    return oeffnen


async def _latch_haelt(hass, freezer, oeffnen):
    await _weiter(hass, freezer, _t(27, 20, 30))
    assert _latch(hass).state == "set"
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"  # auch keine Pause
    assert oeffnen == []


@pytest.mark.parametrize(
    ("dienst", "daten"), [("close_cover", {}), ("stop_cover", {}), ("set_cover_position", {"position": 0})]
)
async def test_zu_und_stopp_am_raum_cover_lassen_den_latch(hass, freezer, start, dienst, daten):
    oeffnen = await _latch_am_abend(hass, freezer, start)
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", dienst, {"entity_id": raum, **daten}, blocking=True)
    await _latch_haelt(hass, freezer, oeffnen)


async def test_ein_stueck_oeffnen_am_raum_cover_hebt_den_latch_auf(hass, freezer, start):
    await _latch_am_abend(hass, freezer, start)
    raum = _id(hass, "cover", "raum_cover")
    await hass.services.async_call("cover", "set_cover_position", {"entity_id": raum, "position": 30}, blocking=True)
    await hass.async_block_till_done()
    assert _latch(hass).state == "clear"


@pytest.mark.parametrize(("zustand", "position"), [("open", 20), ("closing", 80), ("closed", 0)])
async def test_zufahren_am_antrieb_laesst_den_latch(hass, freezer, start, zustand, position):
    oeffnen = await _latch_am_abend(hass, freezer, start, position=80)  # der Antrieb meldet noch 80 %
    oeffnen.clear()  # Wiederholungen des Schlummermodus-Befehls zählen hier nicht
    hass.states.async_set(COVER, zustand, {"current_position": position, "supported_features": 15})
    await _latch_haelt(hass, freezer, oeffnen)


async def test_invertierter_antrieb_zufahren_laesst_den_latch(hass, freezer, start):
    daten = _daten(zeit=True)
    daten["cover"]["invertiert"] = True  # gemeldete 100 = zu
    oeffnen = await _latch_am_abend(hass, freezer, start, daten, position=20)
    oeffnen.clear()
    _zu(hass, 90)  # gemeldet steigend = Zufahren
    await _latch_haelt(hass, freezer, oeffnen)
    _zu(hass, 10)  # gemeldet fallend = Öffnen
    await _weiter(hass, freezer, _t(27, 20, 40))
    assert _latch(hass).state == "clear"


@pytest.mark.parametrize("manuell_an", [True, False])  # auch bei ausgeschaltetem Modus „Manuell“
@pytest.mark.parametrize(("taste", "latch"), [("zu", "set"), ("auf", "clear")])
async def test_wandschalter_nur_auf_hebt_den_latch_auf(hass, freezer, start, taste, latch, manuell_an):
    daten = _daten(zeit=True)
    manuell = next(m for m in daten["modi"] if m["id"] == "manuell")
    manuell["einstellungen"]["wandschalter"] = [
        {"id": "w1", "name": "Tür", "auf_entity": "binary_sensor.auf", "zu_entity": "binary_sensor.zu"}
    ]
    hass.states.async_set("binary_sensor.auf", "off")
    hass.states.async_set("binary_sensor.zu", "off")
    await _latch_am_abend(hass, freezer, start, daten)
    if not manuell_an:
        schalter = _id(hass, "switch", "modus_manuell")
        await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    hass.states.async_set(f"binary_sensor.{taste}", "on")
    await _weiter(hass, freezer, _t(27, 20, 30))
    assert _latch(hass).state == latch
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


def _mit_taster():
    daten = _daten(zeit=True)
    manuell = next(m for m in daten["modi"] if m["id"] == "manuell")
    manuell["einstellungen"]["wandschalter"] = [
        {"id": "w1", "name": "Tür", "auf_entity": "binary_sensor.auf", "zu_entity": "binary_sensor.zu"}
    ]
    return daten, ("binary_sensor.auf", "binary_sensor.zu")


async def _tippe(hass, taste):
    hass.states.async_set(f"binary_sensor.{taste}", "on")
    await hass.async_block_till_done()
    hass.states.async_set(f"binary_sensor.{taste}", "off")
    await hass.async_block_till_done()


async def test_taster_zu_bei_latch_faehrt_nicht(hass, freezer, start):
    daten, entitaeten = _mit_taster()
    for e in entitaeten:
        hass.states.async_set(e, "off")
    oeffnen = await _latch_am_abend(hass, freezer, start, daten)
    schliessen = beobachte(hass, "close_cover")
    await _tippe(hass, "zu")
    await _latch_haelt(hass, freezer, oeffnen)
    assert schliessen == []


async def test_taster_auf_hebt_latch_auf_und_die_automatik_faehrt(hass, freezer, start):
    daten, entitaeten = _mit_taster()
    for e in entitaeten:
        hass.states.async_set(e, "off")
    oeffnen = await _latch_am_abend(hass, freezer, start, daten)
    await _tippe(hass, "auf")
    await _weiter(hass, freezer, _t(27, 20, 21))
    assert _latch(hass).state == "clear"
    assert len(oeffnen) >= 1  # die Standardposition (100 %) übernimmt
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


async def test_taster_kurz_nach_dem_aufheben_faehrt_ohne_pause(hass, freezer, start):
    daten, entitaeten = _mit_taster()
    for e in entitaeten:
        hass.states.async_set(e, "off")
    await _latch_am_abend(hass, freezer, start, daten)
    schliessen = beobachte(hass, "close_cover")
    await _tippe(hass, "auf")
    freezer.tick(30)
    await _tippe(hass, "zu")
    assert len(schliessen) == 1
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    freezer.tick(40)  # 60 Sekunden sind vorbei
    await _tippe(hass, "zu")
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"


async def test_ohne_aufheben_bei_manuell_startet_die_normale_pause(hass, freezer, start):
    await start(_daten(aufheben=False))
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(27, 20, 5))
    _zu(hass, 40)
    await _weiter(hass, freezer, _t(27, 20, 30))
    assert _latch(hass).state == "set"  # Latch bleibt
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"
    assert oeffnen == []  # Pause hält die Automatik zurück


async def test_schalter_aus_hebt_auf_und_ein_setzt_in_der_nacht_neu(hass, freezer, start):
    await start(_daten())
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    schalter = _id(hass, "switch", "modus_schlummer")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 21))
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["grund"] == "Schlummermodus-Schalter aus"
    _zu(hass, 100)
    await hass.services.async_call("switch", "turn_on", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 21, 10))
    assert _latch(hass).state == "set"  # Auslöser gilt noch (Nacht): Schlummermodus schließt wieder
    assert len(schliessen) == 2


async def test_reset_hebt_latch_auf_und_wird_protokolliert(hass, freezer, start):
    await start(_daten())
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(28, 12, 30))  # tagsüber: Auslöser nicht mehr gültig
    assert _latch(hass).state == "set"
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    await _weiter(hass, freezer, _t(28, 12, 35))
    assert _latch(hass).state == "clear"
    assert any(p["grund"] == "Reset" and p["ereignis"] == "aufgehoben" for p in _protokoll(hass))
    assert len(oeffnen) == 1  # Standardposition übernimmt


async def test_knopf_hebt_latch_auf(hass, freezer, start):
    await start(_daten())
    beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, "button", "latch_aufheben")}, blocking=True
    )
    await _weiter(hass, freezer, _t(27, 22))
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["grund"] == "Knopf"


async def test_automatisches_ende_hebt_auf_und_setzt_nicht_neu(hass, freezer, start):
    await start(_daten(ende="08:00"))
    schliessen = beobachte(hass, "close_cover")
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(28, 3))
    assert _latch(hass).state == "set"
    await _weiter(hass, freezer, _t(28, 8, 1))
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["grund"] == "Automatisches Ende"
    assert len(oeffnen) == 1
    _zu(hass, 100)
    await _weiter(hass, freezer, _t(28, 10))  # Auslöser von gestern ist verbraucht
    assert _latch(hass).state == "clear" and len(schliessen) == 1


# --- Neustart ------------------------------------------------------------------------------------


async def test_latch_ueberlebt_neustart_auch_am_tag(hass, freezer, start):
    eintrag = await start(_daten())
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(28, 14))  # Tag, Auslöser längst verfallen
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _t(28, 14, 5))
    assert _latch(hass).state == "set"  # kein Neustart-Aufheben: der Rollladen bleibt zu
    assert oeffnen == []
    assert _protokoll(hass)[0]["ereignis"] == "gesetzt"  # Protokoll ist erhalten


# --- Überdeckt durch höheren Modus: Neubewertung ----------------------------------------------


async def test_ueberdeckter_ausloeser_setzt_den_latch_erst_wenn_der_schlummermodus_gewinnt(hass, freezer, start):
    """Weihnachten: Sonderzeitraum hält bis 00:00 offen, danach schließt der Schlummermodus."""
    await start(_daten(sonder=("16:00", "00:00")))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert _latch(hass).state == "clear" and schliessen == []  # Auslöser kam, aber überdeckt
    await _weiter(hass, freezer, _t(28, 0, 1))
    assert len(schliessen) == 1
    assert _latch(hass).state == "set"


async def test_hoeherer_modus_hebt_den_latch_auf_und_der_schlummermodus_kommt_danach_zurueck(hass, freezer, start):
    """Das Weihnachts-Beispiel: Latch gesetzt, dann übernimmt der höhere Sonderzeitraum - der Latch wird aufgehoben
    (Karte zeigt kein „bleibt zu“ mehr); endet der Sonderzeitraum in der Nacht, setzt der Schlummermodus ihn neu."""
    await start(_daten(sonder=("21:00", "03:00")))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    assert _latch(hass).state == "set"
    await _weiter(hass, freezer, _t(27, 21, 1))  # Sonderzeitraum übernimmt
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["grund"] == "Überdeckt von Sonderzeitraum"
    _zu(hass, 100)
    await _weiter(hass, freezer, _t(28, 3, 1))  # Sonderzeitraum endet in der Nacht: der Auslöser gilt noch
    assert _latch(hass).state == "set" and len(schliessen) == 2


async def test_latch_wird_bei_wiederkehr_in_der_nacht_behalten(hass, freezer, start):
    await start(_daten(sonder=("21:00", "03:00")))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    assert _latch(hass).state == "set" and len(schliessen) == 1
    await _weiter(hass, freezer, _t(27, 22))  # Sonderzeitraum hält offen
    _zu(hass, 100)
    await _weiter(hass, freezer, _t(28, 3, 1))  # Sonderzeitraum endet, noch Nacht: Latch gilt weiter
    assert _latch(hass).state == "set"
    assert len(schliessen) == 2


async def test_latch_wird_bei_wiederkehr_am_tag_neu_bewertet_und_verworfen(hass, freezer, start):
    await start(_daten(sonder=("21:00", "14:00")))
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    assert _latch(hass).state == "set"
    await _weiter(hass, freezer, _t(27, 22))
    _zu(hass, 100)
    await _weiter(hass, freezer, _t(28, 14, 1))  # Sonderzeitraum endet am Tag
    assert _latch(hass).state == "clear"
    assert _protokoll(hass)[0]["grund"] == "Überdeckt von Sonderzeitraum"  # der Latch fiel schon beim Übernehmen weg
    assert len(schliessen) == 1  # kein Zufahren am Tag



# --- „Nächste Änderung“ darf nicht von überdeckten Modi kommen --------------------------------


def _naechste(hass):
    return hass.states.get(_id(hass, "sensor", "naechste_aenderung"))


async def test_naechste_aenderung_ignoriert_modi_unter_einem_gesetzten_latch(hass, freezer, start):
    """Latch gesetzt: der Zeit-Modus darunter (21:00 / 07:00) kann nichts ändern – keine „nächste Änderung“."""
    beobachte(hass, "close_cover")
    await start(_daten(zeit=True))
    await _weiter(hass, freezer, _t(27, 14))
    assert attribute_intern(_naechste(hass).attributes)["was"].startswith("Schlummermodus zufahren")  # Auslöser 20:00 steht an
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert _latch(hass).state == "set"
    assert _naechste(hass).state == "unknown"
    assert attribute_intern(_naechste(hass).attributes)["was"] is None


async def test_naechste_aenderung_kommt_wieder_wenn_der_latch_aufgehoben_ist(hass, freezer, start):
    beobachte(hass, "close_cover")
    beobachte(hass, "open_cover")
    beobachte(hass, "set_cover_position")
    await start(_daten(zeit=True))
    await _weiter(hass, freezer, _t(27, 20, 1))
    assert _naechste(hass).state == "unknown"
    schalter = _id(hass, "switch", "modus_schlummer")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _weiter(hass, freezer, _t(27, 20, 30))
    assert _latch(hass).state == "clear"
    assert attribute_intern(_naechste(hass).attributes)["was"].startswith("Zufahren")  # jetzt zählt der Zeit-Modus: 21:00
    assert "(Zeit)" in attribute_intern(_naechste(hass).attributes)["was"]



# --- Zeit-Modus pausiert nach einer Latch-Aufhebung von Hand --------------------------------------


async def _morgens_latch_und_handbedienung(hass, freezer, start, zeit_pause):
    """Schlummermodus schließt um 04:00 (Latch); um 06:00 öffnet jemand von Hand. Zeit (zu seit 21:00) steht darunter."""
    await start(_daten(ausloeser="04:00", zeit=True, zeit_pause=zeit_pause))
    schliessen = beobachte(hass, "close_cover")
    oeffnen = beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 21, 1))  # Zeit schließt
    _zu(hass)
    await _weiter(hass, freezer, _t(28, 4, 1))  # Schlummermodus: Latch
    assert _latch(hass).state == "set"
    zu_vorher = len(schliessen)
    await _weiter(hass, freezer, _t(28, 6, 0))
    _zu(hass, 80)  # von Hand geöffnet
    await _weiter(hass, freezer, _t(28, 6, 5))
    return schliessen, oeffnen, zu_vorher


async def test_zeit_modus_pausiert_nach_latch_aufhebung_bis_zu_seinem_naechsten_zeitpunkt(hass, freezer, start):
    schliessen, _oeffnen, zu_vorher = await _morgens_latch_und_handbedienung(hass, freezer, start, zeit_pause=True)
    assert _latch(hass).state == "clear"
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"  # keine manuelle Pause
    await _weiter(hass, freezer, _t(28, 6, 30))
    assert len(schliessen) == zu_vorher, "Zeit-Modus hätte nicht wieder zufahren dürfen"
    assert "Wieder aktiv nach Schlummermodus" in attribute_intern(_naechste(hass).attributes)["was"]
    assert _naechste(hass).state != "unknown"
    # um 07:00 ist der Zeit-Modus wieder dabei: Auffahren
    _zu(hass, 80)
    await _weiter(hass, freezer, _t(28, 7, 5))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "zeit"
    assert len(schliessen) == zu_vorher


async def test_ohne_die_option_fuehrt_der_zeit_modus_nach_der_aufhebung_wieder_zu(hass, freezer, start):
    schliessen, _oeffnen, zu_vorher = await _morgens_latch_und_handbedienung(hass, freezer, start, zeit_pause=False)
    assert _latch(hass).state == "clear"
    assert len(schliessen) == zu_vorher + 1  # wie bisher: Zeit (zu-Phase) schließt sofort wieder


async def test_zeit_pause_wird_durch_schalter_aus_und_reset_beendet(hass, freezer, start):
    schliessen, _oeffnen, zu_vorher = await _morgens_latch_und_handbedienung(hass, freezer, start, zeit_pause=True)
    assert len(schliessen) == zu_vorher
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "reset")}, blocking=True)
    await _weiter(hass, freezer, _t(28, 6, 10))
    assert len(schliessen) == zu_vorher + 1  # Reset vergisst die Pause: Zeit (zu-Phase) gilt wieder


async def test_zeit_pause_ueberlebt_neustart(hass, freezer, start):
    schliessen, _oeffnen, zu_vorher = await _morgens_latch_und_handbedienung(hass, freezer, start, zeit_pause=True)
    eintrag = hass.config_entries.async_entries(DOMAIN)[0]
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _t(28, 6, 30))
    assert len(schliessen) == zu_vorher


async def test_pause_mit_helligkeit_endet_erst_wenn_es_wirklich_hell_wird(hass, freezer, start):
    lux = "sensor.lux"
    hass.states.async_set(lux, "1")
    daten = _daten(ausloeser="04:00", zeit=True)
    zeit = next(m for m in daten["modi"] if m["id"] == "zeit")["einstellungen"]
    zeit["lux_entity"] = lux
    zeit["plaene"]["winter"]["auffahren"]["zeitpunkt"] = {"art": "helligkeit", "wert": "40"}
    await start(daten)
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(27, 21, 1))
    _zu(hass)
    await _weiter(hass, freezer, _t(28, 4, 1))
    await _weiter(hass, freezer, _t(28, 6, 0))
    _zu(hass, 80)  # von Hand geoeffnet
    await _weiter(hass, freezer, _t(28, 6, 5))
    zu_vorher = len(schliessen)
    assert "Auffahren" in attribute_intern(_naechste(hass).attributes)["was"]
    # trueber Vormittag, durchgehend beobachtet: nie hell genug
    zeitpunkt = _t(28, 6, 10)
    while zeitpunkt <= _t(28, 12, 30):
        await _weiter(hass, freezer, zeitpunkt)
        zeitpunkt += timedelta(minutes=10)
    assert len(schliessen) == zu_vorher, "ohne Auslöser darf die Pause nicht enden"


async def _truebe_pause(hass, freezer, start, tag, monat, frei=None):
    """Schlummermodus um 04:00, um 06:00 von Hand geoeffnet; Zeit faehrt nach Helligkeit auf, es bleibt dunkel."""
    lux = "sensor.lux"
    hass.states.async_set(lux, "1")
    daten = _daten(ausloeser="04:00", zeit=True)
    zeit = next(m for m in daten["modi"] if m["id"] == "zeit")["einstellungen"]
    zeit["lux_entity"] = lux
    auf = zeit["plaene"]["winter"]["auffahren"]
    auf["zeitpunkt"] = {"art": "helligkeit", "wert": "40"}
    if frei:
        auf["frei"] = frei
    eintrag = await start(daten)
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, _t(tag - 1, 21, 1, monat))
    _zu(hass)
    await _weiter(hass, freezer, _t(tag, 4, 1, monat))
    await _weiter(hass, freezer, _t(tag, 6, 0, monat))
    _zu(hass, 80)
    await _weiter(hass, freezer, _t(tag, 6, 5, monat))
    return eintrag, schliessen, len(schliessen)


async def _bis(hass, freezer, von, bis):
    while von <= bis:
        await _weiter(hass, freezer, von)
        von += timedelta(minutes=10)


async def test_helligkeits_pause_haelt_auch_wenn_danach_eine_feste_uhrzeit_kommt(hass, freezer, start):
    # Freitag nach Helligkeit, am Wochenende erst spaeter um 09:00
    frei = {"art": "spaeter", "zeitpunkt": {"art": "uhrzeit", "wert": "09:00"}}
    _eintrag, schliessen, vorher = await _truebe_pause(hass, freezer, start, 4, 12, frei)
    await _bis(hass, freezer, _t(4, 6, 10, 12), _t(4, 12, 30, 12))
    assert len(schliessen) == vorher


@pytest.mark.parametrize("lux", ["0", "1"])  # der Sensor geht nachts auf genau 0 Lux
async def test_helligkeits_pause_endet_am_abend_auch_wenn_es_nie_hell_wurde(hass, freezer, start, lux):
    """Trüber Tag: Auffahren nach Helligkeit kam nie, die Richtung bleibt „zu“. Um 21:00 gilt das Zufahren neu."""
    eintrag, schliessen, vorher = await _truebe_pause(hass, freezer, start, 28, 11)
    hass.states.async_set("sensor.lux", lux)
    await _bis(hass, freezer, _t(28, 6, 10), _t(28, 20, 50))
    assert len(schliessen) == vorher, "tagsüber darf die Pause nicht enden"
    koordinator = next(iter(eintrag.runtime_data.values()))
    assert "zeit" in koordinator.zeit_pause_bis
    await _bis(hass, freezer, _t(28, 21, 0), _t(28, 21, 30))
    assert len(schliessen) > vorher, "um 21:00 muss der Rollladen wieder zufahren"  # der Test-Rollladen fährt nicht, daher Wiederholungen
    assert "zeit" not in koordinator.zeit_pause_bis
    assert "zeit" not in koordinator.zeit_pause_hell


async def test_helligkeits_pause_ueberlebt_neustart_ueber_den_mittag(hass, freezer, start):
    eintrag, schliessen, vorher = await _truebe_pause(hass, freezer, start, 28, 11)
    await _bis(hass, freezer, _t(28, 6, 10), _t(28, 11, 50))
    freezer.move_to(_t(28, 12, 8))  # ueber das Fensterende hinweg neu geladen
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await _weiter(hass, freezer, _t(28, 12, 10))
    assert len(schliessen) == vorher
    koordinator = next(iter(hass.config_entries.async_entries(DOMAIN)[0].runtime_data.values()))
    assert "zeit" in koordinator.zeit_pause_bis


# --- Manuelle Pause ändert nichts am Latch, eine endende Grenze/Sperre bewertet ihn neu ---------------

KATZE = "binary_sensor.katze"


def _mit_begrenzer(einstellungen, oben=False):
    daten = _daten()
    begrenzer = {
        "id": "begr", "typ": "begrenzer", "name": "Grenze/Sperre",
        "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": {
            **einstellungen,
            "bedingung": {"verknuepfung": "und",
                          "konditionen": [{"id": "k", "entity_id": KATZE, "art": "binaer", "erwartet": "on"}]},
        },
    }
    daten["modi"].insert(1 if oben else len(daten["modi"]), begrenzer)
    return daten


async def _begrenzer_endet(hass, freezer, start, einstellungen, ende, oben=False):
    """Latch um 20:00, die Grenze/Sperre wirkt; zum Zeitpunkt ``ende`` geht er aus. Liefert die Befehle danach."""
    hass.states.async_set(KATZE, "on")
    await start(_mit_begrenzer(einstellungen, oben))
    befehle = []
    listen = [beobachte(hass, d) for d in ("open_cover", "close_cover", "set_cover_position")]
    await _weiter(hass, freezer, _t(27, 20, 1))
    for minute in (5, 10, 15):
        await _weiter(hass, freezer, _t(27, 20, minute))
    assert _latch(hass).state == "set"
    hass.states.async_set(COVER, "open", {"current_position": 30, "supported_features": 15})
    await _weiter(hass, freezer, _t(27, 20, 30))
    _latch_noch = _latch(hass).state
    assert _latch_noch == "set"
    for liste in listen:
        liste.clear()
    freezer.move_to(ende)
    hass.states.async_set(KATZE, "off")
    await _weiter(hass, freezer, ende + timedelta(minutes=1))
    for liste, dienst in zip(listen, ("auf", "zu", "position"), strict=True):
        befehle += [dienst] * len(liste)
    return befehle


@pytest.mark.parametrize("einstellungen", [{"min_position": 30}, {"art": "sperre"}])
async def test_begrenzer_endet_am_tag_latch_wird_verworfen_ohne_kurz_zuzufahren(hass, freezer, start, einstellungen):
    befehle = await _begrenzer_endet(hass, freezer, start, einstellungen, _t(28, 12, 0))
    assert _latch(hass).state == "clear"
    assert befehle == ["auf"]  # direkt die Standardposition, nicht erst noch zu


async def test_begrenzer_endet_in_der_nacht_latch_bleibt_und_faehrt_zu(hass, freezer, start):
    befehle = await _begrenzer_endet(hass, freezer, start, {"min_position": 30}, _t(27, 23, 0))
    assert _latch(hass).state == "set"
    assert befehle == ["zu"]


async def test_fester_begrenzer_endet_in_der_nacht_ohne_zwischenfahrt(hass, freezer, start):
    hass.states.async_set(KATZE, "off")
    await start(_mit_begrenzer({"art": "fest", "fest_position": 30}, oben=True))
    schliessen, oeffnen = beobachte(hass, "close_cover"), beobachte(hass, "open_cover")
    setze = beobachte(hass, "set_cover_position")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    for minute in (5, 10, 15):
        await _weiter(hass, freezer, _t(27, 20, minute))
    assert _latch(hass).state == "set"
    hass.states.async_set(KATZE, "on")  # die Grenze/Sperre übernimmt
    await _weiter(hass, freezer, _t(27, 21, 0))
    assert setze and _latch(hass).state == "set"
    _zu(hass, 30)
    await _weiter(hass, freezer, _t(27, 22, 0))
    for liste in (schliessen, oeffnen, setze):
        liste.clear()
    hass.states.async_set(KATZE, "off")
    await _weiter(hass, freezer, _t(27, 22, 1))
    assert _latch(hass).state == "set"
    assert (len(schliessen), oeffnen, setze) == (1, [], [])  # direkt zu, nicht erst auf


@pytest.mark.parametrize(("hand", "danach", "latch"), [
    (_t(27, 23, 0), _t(28, 8, 0), "gesetzt"),  # Pause endet bei Sonnenaufgang, der Auslöser gilt noch: wieder zu
    (_t(28, 9, 0), _t(28, 21, 30), "frei"),  # Pause bis abends, der Auslöser von gestern ist verfallen
])
async def test_nach_der_manuellen_pause_zaehlt_ob_der_ausloeser_noch_gilt(hass, freezer, start, hand, danach, latch):
    daten = _daten(aufheben=False, ausloeser="20:00")
    next(m for m in daten["modi"] if m["id"] == "manuell")["einstellungen"] = {
        "ende_ereignisse": ["sunriseStart", "sunsetEnd"], "max_stunden": 12,
    }
    await start(daten)
    schliessen = beobachte(hass, "close_cover")
    beobachte(hass, "open_cover")
    await _weiter(hass, freezer, _t(27, 20, 1))
    _zu(hass)
    for minute in (5, 10, 15):
        await _weiter(hass, freezer, _t(27, 20, minute))
    await _weiter(hass, freezer, hand)
    assert _latch(hass).state == "set"
    assert attribute_intern(_latch(hass).attributes)["nach_pause"] is None  # ohne Pause kein Hinweis
    _zu(hass, 60)
    await _weiter(hass, freezer, hand + timedelta(minutes=5))
    ende = hass.states.get(_id(hass, "sensor", "manuell_bis")).state
    assert ende != "unknown"
    hinweis = attribute_intern(_latch(hass).attributes)["nach_pause"]  # was die Karte während der Pause ankündigt
    assert hinweis["position"] == 0
    assert hinweis["faehrt"] is (latch == "gesetzt")
    if latch == "gesetzt":
        assert abs(datetime.fromisoformat(hinweis["um"]) - datetime.fromisoformat(ende)) < timedelta(seconds=1)
    else:
        assert hinweis["um"] is None
    schliessen.clear()
    await _weiter(hass, freezer, danach)
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    if latch == "gesetzt":
        assert _latch(hass).state == "set" and schliessen
    else:
        # um 20:00 desselben Tages kam kein neuer Auslöser mehr durch die Pause: der alte ist verworfen
        assert [e["grund"] for e in _protokoll(hass)].count("Neubewertung: Auslöser nicht mehr gültig") == 1


async def test_zweiter_druck_nach_dem_aufheben_verwirft_die_wartende_automatikfahrt(hass, freezer, start):
    daten, entitaeten = _mit_taster()
    daten["mindest_abstand_s"] = 1800  # die Fahrt der Automatik nach dem Aufheben muss warten
    for e in entitaeten:
        hass.states.async_set(e, "off")
    oeffnen = await _latch_am_abend(hass, freezer, start, daten)
    schliessen = beobachte(hass, "close_cover")
    await _tippe(hass, "auf")  # hebt den Latch auf, die Automatik will auf 100 % und wartet
    await _weiter(hass, freezer, _t(27, 20, 20) + timedelta(seconds=10))
    assert _latch(hass).state == "clear" and oeffnen == []
    await _tippe(hass, "zu")  # doch lieber zu
    assert len(schliessen) == 1
    for minute in (31, 45):  # der Mindestabstand ist ab 20:30 vorbei
        await _weiter(hass, freezer, _t(27, 20, minute))
    assert oeffnen == []  # die wartende Fahrt ist verfallen
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
