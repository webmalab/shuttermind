"""Das vom Panel erzeugte Datenpaket muss die Server-Prüfung bestehen.

Die Datei ``frontend_tests/payload_neu.json`` wird von ``panel.test.mjs`` erzeugt
und mit eingecheckt.
"""
import json
from pathlib import Path

import pytest

from custom_components.shuttermind.logic.modell import Rollladen

PAYLOAD = Path(__file__).parent.parent / "frontend_tests" / "payload_neu.json"


def test_panel_ergebnis_besteht_servervalidierung():
    daten = json.loads(PAYLOAD.read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    assert rollladen.name == "Büro OG"
    assert rollladen.fenster_entprellung_offen_s == 5
    # neu: Einstellung im Fensterzustand selbst; der Modus uebernimmt „Standard“ und hat fuer den Zustand etwas Eigenes
    zustand = rollladen.fensterzustaende[0]
    assert (zustand.verhalten.aktion, zustand.verhalten.wert) == ("min_position", 40)
    assert rollladen.modi[0].fenster_verhalten.standard.aktion == "standard"
    assert rollladen.modi[0].fenster_verhalten.pro_zustand[zustand.id].wert == 100
    assert rollladen.fenster_bei_automatik_aus is True
    assert rollladen.fenster_aktion(zustand.id).wert == 40
    assert Rollladen.aus_dict(rollladen.zu_dict()).zu_dict() == rollladen.zu_dict()


def test_panel_fenster_nichts_aendern_besteht_servervalidierung():
    daten = json.loads(PAYLOAD.with_name("payload_fenster_nichts.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    assert rollladen.fensterzustaende[0].verhalten.aktion == "ignorieren"


def test_panel_zeit_modus_besteht_servervalidierung_und_laesst_sich_auswerten():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from custom_components.shuttermind.logic.sonne import ereignis_zeiten
    from custom_components.shuttermind.logic.tagesart import tagesart
    from custom_components.shuttermind.logic.zeit import (
        ZeitEinstellungen,
        werte_zeit_aus,
    )

    daten = json.loads((PAYLOAD.parent / "payload_zeit.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = ZeitEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    tz = ZoneInfo("Europe/Berlin")
    ergebnis = werte_zeit_aus(
        einst,
        datetime(2026, 11, 27, 22, 0, tzinfo=tz),
        "winter",
        lambda tag: ereignis_zeiten(tag, 52.52, 13.405, tz),
        lambda tag: tagesart(tag, "DE", "NW"),
        tz,
        alternative_aktiv=True,
        schluessel="test",
    )
    assert ergebnis.aktiv and ergebnis.position == 50  # alternative Position


def test_panel_sonderzeitraum_weihnachten_besteht_validierung_und_wirkt():
    from datetime import date, datetime
    from zoneinfo import ZoneInfo

    from custom_components.shuttermind.logic.sonderzeitraum import (
        SonderzeitraumEinstellungen,
        werte_sonderzeitraum_aus,
    )
    from custom_components.shuttermind.logic.sonne import ereignis_zeiten

    daten = json.loads((PAYLOAD.parent / "payload_sonderzeitraum.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = SonderzeitraumEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    tz = ZoneInfo("Europe/Berlin")

    def ereignisse(tag: date):
        return ereignis_zeiten(tag, 52.52, 13.405, tz)

    abends = werte_sonderzeitraum_aus(einst, datetime(2026, 12, 5, 20, 0, tzinfo=tz), ereignisse, tz, "DE", "NW")
    nachts = werte_sonderzeitraum_aus(einst, datetime(2026, 12, 6, 0, 30, tzinfo=tz), ereignisse, tz, "DE", "NW")
    assert abends.aktiv and abends.position == 100
    assert nachts.aktiv is False


def test_panel_manueller_modus_besteht_servervalidierung():
    from custom_components.shuttermind.logic.manuell import ManuellEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_manuell.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = ManuellEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    assert einst.ende_ereignisse == ["sunriseStart", "goldenHourDawnEnd"]
    assert einst.max_stunden == 6 and einst.ende_bei_automatik is False


def test_panel_wandschalter_besteht_servervalidierung():
    from custom_components.shuttermind.logic.manuell import ManuellEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_wandschalter.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    schalter = ManuellEinstellungen.aus_dict(rollladen.modi[0].einstellungen).wandschalter
    assert [(w.auf_entity, w.zu_entity) for w in schalter] == [("event.flur_auf", "binary_sensor.flur_zu")]


def test_panel_spielschutz_besteht_servervalidierung():
    from custom_components.shuttermind.logic.manuell import ManuellEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_spielschutz.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    sp = ManuellEinstellungen.aus_dict(rollladen.modi[0].einstellungen).spielschutz
    assert (sp.aktiv, sp.anzahl, sp.zeitraum_s, sp.sperre_min) == (True, 4, 20, 15)


def test_panel_schlummermodus_besteht_servervalidierung():
    from custom_components.shuttermind.logic.schlummer import SchlummerEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_schlummer.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = SchlummerEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    assert [z.wert for z in einst.sommer.zeitpunkte] == ["nauticalDawn", "21:15"]
    assert einst.winter.position == 10 and einst.ende.wert == "07:30" and einst.aufheben_bei_manuell is False


def test_panel_begrenzer_besteht_servervalidierung():
    from custom_components.shuttermind.logic.begrenzer import BegrenzerEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_begrenzer.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = BegrenzerEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    assert (einst.art, einst.min_position, einst.max_position, einst.fest_position) == ("grenzen", 10, 60, None)
    assert einst.bedingung.konditionen[0].entity_id == "binary_sensor.katze"


def test_panel_hitzeschutz_besteht_servervalidierung():
    from custom_components.shuttermind.logic.hitzeschutz import HitzeschutzEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_hitzeschutz.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = HitzeschutzEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    assert einst.position == 8 and einst.schwelle_innen == 23 and einst.innen_temp_entity == "sensor.innen"
    assert (einst.zu_klarheit, einst.auf_klarheit, einst.min_hoehe_morgens, einst.min_hoehe_abends) == (70, 45, 15, 8)
    assert einst.aktiv_von is not None and einst.aktiv_von.art == "sonne" and einst.aktiv_bis is None


def test_panel_hitzeschutz_geometrie_besteht_servervalidierung():
    from custom_components.shuttermind.logic.hitzeschutz import HitzeschutzEinstellungen

    daten = json.loads((PAYLOAD.parent / "payload_hitzeschutz_geometrie.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    geo = HitzeschutzEinstellungen.aus_dict(rollladen.modi[0].einstellungen).geometrie
    assert geo.ausrichtung == 212 and [v.typ for v in geo.verschattungen] == ["einfach", "horizont"]
    assert [(b.von, b.bis, b.hoehe) for b in geo.verschattungen[1].bereiche] == [(100, 130, 25), (130, 160, 25)]


def test_panel_wetterschutz_besteht_validierung():
    from custom_components.shuttermind.logic.wetterschutz import (
        WetterschutzEinstellungen,
    )

    daten = json.loads((PAYLOAD.parent / "payload_wetterschutz.json").read_text(encoding="utf-8"))
    rollladen = Rollladen.aus_dict(daten)
    assert rollladen.pruefe() == []
    einst = WetterschutzEinstellungen.aus_dict(rollladen.modi[0].einstellungen)
    assert einst.ausloeser[0].art == "sturm" and einst.ausloeser[0].aktiv and einst.ausloeser[0].position == 0
    assert einst.warn_entities == ["binary_sensor.w1", "binary_sensor.w2"] and einst.boeen_entity == "sensor.boeen"


@pytest.mark.parametrize("name", ["leer", "kopie"])
def test_assistent_ergebnis_ist_gueltig(name):
    """Was der Einrichtungsassistent speichert, nimmt der Server an."""
    daten = json.loads((PAYLOAD.parent / f"payload_assistent_{name}.json").read_text(encoding="utf-8"))
    assert Rollladen.aus_dict(daten).pruefe() == []
