# ruff: noqa: F811
"""Antriebstest und Sprungbeobachtung mit dem Koordinator (Ende zu Ende)."""
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.reparaturen import hinweise_fuer

from .test_manuell import COVER, TZ, _daten, _id, _weiter, beobachte, start  # noqa: F401

ANDERES = "cover.anders"


def _t(stunde, minute, sekunde=0):
    return datetime(2026, 11, 27, stunde, minute, sekunde, tzinfo=TZ)


def _koordinator(hass):
    return hass.config_entries.async_entries(DOMAIN)[0].runtime_data["buero"]


async def _melde(hass, freezer, zeit, zustand, position, eid=COVER, features=15):
    freezer.move_to(zeit)
    hass.states.async_set(eid, zustand, {"current_position": position, "supported_features": features})
    await hass.async_block_till_done()


def _sensor(hass):
    return hass.states.get(_id(hass, "sensor", "antriebstest"))


def _dienste(hass, eid):
    aufrufe = []

    def _bei(ereignis):
        d = ereignis.data
        if d.get("domain") == "cover" and (d.get("service_data") or {}).get("entity_id") == eid:
            aufrufe.append((d["service"], (d.get("service_data") or {}).get("position")))

    hass.bus.async_listen("call_service", _bei)
    return aufrufe


async def test_fritzbox_muster_ergibt_vorschlaege_ohne_handbedienung(hass, freezer, start):
    await start(_daten())
    k = _koordinator(hass)
    befehle = _dienste(hass, COVER)
    freezer.move_to(_t(14, 0, 0))
    await k.async_antriebstest("start")
    await hass.async_block_till_done()
    assert befehle == [("close_cover", None)] and _sensor(hass).state == "running"
    await _melde(hass, freezer, _t(14, 0, 12), "open", 60)
    await _melde(hass, freezer, _t(14, 0, 42), "closed", 0)
    await _weiter(hass, freezer, _t(14, 0, 48))
    assert befehle[-1] == ("open_cover", None)
    await _melde(hass, freezer, _t(14, 1, 0), "open", 40)
    await _melde(hass, freezer, _t(14, 1, 30), "open", 100)
    await _weiter(hass, freezer, _t(14, 1, 36))
    # Stopp-Test: zufahren, nach 35 % der Fahrzeit (42 s gemessen: 14,7 s) anhalten
    assert befehle[-1] == ("close_cover", None) and k.antriebstest.phase == "stopp"
    await _weiter(hass, freezer, _t(14, 1, 51))
    assert befehle[-1] == ("stop_cover", None)
    await _melde(hass, freezer, _t(14, 2, 10), "open", 70)  # bleibt stehen
    await _weiter(hass, freezer, _t(14, 2, 59))  # Rest der Fahrt + Abstand + 10 s abgewartet
    assert befehle[-1] == ("set_cover_position", 50)
    await _melde(hass, freezer, _t(14, 3, 10), "open", 50)
    await _weiter(hass, freezer, _t(14, 3, 16))
    assert befehle[-1] == ("open_cover", None)
    await _melde(hass, freezer, _t(14, 3, 40), "open", 100)
    await _weiter(hass, freezer, _t(14, 3, 46))
    assert k.antriebstest.phase == "beobachten"
    await _weiter(hass, freezer, _t(14, 5, 50))
    s = _sensor(hass)
    assert s.state == "done"
    vorschlaege = {v["feld"]: v["wert"] for v in attribute_intern(s.attributes)["ergebnis"]["vorschlaege"]}
    assert vorschlaege["meldeverzoegerung_s"] == 30 and "fahrzeit_zu_s" in vorschlaege
    assert vorschlaege["stopp"] == "ja" and vorschlaege["position"] == "ja" and vorschlaege["fahrstatus"] == "nein"
    # während des Tests keine Handbedienung, danach rechnet die Automatik neu
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    assert not any("Handbedienung erkannt" in e["text"] for e in k.protokoll)
    assert k.antriebstest_letzter["status"] == "fertig" and k.letztes_ziel is None


