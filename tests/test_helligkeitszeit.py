"""Zeit-Modus mit Zeitpunkt „Helligkeit“: Logik."""
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.helligkeitszeit import (
    HelligkeitsZustand,
    beobachte,
)
from custom_components.shuttermind.logic.modell import Zeitpunkt
from custom_components.shuttermind.logic.sonne import ereignis_zeiten
from custom_components.shuttermind.logic.tagesart import WERKTAG
from custom_components.shuttermind.logic.zeit import (
    Auffahren,
    Plan,
    ZeitEinstellungen,
    Zufahren,
    werte_zeit_aus,
)

TZ = ZoneInfo("Europe/Berlin")
TAG = date(2026, 12, 7)


@lru_cache(maxsize=64)
def _ereignisse(tag: date):
    return ereignis_zeiten(tag, 52.52, 13.405, TZ)


def _um(stunde, minute=0, tag=TAG):
    return datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=TZ)


def _hell(lux, **grenzen):
    return Zeitpunkt("helligkeit", str(lux), **grenzen)


def _einst(auf=None, zu=None):
    return ZeitEinstellungen(winter=Plan(
        zufahren=Zufahren(zu or _hell(20), 0), auffahren=Auffahren(True, auf or _hell(40), 100),
    ))


def _werte(einst, jetzt, zustand):
    return werte_zeit_aus(einst, jetzt, "winter", _ereignisse, lambda _t: WERKTAG, TZ, helligkeit=zustand)


def _sieh(zp, art, jetzt, lux, zustand):
    return beobachte(zp, art, jetzt, lux, _ereignisse(jetzt.date()), TZ, zustand, 5)


def test_erst_nach_der_haltedauer_und_nur_einmal():
    zustand, zp = HelligkeitsZustand(), _hell(40)
    assert _sieh(zp, "auf", _um(8), 50, zustand) == _um(8, 5)
    assert _sieh(zp, "auf", _um(8, 3), 30, zustand) is None, "Wolke: Zeit beginnt neu"
    assert _sieh(zp, "auf", _um(8, 4), 50, zustand) == _um(8, 9)
    assert not zustand.ausloeser
    _sieh(zp, "auf", _um(8, 9), 50, zustand)
    assert zustand.ausloeser == {f"auf|{TAG}": _um(8, 9)}
    _sieh(zp, "auf", _um(9), 5, zustand)
    assert zustand.ausloeser == {f"auf|{TAG}": _um(8, 9)}


def test_oeffnen_nur_vormittags_schliessen_nur_nachmittags():
    zustand = HelligkeitsZustand()
    for zeit in (_um(10), _um(10, 10)):
        _sieh(_hell(20), "zu", zeit, 1, zustand)  # Gewitter am Vormittag
    for zeit in (_um(14), _um(14, 10)):
        _sieh(_hell(40), "auf", zeit, 500, zustand)
    assert not zustand.ausloeser


def test_fruehestens_wartet_auch_wenn_es_schon_hell_ist():
    zustand, zp = HelligkeitsZustand(), _hell(40, fruehestens="08:30")
    assert _sieh(zp, "auf", _um(8), 90, zustand) == _um(8, 30)
    _sieh(zp, "auf", _um(8, 30), 90, zustand)
    assert zustand.ausloeser == {f"auf|{TAG}": _um(8, 30)}


def test_sensor_ausfall_nimmt_sonnenaufgang_erst_nach_der_haltedauer():
    zustand, zp = HelligkeitsZustand(), _hell(40)
    sonnenaufgang = _ereignisse(TAG)["sunriseStart"]
    assert _sieh(zp, "auf", _um(6), None, zustand) == sonnenaufgang
    _sieh(zp, "auf", sonnenaufgang, None, zustand)
    assert zustand.ausloeser == {f"auf|{TAG}": sonnenaufgang}


def test_meldung_oeffnet_nach_dem_ausloeser_und_bleibt_sonst_zu():
    einst, zustand = _einst(), HelligkeitsZustand()
    gestern = TAG - timedelta(days=1)
    zustand.ausloeser[f"zu|{gestern}"] = _um(16, 30, gestern)
    zustand.gesehen_bis[f"auf|{TAG}"] = _um(13, 55)
    vorher = _werte(einst, _um(9), zustand)
    assert (vorher.phase, vorher.position) == ("zu", 0)
    assert vorher.naechste_aenderung is None
    assert vorher.wartet_text == "Auffahren bei über 40 Lux"
    # trüber Tag: Sensor gesehen, nie hell genug, am Nachmittag immer noch zu
    assert _werte(einst, _um(14), zustand).phase == "zu"
    zustand.ausloeser[f"auf|{TAG}"] = _um(9, 15)
    nachher = _werte(einst, _um(9, 20), zustand)
    assert (nachher.phase, nachher.position) == ("auf", 100)
    assert nachher.wartet_text == "Zufahren bei unter 20 Lux"


