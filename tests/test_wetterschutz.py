"""Wetterschutz: reine Logik (Auslöser, Hysterese, Verzögerungen, Ausfall, Vorrang) und Ende-zu-Ende."""
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.bezeichner import attribute_intern
from custom_components.shuttermind.logic.modell import MODUS_PRUEFER
from custom_components.shuttermind.logic.wetterschutz import (
    ARTEN,
    WetterEingaben,
    WetterschutzEinstellungen,
    WetterZustand,
    bewerte,
)
from custom_components.shuttermind.verwaltung import pruefe_zentrale

from .test_manuell import BREITE, COVER, LAENGE, TZ, _daten, _id, _weiter, beobachte

T = datetime(2026, 6, 21, 15, 0, tzinfo=TZ)


def _einst(*arten, **kw):
    """Einstellungen mit den genannten Auslösern eingeschaltet (Standardwerte), optional je Auslöser überschrieben."""
    return WetterschutzEinstellungen.aus_dict({"ausloeser": [{"art": a, "aktiv": True, **kw.get(a, {})} for a in arten]})


def _nach(minuten):
    return T + timedelta(minutes=minuten)


def test_standard_alle_ausloeser_aus_in_fester_reihenfolge_und_rundreise():
    e = WetterschutzEinstellungen.aus_dict({})
    assert [a.art for a in e.ausloeser] == list(ARTEN) and not any(a.aktiv for a in e.ausloeser)
    assert e.pruefe() == [] and e.stichwort == "Hagel"
    assert WetterschutzEinstellungen.aus_dict(e.zu_dict()).zu_dict() == e.zu_dict()
    eigene = WetterschutzEinstellungen.aus_dict({"ausloeser": [{"art": "regen", "aktiv": True}, {"art": "quatsch"}]})
    assert [a.art for a in eigene.ausloeser] == ["regen", "hagel", "sturm", "gewitter"]  # eigene Reihenfolge bleibt vorn
    assert bewerte(e, WetterZustand(), T, WetterEingaben(boeen=200)).aktiv is False


def test_pruefung_auf_deutsch_und_ueber_den_modus_und_die_zentrale():
    def fehler(**d):
        return " | ".join(MODUS_PRUEFER["wetterschutz"]({"ausloeser": [d]}))

    assert "Position" in fehler(art="sturm", position=150)
    assert "nicht über der Auslöse" in fehler(art="sturm", ausloesen=40, freigeben=50)
    assert "mindestens so groß" in fehler(art="gewitter", ausloesen=20, freigeben=10)
    assert "Minuten" in fehler(art="hagel", freigeben_nach_min=-1)
    assert MODUS_PRUEFER["wetterschutz"]({"boeen_entity": "kaputt"})
    assert pruefe_zentrale({"wetter_boeen_entity": "kaputt"}) and pruefe_zentrale({"wetter_warn_entities": "x"})
    assert pruefe_zentrale({"wetter_boeen_entity": "sensor.b", "wetter_warn_entities": ["binary_sensor.w1"]}) == []


def test_sturm_mit_hysterese_und_freigabe_nach_ruhezeit():
    e, z = _einst("sturm"), WetterZustand()
    assert bewerte(e, z, T, WetterEingaben(boeen=49)).aktiv is False
    erg = bewerte(e, z, _nach(1), WetterEingaben(boeen=62))
    assert (erg.aktiv, erg.position, erg.art) == (True, 100, "sturm") and "62 km/h" in erg.grund
    assert erg.ereignisse and "ausgelöst" in erg.ereignisse[0]
    # zwischen den Schwellen (35..50): bleibt, kein Flattern
    assert bewerte(e, z, _nach(2), WetterEingaben(boeen=40)).aktiv is True
    # ruhig: die Ruhezeit (15 Min.) läuft, eine Böe dazwischen startet sie neu
    assert bewerte(e, z, _nach(3), WetterEingaben(boeen=20)).aktiv is True
    assert bewerte(e, z, _nach(10), WetterEingaben(boeen=42)).aktiv is True
    erg = bewerte(e, z, _nach(11), WetterEingaben(boeen=20))
    assert erg.naechster == _nach(26)
    assert bewerte(e, z, _nach(25), WetterEingaben(boeen=20)).aktiv is True
    erg = bewerte(e, z, _nach(26), WetterEingaben(boeen=20))
    assert erg.aktiv is False and "vorbei" in erg.ereignisse[0]


