"""Wandschalter: Aktionen je Taste und Druckart, Rollen der Ereignisse, Zeitmessung, Betriebsarten."""
from custom_components.shuttermind.logic.manuell import Wandschalter, zerlege_aktion
from custom_components.shuttermind.logic.modell import Rollladen

EV = "event.taster"
SCHALTER = "switch.taster"


def schalter(typ, **gelernt):
    return Wandschalter(
        id="w", auf_entity=gelernt.pop("entity", EV), zu_entity=None,
        angelernt={"auf": {"quell_entity": gelernt.pop("quell", EV), "typ": typ, **gelernt}},
    )


def test_zerlege_aktion():
    assert zerlege_aktion("auf") == ("auf", None)
    assert zerlege_aktion("position:40") == ("position", 40)
    assert zerlege_aktion("modus:schlummer") == ("modus", "schlummer")
    for falsch in ("position:101", "position:x", "modus:", "fliegen", None, 5):
        assert zerlege_aktion(falsch) is None


def test_vorgabe_ist_die_richtung_auch_bei_gespeicherter_wahl_ohne_anlernen():
    w = Wandschalter(id="w", auf_entity=EV, zu_entity="event.zu", aktionen={"auf": {"kurz": "stopp"}})
    assert w.aktion("auf", "kurz") == "auf"
    assert w.aktion("zu", "lang") == "zu"
    assert w.druck(EV, "a", "b", "irgendwas") == ("auf", "kurz")  # alles zählt als Druck


def test_gespeicherte_wahl_gilt_nach_dem_anlernen_und_ungueltiges_faellt_zurueck():
    w = schalter("ereignis", kurz="press_short", lang="press_long_release")
    w.aktionen = {"auf": {"kurz": "position:30", "lang": "fliegen"}}
    assert w.aktion("auf", "kurz") == "position:30"
    assert w.aktion("auf", "lang") == "auf"
    assert any("fliegen" in f for f in w.pruefe(1))


def test_ereignis_kurz_und_lang_aus_dem_angelernten():
    w = schalter("ereignis", kurz="press_short", lang="press_long_release")
    assert w.druck(EV, "1", "2", "press_short") == ("auf", "kurz")
    assert w.druck(EV, "1", "2", "press_long_release") == ("auf", "lang")
    assert w.druck(EV, "1", "2", "press_long_start") is None


def test_rollen_waehlen_welche_ereignisse_zaehlen():
    w = schalter("ereignis", kurz="press_short", lang="press_long_release")
    w.rollen = {"auf": {"press_short": "kurz", "press_long_start": "lang", "press_long_release": "ignorieren"}}
    assert w.druck(EV, "1", "2", "press_long_start") == ("auf", "lang")
    assert w.druck(EV, "1", "2", "press_long_release") is None
    assert w.druck(EV, "1", "2", "press_cont") is None  # nicht genannt = ignorieren


def test_mehrere_lang_rollen_werden_beanstandet():
    w = schalter("ereignis", kurz="a", lang="b")
    w.rollen = {"auf": {"b": "lang", "c": "lang"}}
    assert any("mehrere Meldungen" in f for f in w.pruefe(1))


def test_ereignis_zeit_misst_zwischen_beginn_und_ende():
    w = schalter("ereignis_zeit", beginn="press", kurz="release", lang="release", schwelle_s=1.0)
    merk: dict = {}
    assert w.druck(EV, "1", "2", "press", jetzt=10, merk=merk) is None
    assert w.druck(EV, "2", "3", "release", jetzt=10.3, merk=merk) == ("auf", "kurz")
    assert w.druck(EV, "3", "4", "press", jetzt=20, merk=merk) is None
    assert w.druck(EV, "4", "5", "release", jetzt=22, merk=merk) == ("auf", "lang")


def test_dauer_wertet_beim_loslassen_aus_oder_gleich_beim_druecken():
    w = schalter("dauer", entity=SCHALTER, quell=SCHALTER, schwelle_s=1.0)
    w.aktionen = {"auf": {"kurz": "auf", "lang": "stopp"}}
    merk: dict = {}
    assert w.druck(SCHALTER, "off", "on", jetzt=5, merk=merk) is None
    assert w.druck(SCHALTER, "on", "off", jetzt=5.4, merk=merk) == ("auf", "kurz")
    assert w.druck(SCHALTER, "off", "on", jetzt=9, merk=merk) is None
    assert w.druck(SCHALTER, "on", "off", jetzt=11, merk=merk) == ("auf", "lang")
    w.aktionen = {}  # kurz und lang tun dasselbe: sofort, nicht erst beim Loslassen, und nur einmal
    assert w.druck(SCHALTER, "off", "on", jetzt=20, merk=merk) == ("auf", "kurz")
    assert w.druck(SCHALTER, "on", "off", jetzt=23, merk=merk) is None


def test_dauer_ohne_bekannten_beginn_gibt_keinen_druck():
    w = schalter("dauer", entity=SCHALTER, quell=SCHALTER, schwelle_s=1.0)
    assert w.druck(SCHALTER, "on", "off", jetzt=5, merk={}) is None