async def test_anderes_cover_faehrt_hin_und_zurueck_und_sprung_wird_erkannt(hass, freezer, start):
    await start(_daten())
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 3})  # nur auf/zu: weder Position noch Stopp
    hass.states.async_set(ANDERES, "open", {"current_position": 70, "supported_features": 15})
    k = _koordinator(hass)
    anderes = _dienste(hass, ANDERES)
    freezer.move_to(_t(14, 0, 0))
    await k.async_antriebstest("start", fremd=ANDERES)
    await hass.async_block_till_done()
    await _melde(hass, freezer, _t(14, 0, 20), "closed", 0, features=3)
    await _weiter(hass, freezer, _t(14, 0, 26))
    await _melde(hass, freezer, _t(14, 0, 46), "open", 100, features=3)
    await _weiter(hass, freezer, _t(14, 0, 52))
    assert k.antriebstest.phase == "beobachten"
    await _weiter(hass, freezer, _t(14, 2, 55))
    assert k.antriebstest.phase == "fremd_hin" and anderes == [("close_cover", None)]
    await _melde(hass, freezer, _t(14, 3, 10), "closed", 0, features=3)  # Sprung ohne Befehl
    await _melde(hass, freezer, _t(14, 3, 45), "open", 100, features=3)
    await _weiter(hass, freezer, _t(14, 4, 26))
    assert anderes == [("close_cover", None), ("set_cover_position", 70)]
    await _weiter(hass, freezer, _t(14, 5, 58))
    ergebnis = attribute_intern(_sensor(hass).attributes)["ergebnis"]
    assert ergebnis["spruenge"] == 2
    vorschlaege = {v["feld"]: v["wert"] for v in ergebnis["vorschlaege"]}
    assert vorschlaege["handbedienung"] == "befehle"
    assert vorschlaege["position"] == "nein" and vorschlaege["stopp"] == "nein"  # bietet HA nicht an


async def test_abbruch_stoppt_und_meldet(hass, freezer, start):
    await start(_daten())
    k = _koordinator(hass)
    befehle = _dienste(hass, COVER)
    await k.async_antriebstest("start")
    await k.async_antriebstest("abbrechen")
    await hass.async_block_till_done()
    assert befehle == [("close_cover", None), ("stop_cover", None)]
    assert _sensor(hass).state == "aborted" and not k.messung_laeuft


async def test_spruenge_im_betrieb_werden_gezaehlt_und_melden_einen_hinweis(hass, freezer, start):
    eintrag = await start(_daten())
    k = _koordinator(hass)
    for minute in (10, 20):
        await _melde(hass, freezer, _t(14, minute, 0), "closed", 0)
        await _melde(hass, freezer, _t(14, minute, 35), "open", 100)
    assert k.spruenge_anzahl == 2
    assert sum("Positionssprung ohne Befehl" in e["text"] for e in k.protokoll) == 2
    assert "spruenge" in [h.art for h in hinweise_fuer(hass, eintrag, "buero")]
    # nach dem Zeitraum (7 Tage) zählen sie nicht mehr
    freezer.move_to(_t(14, 30) + timedelta(days=8))
    assert k.spruenge_anzahl == 0


async def test_websocket_antriebstest(hass, hass_ws_client):
    hass.states.async_set(COVER, "open", {"current_position": 100, "supported_features": 15})
    daten = {**_daten(), "testbetrieb": True}
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={}, options={"mindestabstand_global_s": 0},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "start", "hand": True})
    antwort = (await client.receive_json())["result"]
    assert antwort["ok"] and antwort["status"] == "laeuft" and "hand" in antwort["schritte"]
    await client.send_json({"id": 2, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "fertig"})
    antwort = (await client.receive_json())["result"]
    assert not antwort["ok"] and "nicht auf die Bedienung von Hand" in antwort["fehler"]
    await client.send_json({"id": 3, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "abbrechen"})
    assert (await client.receive_json())["result"]["status"] == "abgebrochen"
    await client.send_json({"id": 4, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "start",
                            "fremd": COVER})
    antwort = (await client.receive_json())["result"]
    assert not antwort["ok"] and "anderen Rollladen" in antwort["fehler"]
    # Umfang „Nur Fahrzeiten“ mit Stoppuhr über die Schnittstelle
    await client.send_json({"id": 5, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "start",
                            "umfang": "fahrzeit", "stoppuhr": True, "durchlaeufe": 2, "pause_s": 45})
    antwort = (await client.receive_json())["result"]
    assert antwort["ok"] and antwort["umfang"] == "fahrzeit" and antwort["wartet_auf_ankunft"]
    assert antwort["schritte"] == ["zu", "auf", "pause2", "zu2", "auf2"]
    await client.send_json({"id": 6, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "abbrechen"})
    await client.receive_json()
    await client.send_json({"id": 7, "type": f"{DOMAIN}/antriebstest", "rollladen_id": "buero", "aktion": "start",
                            "umfang": "alles"})
    assert not (await client.receive_json())["success"]  # unbekannter Umfang: von der Schnittstelle abgelehnt


