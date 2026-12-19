"""Gruppen in Home Assistant: Entitäten, Sammelbedienung, Regeln, versetztes Fahren, Befehle des Panels."""
import asyncio
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import FensterAktion

from . import test_betrieb

SPERRE = {"id": "frost", "typ": "begrenzer", "name": "Frost", "einstellungen": {"art": "sperre"},
          "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}}}


def _rollladen(sid, modi=()):
    d = test_betrieb._daten(name=sid, cover={"entity_id": f"cover.{sid}"}, kontakte=[], fensterzustaende=[],
                            modi=list(modi), testbetrieb=False)
    return ConfigSubentryData(data=d, subentry_type=SUBENTRY_ROLLLADEN, title=sid, subentry_id=sid, unique_id=sid)


async def _start(hass, freezer, gruppe, position=60, ids=("a", "b"), eigene=(), weitere=(), vorher=None):
    if freezer is not None:
        freezer.move_to("2026-11-27 13:00:00+00:00")
    for sid in ids:
        hass.states.async_set(f"cover.{sid}", "open", {"current_position": position, "supported_features": 15})
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={},
        options={"mindestabstand_global_s": 0,
                 "gruppen": [{"id": "dach", "name": "Dach", "rollladen": list(ids), **gruppe}, *weitere]},
        subentries_data=[_rollladen(sid, eigene) for sid in ids],
    )
    eintrag.add_to_hass(hass)
    if vorher is not None:
        vorher(eintrag)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


def _gid(hass, eintrag, plattform, rolle):
    entity_id = er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"{eintrag.entry_id}_gruppe_dach_{rolle}")
    assert entity_id, rolle
    return entity_id


async def _druecke(hass, eintrag, rolle):
    await hass.services.async_call("button", "press", {"entity_id": _gid(hass, eintrag, "button", rolle)}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_sammelbedienung_und_automatik(hass, freezer):
    befehle = {d: async_mock_service(hass, "cover", d) for d in ("open_cover", "close_cover", "set_cover_position", "stop_cover")}
    eintrag = await _start(hass, freezer, {})
    for rolle, dienst in (("auf", "open_cover"), ("zu", "close_cover"), ("stopp", "stop_cover")):
        await _druecke(hass, eintrag, rolle)
        assert {c.data["entity_id"] for c in befehle[dienst]} == {"cover.a", "cover.b"}
    schalter = _gid(hass, eintrag, "switch", "automatik")
    assert hass.states.get(schalter).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    assert [k.automatik_an for k in eintrag.runtime_data.values()] == [False, False]
    await eintrag.runtime_data["a"].async_setze_automatik(True)
    await hass.async_block_till_done()
    assert hass.states.get(schalter).state == "off"  # nicht alle an


async def test_gruppensperre_wirkt_bei_der_automatik_aber_nicht_bei_der_gruppentaste(hass, freezer):
    fahrten = async_mock_service(hass, "cover", "set_cover_position")
    auf = async_mock_service(hass, "cover", "open_cover")
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10)
    await test_betrieb._weiter(hass, freezer)
    assert fahrten == []  # Standardposition 60 ist gesperrt
    assert "g_dach_frost" in eintrag.runtime_data["a"].modus_an
    await _druecke(hass, eintrag, "auf")
    assert len(auf) == 2
    schalter = _gid(hass, eintrag, "switch", "modus_g_dach_frost")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    assert eintrag.runtime_data["b"].modus_an["g_dach_frost"] is False


async def test_staffelung_der_automatik(hass, freezer):
    fahrten = async_mock_service(hass, "cover", "set_cover_position")
    await _start(hass, freezer, {"staffelung_s": 20}, position=10)
    await test_betrieb._weiter(hass, freezer)
    assert len(fahrten) == 0  # das versetzte Fahren sammelt erst, wer fahren will
    await test_betrieb._weiter(hass, freezer, 1)
    assert [c.data["entity_id"] for c in fahrten] == ["cover.a"]  # Reihenfolge der Gruppe
    await test_betrieb._weiter(hass, freezer, 25)
    assert sorted(c.data["entity_id"] for c in fahrten) == ["cover.a", "cover.b"]


