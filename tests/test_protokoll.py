"""Protokoll je Rollladen: Cover-Wechsel, Handbedienung mit Begruendung, Sensor und Speicherung."""
# ruff: noqa: F811
import re
from datetime import date, datetime, timedelta

from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.protokollbuch import (
    aufbewahrung,
    filtere,
    lies_zeilen,
    zeile,
    zu_loeschen,
)

from .test_manuell import COVER, TZ, _daten, _id, _weiter, beobachte, start  # noqa: F401 - Fixture `start`

T = datetime(2026, 11, 27, 14, 0, tzinfo=TZ)


def _cover(hass, zustand, position):
    hass.states.async_set(COVER, zustand, {"current_position": position, "supported_features": 15})


def _texte(hass):
    return [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]


async def test_cover_wechsel_und_handbedienung_stehen_im_protokoll(hass, freezer, start):
    eintrag = await start(_daten())
    await hass.async_block_till_done()
    _cover(hass, "open", 100)
    await _weiter(hass, freezer, T + timedelta(minutes=2))
    _cover(hass, "closed", 0)  # Wandschalter am Cover: keine eigene Fahrt
    await hass.async_block_till_done()
    texte = _texte(hass)
    assert any(t.startswith("Cover:") and "-> closed (0 %)" in t for t in texte)
    assert any(t.startswith("Handbedienung erkannt:") and "Fenster der eigenen Fahrt" in t for t in texte)
    assert any(re.match(r"manuelle Pause \(am Rollladen\) bis \d\d\.\d\d\. \d\d:\d\d \(", t) for t in texte)
    sensor = hass.states.get(_id(hass, "sensor", "protokoll"))
    assert attribute_intern(sensor.attributes)["anzahl"] >= 3 and sensor.state == texte[0][:255]  # neueste zuerst
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_protokoll_bleibt_begrenzt(hass, freezer, start, protokoll_ordner):
    eintrag = await start(_daten())
    koordinator = eintrag.runtime_data["buero"]
    for i in range(200):
        koordinator._protokoll("Eintrag %s", i)
    assert len(koordinator.protokoll) == 20 and koordinator.protokoll[-1]["text"] == "Eintrag 199"
    await hass.config_entries.async_unload(eintrag.entry_id)  # schreibt den Rest ins lange Protokoll
    (datei,) = protokoll_ordner.iterdir()
    assert datei.name == "2026-11-27.jsonl"
    texte = [z["text"] for z in lies_zeilen(datei.read_text(encoding="utf-8"))]
    assert [f"Eintrag {i}" for i in range(200)] == [t for t in texte if t.startswith("Eintrag ")]


async def test_status_sensor_liefert_die_diagnose_je_modus(hass, freezer, start):
    eintrag = await start(_daten())
    await _weiter(hass, freezer, T + timedelta(minutes=1))
    a = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    zeilen = a["diagnose"]
    assert zeilen and all({"id", "name", "status", "text", "position", "grund"} <= set(z) for z in zeilen)
    assert {z["status"] for z in zeilen} <= {"gewinner", "ueberstimmt", "inaktiv", "stumm", "fenster", "grenzen", "wartet"}
    assert a["ziel_position"] is None or any(z["status"] == "gewinner" for z in zeilen) or a["gewinner"] is None
    await hass.config_entries.async_unload(eintrag.entry_id)


# --- langes Protokoll -----------------------------------------------------------------------------


def test_langes_protokoll_frist_und_aufraeumen():
    assert aufbewahrung(None) == 30 and aufbewahrung("x") == 30 and aufbewahrung(True) == 30
    assert aufbewahrung(0) == 1 and aufbewahrung(1000) == 365 and aufbewahrung(14) == 14
    namen = ["2026-11-01.jsonl", "2026-11-28.jsonl", "2026-11-29.jsonl", "2026-12-09.jsonl", "notiz.txt", "2026-13-01.jsonl"]
    # 12 Tage aufbewahren: heute (09.12.) ist der erste, der 28.11. der zwölfte
    assert zu_loeschen(namen, datetime(2026, 12, 9).date(), 12) == ["2026-11-01.jsonl"]
    assert zu_loeschen(namen, datetime(2026, 12, 9).date(), 11) == ["2026-11-01.jsonl", "2026-11-28.jsonl"]


