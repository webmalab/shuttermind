"""Alarm-Eingänge: Logik, Arbiter (Grenzen der Grenze/Sperre) und Ende-zu-Ende."""
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.alarm import (
    AlarmEingang,
    aktiver_alarm,
    pruefe_alarme,
)
from custom_components.shuttermind.logic.arbiter import (
    AlarmWirkung,
    ArbiterEingang,
    ModusMeldung,
    entscheide,
)
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.verwaltung import pruefe_zentrale

from .test_manuell import BREITE, COVER, LAENGE, TZ, _daten, _id, _weiter, beobachte

# --- Logik -------------------------------------------------------------------------------------


def _a(id, entity="binary_sensor.rauch", **kw):
    return AlarmEingang(id=id, name=id, entity_id=entity, **kw)


def test_oberster_aktiver_alarm_gilt_nach_der_reihenfolge_der_liste():
    zustaende = {"binary_sensor.rauch": "on", "binary_sensor.sturm": "on"}
    alarme = [_a("sturm", "binary_sensor.sturm", position=0), _a("rauch", position=100)]
    assert aktiver_alarm(alarme, "buero", zustaende.get).id == "sturm"
    zustaende["binary_sensor.sturm"] = "off"
    assert aktiver_alarm(alarme, "buero", zustaende.get).id == "rauch"
    zustaende["binary_sensor.rauch"] = "off"
    assert aktiver_alarm(alarme, "buero", zustaende.get) is None


def test_alarm_betrifft_nur_die_gewaehlten_rollaeden_und_ignoriert_nicht_verfuegbare_entitaeten():
    alarme = [_a("nur_kueche", rollladen=["kueche"]), _a("alle", "binary_sensor.alle")]
    zustaende = {"binary_sensor.rauch": "on", "binary_sensor.alle": "unavailable"}
    assert aktiver_alarm(alarme, "kueche", zustaende.get).id == "nur_kueche"
    assert aktiver_alarm(alarme, "buero", zustaende.get) is None  # „alle“ ist nicht verfügbar, „nur_kueche“ betrifft das Büro nicht
    assert aktiver_alarm([_a("x", zustand="Offen")], "buero", {"binary_sensor.rauch": "offen"}.get).id == "x"  # Groß-/Kleinschreibung egal


def test_alarm_wird_gelesen_und_geprueft():
    a = AlarmEingang.aus_dict({"id": "r", "entity_id": "binary_sensor.rauch"})
    assert (a.zustand, a.position, a.rollladen, a.ueberstimmt_min, a.ueberstimmt_max, a.ueberstimmt_fenster) == ("on", 100, [], False, False, True)
    assert AlarmEingang.aus_dict(a.zu_dict()) == a
    assert pruefe_alarme(None) == [] and pruefe_alarme([]) == []
    fehler = pruefe_alarme([{"id": "a", "entity_id": "kaputt", "position": 150}, {"id": "a", "entity_id": "binary_sensor.x"}, {"entity_id": "binary_sensor.y"}, 5])
    text = " | ".join(fehler)
    assert "Entität fehlt oder ist ungültig" in text and "Position muss zwischen 0 und 100" in text
    assert "doppelt" in text and "Kennung fehlt" in text and "ungültige Angaben" in text
    assert pruefe_zentrale({"alarme": [{"id": "a", "entity_id": "kaputt"}]})  # wird auch in der Zentrale geprüft
    assert pruefe_zentrale({"alarme": [{"id": "a", "entity_id": "binary_sensor.x", "position": 0}]}) == []


# --- Arbiter ------------------------------------------------------------------------------------


def _m(modus_id, **kw):
    kw.setdefault("name", modus_id)
    return ModusMeldung(modus_id, **kw)


def _entscheide(alarm, *meldungen, **kw):
    return entscheide(ArbiterEingang(list(meldungen), alarm=alarm, **kw))


def test_alarm_ueberstimmt_modi_aber_nicht_die_grenzen_des_begrenzers_wenn_nicht_gewaehlt():
    zeit, klima = _m("zeit", aktiv=True, position=100), _m("klima", aktiv=True, min_position=20)
    e = _entscheide(AlarmWirkung("Sturm", 0, ueberstimmt_min=False), zeit, klima)
    assert (e.position, e.gewinner, e.gesperrt, e.min_position) == (20, "alarm", True, 20)  # Brett am Boden: nicht tiefer
    assert "begrenzt auf 20 %" in e.grund
    e = _entscheide(AlarmWirkung("Sturm", 0, ueberstimmt_min=True), zeit, klima)
    assert (e.position, e.min_position) == (0, None)


def test_alarm_hoechstposition_des_begrenzers_gilt_oder_wird_ueberstimmt():
    klima = _m("klima", aktiv=True, max_position=60)
    assert _entscheide(AlarmWirkung("Rauch", 100, ueberstimmt_max=False), klima).position == 60
    assert _entscheide(AlarmWirkung("Rauch", 100, ueberstimmt_max=True), klima).position == 100


def test_alarm_ueberstimmt_fenster_automatik_aus_und_zeigt_sich_in_der_diagnose():
    zeit = _m("zeit", aktiv=True, position=50)
    e = _entscheide(AlarmWirkung("Rauch", 100), zeit, fenster_zustand="offen", automatik_an=False)
    assert e.position == 100 and e.zeilen[0]["id"] == "alarm" and e.zeilen[0]["status"] == "gewinner"
    z = {x["id"]: x for x in e.zeilen}
    assert z["zeit"]["status"] in ("stumm", "ueberstimmt")  # Automatik aus: stumm
    e = _entscheide(AlarmWirkung("Rauch", 100), zeit)
    assert {x["id"]: x for x in e.zeilen}["zeit"]["status"] == "ueberstimmt"
    assert "Rauch" in {x["id"]: x for x in e.zeilen}["zeit"]["text"]