async def test_panel_befehle(hass, hass_ws_client):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, None, {})
    ws = await hass_ws_client(hass)

    async def sende(typ, **felder):
        await ws.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **felder})
        antwort = await ws.receive_json()
        await hass.async_block_till_done()
        return antwort

    neu = {"name": "EG", "rollladen": ["a", "gibtsnicht"], "staffelung_s": 0, "regeln": []}
    gid = (await sende("gruppe_speichern", gruppe=neu))["result"]["id"]
    assert eintrag.options["gruppen"][1]["rollladen"] == ["a"]
    assert (await sende("gruppe_speichern", gruppe=neu))["result"]["ok"] is False  # Name doppelt
    await sende("zentrale_speichern", einstellungen={"mindestabstand_global_s": 1})
    assert len(eintrag.options["gruppen"]) == 2  # bleiben beim Speichern der Zentrale erhalten
    await sende("gruppe_loeschen", gruppe_id=gid)
    assert len(eintrag.options["gruppen"]) == 1
    assert not [d for d in dr.async_entries_for_config_entry(dr.async_get(hass), eintrag.entry_id)
                if (DOMAIN, f"gruppe_{gid}") in d.identifiers]


async def test_aufhebungen_nur_wenn_ein_mitglied_sie_kennt(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {})
    registry = er.async_get(hass)
    for rolle in ("latch_aufheben", "sperre_aufheben"):  # kein Mitglied hat Schlummermodus oder Spielschutz
        assert registry.async_get_entity_id("button", DOMAIN, f"{eintrag.entry_id}_gruppe_dach_{rolle}") is None


async def test_modus_schalter_liefert_angaben_fuer_die_karte(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10)
    schalter = _gid(hass, eintrag, "switch", "modus_g_dach_frost")
    await eintrag.runtime_data["a"].async_setze_modus("g_dach_frost", False)
    await test_betrieb._weiter(hass, freezer)
    zustand = hass.states.get(schalter)
    assert zustand.state == "off"
    assert (attribute_intern(zustand.attributes)["shuttermind_an"], attribute_intern(zustand.attributes)["shuttermind_gesamt"]) == (1, 2)
    assert attribute_intern(zustand.attributes)["shuttermind_modus_name"] == "Frost"


async def test_modus_schalter_des_rollladens_nennt_seine_gruppe(hass, freezer):
    """Die Karte des Rollladens markiert Gruppenmodi; eigene Namen, damit die Gruppenkarte sie nicht einsammelt."""
    async_mock_service(hass, "cover", "set_cover_position")
    await _start(hass, freezer, {"regeln": [SPERRE]}, position=10)
    modi = {attribute_intern(s.attributes)["shuttermind_modus"]: attribute_intern(s.attributes) for s in hass.states.async_all("switch")
            if str(attribute_intern(s.attributes).get("shuttermind_rolle", "")).startswith("modus_") and attribute_intern(s.attributes).get("shuttermind_rollladen")}
    assert modi["g_dach_frost"]["shuttermind_aus_gruppe"] == "dach"
    assert modi["g_dach_frost"]["shuttermind_aus_gruppe_name"] == "Dach"
    assert "shuttermind_gruppe" not in modi["g_dach_frost"]


