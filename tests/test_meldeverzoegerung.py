# ruff: noqa: F811
"""Verzögerung der Rückmeldung: Antriebe, deren Position nur abgefragt wird (FRITZ!Box alle 30 Sekunden).

Beispiel: kein „öffnet/schließt“,
erst ein Zwischenwert, 30 Sekunden später der Endwert.
"""
from datetime import timedelta

from custom_components.shuttermind.const import DOMAIN

from .test_handbedienung_erkennung import _abends_zu, _meldungen, _pause
from .test_manuell import _weiter, start  # noqa: F401
from .test_schlummer_e2e import _daten, _latch, _t


def _fritzbox(verzoegerung=None):
    daten = _daten()
    if verzoegerung is not None:
        daten["cover"]["meldeverzoegerung_s"] = verzoegerung
    return daten


def _koordinator(hass):
    return next(iter(hass.config_entries.async_entries(DOMAIN)[0].runtime_data.values()))


def _hand_erkannt(hass):
    return any("Handbedienung erkannt" in e["text"] for e in _koordinator(hass).protokoll)


async def _spaete_rueckmeldung(hass, freezer):
    """Befehl um 20:01; Zwischenwert nach 30 s, Endwert erst nach 75 s (nach der nächsten Abfrage)."""
    befehl = _t(27, 20, 1)
    await _weiter(hass, freezer, befehl + timedelta(seconds=30))
    await _meldungen(hass, ("open", 40))
    await _weiter(hass, freezer, befehl + timedelta(seconds=75))
    await _meldungen(hass, ("closed", 0))
    await _weiter(hass, freezer, _t(27, 20, 5))


async def test_ohne_verzoegerung_gilt_der_spaete_endwert_als_handbedienung(hass, freezer, start):
    await _abends_zu(hass, freezer, start, _fritzbox())
    await _spaete_rueckmeldung(hass, freezer)
    assert _hand_erkannt(hass)


async def test_mit_verzoegerung_gehoert_der_spaete_endwert_zur_eigenen_fahrt(hass, freezer, start):
    schliessen, oeffnen = await _abends_zu(hass, freezer, start, _fritzbox(30))
    await _spaete_rueckmeldung(hass, freezer)
    assert not _hand_erkannt(hass) and not _pause(hass) and _latch(hass).state == "set"
    assert len(schliessen) == 1 and oeffnen == []
    # bewegt, aber nie „öffnet/schließt“ gemeldet: das weiß der Koordinator jetzt
    assert _koordinator(hass).meldet_fahrstatus is False


async def test_handbedienung_nach_der_verlaengerten_fahrt_wird_erkannt(hass, freezer, start):
    await _abends_zu(hass, freezer, start, _fritzbox(30))
    await _spaete_rueckmeldung(hass, freezer)
    await _meldungen(hass, ("open", 60))
    await _weiter(hass, freezer, _t(27, 20, 6))
    assert _latch(hass).state == "clear"


async def test_fahrtkontrolle_wartet_die_verzoegerung_ab(hass, freezer, start):
    await _abends_zu(hass, freezer, start, _fritzbox(30))
    k = _koordinator(hass)
    assert k._pruefung_um is not None
    warten = (k._pruefung_um - _t(27, 20, 1)).total_seconds()
    assert k.zentrale.verifikation_s + 30 <= warten <= k.zentrale.verifikation_s + 33
