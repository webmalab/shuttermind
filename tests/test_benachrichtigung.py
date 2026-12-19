# ruff: noqa: F811
"""Benachrichtigungen: Logik (Ruhezeit, Drossel, Sammelnachricht) und Versand über notify-Dienste."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttermind.benachrichtigung import benachrichtiger_fuer
from custom_components.shuttermind.logic.benachrichtigung import (
    STANDARD_ANLAESSE,
    Drossel,
    Einstellungen,
    Meldung,
    pruefe,
    zusammenfassen,
)

from .test_manuell import COVER, start  # noqa: F401
from .test_manuell import _daten as _daten_ohne_fahrverhalten


def _daten(**kw):
    """Testdaten mit vollständigen Antriebswerten (sonst meldet sich zusätzlich der Hinweis dazu)."""
    d = _daten_ohne_fahrverhalten(**kw)
    d["cover"] = {**d["cover"], "fahrstatus": "ja", "position": "ja", "stopp": "ja", "handbedienung": "rueckmeldung"}
    return d

TZ = ZoneInfo("Europe/Berlin")


def _lokal(stunde, minute=0):
    return datetime(2026, 12, 9, stunde, minute, tzinfo=TZ)


# --- reine Logik ---------------------------------------------------------------------------


def test_vorgaben_alles_ausser_motorschutz_ruhezeit_22_bis_7_ohne_dienst_inaktiv():
    e = Einstellungen.aus_optionen({})
    assert e.anlaesse == STANDARD_ANLAESSE and "motorschutz" not in e.anlaesse
    assert (e.ruhe_von.hour, e.ruhe_bis.hour) == (22, 7)
    assert e.aktiv is False and e.will("fahrt") is False
    e = Einstellungen.aus_optionen({"benachrichtigung_dienste": ["pushover"], "benachrichtigung_anlaesse": ["alarm", "quatsch"]})
    assert e.will("alarm") and not e.will("fahrt") and e.anlaesse == ["alarm"]


def test_ruhezeit_ueber_mitternacht_am_tag_und_ohne():
    e = Einstellungen.aus_optionen({})
    assert e.in_ruhezeit(_lokal(23)) and e.in_ruhezeit(_lokal(6, 59)) and e.in_ruhezeit(_lokal(22))
    assert not e.in_ruhezeit(_lokal(7)) and not e.in_ruhezeit(_lokal(12))
    assert e.ruhezeit_ende(_lokal(23)) == datetime(2026, 12, 10, 7, 0, tzinfo=TZ)
    assert e.ruhezeit_ende(_lokal(3)) == _lokal(7)
    assert e.ruhezeit_ende(_lokal(12)) is None
    mittag = Einstellungen.aus_optionen({"benachrichtigung_ruhe_von": "12:00", "benachrichtigung_ruhe_bis": "14:00"})
    assert mittag.in_ruhezeit(_lokal(13)) and not mittag.in_ruhezeit(_lokal(14))
    ohne = Einstellungen.aus_optionen({"benachrichtigung_ruhe_von": None, "benachrichtigung_ruhe_bis": None})
    assert not ohne.in_ruhezeit(_lokal(23))


def test_pruefung_der_einstellungen():
    assert pruefe({}) == []
    assert pruefe({"benachrichtigung_dienste": ["a"], "benachrichtigung_ruhe_von": "22:00", "benachrichtigung_ruhe_bis": "07:00"}) == []
    assert any("Anlass" in f for f in pruefe({"benachrichtigung_anlaesse": ["xyz"]}))
    assert any("Uhrzeit" in f for f in pruefe({"benachrichtigung_ruhe_von": "25:99", "benachrichtigung_ruhe_bis": "07:00"}))
    assert any("beide leer" in f for f in pruefe({"benachrichtigung_ruhe_von": "22:00", "benachrichtigung_ruhe_bis": None}))
    assert any("Abstand" in f for f in pruefe({"benachrichtigung_abstand_min": 5000}))
    assert any("Liste" in f for f in pruefe({"benachrichtigung_dienste": "pushover"}))


def test_drossel_je_anlass_rollladen_und_text():
    d, jetzt = Drossel(), _lokal(12)
    m = Meldung("wetter", "Büro", "Sturm ausgelöst")
    assert d.darf(m, jetzt, 60)
    assert not d.darf(m, jetzt + timedelta(minutes=30), 60)
    assert d.darf(Meldung("wetter", "Büro", "Sturm freigegeben"), jetzt, 60)  # anderer Text
    assert d.darf(Meldung("wetter", "Küche", "Sturm ausgelöst"), jetzt, 60)  # anderer Rollladen
    assert d.darf(m, jetzt + timedelta(minutes=61), 60)
    assert d.darf(m, jetzt + timedelta(minutes=62), 0) and d.darf(m, jetzt + timedelta(minutes=62), 0)  # 0 = nie drosseln


def test_sammelnachricht_fasst_gleiche_texte_zusammen():
    titel, text = zusammenfassen([
        Meldung("wetter", "Büro OG", "Sturm ausgelöst"), Meldung("wetter", "Küche OG", "Sturm ausgelöst"),
        Meldung("wetter", "Bad OG", "Regen ausgelöst"),
    ])
    assert titel == "Shuttermind: Wetterschutz"
    assert text == "Büro OG, Küche OG: Sturm ausgelöst\nBad OG: Regen ausgelöst"
    titel, text = zusammenfassen([Meldung("fahrt", "Büro OG", "x"), Meldung("ausfall", "", "sensor.a fehlt")], nach_ruhezeit=True)
    assert titel == "Shuttermind"
    assert text == "Während der Ruhezeit:\nFahrt fehlgeschlagen – Büro OG: x\nAusgefallen – sensor.a fehlt"
    assert zusammenfassen([]) is None


# --- im simulierten Home Assistant ------------------------------------------------------------------


async def _weiter(hass, freezer, sekunden):
    jetzt = dt_util.utcnow() + timedelta(seconds=sekunden)
    freezer.move_to(jetzt)
    async_fire_time_changed(hass, jetzt)
    await hass.async_block_till_done()


def _optionen(hass, eintrag, **werte):
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, **werte})


async def test_meldungen_werden_gesammelt_gedrosselt_und_in_der_ruhezeit_aufgehoben(hass, freezer, start):
    eintrag = await start(_daten(ende=[]))  # 27.11., 14 Uhr
    nachrichten = async_mock_service(hass, "notify", "pushover")
    b = benachrichtiger_fuer(hass, eintrag)
    b.melde("fahrt", "Büro OG", "x")  # noch kein Dienst gewählt
    _optionen(hass, eintrag, benachrichtigung_dienste=["pushover"])
    await hass.async_block_till_done()
    b = benachrichtiger_fuer(hass, eintrag)
    b.melde("wetter", "Büro OG", "Sturm ausgelöst")
    b.melde("wetter", "Küche OG", "Sturm ausgelöst")
    b.melde("wetter", "Büro OG", "Sturm ausgelöst")  # gedrosselt
    b.melde("motorschutz", "Büro OG", "wartet")  # Anlass aus
    await _weiter(hass, freezer, 11)
    assert [(n.data["title"], n.data["message"]) for n in nachrichten] == [
        ("Shuttermind: Wetterschutz", "Büro OG, Küche OG: Sturm ausgelöst")
    ]

    freezer.move_to(datetime(2026, 11, 27, 23, 0, tzinfo=TZ))
    b.melde("fahrt", "Büro OG", "sollte auf 0 %, steht auf 40 %")
    b.melde("alarm", "Büro OG", "„Rauch“ beginnt, fährt auf 100 %")  # kommt trotzdem
    await _weiter(hass, freezer, 11)
    assert nachrichten[-1].data["title"] == "Shuttermind: Alarm" and len(nachrichten) == 2
    freezer.move_to(datetime(2026, 11, 28, 6, 59, 50, tzinfo=TZ))
    await _weiter(hass, freezer, 15)
    assert nachrichten[-1].data["message"] == "Während der Ruhezeit:\nBüro OG: sollte auf 0 %, steht auf 40 %"


async def test_fehlgeschlagene_fahrt_und_ausfall_kommen_an(hass, freezer, start):
    d = _daten(ende=[])
    d["kontakte"] = [{"id": "f", "name": "Fenster", "entity_id": "binary_sensor.fenster"}]
    hass.states.async_set("binary_sensor.fenster", "off")
    eintrag = await start(d)
    _optionen(hass, eintrag, benachrichtigung_dienste=["pushover"], benachrichtigung_ausfall_min=10)
    await hass.async_block_till_done()
    nachrichten = async_mock_service(hass, "notify", "pushover")
    hass.states.async_set("binary_sensor.fenster", "unavailable")
    await _weiter(hass, freezer, 9 * 60)
    hass.states.async_set("binary_sensor.fenster", "off")  # kurz wieder da: zählt neu
    await _weiter(hass, freezer, 60)
    hass.states.async_set("binary_sensor.fenster", "unavailable")
    await _weiter(hass, freezer, 9 * 60)
    assert nachrichten == []
    await _weiter(hass, freezer, 61)  # nach 10 Minuten am Stück
    await _weiter(hass, freezer, 11)
    await _weiter(hass, freezer, 60 * 60)  # nur einmal je Ausfall
    texte = [n.data["message"] for n in nachrichten]
    assert len(texte) == 1 and "binary_sensor.fenster ist seit 10 Min." in texte[0] and "Büro OG: Kontakt „Fenster“" in texte[0]

    k = next(iter(eintrag.runtime_data.values()))
    k.zentrale.benachrichtiger.melde("fahrt", k.rollladen.name, "sollte auf 0 %, steht auf 40 % (nach 3 Versuchen)")
    await _weiter(hass, freezer, 11)
    assert nachrichten[-1].data["title"] == "Shuttermind: Fahrt fehlgeschlagen"


async def test_testnachricht_meldet_fehlende_dienste(hass, start):
    eintrag = await start(_daten(ende=[]))
    nachrichten = async_mock_service(hass, "notify", "mobile_app_handy")
    fehler = await benachrichtiger_fuer(hass, eintrag).async_sende("T", "x", ["mobile_app_handy", "gibtsnicht"])
    assert fehler == ["notify.gibtsnicht gibt es nicht"] and len(nachrichten) == 1


async def test_neuer_plausibilitaetshinweis_wird_gemeldet_bestehende_nicht(hass, freezer, start):
    eintrag = await start({**_daten(ende=[]), "testbetrieb": True})
    _optionen(hass, eintrag, benachrichtigung_dienste=["pushover"])
    await hass.async_block_till_done()
    nachrichten = async_mock_service(hass, "notify", "pushover")
    await _weiter(hass, freezer, 20)  # erste Prüfung nach dem Neuladen: Probebetrieb ist schon bekannt
    assert nachrichten == []
    k = next(iter(eintrag.runtime_data.values()))
    b = k.zentrale.benachrichtiger
    (bekannt,) = b._hinweise_bekannt  # der Probebetrieb
    b.neue_hinweise({bekannt: ("Büro OG", "Probebetrieb ist an"), "neu": ("Büro OG", "Neu!")})
    await _weiter(hass, freezer, 11)
    assert [n.data["message"] for n in nachrichten] == ["Büro OG: Neu!"]