async def test_testbetrieb_bleibt_an_solange_das_fahrverhalten_offen_ist(hass, freezer, start):
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    await start(_daten())  # ohne Fahrverhalten
    k = _koordinator(hass)
    await k.async_setze_testbetrieb(True)
    with pytest.raises(ServiceValidationError, match="Antriebstest"):
        await k.async_setze_testbetrieb(False)
    assert k.testbetrieb is True


async def test_sprung_kurz_nach_einem_befehl_zaehlt_nicht(hass, freezer, start):
    """Velux meldet nach einem unterbrochenen Befehl (z. B. Stopp von der Karte) kurz „offen 100 %“."""
    from pytest_homeassistant_custom_component.common import async_mock_service

    await start(_daten())
    k = _koordinator(hass)
    async_mock_service(hass, "cover", "stop_cover")
    await _melde(hass, freezer, _t(14, 10, 0), "open", 40)
    await hass.services.async_call("cover", "stop_cover", {"entity_id": COVER}, blocking=True)
    await _melde(hass, freezer, _t(14, 10, 1), "open", 100)
    await _melde(hass, freezer, _t(14, 10, 4), "open", 40)
    assert k.spruenge_anzahl == 0
    # ohne Befehl in der Nähe zählt derselbe Sprung
    await _melde(hass, freezer, _t(14, 20, 0), "open", 100)
    await _melde(hass, freezer, _t(14, 20, 3), "open", 40)
    assert k.spruenge_anzahl == 1


async def test_neuladen_waehrend_des_tests_bricht_sauber_ab(hass, freezer, start):
    """Neustart/Neuladen hält den Rollladen an, fährt das andere Cover zurück und vermerkt es."""
    eintrag = await start(_daten())
    hass.states.async_set(ANDERES, "open", {"current_position": 70, "supported_features": 15})
    k = _koordinator(hass)
    befehle, anderes = _dienste(hass, COVER), _dienste(hass, ANDERES)
    await k.async_antriebstest("start", fremd=ANDERES, umfang="spruenge")
    await _weiter(hass, freezer, _t(14, 2, 5))  # beobachten vorbei: das andere Cover fährt
    assert anderes == [("close_cover", None)]
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert anderes == [("close_cover", None), ("set_cover_position", 70)]
    assert befehle == []  # beim Beobachten fährt der eigene Rollladen nicht: nichts anzuhalten
    s = _sensor(hass)
    assert s.state == "aborted" and "neu" in attribute_intern(s.attributes)["text"]
    assert any("Antriebstest abgebrochen" in e["text"] for e in _koordinator(hass).protokoll)


async def test_fahrt_von_hand_im_test_zaehlt_fuer_den_motorschutz(hass, freezer, start):
    await start(_daten())
    k = _koordinator(hass)
    await k.async_antriebstest("start", umfang="hand", hand=True)
    assert k.antriebstest.phase == "hand"
    await _melde(hass, freezer, _t(14, 0, 30), "closing", 100)
    await _melde(hass, freezer, _t(14, 0, 50), "closed", 0)
    assert [round(d) for _, d in k._fahrten] == [45]


async def test_alte_blockaden_invertierter_antriebe_werden_verworfen(hass, freezer, start):
    from homeassistant.helpers.storage import Store

    daten = _daten()
    daten["cover"] = {**daten["cover"], "invertiert": True}
    alt = {"zeit": "2026-12-01T05:00:00+00:00", "ziel": 0, "position": 40, "temp": -1, "frost": True}
    neu = {**alt, "ziel": 100, "position": 60, "anzeige": True}
    await Store(hass, 1, f"{DOMAIN}_buero").async_save({"blockaden": [alt, neu]})
    await start(daten)
    assert _koordinator(hass).antriebstest_anzeige()["blockaden"] == [neu]