async def test_gruppenkarte_trennt_eigene_und_gruppenmodi_gleichen_namens(hass, freezer):
    """Eigener „Frost“ der Rollläden und „Frost“ aus der Gruppe: zwei Sammelschalter, jeder schaltet nur seine."""
    async_mock_service(hass, "cover", "set_cover_position")
    eigen = {**SPERRE, "id": "eigenfrost"}
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10, eigene=[eigen])
    aus_gruppe = _gid(hass, eintrag, "switch", "modus_g_dach_frost")
    eigene = _gid(hass, eintrag, "switch", "modus_begrenzer_frost")  # Kennung wie bisher
    a = attribute_intern(hass.states.get(aus_gruppe).attributes)
    assert (a["shuttermind_aus_gruppe"], a["shuttermind_aus_gruppe_name"], a["shuttermind_gesamt"]) == ("dach", "Dach", 2)
    assert "shuttermind_aus_gruppe" not in attribute_intern(hass.states.get(eigene).attributes)
    assert attribute_intern(hass.states.get(eigene).attributes)["shuttermind_gesamt"] == 2
    await hass.services.async_call("switch", "turn_off", {"entity_id": aus_gruppe}, blocking=True)
    for k in eintrag.runtime_data.values():
        assert k.modus_an["g_dach_frost"] is False
        assert k.modus_an.get("eigenfrost", True) is True
    await hass.services.async_call("switch", "turn_off", {"entity_id": eigene}, blocking=True)
    assert all(k.modus_an["eigenfrost"] is False for k in eintrag.runtime_data.values())


async def test_alter_sammelschalter_zieht_auf_die_neue_kennung_um(hass, freezer):
    """Bis 0.73 hieß der Sammelschalter „modus_begrenzer_frost“: Entitäts-ID bleibt, Kennung wandert."""
    async_mock_service(hass, "cover", "set_cover_position")
    registry = er.async_get(hass)

    def alt_anlegen(eintrag):
        registry.async_get_or_create("switch", DOMAIN, f"{eintrag.entry_id}_gruppe_dach_modus_begrenzer_frost",
                                     suggested_object_id="dach_frost_alt", config_entry=eintrag)

    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10, vorher=alt_anlegen)
    assert registry.async_get("switch.dach_frost_alt").unique_id == f"{eintrag.entry_id}_gruppe_dach_modus_g_dach_frost"
    zustand = hass.states.get("switch.dach_frost_alt")
    assert attribute_intern(zustand.attributes)["shuttermind_alte_rolle"] == "modus_begrenzer_frost"
    assert _gid(hass, eintrag, "switch", "modus_g_dach_frost") == "switch.dach_frost_alt"


async def test_alte_kennung_bleibt_beim_gleichnamigen_eigenen_modus(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    registry = er.async_get(hass)

    def alt_anlegen(eintrag):
        registry.async_get_or_create("switch", DOMAIN, f"{eintrag.entry_id}_gruppe_dach_modus_begrenzer_frost",
                                     suggested_object_id="dach_frost_alt", config_entry=eintrag)

    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10, eigene=[{**SPERRE, "id": "eigenfrost"}],
                           vorher=alt_anlegen)
    assert registry.async_get("switch.dach_frost_alt").unique_id.endswith("_modus_begrenzer_frost")
    assert _gid(hass, eintrag, "switch", "modus_g_dach_frost") != "switch.dach_frost_alt"


async def test_rollladen_in_zwei_gruppen_jede_karte_nur_mit_ihren_modi(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    sued = {"id": "sued", "name": "Süd", "rollladen": ["a"], "regeln": [{**SPERRE, "id": "sturm", "name": "Sturm"}]}
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10, weitere=[sued])
    registry = er.async_get(hass)
    uids = {e.unique_id.removeprefix(f"{eintrag.entry_id}_") for e in er.async_entries_for_config_entry(registry, eintrag.entry_id)
            if e.domain == "switch" and "_gruppe_" in f"_{e.unique_id}"}
    assert "gruppe_dach_modus_g_dach_frost" in uids and "gruppe_sued_modus_g_sued_sturm" in uids
    assert "gruppe_dach_modus_g_sued_sturm" not in uids and "gruppe_sued_modus_g_dach_frost" not in uids
    sturm = registry.async_get_entity_id("switch", DOMAIN, f"{eintrag.entry_id}_gruppe_sued_modus_g_sued_sturm")
    assert attribute_intern(hass.states.get(sturm).attributes)["shuttermind_gesamt"] == 1


