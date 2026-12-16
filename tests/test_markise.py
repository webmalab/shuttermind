"""Behangtyp Markise: Die Zahlen sind die von Home Assistant (100 % = ausgefahren)."""
from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.shuttermind.koordinator import NACHFAHRTEN_MAX
from custom_components.shuttermind.logic.alarm import AlarmEingang, aktiver_alarm
from custom_components.shuttermind.logic.arbiter import (
    AlarmWirkung,
    ArbiterEingang,
    ModusMeldung,
    Sperre,
    entscheide,
)
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.gruppen import gemischte_gruppen, lies_gruppen
from custom_components.shuttermind.logic.modell import (
    FensterAktion,
    FensterVerhalten,
    Rollladen,
)
from custom_components.shuttermind.logic.wetterschutz import (
    WetterEingaben,
    WetterschutzEinstellungen,
    WetterZustand,
    bewerte,
)

from .test_verwaltung import _befehl, zentrale  # noqa: F401

MARKISE = {"name": "Terrasse", "behangtyp": "markise", "cover": {"entity_id": "cover.markise"}}


def _markise(*modi, **extra):
    return Rollladen.aus_dict({**MARKISE, "modi": list(modi), **extra})


def test_markise_ist_gueltig_und_steht_eingefahren():
    r = _markise()
    assert r.pruefe() == [] and r.standardposition == 0
    assert Rollladen.aus_dict({"name": "R", "cover": {"entity_id": "cover.r"}}).standardposition == 100


def test_vorgaben_die_bei_der_markise_schaden_werden_abgelehnt():
    hitze = {"id": "h", "typ": "hitzeschutz", "name": "Hitze", "einstellungen": {"position": 100, "nie_auffahren": True}}
    wetter = {"id": "w", "typ": "wetterschutz", "name": "Wetter",
              "einstellungen": {"ausloeser": [{"art": "sturm", "aktiv": True}]}}
    text = " ".join(_markise(hitze, wetter).pruefe())
    assert "Nie weiter auffahren" in text and "Bei der Markise muss jeder Auslöser" in text


def test_jeder_alarm_faehrt_die_markise_ein():
    alle = AlarmEingang.aus_dict({"id": "a", "entity_id": "binary_sensor.rauch", "position": 100})
    gezielt = AlarmEingang.aus_dict({"id": "b", "entity_id": "binary_sensor.rauch", "position": 0, "rollladen": ["m"]})
    zustand = {"binary_sensor.rauch": "on"}.get
    assert aktiver_alarm([alle], "r", zustand) is alle
    for alarm in (alle, gezielt):
        wirkt = aktiver_alarm([alarm], "m", zustand, markise=True)
        assert (wirkt.position, wirkt.ueberstimmt_min, wirkt.ueberstimmt_max, wirkt.ueberstimmt_fenster) == (0, True, True, True)
    assert alle.position == 100, "die Einstellung bleibt, wie sie ist"
    assert aktiver_alarm([gezielt], "r", zustand) is None, "die Auswahl gilt weiter"
    for bestaetigt, ziel in ((100, 100), (50, 0), (None, 0)):  # nur für genau diese Position bestätigt
        hitze = AlarmEingang.aus_dict({"id": "h", "entity_id": "binary_sensor.rauch", "position": 100, "markise_bestaetigt": bestaetigt})
        assert aktiver_alarm([hitze], "m", zustand, markise=True).position == ziel, bestaetigt
        assert hitze.zu_dict().get("markise_bestaetigt") == bestaetigt


def test_wetterschutz_geht_auch_dem_bestaetigten_alarm_vor():
    wetter = [ModusMeldung("w", "Sturm", aktiv=True, position=0, zwingend=True)]
    hitze = AlarmWirkung(position=100, weicht_wetter=True)
    e = entscheide(ArbiterEingang(meldungen=wetter, alarm=hitze))
    assert (e.position, e.gewinner, e.zwingend, e.gesperrt) == (0, "w", True, True)
    ruhig = entscheide(ArbiterEingang(meldungen=[], alarm=hitze))
    assert (ruhig.position, ruhig.gewinner, ruhig.zwingend) == (100, "alarm", False)