def test_alarm_ueberstimmt_die_fenster_einstellung_oder_nicht():
    from custom_components.shuttermind.logic.modell import FensterAktion

    zeit = _m("zeit", aktiv=True, position=100)
    offen = {"fenster_zustand": "offen"}
    # Einbruch: alles zu, auch wenn ein Fenster geöffnet wird (Fenster steht auf „Feste Position 100 %“)
    e = _entscheide(AlarmWirkung("Einbruch", 0, ueberstimmt_fenster=True), zeit, fenster_aktion=FensterAktion("position", 100), **offen)
    assert e.position == 0 and "Fenster" not in e.grund
    # Fenster-Einstellung gilt auch beim Alarm: bleibt auf der festen Fensterposition
    e = _entscheide(AlarmWirkung("Sturm", 0, ueberstimmt_fenster=False), zeit, fenster_aktion=FensterAktion("position", 100), **offen)
    assert e.position == 100 and "feste Position 100 %" in e.grund and e.gewinner == "alarm"
    # Mindestposition bei offenem Fenster begrenzt den Alarm „zu“
    e = _entscheide(AlarmWirkung("Sturm", 0, ueberstimmt_fenster=False), zeit, fenster_aktion=FensterAktion("min_position", 40), **offen)
    assert e.position == 40 and e.min_position == 40
    # geschlossenes Fenster: keine Wirkung; ohne Fenster-Einstellung auch nicht
    e = _entscheide(AlarmWirkung("Sturm", 0, ueberstimmt_fenster=False), zeit, fenster_aktion=None)
    assert e.position == 0
    # Mindestposition des Fensters und Untergrenze der Grenze/Sperre: die höhere gilt
    klima = _m("klima", aktiv=True, min_position=60)
    e = _entscheide(AlarmWirkung("Sturm", 0, ueberstimmt_min=False, ueberstimmt_fenster=False), klima, fenster_aktion=FensterAktion("min_position", 40), **offen)
    assert e.position == 60


# --- Ende zu Ende -------------------------------------------------------------------------------

JETZT = datetime(2026, 11, 27, 21, 0, tzinfo=TZ)  # abends: der Zeit-Modus will zu (0 %)


async def _start(hass, freezer, alarme, daten_zusatz=None):
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = BREITE, LAENGE
    freezer.move_to(JETZT)
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    for a in alarme:
        hass.states.async_set(a["entity_id"], "off")
    daten = {**_daten(), **(daten_zusatz or {})}
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0, "alarme": alarme},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


def _meldung(hass, cover_zustand, position):
    hass.states.async_set(COVER, cover_zustand, {"current_position": position, "supported_features": 15})


async def test_alarm_faehrt_den_rollladen_auf_seine_position_und_danach_rechnet_die_automatik_neu(hass, freezer):
    oeffnen = beobachte(hass, "open_cover")
    schliessen = beobachte(hass, "close_cover")
    alarme = [{"id": "rauch", "name": "Rauchmelder", "entity_id": "binary_sensor.rauch", "position": 100}]
    eintrag = await _start(hass, freezer, alarme)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert len(schliessen) == 1  # normal: abends zu (Zeit-Modus)
    _meldung(hass, "closed", 0)
    hass.states.async_set("binary_sensor.rauch", "on")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=10))
    assert len(oeffnen) == 1  # Alarm: ganz auf, trotz Zeit-Modus und Mindestabstand
    texte = [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]
    assert any(t.startswith("Alarm „Rauchmelder“ beginnt: Position 100 %") for t in texte)
    a = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    assert a["gewinner"] == "alarm" and a["ziel_position"] == 100 and a["diagnose"][0]["id"] == "alarm"
    # der Alarm hält die Position: weitere Meldungen lösen keine neuen Befehle aus
    _meldung(hass, "open", 100)
    await _weiter(hass, freezer, JETZT + timedelta(minutes=6))
    assert len(oeffnen) == 1
    # Alarm vorbei: die Automatik rechnet neu (abends zu)
    hass.states.async_set("binary_sensor.rauch", "off")
    await _weiter(hass, freezer, JETZT + timedelta(minutes=7))
    assert len(schliessen) == 2
    texte = [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]
    assert any("Alarm ist vorbei" in t for t in texte)
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_mehrere_alarme_oberster_gewinnt_und_position_ist_einstellbar(hass, freezer):
    schliessen = beobachte(hass, "close_cover")
    positionen = beobachte(hass, "set_cover_position")
    alarme = [
        {"id": "sturm", "name": "Sturm", "entity_id": "binary_sensor.sturm", "position": 30},
        {"id": "rauch", "name": "Rauch", "entity_id": "binary_sensor.rauch", "position": 100},
        {"id": "andere", "name": "Andere", "entity_id": "binary_sensor.andere", "position": 0, "rollladen": ["gibts_nicht"]},
    ]
    eintrag = await _start(hass, freezer, alarme)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    _meldung(hass, "closed", 0)
    hass.states.async_set("binary_sensor.rauch", "on")
    hass.states.async_set("binary_sensor.sturm", "on")
    hass.states.async_set("binary_sensor.andere", "on")  # betrifft das Büro nicht
    await _weiter(hass, freezer, JETZT + timedelta(seconds=15))
    assert [p.data["position"] for p in positionen] == [30]  # Sturm steht oben in der Liste
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["grund"].startswith("Alarm „Sturm“")
    assert len(schliessen) == 1  # nur der normale Fahrbefehl vor dem Alarm
    await hass.config_entries.async_unload(eintrag.entry_id)