async def test_umbenannte_gruppe_erscheint_in_den_modus_schaltern(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10)
    gruppen = [{**eintrag.options["gruppen"][0], "name": "Dachfenster"}]
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, "gruppen": gruppen})
    await hass.async_block_till_done(wait_background_tasks=True)
    namen = {attribute_intern(s.attributes).get("shuttermind_aus_gruppe_name") for s in hass.states.async_all("switch")
             if attribute_intern(s.attributes).get("shuttermind_modus") == "g_dach_frost" or str(attribute_intern(s.attributes).get("shuttermind_rolle")) == "modus_g_dach_frost"}
    assert namen == {"Dachfenster"}


async def test_dienst_fahren_mit_der_gruppe_als_ziel(hass, freezer):
    fahrten = async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {}, position=60)
    await hass.services.async_call(DOMAIN, "move", {"entity_id": _gid(hass, eintrag, "switch", "automatik"), "position": 40},
                                   blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sorted((c.data["entity_id"], c.data["position"]) for c in fahrten) == [("cover.a", 40), ("cover.b", 40)]


async def test_dienst_pause_trotz_ausgeschaltetem_manuell_bei_einem_mitglied(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {}, eigene=[{"id": "manuell", "typ": "manuell", "name": "Manuell"}])
    a, b = eintrag.runtime_data["a"], eintrag.runtime_data["b"]
    await a.async_setze_modus("manuell", False)
    with pytest.raises(ServiceValidationError, match="a: kein eingeschalteter Modus"):
        await hass.services.async_call(DOMAIN, "pause", {"entity_id": _gid(hass, eintrag, "switch", "automatik")},
                                       blocking=True)
    assert a.manuell_bis is None and b.manuell_bis is not None


async def test_dienst_modus_zeitweise_ueber_den_sammelschalter(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10)
    schalter = _gid(hass, eintrag, "switch", "modus_g_dach_frost")
    await hass.services.async_call(DOMAIN, "set_mode_temporarily", {"entity_id": schalter, "enabled": False, "duration": {"minutes": 30}},
                                   blocking=True)
    await hass.async_block_till_done()
    assert [k.modus_an["g_dach_frost"] for k in eintrag.runtime_data.values()] == [False, False]
    assert "shuttermind_bis" in attribute_intern(hass.states.get(schalter).attributes)
    await test_betrieb._weiter(hass, freezer, 31 * 60)
    assert [k.modus_an["g_dach_frost"] for k in eintrag.runtime_data.values()] == [True, True]


@pytest.mark.parametrize(("position", "erwartet"), [(20, []), (80, [50])])
async def test_schliessen_oeffnet_bei_offenem_fenster_nie(hass, freezer, position, erwartet):
    fahrten = async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {}, position=position)
    steuerung = hass.data[DOMAIN][eintrag.entry_id].gruppen_steuerung["dach"]
    k = eintrag.runtime_data["a"]
    fahrten.clear()
    with (patch.object(type(k.rollladen), "fenster_aktion", return_value=FensterAktion("min_position", 50)),
          patch.object(k, "async_bediene", wraps=k.async_bediene) as bediene):
        await steuerung._fahre_einen(k, 0)
    assert [c.kwargs["ziel"] for c in bediene.call_args_list] == erwartet
    assert all(c.kwargs["zaehlt"] is False for c in bediene.call_args_list)  # zählt nicht für den Spielschutz


async def test_reset_taste_und_stopp_ohne_stoppfunktion(hass, freezer):
    async_mock_service(hass, "cover", "stop_cover")
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {})
    a = eintrag.runtime_data["a"]
    a._handbefehl_wartet = ("open_cover", None, 100)
    hass.states.async_set("cover.a", "open", {"current_position": 60, "supported_features": 7})
    await hass.data[DOMAIN][eintrag.entry_id].gruppen_steuerung["dach"].async_stopp()
    assert a._handbefehl_wartet is None
    a.letztes_ziel = 33
    with patch.object(a, "async_reset", wraps=a.async_reset) as reset:
        await _druecke(hass, eintrag, "reset")
    reset.assert_awaited_once()