def test_spaetestens_faehrt_auch_ohne_helligkeit_und_ist_die_naechste_aenderung():
    einst = _einst(auf=_hell(40, spaetestens="09:00"))
    zustand = HelligkeitsZustand()
    gestern = TAG - timedelta(days=1)
    zustand.ausloeser[f"zu|{gestern}"] = _um(16, 30, gestern)
    vorher = _werte(einst, _um(7), zustand)
    assert vorher.naechste_aenderung == _um(9)
    assert vorher.naechste_aenderung_text == "Auffahren spätestens, früher bei über 40 Lux"
    assert _werte(einst, _um(9, 1), zustand).phase == "auf"


def test_nicht_beobachteter_tag_nimmt_sonnenereignisse():
    """Home Assistant lief morgens nicht: mittags gilt trotzdem „auf“."""
    assert _werte(_einst(), _um(13), HelligkeitsZustand()).phase == "auf"


def test_gemerktes_bleibt_ueber_speichern_erhalten():
    zustand = HelligkeitsZustand(ausloeser={f"auf|{TAG}": _um(8)}, gesehen_bis={f"auf|{TAG}": _um(8)})
    assert HelligkeitsZustand.aus_dict(zustand.zu_dict()).zu_dict() == zustand.zu_dict()
    zustand.raeume_auf(TAG + timedelta(days=30))
    assert not zustand.ausloeser and not zustand.gesehen_bis


def test_pruefung_nur_im_zeit_modus_erlaubt():
    assert _einst().pruefe() == []
    assert any("Lux" in f for f in _einst(auf=Zeitpunkt("helligkeit", "abc")).pruefe())
    assert _hell(40).pruefe("Kinder"), "andere Modi kennen die Art nicht"


def _beobachte_von_bis(zp, art, von, bis, lux, zustand):
    while von <= bis:
        _sieh(zp, art, von, lux, zustand)
        von += timedelta(minutes=5)


def test_durchgehend_beobachtet_und_nie_hell_bleibt_zu():
    zustand, einst = HelligkeitsZustand(), _einst()
    gestern = TAG - timedelta(days=1)
    zustand.ausloeser[f"zu|{gestern}"] = _um(16, 30, gestern)
    _beobachte_von_bis(_hell(40), "auf", _um(6), _um(11, 55), 5, zustand)
    assert _werte(einst, _um(14), zustand).phase == "zu"


def test_luecke_am_vormittag_nimmt_den_sonnenaufgang():
    """Eine einzelne Messung frueh am Tag reicht nicht, wenn danach nichts mehr kam."""
    zustand = HelligkeitsZustand()
    gestern = TAG - timedelta(days=1)
    zustand.ausloeser[f"zu|{gestern}"] = _um(16, 30, gestern)
    _beobachte_von_bis(_hell(40), "auf", _um(6), _um(6, 30), 5, zustand)
    _sieh(_hell(40), "auf", _um(12, 30), 5, zustand)
    assert _werte(_einst(), _um(13), zustand).phase == "auf"


def test_luecke_am_abend_nimmt_den_sonnenuntergang():
    zustand = HelligkeitsZustand()
    zustand.ausloeser[f"auf|{TAG}"] = _um(8, 30)
    _beobachte_von_bis(_hell(20), "zu", _um(14), _um(15), 500, zustand)  # danach lief HA nicht
    morgen = TAG + timedelta(days=1)
    assert _werte(_einst(), _um(0, 30, morgen), zustand).phase == "zu"


def test_vorschau_sagt_keine_kuenftige_helligkeit_voraus():
    zustand = HelligkeitsZustand(stand=_um(6))
    gestern = TAG - timedelta(days=1)
    zustand.ausloeser[f"zu|{gestern}"] = _um(16, 30, gestern)
    assert _werte(_einst(), _um(13), zustand).phase == "zu"


def test_zufahren_bei_null_lux_wird_abgelehnt():
    assert any("mehr als 0 Lux" in f for f in _einst(zu=_hell(0)).pruefe())
    assert _einst(auf=_hell(0)).pruefe() == []


def test_zufahren_bei_null_in_jeder_schreibweise_abgelehnt():
    for wert in ("0.00", "00", "-0", 0):
        assert _einst(zu=_hell(wert)).pruefe(), wert
