"""Dienste für Automationen: move, pause, resume, set_mode_temporarily."""
# ruff: noqa: F811 - das Fixture „starte“ wird importiert und als Parameter genutzt
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.dienste import ende_aus

from .test_manuell import SPIEL, _daten, _id, _weiter, beobachte
from .test_manuell import start as starte  # noqa: F401 - Fixture, hier unter dem Namen „starte“

TZ = ZoneInfo("Europe/Berlin")


# --- reine Logik -----------------------------------------------------------------------------


def test_ende_aus_dauer_uhrzeit_und_zeitpunkt():
    jetzt = datetime(2026, 11, 27, 13, 0, tzinfo=UTC)  # 14:00 in Berlin
    assert ende_aus(jetzt, TZ) is None
    assert ende_aus(jetzt, TZ, dauer=timedelta(hours=2)) == jetzt + timedelta(hours=2)
    assert ende_aus(jetzt, TZ, bis=time(18, 0)) == datetime(2026, 11, 27, 18, 0, tzinfo=TZ)
    assert ende_aus(jetzt, TZ, bis=time(9, 0)) == datetime(2026, 11, 28, 9, 0, tzinfo=TZ), "vorbei: morgen"
    assert ende_aus(jetzt, TZ, bis=datetime(2026, 11, 29, 7, 30)) == datetime(2026, 11, 29, 7, 30, tzinfo=TZ), "ohne Zone: Ortszeit"


@pytest.mark.parametrize("falsch", [
    {"dauer": timedelta(hours=1), "bis": time(18, 0)},
    {"dauer": timedelta(0)},
    {"bis": datetime(2026, 11, 27, 10, 0)},
])
def test_ende_aus_lehnt_ab(falsch):
    with pytest.raises(ValueError):
        ende_aus(datetime(2026, 11, 27, 13, 0, tzinfo=UTC), TZ, **falsch)


def test_ende_aus_ueber_die_zeitumstellung():
    jetzt = datetime(2026, 3, 28, 22, 0, tzinfo=UTC)  # 23:00 Winterzeit, in der Nacht beginnt die Sommerzeit
    assert ende_aus(jetzt, TZ, bis=time(7, 0)) == datetime(2026, 3, 29, 7, 0, tzinfo=TZ)
    assert ende_aus(jetzt, TZ, bis=time(7, 0)) - jetzt == timedelta(hours=7)


# --- Ende-zu-Ende ----------------------------------------------------------------------------


async def _dienst(hass, name, ziel, **daten):
    await hass.services.async_call(DOMAIN, name, {"entity_id": ziel, **daten}, blocking=True)
    await hass.async_block_till_done()


def _status(hass):
    return hass.states.get(_id(hass, "sensor", "status"))


async def test_fahren_wie_eingestellt_pausiert_die_automatik(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    position = beobachte(hass, "set_cover_position")
    await _dienst(hass, "move", _id(hass, "cover", "raum_cover"), position=30)
    assert [a.data["position"] for a in position] == [30]
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state != "unknown"
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert schliessen == [], "die Pause hält den Zeitmodus zurück"


async def test_fahren_ohne_pause_laesst_die_automatik_weiterlaufen(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    position = beobachte(hass, "set_cover_position")
    await _dienst(hass, "move", _id(hass, "cover", "raum_cover"), position=30, pause="none")
    assert [a.data["position"] for a in position] == [30]
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 1, tzinfo=TZ))
    assert len(schliessen) == 1, "um 20:00 fährt der Zeitmodus wie gewohnt"


async def test_fahren_mit_dauer_und_grund(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    await _dienst(hass, "move", _id(hass, "cover", "raum_cover"), position=30, duration={"hours": 7}, reason="Lüften")
    bis = datetime.fromisoformat(hass.states.get(_id(hass, "sensor", "manuell_bis")).state)
    assert bis == datetime(2026, 11, 27, 21, 0, tzinfo=TZ)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    assert "Lüften" in attribute_intern(hass.states.get(_id(hass, "sensor", "manuell_bis")).attributes)["ende_grund"]
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    assert schliessen == []
    await _weiter(hass, freezer, datetime(2026, 11, 27, 21, 1, tzinfo=TZ))
    assert len(schliessen) == 1, "nach der Pause übernimmt der Zeitmodus"


async def test_fahren_zaehlt_nicht_fuer_den_spielschutz_aber_eine_sperre_gilt(hass, freezer, starte):
    await starte(_daten(ende=[], spielschutz=SPIEL))
    raum = _id(hass, "cover", "raum_cover")
    position = beobachte(hass, "set_cover_position")
    for ziel in (30, 40, 50, 60):
        await _dienst(hass, "move", raum, position=ziel)
    assert len(position) == 4
    assert hass.states.get(_id(hass, "sensor", "gesperrt_bis")).state == "unknown"
    # von Hand gesperrt: auch die Automation fährt nicht
    for _ in range(3):
        await hass.services.async_call("cover", "open_cover", {"entity_id": raum}, blocking=True)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError, match="gesperrt"):
        await _dienst(hass, "move", raum, position=20)


async def test_pause_ohne_fahren_bis_uhrzeit(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    position = beobachte(hass, "set_cover_position")
    await _dienst(hass, "pause", _id(hass, "cover", "raum_cover"), until="20:30", reason="Besuch")
    assert position == []
    bis = datetime.fromisoformat(hass.states.get(_id(hass, "sensor", "manuell_bis")).state)
    assert bis == datetime(2026, 11, 27, 20, 30, tzinfo=TZ)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 1, tzinfo=TZ))
    assert "Besuch" in attribute_intern(hass.states.get(_id(hass, "sensor", "manuell_bis")).attributes)["ende_grund"]