def test_ausloesen_erst_nach_der_verzoegerung():
    e, z = _einst("regen"), WetterZustand()  # Regen: 2 Min.
    erg = bewerte(e, z, T, WetterEingaben(regen=3))
    assert erg.aktiv is False and erg.naechster == _nach(2)
    assert bewerte(e, z, _nach(1), WetterEingaben(regen=0)).aktiv is False  # kurzer Schauer: Timer weg
    bewerte(e, z, _nach(2), WetterEingaben(regen=3))
    assert bewerte(e, z, _nach(3), WetterEingaben(regen=3)).aktiv is False
    assert bewerte(e, z, _nach(4), WetterEingaben(regen=3)).aktiv is True


def test_sensorausfall_haelt_den_alarm_und_loest_keinen_neuen_aus():
    e, z = _einst("sturm"), WetterZustand()
    assert bewerte(e, z, T, WetterEingaben(boeen=None)).aktiv is False
    bewerte(e, z, _nach(1), WetterEingaben(boeen=80))
    for minute in (2, 60, 600):
        assert bewerte(e, z, _nach(minute), WetterEingaben(boeen=None)).aktiv is True
    # Ausfall während der Freigabe setzt die Ruhezeit zurück
    bewerte(e, z, _nach(601), WetterEingaben(boeen=10))
    bewerte(e, z, _nach(610), WetterEingaben(boeen=None))
    assert bewerte(e, z, _nach(620), WetterEingaben(boeen=10)).aktiv is True
    assert bewerte(e, z, _nach(635), WetterEingaben(boeen=10)).aktiv is False


def test_gewitter_nur_frische_blitze_und_ausschalten_ueber_alter():
    e, z = _einst("gewitter"), WetterZustand()
    alt = WetterEingaben(blitz_km=3, blitz_zeit=T - timedelta(hours=2))
    assert bewerte(e, z, T, alt).aktiv is False  # die Station behält den letzten Wert
    frisch = WetterEingaben(blitz_km=8, blitz_zeit=T)
    erg = bewerte(e, z, T, frisch)
    assert erg.aktiv is True and erg.naechster == T + timedelta(minutes=30, seconds=1)
    assert bewerte(e, z, _nach(1), WetterEingaben(blitz_km=17, blitz_zeit=_nach(1))).aktiv is True  # 15..20 km: dazwischen
    bewerte(e, z, _nach(31 + 1), WetterEingaben(blitz_km=8, blitz_zeit=_nach(1)))  # Blitz älter als 30 Min.: Freigabe läuft
    assert bewerte(e, z, _nach(31 + 1 + 15), WetterEingaben(blitz_km=8, blitz_zeit=_nach(1))).aktiv is False


def test_mehrere_ausloeser_die_reihenfolge_bestimmt_die_position():
    daten = {"sturm": {"position": 100}, "regen": {"position": 30, "ausloesen_nach_min": 0}, "hagel": {"position": 0}}
    e, z = _einst("sturm", "regen", "hagel", **daten), WetterZustand()
    erg = bewerte(e, z, T, WetterEingaben(boeen=70, regen=5, hagel=False))
    assert (erg.art, erg.position) == ("sturm", 100)
    erg = bewerte(e, z, _nach(1), WetterEingaben(boeen=70, regen=5, hagel=True, hagel_text="Warnung: Hagel"))
    assert (erg.art, erg.position) == ("sturm", 100)  # Sturm steht in diesen Einstellungen vor Hagel
    e2, z2 = _einst("hagel", "sturm", **daten), WetterZustand()
    erg = bewerte(e2, z2, T, WetterEingaben(boeen=70, hagel=True))
    assert (erg.art, erg.position) == ("hagel", 0)


def test_abgeschalteter_ausloeser_vergisst_seinen_zustand_und_zustand_wird_gespeichert():
    e, z = _einst("sturm"), WetterZustand()
    bewerte(e, z, T, WetterEingaben(boeen=70))
    gespeichert = WetterZustand.aus_dict(z.zu_dict())
    assert bewerte(e, gespeichert, _nach(1), WetterEingaben(boeen=None)).aktiv is True  # nach Neustart noch da
    aus = WetterschutzEinstellungen.aus_dict({})
    assert bewerte(aus, gespeichert, _nach(2), WetterEingaben(boeen=70)).aktiv is False
    assert bewerte(e, gespeichert, _nach(3), WetterEingaben(boeen=40)).aktiv is False