async def test_gruppenfahrt_laeuft_nach_dem_neuladen_weiter(hass):
    auf = async_mock_service(hass, "cover", "open_cover")
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, None, {"staffelung_s": 1})
    await hass.services.async_call("button", "press", {"entity_id": _gid(hass, eintrag, "button", "auf")}, blocking=True)
    await asyncio.sleep(0.1)
    assert [c.data["entity_id"] for c in auf] == ["cover.a"]
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [c.data["entity_id"] for c in auf] == ["cover.a", "cover.b"]


async def test_aehnliche_modusnamen_ergeben_zwei_schalter(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    regeln = [{**SPERRE, "id": "eins", "name": "Frost"}, {**SPERRE, "id": "zwei", "name": "frost"}]
    eintrag = await _start(hass, freezer, {"regeln": regeln}, position=10)
    namen = {attribute_intern(s.attributes).get("shuttermind_modus_name") for s in hass.states.async_all("switch")}
    assert {"Frost", "frost"} <= namen
    assert eintrag


async def test_hitzeschutz_fuer_heute_aussetzen(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {})
    k = eintrag.runtime_data["a"]
    assert k.hitze_aussetzbar is False  # ohne wirkenden Hitzeschutz wird nichts angeboten
    await k.async_setze_hitze_aussetzen(True)
    assert k.hitze_ausgesetzt and k.hitze_aussetzbar  # zurücknehmbar
    lokal = k.hitze_ausgesetzt_bis.astimezone(k._zeitzone())
    assert (lokal.hour, lokal.minute) == (0, 0)
    freezer.move_to(k.hitze_ausgesetzt_bis)
    assert k.hitze_ausgesetzt is False
    await k.async_setze_hitze_aussetzen(True)
    await k.async_reset()
    assert k.hitze_ausgesetzt is False



async def test_verwaiste_gruppenschalter_werden_entfernt(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, freezer, {"regeln": [SPERRE]}, position=10)
    alt = _gid(hass, eintrag, "switch", "modus_g_dach_frost")
    gruppen = [{**eintrag.options["gruppen"][0], "regeln": [{**SPERRE, "name": "Eis"}]}]
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, "gruppen": gruppen})
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert registry.async_get(alt) is not None  # Regel umbenannt: derselbe Schalter (Kennung aus der Regel)
    assert attribute_intern(hass.states.get(alt).attributes)["shuttermind_modus_name"] == "Eis"
    gruppen = [{**eintrag.options["gruppen"][0], "regeln": []}]
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, "gruppen": gruppen})
    await hass.async_block_till_done()
    assert registry.async_get(alt) is None
    assert _gid(hass, eintrag, "switch", "automatik")


async def _start_staffel_mit_manuell(hass, freezer):
    """Zwei Rollläden mit Modus „Manuell“, versetztes Fahren 20 s: a fährt sofort, b wartet auf seinen Platz."""
    freezer.move_to("2026-11-27 13:00:00+00:00")
    manuell = {"id": "manuell", "typ": "manuell", "name": "Manuell", "einstellungen": {}}
    unter = []
    for sid in ("a", "b"):
        hass.states.async_set(f"cover.{sid}", "open", {"current_position": 10, "supported_features": 15})
        d = test_betrieb._daten(name=sid, cover={"entity_id": f"cover.{sid}"}, kontakte=[], fensterzustaende=[],
                                modi=[manuell], testbetrieb=False)
        unter.append(ConfigSubentryData(data=d, subentry_type=SUBENTRY_ROLLLADEN, title=sid, subentry_id=sid, unique_id=sid))
    gruppe = {"id": "dach", "name": "Dach", "rollladen": ["a", "b"], "staffelung_s": 20}
    eintrag = MockConfigEntry(domain=DOMAIN, title="Shuttermind", data={},
                              options={"mindestabstand_global_s": 0, "gruppen": [gruppe]}, subentries_data=unter)
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    await test_betrieb._weiter(hass, freezer)
    await test_betrieb._weiter(hass, freezer, 1)  # Ende der Sammelrunde des versetzten Fahrens
    wartend = next(k for k in eintrag.runtime_data.values() if k.letztes_ziel is None)
    return wartend, wartend.rollladen.cover.entity_id