def test_alarm_der_markise_geht_auch_der_mindestposition_vor():
    meldungen = [ModusMeldung("g", "Grenze", aktiv=True, min_position=30, vorrang_min=30)]
    e = entscheide(ArbiterEingang(meldungen=meldungen, alarm=AlarmWirkung(position=0, zwingend=True)))
    assert (e.position, e.zwingend, e.gesperrt) == (0, True, True)
    assert entscheide(ArbiterEingang(meldungen=meldungen, alarm=AlarmWirkung(position=0))).position == 30


@pytest.mark.parametrize("behang", ["markise", "rollladen"])
async def test_alarm_im_simulierten_home_assistant(hass, hass_ws_client, zentrale, behang):  # noqa: F811
    client = await hass_ws_client(hass)
    hass.states.async_set("cover.t", "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set("binary_sensor.rauch", "off")
    for dienst in ("open_cover", "close_cover"):
        async_mock_service(hass, "cover", dienst)
    antwort = await _befehl(client, "speichern", daten={
        "name": "T", "behangtyp": behang, "testbetrieb": False, "start_wartezeit_s": 0, "modi": [],
        "cover": {"entity_id": "cover.t", "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"}})
    assert antwort["result"]["ok"], antwort
    hass.config_entries.async_update_entry(zentrale, options={**zentrale.options, "alarme": [
        {"id": "a", "name": "Rauch", "entity_id": "binary_sensor.rauch", "position": 100}]})
    await hass.async_block_till_done()
    k = zentrale.runtime_data[antwort["result"]["id"]]
    k._fahrt_frei_ab = dt_util.utcnow()
    hass.states.async_set("binary_sensor.rauch", "on")
    await k.async_berechne()
    if behang == "rollladen":
        assert k.entscheidung.position == 100 and not k.entscheidung.zwingend
        return
    assert k.entscheidung.position == 0 and k.entscheidung.zwingend
    assert any("nicht bestätigt" in p["text"] for p in k.protokoll)
    assert "Alarm geht vor" in k.hand_vorrang
    with pytest.raises(ServiceValidationError, match="Alarm geht vor"):
        await k.async_dienst_fahren(100)

    # Bestätigt (über das Speichern im Panel): die Markise folgt der eingestellten Position
    antwort = await _befehl(client, "zentrale_speichern", einstellungen={"alarme": [
        {"id": "a", "name": "Hitze", "entity_id": "binary_sensor.rauch", "position": 100, "markise_bestaetigt": 100}]})
    assert antwort["result"]["ok"], antwort
    await hass.async_block_till_done()
    assert zentrale.options["alarme"][0]["markise_bestaetigt"] == 100
    k = zentrale.runtime_data[k.subentry.subentry_id]
    k._fahrt_frei_ab = dt_util.utcnow()
    await k.async_berechne()
    assert k.entscheidung.position == 100 and not k.entscheidung.zwingend and k.hand_vorrang is None


def test_gruppen_mischen_keine_behangtypen():
    gruppen = lies_gruppen([{"id": "g", "name": "Süd", "rollladen": ["r", "m"]}])
    assert gemischte_gruppen(gruppen, {"r": "rollladen", "m": "markise"})
    assert not gemischte_gruppen(gruppen, {"r": "markise", "m": "markise"})


async def test_speichern_und_gruppe_im_simulierten_home_assistant(hass, hass_ws_client, zentrale):  # noqa: F811
    client = await hass_ws_client(hass)

    async def speichern(daten, **extra):
        antwort = await _befehl(client, "speichern", daten={**daten, "testbetrieb": True}, **extra)
        assert antwort["success"], antwort
        return antwort["result"]

    markise = await speichern(MARKISE)
    rollladen = await speichern({"name": "Bad", "cover": {"entity_id": "cover.bad"}})
    assert markise["ok"] and rollladen["ok"], (markise, rollladen)
    info = await _befehl(client, "info")
    assert info["result"]["zentrale_warnsensoren"] == []
    await hass.async_block_till_done()
    assert zentrale.subentries[markise["id"]].data["behangtyp"] == "markise"
    status = [z for z in hass.states.async_all("sensor") if attribute_intern(z.attributes).get("shuttermind_rolle") == "status"
              and attribute_intern(z.attributes).get("shuttermind_rollladen") == markise["id"]]
    assert status and attribute_intern(status[0].attributes)["shuttermind_behang"] == "markise"
    k = zentrale.runtime_data[markise["id"]]
    k.protokolliere("Zufahren seit gestern: der Rollladen fährt auf 0 %")
    assert k.protokoll[-1]["text"] == "Einfahren seit gestern: die Markise fährt auf 0 %"
    assert "Rollladen" not in status[0].state and "Zufahr" not in status[0].state

    gemischt = await _befehl(client, "gruppe_speichern",
                             gruppe={"name": "Süd", "rollladen": [markise["id"], rollladen["id"]]})
    assert gemischt["result"]["ok"] is False and "Markisen" in gemischt["result"]["fehler"][0]

    nur_bad = await _befehl(client, "gruppe_speichern", gruppe={"name": "Süd", "rollladen": [rollladen["id"]]})
    assert nur_bad["result"]["ok"]
    zweites = await speichern({"name": "WC", "cover": {"entity_id": "cover.wc"}})
    await _befehl(client, "gruppe_speichern",
                  gruppe={"id": nur_bad["result"]["id"], "name": "Süd", "rollladen": [rollladen["id"], zweites["id"]]})
    wechsel = await speichern(
        {"name": "Bad", "behangtyp": "markise", "cover": {"entity_id": "cover.bad"}}, rollladen_id=rollladen["id"]
    )
    assert wechsel["ok"] is False and "nachträglich" in wechsel["fehler"][0], "der Behang steht beim Anlegen fest"


@pytest.mark.parametrize("position", [None, 50, 100])
def test_wetterschutz_der_markise_muss_einfahren(position):
    modus = {"id": "w", "typ": "wetterschutz", "name": "Sturm", "einstellungen": {"ausloeser": [{"art": "sturm", "aktiv": True, "position": position}]}}
    markise = Rollladen.aus_dict({**MARKISE, "modi": [modus]})
    assert any("0 %" in f for f in markise.pruefe())


def _sturm(**extra):
    return {"id": "w", "typ": "wetterschutz", "name": "Sturm", "einstellungen": {
        "ausloeser": [{"art": "sturm", "aktiv": True, "position": 0}, {"art": "gewitter", "aktiv": False}],
        "boeen_entity": "sensor.boeen", **extra}}


def test_zwingender_wetterschutz_geht_modi_grenzen_sperren_und_fenster_vor():
    meldungen = [
        ModusMeldung("hand", "Manuell", aktiv=True, pausiert=True),
        ModusMeldung("grenze", "Grenze", aktiv=True, min_position=30, vorrang_min=30),
        ModusMeldung("frost", "Frost", aktiv=True, sperre=Sperre("frost", "Frost")),
        ModusMeldung("w", "Sturm", aktiv=True, position=0, zwingend=True, automatik_gesteuert=False,
                     fenster_verhalten=FensterVerhalten(standard=FensterAktion("position", 100))),
    ]
    e = entscheide(ArbiterEingang(meldungen=meldungen, fenster_zustand="offen", aktuelle_position=100))
    assert (e.position, e.gewinner, e.zwingend, e.sperren) == (0, "w", True, [])
    assert [z["status"] for z in e.zeilen] == ["ueberstimmt", "ueberstimmt", "ueberstimmt", "gewinner"]
    alarm = entscheide(ArbiterEingang(meldungen=meldungen, alarm=AlarmWirkung(position=100)))
    assert alarm.gewinner == "alarm" and alarm.position == 100 and not alarm.zwingend


def test_sensorausfall_loest_nach_der_frist_aus():
    einst = WetterschutzEinstellungen.aus_dict(_sturm()["einstellungen"])
    zustand, start = WetterZustand(), datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    aus = WetterEingaben(ausgefallen=frozenset({"sturm"}))
    erst = bewerte(einst, zustand, start, aus)
    assert not erst.aktiv and erst.naechster == start + timedelta(minutes=5)
    dann = bewerte(einst, zustand, start + timedelta(minutes=5), aus)
    assert dann.aktiv and dann.position == 0 and "nicht verfügbar" in dann.grund
    ruhig = bewerte(einst, zustand, start + timedelta(minutes=6), WetterEingaben(boeen=3))
    assert ruhig.aktiv and ruhig.naechster == start + timedelta(minutes=21), "erst die normale Freigabe-Zeit"
    ohne = bewerte(einst, WetterZustand(), start + timedelta(hours=1), WetterEingaben())
    assert not ohne.aktiv and ohne.naechster is None, "ohne Markise ändert ein Ausfall nichts"


def test_ausfallfrist_wird_gespeichert_und_geprueft():
    assert WetterschutzEinstellungen.aus_dict({"ausfall_nach_min": 0}).zu_dict()["ausfall_nach_min"] == 0
    assert "ausfall_nach_min" not in WetterschutzEinstellungen.aus_dict({}).zu_dict()
    assert any("Sensorausfall" in f for f in WetterschutzEinstellungen.aus_dict({"ausfall_nach_min": -1}).pruefe())


@pytest.mark.parametrize("behang", ["markise", "rollladen"])
async def test_sturm_und_sensorausfall_im_simulierten_home_assistant(hass, hass_ws_client, zentrale, behang):  # noqa: F811
    client = await hass_ws_client(hass)
    hass.states.async_set("cover.t", "open", {"current_position": 100, "supported_features": 15})
    hass.states.async_set("sensor.boeen", "90")
    grenze = {"id": "g", "typ": "begrenzer", "name": "Grenze", "einstellungen": {"art": "grenzen", "min_position": 30}}
    manuell = {"id": "m", "typ": "manuell", "name": "Manuell", "einstellungen": {}}
    sturm = _sturm(ausfall_nach_min=0)
    if behang == "rollladen":
        sturm["einstellungen"]["ausloeser"][0]["position"] = 100
    antwort = await _befehl(client, "speichern", daten={
        "name": "T", "behangtyp": behang, "testbetrieb": False,
        "cover": {"entity_id": "cover.t", "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"},
        "start_wartezeit_s": 0, "modi": [manuell, grenze, sturm]})
    assert antwort["result"]["ok"], antwort
    await hass.async_block_till_done()
    k = zentrale.runtime_data[antwort["result"]["id"]]
    k._fahrt_frei_ab = dt_util.utcnow()
    await k.async_berechne()
    if behang == "markise":
        assert k.entscheidung.zwingend and k.entscheidung.position == 0
        assert "Wetterschutz geht vor" in k.hand_vorrang
        with pytest.raises(ServiceValidationError, match="die Markise bleibt"):
            await k.async_dienst_fahren(100)
        assert k._vorrang_vor_hand(0) is None, "Einfahren von Hand bleibt möglich"
        k.letztes_ziel = 0
        k._handbedienung("extern", oeffnet=True)
        assert k.letztes_ziel is None, "von Hand ausgefahren: es wird erneut eingefahren"
        await k._taster_gedrueckt({"wandschalter": "Terrasse", "richtung": "auf"}, 0)
        assert "Wetterschutz geht vor" in k.protokoll[-1]["text"]
        einst, quellen = WetterschutzEinstellungen(), {"blitz": "sensor.blitz", "hagel": None, "warnungen": []}
        ohne_regen = WetterEingaben(boeen=1, ohne_sensor=frozenset({"regen"}))
        hass.states.async_set("sensor.blitz", "unknown")
        assert k._ausgefallene_quellen(einst, quellen, ohne_regen) == frozenset(), "„unbekannt“ = kein Blitz"
        hass.states.async_set("sensor.blitz", "unavailable")
        assert k._ausgefallene_quellen(einst, quellen, ohne_regen) == {"gewitter"}
        hagel = {"blitz": None, "hagel": "binary_sensor.hagel", "warnungen": []}
        ein = WetterEingaben(hagel=False, ohne_sensor=frozenset({"regen", "sturm"}))
        assert k._ausgefallene_quellen(einst, hagel, ein) == {"hagel"}, "Sensor fehlt ganz"
        hass.states.async_set("binary_sensor.hagel", "unknown")
        assert k._ausgefallene_quellen(einst, hagel, ein) == frozenset()
    else:
        assert not k.entscheidung.zwingend and k.hand_vorrang is None
    hass.states.async_set("sensor.boeen", "unavailable")
    wetter = WetterZustand()
    k.wetter["w"] = wetter
    await k.async_berechne()
    assert k.entscheidung.gewinner == ("w" if behang == "markise" else None)


async def test_bei_sturm_bleibt_die_markise_drin(hass, hass_ws_client, zentrale):  # noqa: F811
    """Wege, auf denen sie trotz Sturm ausgefahren blieb."""
    client = await hass_ws_client(hass)
    lage = {"supported_features": 15}
    hass.states.async_set("cover.t", "closed", {**lage, "current_position": 0})
    hass.states.async_set("sensor.boeen", "90")
    befehle = async_mock_service(hass, "cover", "close_cover")
    ausfahren = async_mock_service(hass, "cover", "open_cover")
    anhalten = async_mock_service(hass, "cover", "stop_cover")
    antwort = await _befehl(client, "speichern", daten={
        "name": "T", "behangtyp": "markise", "testbetrieb": False, "start_wartezeit_s": 0,
        "cover": {"entity_id": "cover.t", "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "befehle"},
        "modi": [_sturm()]})
    assert antwort["result"]["ok"], antwort
    await hass.async_block_till_done()
    k = zentrale.runtime_data[antwort["result"]["id"]]
    k._fahrt_frei_ab = dt_util.utcnow()
    await k.async_berechne()
    assert k.entscheidung.zwingend

    k._handbefehl_wartet = ("open_cover", None, 100, "raum_cover")  # vor dem Sturm getippt, wartet noch
    await k._sende_wartenden(dt_util.utcnow())
    await k._taster_stopp({"wandschalter": "S", "richtung": "zu"}, "Wandschalter „S“ Zu", 0, erzwingen=True)
    await hass.async_block_till_done()
    assert not ausfahren and not anhalten

    # Funkfernbedienung: die Handbedienung wird nicht gemeldet, die Position schon
    hass.states.async_set("cover.t", "open", {**lage, "current_position": 100})
    for versuch in range(NACHFAHRTEN_MAX + 2):
        k._verwerfe_fahrtkontrolle()
        k.letztes_ziel, k._eigene_fahrt_bis, k.letzter_befehl = 0, None, None
        vorher = len(befehle)
        await k.async_berechne()
        await hass.async_block_till_done()
        assert (len(befehle) > vorher) == (versuch < NACHFAHRTEN_MAX), versuch
    assert k._nachfahrten == NACHFAHRTEN_MAX
    # Die Fahrtkontrolle ist noch dran: dann wiederholt nur sie
    k._nachfahrten, k.letztes_ziel, k._eigene_fahrt_bis, k.letzter_befehl = 0, 0, None, None
    k._pruefung_um = dt_util.utcnow() + timedelta(minutes=1)
    vorher = len(befehle)
    await k.async_berechne()
    await hass.async_block_till_done()
    assert len(befehle) == vorher
    k._verwerfe_fahrtkontrolle()

    # Wandschalter: Ausfahren wirkt nicht, „Zu“ lässt sie erneut einfahren
    taste = {"wandschalter": "S", "richtung": "auf"}
    await k._taster_gedrueckt(taste, 0)
    await hass.async_block_till_done()
    assert not ausfahren
    k._nachfahrten, k.letztes_ziel, k._eigene_fahrt_bis, k.letzter_befehl = NACHFAHRTEN_MAX, 0, None, None
    vorher = len(befehle)
    await k._taster_gedrueckt({**taste, "richtung": "zu"}, 0)
    assert k._nachfahrten == 0
    await k.async_berechne()
    await hass.async_block_till_done()
    assert len(befehle) > vorher

    # ohne Positionsmeldung zählt „offen“
    k._verwerfe_fahrtkontrolle()
    hass.states.async_set("cover.t", "open", lage)
    assert k._stand_fuer_wetter() == 100

    hass.states.async_set("cover.t", "closed", {**lage, "current_position": 4})
    k._verwerfe_fahrtkontrolle()
    k.letztes_ziel = 0
    await k.async_berechne()
    k._gegen_die_hand()
    assert k.letztes_ziel == 0 and k._nachfahrten == 0, "4 % gilt wie bei der Fahrtkontrolle als angekommen"

    k.test_modus_id, k.test_position, k.test_bis = "w", 100, dt_util.utcnow() + timedelta(minutes=5)
    await k.async_berechne()
    assert k.entscheidung.position == 0, "das Testwerkzeug fährt bei Sturm nicht aus"


def test_ungueltige_ausfallfrist_faellt_auf_die_vorgabe_zurueck():
    einst = WetterschutzEinstellungen.aus_dict(_sturm(ausfall_nach_min="bald")["einstellungen"])
    start = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    ergebnis = bewerte(einst, WetterZustand(), start, WetterEingaben(ausgefallen=frozenset({"sturm"})))
    assert ergebnis.naechster == start + timedelta(minutes=5)