def test_langes_protokoll_zeilen_und_filter():
    a = {"zeit": "2026-12-09T10:00:00+00:00", "text": "Fahrt auf 40 %", "rollladen": "buero", "name": "Büro OG"}
    b = {"zeit": "2026-12-09T11:00:00+00:00", "text": "Handbedienung", "rollladen": "kueche", "name": "Küche"}
    text = zeile(a) + "kaputt{\n" + zeile(b)
    assert lies_zeilen(text) == [a, b]  # kaputte Zeile übersprungen
    assert filtere([a, b], {"kueche"}) == [b]
    assert filtere([a, b], None, "BÜRO") == [a]  # sucht auch im Namen, Groß/klein egal
    assert filtere([a, b], None, "  ") == [a, b]


async def test_langes_protokoll_lesen_mit_puffer_filter_und_grenze(hass, freezer, start, protokoll_ordner):
    eintrag = await start(_daten())
    koordinator = eintrag.runtime_data["buero"]
    koordinator._protokoll("Suchbares Ereignis")
    protokoll_ordner.mkdir(exist_ok=True)
    (protokoll_ordner / "2026-11-20.jsonl").write_text(
        zeile({"zeit": "2026-11-20T08:00:00+00:00", "text": "Alter Eintrag", "rollladen": "buero", "name": "Büro OG"}),
        encoding="utf-8",
    )
    buch = hass.data["shuttermind"][eintrag.entry_id].protokollbuch
    von, bis = date(2026, 11, 20), date(2026, 11, 27)
    eintraege, abgeschnitten = await buch.async_lies(von, bis, None, None, 5000)
    texte = [e["text"] for e in eintraege]
    assert texte[-1] == "Alter Eintrag" and "Suchbares Ereignis" in texte and not abgeschnitten  # neueste zuerst
    assert all(e["name"] == "Büro OG" and e["rollladen"] == "buero" for e in eintraege)
    assert [e["text"] for e in (await buch.async_lies(von, bis, None, "suchbar", 1))[0]] == ["Suchbares Ereignis"]
    assert (await buch.async_lies(von, bis, None, None, 1))[1] is True
    assert (await buch.async_lies(von, bis, {"anderer"}, None, 10))[0] == []
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_langes_protokoll_raeumt_alte_tage_auf(hass, freezer, start, protokoll_ordner):
    protokoll_ordner.mkdir()
    for name in ("2026-10-01.jsonl", "2026-11-20.jsonl", "fremd.txt"):
        (protokoll_ordner / name).write_text("", encoding="utf-8")
    eintrag = await start(_daten())  # heute: 27.11., 30 Tage
    await hass.async_block_till_done()
    assert sorted(p.name for p in protokoll_ordner.iterdir()) == ["2026-11-20.jsonl", "fremd.txt"]
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_langes_protokoll_raeumt_beim_ersten_schreiben_eines_neuen_tages_auf(hass, freezer, start, protokoll_ordner):
    eintrag = await start(_daten())  # 27.11.
    await hass.async_block_till_done()
    protokoll_ordner.mkdir(exist_ok=True)
    (protokoll_ordner / "2026-10-29.jsonl").write_text("", encoding="utf-8")  # am 27.11. der 30. Tag, am 28.11. zu alt
    buch = hass.data["shuttermind"][eintrag.entry_id].protokollbuch
    freezer.move_to(datetime(2026, 11, 28, 9, 0, tzinfo=TZ))
    eintrag.runtime_data["buero"]._protokoll("Neuer Tag")
    await buch.async_schreibe()
    assert not (protokoll_ordner / "2026-10-29.jsonl").exists()
    assert (protokoll_ordner / "2026-11-28.jsonl").exists()
    await hass.config_entries.async_unload(eintrag.entry_id)