# --- Ende zu Ende -------------------------------------------------------------------------------


JETZT = datetime(2026, 11, 27, 14, 0, tzinfo=TZ)


def _modus(**einstellungen):
    return {
        "id": "wetter", "typ": "wetterschutz", "name": "Wetterschutz", "automatik_gesteuert": False,
        "mindest_abstand_s": 0, "fenster_verhalten": {"standard": {"aktion": "ignorieren"}, "pro_zustand": {}},
        "einstellungen": einstellungen,
    }


async def _start(hass, freezer, einstellungen):
    hass.config.time_zone = "Europe/Berlin"
    hass.config.latitude, hass.config.longitude = BREITE, LAENGE
    freezer.move_to(JETZT)
    hass.states.async_set(COVER, "open", {"current_position": 50, "supported_features": 15})
    hass.states.async_set("sensor.boeen", "10")
    hass.states.async_set("binary_sensor.warnung_1", "off")
    daten = _daten()
    daten["modi"] = [_modus(**einstellungen), *daten["modi"]]  # ganz oben
    eintrag = MockConfigEntry(
        domain=DOMAIN, title="Shuttermind", data={},
        options={"mindestabstand_global_s": 0, "wetter_boeen_entity": "sensor.boeen", "wetter_warn_entities": ["binary_sensor.warnung_1"]},
        subentries_data=[ConfigSubentryData(
            data=daten, subentry_type=SUBENTRY_ROLLLADEN, title="Büro OG", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


def _texte(hass):
    return [e["text"] for e in attribute_intern(hass.states.get(_id(hass, "sensor", "protokoll")).attributes)["eintraege"]]


async def test_sturm_faehrt_haelt_bei_sensorausfall_und_gibt_wieder_frei(hass, freezer):
    schliessen = beobachte(hass, "close_cover")
    einst = {"ausloeser": [{"art": "sturm", "aktiv": True, "position": 0, "freigeben_nach_min": 5}]}
    eintrag = await _start(hass, freezer, einst)
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    assert schliessen == []  # ohne Sturm: Standardposition (auf)
    hass.states.async_set("sensor.boeen", "75")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    assert len(schliessen) == 1
    status = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    assert status["gewinner"] == "wetter" and "Sturm: 0 % (Böen 75 km/h)" in status["grund"]
    assert any("Wetterschutz Sturm ausgelöst" in t for t in _texte(hass))
    hass.states.async_set("sensor.boeen", "unavailable")
    await _weiter(hass, freezer, JETZT + timedelta(minutes=30))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] == "wetter"
    hass.states.async_set("sensor.boeen", "10")
    await _weiter(hass, freezer, JETZT + timedelta(minutes=31))
    await _weiter(hass, freezer, JETZT + timedelta(minutes=37))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] != "wetter"
    assert any("Wetterschutz Sturm vorbei" in t for t in _texte(hass))
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_hagelwarnung_mit_stichwort_andere_warnungen_zaehlen_nicht(hass, freezer):
    schliessen = beobachte(hass, "close_cover")
    eintrag = await _start(hass, freezer, {"ausloeser": [{"art": "hagel", "aktiv": True, "position": 0}]})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    hass.states.async_set("binary_sensor.warnung_1", "on", {"headline": "Amtliche Warnung vor Glätte"})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    assert attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)["gewinner"] != "wetter"
    hass.states.async_set("binary_sensor.warnung_1", "on", {"headline": "Warnung vor Gewitter", "description": "mit HAGEL und Böen"})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=40))
    a = attribute_intern(hass.states.get(_id(hass, "sensor", "status")).attributes)
    assert a["gewinner"] == "wetter" and "Warnung vor Gewitter" in a["grund"] and len(schliessen) == 1
    await hass.config_entries.async_unload(eintrag.entry_id)


async def test_wetterschutz_wirkt_bei_automatik_aus(hass, freezer):
    eintrag = await _start(hass, freezer, {"ausloeser": [{"art": "sturm", "aktiv": True}]})
    koordinator = eintrag.runtime_data["buero"]
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _id(hass, "switch", "automatik")}, blocking=True
    )
    hass.states.async_set("sensor.boeen", "90")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=30))
    assert koordinator.entscheidung.gewinner == "wetter"
    await hass.config_entries.async_unload(eintrag.entry_id)