def test_impuls_zaehlt_beim_einschalten():
    w = schalter("impuls", entity=SCHALTER, quell=SCHALTER)
    assert w.druck(SCHALTER, "off", "on") == ("auf", "kurz")
    assert w.druck(SCHALTER, "on", "off") is None


def test_rast_und_wechsel_betriebsarten():
    rast = schalter("rast", entity=SCHALTER, quell=SCHALTER)
    assert rast.betriebsart("auf") == "ein"
    assert rast.druck(SCHALTER, "off", "on") == ("auf", "kurz")
    assert rast.druck(SCHALTER, "on", "off") is None
    rast.betrieb = {"auf": "fahren"}
    assert rast.druck(SCHALTER, "on", "off") == ("auf", "los")
    rast.betrieb = {"auf": "aenderung"}
    assert rast.druck(SCHALTER, "on", "off") == ("auf", "kurz")
    wechsel = schalter("wechsel", entity=SCHALTER, quell=SCHALTER)
    assert wechsel.betriebsart("auf") == "aenderung"
    assert wechsel.druck(SCHALTER, "on", "off") == ("auf", "kurz")
    assert wechsel.druck(SCHALTER, "unavailable", "on") is None


def test_text_taster_kurz_und_lang():
    w = Wandschalter(id="w", auf_entity="sensor.t", angelernt={"auf": {
        "quell_entity": "sensor.t", "typ": "text", "kurz": "klick", "lang": "halten"}})
    assert w.druck("sensor.t", "x", "klick") == ("auf", "kurz")
    assert w.druck("sensor.t", "x", "halten") == ("auf", "lang")
    assert w.druck("sensor.t", "x", "anderes") is None


def test_eigene_entitaet_fuer_lang_ohne_anlernen():
    w = Wandschalter(id="w", auf_entity="event.kurz", auf_lang_entity="event.lang",
                     aktionen={"auf": {"lang": "stopp"}})
    assert w.druck("event.kurz", "1", "2") == ("auf", "kurz")
    assert w.druck("event.lang", "1", "2") == ("auf", "lang")
    assert w.aktion("auf", "lang") == "stopp"  # eine eigene Lang-Entität schaltet die Wahl frei
    assert ("auf", "event.lang") in w.entitaeten()


def test_speichern_und_laden_rund():
    w = schalter("ereignis", kurz="s", lang="l")
    w.aktionen = {"auf": {"kurz": "auf", "lang": "modus:schlummer"}}
    w.rollen = {"auf": {"s": "kurz"}}
    w.betrieb = {"auf": "fahren"}
    w.zu_lang_entity = "event.x"
    d = w.zu_dict()
    w2 = Wandschalter.aus_dict(d)
    assert (w2.aktionen, w2.rollen, w2.betrieb, w2.zu_lang_entity) == (w.aktionen, w.rollen, w.betrieb, "event.x")
    # kaputte Werte werden verworfen statt abzustürzen
    w3 = Wandschalter.aus_dict({"id": "w", "aktionen": {"auf": 5, "zu": {"kurz": 3, "lang": "zu"}},
                                "rollen": "x", "betrieb": {"auf": "quatsch"}})
    assert w3.aktionen == {"zu": {"lang": "zu"}} and w3.rollen == {} and w3.betrieb == {}


def test_lang_entity_zaehlt_keine_zwischenmeldungen():
    w = Wandschalter(id="w", auf_entity="event.kurz", auf_lang_entity="event.lang")
    arten = ["press_long_start", "press_long", "press_long_release"]
    assert w.druck("event.lang", "1", "2", "press_long", arten) is None
    assert w.druck("event.lang", "1", "2", "press_long_release", arten) == ("auf", "lang")


def test_rollen_gelten_nicht_ohne_anlernen():
    w = Wandschalter(id="w", auf_entity="event.neu", rollen={"auf": {"press_short": "kurz"}})
    assert w.druck("event.neu", "1", "2", "single") == ("auf", "kurz")  # alte Rollen einer anderen Entität stören nicht


def test_zeitmessung_ignoriert_einen_zu_alten_beginn():
    w = schalter("dauer", entity=SCHALTER, quell=SCHALTER, schwelle_s=1.0)
    w.aktionen = {"auf": {"kurz": "auf", "lang": "stopp"}}
    merk = {SCHALTER: 0.0}  # Loslassen ging verloren, Minuten später kommt das nächste „aus“
    assert w.druck(SCHALTER, "on", "off", jetzt=600, merk=merk) == ("auf", "kurz")


def test_wandschalter_darf_einen_gruppenmodus_schalten():
    def daten(aktion):
        wand = {"id": "w", "auf_entity": EV, "aktionen": {"auf": {"kurz": aktion}}}
        return Rollladen.aus_dict({"name": "B", "cover": {"entity_id": "cover.b"}, "standardposition": 100, "modi": [
            {"id": "manuell", "typ": "manuell", "name": "Manuell", "einstellungen": {"wandschalter": [wand]}}]})

    assert not any("gibt" in f for f in daten("modus:g_og_k").pruefe())
    assert any("gibt" in f for f in daten("modus:fehlt").pruefe())