def _beobachte(hass):
    """Mit Modus „Manuell“ lädt die Cover-Plattform und ersetzt gemockte Dienste: deshalb Ereignisse mitlesen."""
    aufrufe = []

    def _bei(ereignis):
        if ereignis.data.get("domain") == "cover" and ereignis.data.get("service") == "set_cover_position":
            aufrufe.append(ereignis.data["service_data"]["entity_id"])

    hass.bus.async_listen("call_service", _bei)
    return aufrufe


def _texte(k):
    return [e["text"] for e in k.protokoll]


async def _melde(hass, cover, position):
    zustand = "closed" if position == 0 else "open"
    hass.states.async_set(cover, zustand, {"current_position": position, "supported_features": 15})
    await hass.async_block_till_done()


async def test_meldung_des_anstehenden_ziels_ist_keine_handbedienung(hass, freezer):
    fahrten = _beobachte(hass)
    k, cover = await _start_staffel_mit_manuell(hass, freezer)
    assert len(fahrten) == 1 and cover not in fahrten
    assert any("wartet auf das versetzte Fahren" in t for t in _texte(k))

    await _melde(hass, cover, 60)  # die Anlage meldet das Ziel, bevor Shuttermind gefahren ist
    await test_betrieb._weiter(hass, freezer, 25)
    assert k.manuell_bis is None
    assert cover in fahrten  # der Befehl geht trotzdem raus
    assert any("keine Handbedienung" in t for t in _texte(k))

    await _melde(hass, cover, 10)  # Rücksprung der Meldung: gehört noch zur eigenen Fahrt
    assert k.manuell_bis is None


async def test_gegenrichtung_waehrend_des_wartens_bleibt_handbedienung(hass, freezer):
    fahrten = _beobachte(hass)
    k, cover = await _start_staffel_mit_manuell(hass, freezer)
    await _melde(hass, cover, 0)
    assert k.manuell_bis is not None
    await test_betrieb._weiter(hass, freezer, 25)
    assert cover not in fahrten


async def test_handbefehl_und_mindestabstand_stehen_im_protokoll(hass, freezer):
    async_mock_service(hass, "cover", "set_cover_position")
    async_mock_service(hass, "cover", "open_cover")
    eintrag = await _start(hass, freezer, {}, position=10)
    await test_betrieb._weiter(hass, freezer)
    k = eintrag.runtime_data["a"]
    await k.async_bediene("open_cover", None, 100)
    assert "Handbefehl (Karte, Raum-Cover oder Gruppe): open_cover" in _texte(k)

    k.letztes_ziel = None
    with patch.object(k, "_mindestabstand", return_value=600):
        for _ in range(2):
            k.anfordern()
            await test_betrieb._weiter(hass, freezer, 5)
    assert len([t for t in _texte(k) if t.startswith("Fahrt auf 60 % aufgeschoben: Mindestabstand")]) == 1


async def test_einzeln_bedienter_rollladen_faehrt_in_der_gruppenfahrt_nicht_mehr_mit(hass):
    auf = async_mock_service(hass, "cover", "open_cover")
    zu = async_mock_service(hass, "cover", "close_cover")
    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, None, {"staffelung_s": 1}, ids=("a", "b", "c"))
    await hass.services.async_call("button", "press", {"entity_id": _gid(hass, eintrag, "button", "auf")}, blocking=True)
    await asyncio.sleep(0.1)
    await eintrag.runtime_data["b"].async_bediene("close_cover", ziel=0)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [c.data["entity_id"] for c in auf] == ["cover.a", "cover.c"]  # „b“ raus, „c“ nicht übersprungen
    assert [c.data["entity_id"] for c in zu] == ["cover.b"]