def test_aufheben_gilt_bis_zur_freigabe_dieses_ereignisses():
    einst = _einst("sturm")
    zustand = WetterZustand()
    assert bewerte(einst, zustand, _nach(0), WetterEingaben(boeen=90)).aktiv
    assert zustand.hebe_auf() == ["sturm"] and zustand.hebe_auf() == []
    e = bewerte(einst, zustand, _nach(1), WetterEingaben(boeen=90))
    assert not e.aktiv and "aufgehoben" in e.grund
    assert not bewerte(einst, zustand, _nach(2), WetterEingaben(boeen=None)).aktiv  # Sensorausfall
    gespeichert = WetterZustand.aus_dict(zustand.zu_dict())
    assert not bewerte(einst, gespeichert, _nach(3), WetterEingaben(boeen=90)).aktiv
    bewerte(einst, gespeichert, _nach(4), WetterEingaben(boeen=5))
    bewerte(einst, gespeichert, _nach(60), WetterEingaben(boeen=5))  # Entwarnung
    assert bewerte(einst, gespeichert, _nach(61), WetterEingaben(boeen=90)).aktiv


async def test_knopf_hebt_haengenden_wetterschutz_auf(hass, freezer):
    oeffnen = beobachte(hass, "open_cover")
    eintrag = await _start(hass, freezer, {"ausloeser": [{"art": "sturm", "aktiv": True, "position": 0}]})
    await _weiter(hass, freezer, JETZT + timedelta(seconds=5))
    hass.states.async_set("sensor.boeen", "75")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=20))
    hass.states.async_set(COVER, "closed", {"current_position": 0, "supported_features": 15})
    hass.states.async_set("sensor.boeen", "unavailable")
    await _weiter(hass, freezer, JETZT + timedelta(minutes=10))
    status = _id(hass, "sensor", "status")
    assert "Sturm" in attribute_intern(hass.states.get(status).attributes)["wetterschutz"]
    vorher = len(oeffnen)
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, "button", "wetterschutz_aufheben")}, blocking=True)
    await _weiter(hass, freezer, JETZT + timedelta(minutes=11))
    a = attribute_intern(hass.states.get(status).attributes)
    assert a["wetterschutz"] is None and a["gewinner"] != "wetter"
    assert len(oeffnen) == vorher + 1  # zurück zur Standardposition
    assert any("von Hand aufgehoben" in t for t in _texte(hass))
    await hass.config_entries.async_unload(eintrag.entry_id)


def test_aufheben_laesst_eine_laufende_freigabe_weiterlaufen_und_andere_arten_greifen():
    einst = _einst("sturm", "regen")
    zustand = WetterZustand()
    bewerte(einst, zustand, _nach(0), WetterEingaben(boeen=90, regen=0))
    bewerte(einst, zustand, _nach(1), WetterEingaben(boeen=5, regen=0))  # Freigabe beginnt
    seit = zustand.je("sturm").frei_seit
    zustand.hebe_auf()
    assert seit is not None and zustand.je("sturm").frei_seit == seit
    bewerte(einst, zustand, _nach(2), WetterEingaben(boeen=5, regen=50))
    assert bewerte(einst, zustand, _nach(4), WetterEingaben(boeen=5, regen=50)).art == "regen"


async def test_ausgeschalteter_modus_wird_nicht_mit_aufgehoben(hass, freezer):
    eintrag = await _start(hass, freezer, {"ausloeser": [{"art": "sturm", "aktiv": True}]})
    k = eintrag.runtime_data["buero"]
    hass.states.async_set("sensor.boeen", "90")
    await _weiter(hass, freezer, JETZT + timedelta(seconds=30))
    await hass.services.async_call("switch", "turn_off", {"entity_id": _id(hass, "switch", "modus_wetter")}, blocking=True)
    k.wetter["wetter"].je("sturm").aktiv = True  # Zustand bleibt beim Ausschalten nicht immer leer
    await k.async_wetterschutz_aufheben()
    assert not k.wetter["wetter"].je("sturm").aufgehoben
    assert k.wetterschutz_text() is None
    await hass.config_entries.async_unload(eintrag.entry_id)
