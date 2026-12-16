"""Jalousie/Raffstore: Höhe wie beim Rollladen, dazu die Lamellen (0 % = geschlossen, 100 % = offen)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.shuttermind.logic.alarm import AlarmEingang, pruefe_alarme
from custom_components.shuttermind.logic.arbiter import (
    AlarmWirkung,
    ArbiterEingang,
    ModusMeldung,
    entscheide,
)
from custom_components.shuttermind.logic.begrenzer import BegrenzerEinstellungen
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.gruppen import gemischte_gruppen, lies_gruppen
from custom_components.shuttermind.logic.hitzeschutz import HitzeschutzEinstellungen
from custom_components.shuttermind.logic.lamellen import lamellen_fertig, lamellen_ziel
from custom_components.shuttermind.logic.markise import jalousie_text
from custom_components.shuttermind.logic.modell import (
    CoverEinstellung,
    FensterAktion,
    FensterVerhalten,
    Rollladen,
)
from custom_components.shuttermind.logic.schlummer import SchlummerPlan
from custom_components.shuttermind.logic.sonderzeitraum import (
    SonderzeitraumEinstellungen,
)
from custom_components.shuttermind.logic.zeit import ZeitEinstellungen, werte_zeit_aus

from .test_verwaltung import _befehl, zentrale  # noqa: F401

BEISPIELE = json.loads((Path(__file__).parent.parent / "frontend_tests" / "jalousie_beispiele.json").read_text(encoding="utf-8"))


def _jalousie(**extra):
    return Rollladen.aus_dict({"name": "Büro", "behangtyp": "jalousie", "montage": "innen",
                               "cover": {"entity_id": "cover.test"}, **extra})


def test_jalousie_ist_gueltig_und_hat_vorgaben():
    j = _jalousie()
    assert j.pruefe() == []
    assert (j.standardposition, j.lamellen_standard, j.lamellen_leer) == (100, 0, "standard")
    assert Rollladen.aus_dict(j.zu_dict()).zu_dict() == j.zu_dict()


@pytest.mark.parametrize("feld,wert", [("lamellen_standard", 101), ("lamellen_standard", "halb"), ("lamellen_leer", "egal")])
def test_falsche_lamellen_werte_werden_abgelehnt(feld, wert):
    assert _jalousie(**{feld: wert}).pruefe()


def test_rollladen_bleibt_von_lamellen_unberuehrt():
    r = Rollladen(name="x", cover=CoverEinstellung("cover.x"), lamellen_standard=500)
    assert not [f for f in r.pruefe() if "Lamellen" in f]


@pytest.mark.parametrize(
    "wert,standard,leer,hoehe,erwartet",
    [
        (40, 0, "standard", 0, 40),  # der Modus bestimmt
        (None, 25, "standard", 0, 25),  # leeres Feld: Standardwert
        (None, 25, "belassen", 0, None),  # leeres Feld: nicht anfassen
        (40, 25, "belassen", 50, 40),
        (40, 25, "standard", 100, None),  # ganz oben gibt es nichts zu stellen
        (40, 25, "standard", None, None),
        ("x", "y", "quatsch", 0, 0),  # Unsinn fällt zurück statt abzustürzen
    ],
)
def test_welcher_winkel_gilt(wert, standard, leer, hoehe, erwartet):
    assert lamellen_ziel(wert, standard, leer, hoehe) == erwartet


def test_lamellen_fertig_mit_toleranz():
    assert lamellen_fertig(42, 40) and not lamellen_fertig(50, 40) and not lamellen_fertig(None, 40)


def _zeit_ergebnis(stunde: int, *, alternative: bool = False, **zufahren):
    einst = ZeitEinstellungen.aus_dict({"plaene": {"sommer": {"aktiv": True, "zufahren": {
        "zeitpunkt": {"art": "uhrzeit", "wert": "20:00"}, "position": 0, "alternative_position": 30, **zufahren},
        "auffahren": {"aktiv": True, "zeitpunkt": {"art": "uhrzeit", "wert": "07:00"}, "position": 50, "lamellen": 80}}}})
    assert not [f for f in einst.pruefe() if "Lamellen" in f]
    jetzt = datetime(2026, 6, 10, stunde, tzinfo=UTC)
    return werte_zeit_aus(einst, jetzt, "sommer", lambda tag: {}, lambda tag: "arbeit", UTC, alternative, "k")


def test_zeit_meldet_die_lamellen_zur_phase():
    assert _zeit_ergebnis(21, lamellen=10).lamellen == 10
    assert _zeit_ergebnis(12, lamellen=10).lamellen == 80
    assert _zeit_ergebnis(21, lamellen=10, alternative=True).lamellen == 10  # ohne eigene: wie normal
    assert _zeit_ergebnis(21, lamellen=10, alternative=True, alternative_lamellen=60).lamellen == 60
    assert _zeit_ergebnis(21).lamellen is None


def test_falsche_lamellen_im_zeit_und_hitzeschutz():
    zeit = ZeitEinstellungen.aus_dict({"plaene": {"sommer": {"aktiv": True, "zufahren": {"lamellen": 120}}}})
    assert any("Lamellen" in f for f in zeit.pruefe())
    assert any("Lamellen" in f for f in HitzeschutzEinstellungen.aus_dict({"lamellen": -1}).pruefe())
    hitze = HitzeschutzEinstellungen.aus_dict({"lamellen": 35})
    assert hitze.zu_dict()["lamellen"] == 35


def _entscheide(meldung, **extra):
    werte = {"fenster_zustand": "geschlossen", "standardposition": 100, "automatik_an": True, **extra}
    return entscheide(ArbiterEingang(meldungen=[meldung], **werte))


def test_entscheidung_nimmt_die_lamellen_des_gewinners():
    m = ModusMeldung("zeit", aktiv=True, position=0, lamellen=40)
    assert _entscheide(m).lamellen == 40
    assert _entscheide(ModusMeldung("zeit")).lamellen is None  # Standardposition


def test_fenster_und_alarm_uebernehmen_die_lamellen_nicht():
    m = ModusMeldung("zeit", aktiv=True, position=0, lamellen=40,
                     fenster_verhalten=FensterVerhalten(standard=FensterAktion("position", 50)))
    e = _entscheide(m, fenster_zustand="geoeffnet")
    assert e.position == 50 and e.lamellen is None
    assert _entscheide(m, alarm=AlarmWirkung()).lamellen is None


def test_gruppen_mischen_keine_jalousie():
    fehler = gemischte_gruppen(lies_gruppen([{"id": "g", "name": "G", "rollladen": ["a", "b"]}]),
                               {"a": "rollladen", "b": "jalousie"})
    assert fehler and "Jalousien" in fehler[0]


def _angekommen(k):
    """Das Fenster der eigenen Fahrt ist abgelaufen."""
    k._eigene_fahrt_bis = k._nachlauf_bis = k._eigene_fahrt_gesehen_bis = None


async def _angelegt(hass, client, zentrale, *, features=255, hoehe=100, **extra):  # noqa: F811
    hass.states.async_set("cover.t", "open", {"current_position": hoehe, "current_tilt_position": 100,
                                             "supported_features": features})
    await async_setup_component(hass, "cover", {})  # sonst überschreibt die Plattform später die Attrappen
    dienste = {d: async_mock_service(hass, "cover", d)
               for d in ("open_cover", "close_cover", "set_cover_position", "set_cover_tilt_position")}
    antwort = await _befehl(client, "speichern", daten={
        "name": "T", "behangtyp": "jalousie", "testbetrieb": False, "start_wartezeit_s": 0, "modi": [],
        "standardposition": 0, "mindest_abstand_s": 0, "montage": "innen",
        "cover": {"entity_id": "cover.t", "fahrstatus": "ja", "position": "ja", "stopp": "ja",
                  "handbedienung": "rueckmeldung"}, **extra})
    assert antwort["result"]["ok"], antwort
    await hass.async_block_till_done()
    k = zentrale.runtime_data[antwort["result"]["id"]]
    k._fahrt_frei_ab = dt_util.utcnow()
    return k, dienste


def _cover(hass, zustand, hoehe, lamellen, features=255):
    hass.states.async_set("cover.t", zustand, {"current_position": hoehe, "current_tilt_position": lamellen,
                                               "supported_features": features})


async def test_erst_die_hoehe_dann_die_lamellen(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    k, dienste = await _angelegt(hass, client, zentrale, lamellen_standard=20)
    await k.async_berechne()
    await hass.async_block_till_done()
    assert dienste["close_cover"] or dienste["set_cover_position"]
    assert not dienste["set_cover_tilt_position"]  # erst muss die Höhe stimmen

    _cover(hass, "closing", 50, 100)
    await hass.async_block_till_done()
    assert not dienste["set_cover_tilt_position"]  # der Antrieb fährt noch
    _cover(hass, "closed", 0, 0)
    await hass.async_block_till_done()
    _cover(hass, "closed", 0, 60)  # Antrieb hat die Lamellen anders stehen lassen
    _angekommen(k)
    await k.async_berechne()
    await hass.async_block_till_done()
    assert [a.data["tilt_position"] for a in dienste["set_cover_tilt_position"]] == [20]

    # Einmal gesendet: von Hand verstellte Lamellen werden nicht zurückgestellt
    _cover(hass, "closed", 0, 90)
    await k.async_berechne()
    await hass.async_block_till_done()
    assert len(dienste["set_cover_tilt_position"]) == 1


async def test_lamellen_so_lassen(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    k, dienste = await _angelegt(hass, client, zentrale, hoehe=0, lamellen_leer="belassen")
    await k.async_berechne()
    await hass.async_block_till_done()
    assert not dienste["set_cover_tilt_position"]


async def test_antrieb_ohne_lamellen_wird_gemeldet(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    k, dienste = await _angelegt(hass, client, zentrale, hoehe=0, features=15)
    _cover(hass, "closed", 0, 100, features=15)
    await k.async_berechne()
    await hass.async_block_till_done()
    assert not dienste["set_cover_tilt_position"]
    assert any("Lamellen" in w for w in k.warnungen())


def _raffstore(**extra):
    return _jalousie(montage="aussen", **extra)


def _wetter(position):
    return {"id": "w", "typ": "wetterschutz", "name": "Wetter", "einstellungen": {
        "ausloeser": [{"art": "sturm", "aktiv": True, "position": position}]}}


def test_montage_muss_angegeben_sein_und_bestimmt_den_vorrang():
    assert any("außen oder innen" in f for f in _jalousie(montage=None).pruefe())
    assert _jalousie(montage=None).wetter_ziel() == 100  # ohne Angabe zur Sicherheit wie außen
    assert (_raffstore().wetter_ziel(), _jalousie().wetter_ziel()) == (100, None)


def test_raffstore_aussen_verlangt_wetterschutz_nach_oben():
    assert any("Außen muss jeder Auslöser" in f for f in _raffstore(modi=[_wetter(0)]).pruefe())
    assert not any("Außen muss" in f for f in _raffstore(modi=[_wetter(100)]).pruefe())
    assert not any("Außen muss" in f for f in _jalousie(modi=[_wetter(0)]).pruefe())


def test_fensteraktion_und_alarm_bringen_eigene_lamellen_mit():
    m = ModusMeldung("zeit", aktiv=True, position=0, lamellen=40,
                     fenster_verhalten=FensterVerhalten(standard=FensterAktion("position", 50, 70)))
    assert _entscheide(m, fenster_zustand="geoeffnet").lamellen == 70
    assert _entscheide(m, alarm=AlarmWirkung(position=0, lamellen=30)).lamellen == 30
    assert FensterAktion("position", 50, 200).pruefe("x")


def test_uebrige_modi_kennen_lamellen():
    assert BegrenzerEinstellungen.aus_dict({"art": "fest", "fest_position": 0, "fest_lamellen": 20}).zu_dict()["fest_lamellen"] == 20
    assert SchlummerPlan.aus_dict({"position": 0, "lamellen": 15}).zu_dict()["lamellen"] == 15
    assert SonderzeitraumEinstellungen.aus_dict({"lamellen": 25}).zu_dict()["lamellen"] == 25
    assert any("Lamellen" in f for f in SonderzeitraumEinstellungen.aus_dict({"lamellen": 250}).pruefe())
    alarm = {"id": "a", "entity_id": "binary_sensor.rauch", "position": 100}
    assert pruefe_alarme([{**alarm, "lamellen": 40}]) == []
    assert pruefe_alarme([{**alarm, "lamellen": "x"}])
    assert AlarmEingang.aus_dict({**alarm, "lamellen": 40}).zu_dict()["lamellen"] == 40


async def test_bei_sturm_faehrt_der_raffstore_hoch(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    hass.states.async_set("sensor.boeen", "10")
    hass.config_entries.async_update_entry(zentrale, options={**zentrale.options, "boeen_entity": "sensor.boeen"})
    await hass.async_block_till_done()
    modus = {"id": "w", "typ": "wetterschutz", "name": "Wetter", "aktiv": True, "einstellungen": {
        "ausloeser": [{"art": "sturm", "aktiv": True, "position": 100}], "boeen_entity": "sensor.boeen"}}
    k, dienste = await _angelegt(hass, client, zentrale, hoehe=0, montage="aussen", modi=[modus])
    k = zentrale.runtime_data[k.subentry.subentry_id]
    hass.states.async_set("sensor.boeen", "80")
    await k.async_berechne()
    await hass.async_block_till_done()
    assert (k.entscheidung.position, k.entscheidung.zwingend) == (100, True)
    assert dienste["open_cover"] or dienste["set_cover_position"]
    # herunter von Hand wird abgelehnt, hinauf geht
    assert "Wetterschutz geht vor" in k.hand_vorrang
    assert k._vorrang_vor_hand(0) and k._vorrang_vor_hand(100) is None


async def _gestellt(hass, client, zentrale, **extra):  # noqa: F811
    """Jalousie steht unten, die Automatik hat die Lamellen auf 20 % geschickt."""
    k, dienste = await _angelegt(hass, client, zentrale, hoehe=0, lamellen_standard=20, **extra)
    _cover(hass, "closed", 0, 100)
    await k.async_berechne()
    await hass.async_block_till_done()
    assert len(dienste["set_cover_tilt_position"]) == 1
    return k, dienste


async def test_lamellen_werden_nachgeprueft_und_wiederholt(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    k, dienste = await _gestellt(hass, client, zentrale)
    versuche = k.zentrale.verifikation_versuche
    for _ in range(versuche + 2):
        k._lamellen_pruefung = k._lamellen_pruefung and (dt_util.utcnow(), k._lamellen_pruefung[1])
        _angekommen(k)
        await k.async_berechne()
        await hass.async_block_till_done()
    assert len(dienste["set_cover_tilt_position"]) == 1 + versuche
    assert any("nicht angekommen" in w for w in k.warnungen())


async def test_lamellen_von_hand_am_antrieb_pausiert(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    manuell = {"id": "m", "typ": "manuell", "name": "Manuell", "aktiv": True, "einstellungen": {}}
    k, _ = await _gestellt(hass, client, zentrale, modi=[manuell])
    _cover(hass, "closed", 0, 20)  # angekommen
    await hass.async_block_till_done()
    _angekommen(k)
    assert k.manuell_bis is None
    _cover(hass, "closed", 0, 80)
    await hass.async_block_till_done()
    assert k.manuell_bis is not None


async def test_lamellen_befehl_an_das_cover_ist_handbedienung(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    manuell = {"id": "m", "typ": "manuell", "name": "Manuell", "aktiv": True, "einstellungen": {}}
    cover = {"entity_id": "cover.t", "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "befehle"}
    k, _ = await _gestellt(hass, client, zentrale, modi=[manuell], cover=cover)
    assert k.manuell_bis is None  # der eigene Befehl zählt nicht
    await hass.services.async_call("cover", "set_cover_tilt_position", {"entity_id": "cover.t", "tilt_position": 70}, blocking=True)
    await hass.async_block_till_done()
    assert k.manuell_bis is not None


def test_woerter_der_jalousie():
    assert jalousie_text("Der Rollladen fährt zu, weil der Rollladen offen ist.") == "Die Jalousie fährt zu, weil die Jalousie offen ist."
    assert jalousie_text("Name des Rollladens", ["Rollladen Süd"]) == "Name der Jalousie"
    assert jalousie_text("Rollladen Süd: Rollladen zu", ["Rollladen Süd"]) == "Rollladen Süd: Jalousie zu"


async def test_lamellen_ueber_das_raum_cover(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    manuell = {"id": "m", "typ": "manuell", "name": "Manuell", "aktiv": True, "einstellungen": {}}
    k, dienste = await _gestellt(hass, client, zentrale, modi=[manuell])
    raum = next(s for s in hass.states.async_all("cover") if s.entity_id != "cover.t")
    assert attribute_intern(raum.attributes)["supported_features"] & 128
    await k.async_lamellen(70)
    await hass.async_block_till_done()
    assert dienste["set_cover_tilt_position"][-1].data["tilt_position"] == 70
    assert k.manuell_bis is not None


_MANUELL = {"id": "m", "typ": "manuell", "name": "Manuell", "aktiv": True, "einstellungen": {}}


async def _erneut(hass, k):
    """Nachprüfung fällig, Fenster vorbei, neu rechnen."""
    k._lamellen_pruefung = k._lamellen_pruefung and (dt_util.utcnow(), k._lamellen_pruefung[1])
    _angekommen(k)
    await k.async_berechne()
    await hass.async_block_till_done()


async def test_ohne_manuell_modus_stellt_die_nachpruefung_nicht_gegen_die_hand(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    k, dienste = await _gestellt(hass, client, zentrale)
    _angekommen(k)
    _cover(hass, "closed", 0, 80)  # vor der Nachprüfung von Hand gedreht
    await hass.async_block_till_done()
    await _erneut(hass, k)
    assert len(dienste["set_cover_tilt_position"]) == 1


async def test_kein_zuruecksetzen_ohne_pause(hass, hass_ws_client, zentrale):  # noqa: F811
    """Schlummermodus-Latch: Handbedienung ohne Pause darf die Lamellen nicht sofort wieder stellen."""
    client = await hass_ws_client(hass)
    k, dienste = await _gestellt(hass, client, zentrale, modi=[_MANUELL])
    _cover(hass, "closed", 0, 20)
    await hass.async_block_till_done()
    k._schlummer_latch_aktiv = lambda: True
    _angekommen(k)
    _cover(hass, "closed", 0, 80)
    await hass.async_block_till_done()
    await _erneut(hass, k)
    assert k.manuell_bis is None
    assert len(dienste["set_cover_tilt_position"]) == 1


async def test_wenden_mit_oeffnet_meldung_ist_kein_oeffnen(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    k, _ = await _gestellt(hass, client, zentrale, modi=[_MANUELL])
    _cover(hass, "closed", 0, 20)
    await hass.async_block_till_done()
    _angekommen(k)
    gemeldet = []
    original = k._handbedienung
    k._handbedienung = lambda *a, **kw: (gemeldet.append(kw.get("oeffnet")), original(*a, **kw))
    _cover(hass, "opening", 0, 60)
    await hass.async_block_till_done()
    assert gemeldet == [False]


async def test_keine_lamellen_waehrend_der_eigenen_fahrt(hass, hass_ws_client, zentrale):  # noqa: F811
    """Antrieb meldet erst das Ziel („zu, 0 %“) und danach „schließt“."""
    client = await hass_ws_client(hass)
    k, dienste = await _angelegt(hass, client, zentrale, lamellen_standard=20)
    await k.async_berechne()
    await hass.async_block_till_done()
    _cover(hass, "closed", 0, 100)
    await hass.async_block_till_done()
    await k.async_berechne()
    await hass.async_block_till_done()
    assert not dienste["set_cover_tilt_position"]


async def test_lamellen_von_hand_weichen_einem_modus_ueber_manuell(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    fest = {"id": "f", "typ": "begrenzer", "name": "Fest", "aktiv": True,
            "einstellungen": {"art": "fest", "fest_position": 0, "fest_lamellen": 20}}
    k, _ = await _gestellt(hass, client, zentrale, modi=[fest, _MANUELL])
    with pytest.raises(ServiceValidationError, match="Fest geht vor"):
        await k.async_lamellen(70)


@pytest.mark.parametrize(("vorher", "nachher"), BEISPIELE)
def test_beispiele_wie_im_panel(vorher, nachher):
    assert jalousie_text(vorher) == nachher


def test_alarm_weicht_dem_wetterschutz_am_raffstore():
    meldung = ModusMeldung("w", aktiv=True, position=100, zwingend=True)
    e = _entscheide(meldung, alarm=AlarmWirkung(position=0, weicht_wetter=True))
    assert (e.position, e.zwingend, e.gesperrt) == (100, True, True)


async def test_raffstore_sensorausfall_und_wandtaster(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)
    hass.states.async_set("sensor.boeen", "unavailable")
    modus = {"id": "w", "typ": "wetterschutz", "name": "Wetter", "aktiv": True, "einstellungen": {
        "ausloeser": [{"art": "sturm", "aktiv": True, "position": 100}], "boeen_entity": "sensor.boeen", "ausfall_nach_min": 0}}
    k, _ = await _angelegt(hass, client, zentrale, hoehe=0, montage="aussen", modi=[modus])
    await k.async_berechne()
    await hass.async_block_till_done()
    assert (k.entscheidung.position, k.entscheidung.zwingend) == (100, True)
    await k._taster_gedrueckt({"wandschalter": "Büro", "richtung": "zu"}, 0)
    assert "Wetterschutz geht vor" in k.protokoll[-1]["text"]