async def test_staffelung_folgt_der_reihenfolge_der_gruppe(hass, freezer):
    fahrten = async_mock_service(hass, "cover", "set_cover_position")
    await _start(hass, freezer, {"staffelung_s": 20, "rollladen": ["b", "a"]}, position=10)
    await test_betrieb._weiter(hass, freezer)
    await test_betrieb._weiter(hass, freezer, 1)
    assert [c.data["entity_id"] for c in fahrten] == ["cover.b"]
    await test_betrieb._weiter(hass, freezer, 25)
    assert [c.data["entity_id"] for c in fahrten] == ["cover.b", "cover.a"]


async def test_zeit_und_schlummermodus_aus_der_gruppe_je_rollladen(hass, freezer):
    from .test_gruppen import SCHLUMMER, ZEIT

    eintrag = await _start(hass, freezer, {"regeln": [ZEIT, SCHLUMMER]})
    a, b = eintrag.runtime_data["a"], eintrag.runtime_data["b"]
    # eigener Modus, eigener Schalter und eigener Schlummermodus-Zustand je Rollladen
    assert {"g_dach_abend", "g_dach_nacht"} <= set(a.modus_an) and {"g_dach_abend", "g_dach_nacht"} <= set(b.modus_an)
    assert "g_dach_nacht" in a.schlummer and "g_dach_nacht" in b.schlummer and a.schlummer["g_dach_nacht"] is not b.schlummer["g_dach_nacht"]
    schalter = [e for e in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
                if e.domain == "switch" and e.unique_id.endswith("g_dach_nacht") and "_gruppe_" not in e.unique_id]
    assert len(schalter) == 2, [e.unique_id for e in schalter]
    zeit = next(m for m in a.rollladen.modi if m.id == "g_dach_abend")
    assert zeit.fenster_verhalten.pro_zustand == {}, "Fensterzustände der Gruppe werden verworfen"

    # Anpassung und „gilt hier“ aus am Rollladen
    sub = eintrag.subentries["b"]
    hass.config_entries.async_update_subentry(eintrag, sub, data={**sub.data, "gruppen_regeln": {
        "g_dach_abend": {"position_zu": 0}, "g_dach_nacht": {"aus": True}}})
    await hass.async_block_till_done()
    b = eintrag.runtime_data["b"]
    zeit_b = next(m for m in b.rollladen.modi if m.id == "g_dach_abend")
    assert zeit_b.einstellungen["plaene"]["winter"]["zufahren"]["position"] == 0
    assert "g_dach_nacht" not in b.schlummer and "g_dach_nacht" not in b.modus_an
    assert "g_dach_nacht" in eintrag.runtime_data["a"].schlummer, "beim anderen Mitglied unverändert"


async def test_panel_speichert_gruppe_mit_zeit_und_schlummermodus(hass, hass_ws_client):
    from .test_gruppen import SCHLUMMER, ZEIT

    async_mock_service(hass, "cover", "set_cover_position")
    eintrag = await _start(hass, None, {})
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/gruppe_speichern", "gruppe": {
        "id": "dach", "name": "Dach", "rollladen": ["a", "b"], "staffelung_s": 0, "regeln": [ZEIT, SCHLUMMER]}})
    assert (await ws.receive_json())["result"]["ok"] is True, "Zeitmodus mit pro_zustand wird angenommen"
    await hass.async_block_till_done()
    assert [r["typ"] for r in eintrag.options["gruppen"][0]["regeln"]] == ["zeit", "schlummer"]
    assert "g_dach_nacht" in eintrag.runtime_data["a"].schlummer


async def test_staffel_meldung_nennt_den_eigenen_zeitpunkt(hass, freezer):
    """Fehler 2026-12-18: Alle Wartenden meldeten das Ende der Sammelrunde statt ihres eigenen Platzes."""
    k, _ = await _start_staffel_mit_manuell(hass, freezer)
    eigener = k.zentrale.staffel._platz[k.subentry.subentry_id]
    meldungen = [t for t in _texte(k) if "wartet auf das versetzte Fahren" in t]
    assert len(meldungen) == 1
    assert meldungen[0].endswith(k._uhrzeit(eigener))