async def test_pause_braucht_den_modus_manuell(hass, starte):
    daten = _daten()
    daten["modi"] = [m for m in daten["modi"] if m["typ"] != "manuell"]
    await starte(daten)
    ziel = _id(hass, "switch", "automatik")
    with pytest.raises(ServiceValidationError, match="Manuell"):
        await _dienst(hass, "pause", ziel)


async def test_fortsetzen_beendet_die_pause_und_faehrt_sofort(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    await _dienst(hass, "pause", _id(hass, "cover", "raum_cover"), duration={"hours": 12})
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 30, tzinfo=TZ))
    schliessen = beobachte(hass, "close_cover")
    await _dienst(hass, "resume", _id(hass, "switch", "automatik"))
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 31, tzinfo=TZ))
    assert len(schliessen) == 1
    assert hass.states.get(_id(hass, "sensor", "manuell_bis")).state == "unknown"


async def test_ziel_ueber_das_geraet(hass, starte):
    await starte(_daten(ende=[], max_stunden=12))
    geraet = er.async_get(hass).async_get(_id(hass, "cover", "raum_cover")).device_id
    assert geraet is not None
    position = beobachte(hass, "set_cover_position")
    await hass.services.async_call(DOMAIN, "move", {"device_id": geraet, "position": 45}, blocking=True)
    await hass.async_block_till_done()
    assert [a.data["position"] for a in position] == [45], "ein Befehl je Rollladen, auch wenn das Gerät viele Entitäten hat"


async def test_falsche_angaben_werden_abgelehnt(hass, starte):
    await starte(_daten())
    raum = _id(hass, "cover", "raum_cover")
    with pytest.raises(ServiceValidationError):
        await _dienst(hass, "move", raum, position=30, pause="none", duration={"hours": 1})
    with pytest.raises(ServiceValidationError):
        await _dienst(hass, "pause", raum, duration={"hours": 1}, until="18:00")
    with pytest.raises(ServiceValidationError, match="Modus-Schalter"):
        await _dienst(hass, "set_mode_temporarily", _id(hass, "switch", "automatik"), enabled=False, duration={"hours": 1})
    with pytest.raises(ServiceValidationError, match="Dauer"):
        await _dienst(hass, "set_mode_temporarily", _id(hass, "switch", "modus_zeit"), enabled=False)


async def test_modus_zeitweise_aus_und_danach_wie_vorher(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    schalter = _id(hass, "switch", "modus_zeit")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 19, 30, tzinfo=TZ))
    await _dienst(hass, "set_mode_temporarily", schalter, enabled=False, until="20:30")
    zustand = hass.states.get(schalter)
    assert zustand.state == "off"
    assert datetime.fromisoformat(attribute_intern(zustand.attributes)["shuttermind_bis"]) == datetime(2026, 11, 27, 20, 30, tzinfo=TZ)
    schliessen = beobachte(hass, "close_cover")
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 10, tzinfo=TZ))
    assert schliessen == [], "Zeitmodus ist aus"
    await _weiter(hass, freezer, datetime(2026, 11, 27, 20, 31, tzinfo=TZ))
    assert hass.states.get(schalter).state == "on"
    assert "shuttermind_bis" not in attribute_intern(hass.states.get(schalter).attributes)
    assert len(schliessen) == 1, "wieder an: der Zeitmodus fährt zu"


async def test_modus_zeitweise_war_schon_aus_bleibt_danach_aus(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    schalter = _id(hass, "switch", "modus_zeit")
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await _dienst(hass, "set_mode_temporarily", schalter, enabled=True, duration={"minutes": 30})
    assert hass.states.get(schalter).state == "on"
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 31, tzinfo=TZ))
    assert hass.states.get(schalter).state == "off"


async def test_von_hand_geschaltet_entfaellt_die_frist(hass, freezer, starte):
    await starte(_daten(ende=[], max_stunden=12))
    schalter = _id(hass, "switch", "modus_zeit")
    await _dienst(hass, "set_mode_temporarily", schalter, enabled=False, duration={"minutes": 30})
    await hass.services.async_call("switch", "turn_off", {"entity_id": schalter}, blocking=True)
    await hass.async_block_till_done()
    assert "shuttermind_bis" not in attribute_intern(hass.states.get(schalter).attributes)
    await _weiter(hass, freezer, datetime(2026, 11, 27, 14, 31, tzinfo=TZ))
    assert hass.states.get(schalter).state == "off", "dein Schalten gilt"


async def test_frist_ueberlebt_das_neuladen_und_laeuft_waehrenddessen_ab(hass, freezer, starte):
    eintrag = await starte(_daten(ende=[], max_stunden=12))
    schalter = _id(hass, "switch", "modus_zeit")
    await _dienst(hass, "set_mode_temporarily", schalter, enabled=False, duration={"minutes": 30})
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(schalter).state == "off"
    assert "shuttermind_bis" in attribute_intern(hass.states.get(schalter).attributes)
    await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()
    freezer.move_to(datetime(2026, 11, 27, 15, 0, tzinfo=TZ))
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(schalter).state == "on", "während der Pause abgelaufen: gleich wie vorher"
