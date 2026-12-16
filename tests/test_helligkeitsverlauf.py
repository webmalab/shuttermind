"""Helligkeitsverlauf-Grafik (Hitzeschutz, Reiter „Helligkeit“): reine Rechnung."""
from datetime import datetime
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.geometrie import Geometrie
from custom_components.shuttermind.logic.helligkeitsverlauf import SCHRITT_MIN, berechne
from custom_components.shuttermind.logic.hitzeschutz import (
    HitzeschutzEinstellungen,
    klarhimmel_lux,
)
from custom_components.shuttermind.logic.modell import Zeitpunkt

ZONE = ZoneInfo("Europe/Berlin")
JETZT = datetime(2026, 6, 21, 12, 0, tzinfo=ZONE)
BREITE, LAENGE = 52.5, 13.4  # Berlin


def _rechne(**kw):
    return berechne(HitzeschutzEinstellungen(**kw), BREITE, LAENGE, ZONE, JETZT)


def _minuten(uhrzeit):
    return int(uhrzeit[:2]) * 60 + int(uhrzeit[3:])


def _bei(erg, stunde, minute=0):
    minute_des_tages = stunde * 60 + minute
    return next(p for p in erg["punkte"] if p[0] == minute_des_tages)


def test_klarkurve_steigt_zum_mittag_und_nachts_gibt_es_keine_punkte():
    erg = _rechne()
    assert erg["schritt"] == SCHRITT_MIN
    assert erg["punkte"][0][0] > 3 * 60 and erg["punkte"][-1][0] < 23 * 60  # nur bei Sonne
    assert _bei(erg, 13)[1] > _bei(erg, 8)[1] > _bei(erg, 5, 30)[1] > 0
    assert abs(_bei(erg, 13)[1] - klarhimmel_lux(_bei(erg, 13)[3])) < 100  # dieselbe Formel wie im Hitzeschutz (Höhe gerundet)


def test_sensor_faktor_skaliert_die_kurve():
    voll, halb = _rechne(), _rechne(sensor_faktor=50)
    assert abs(_bei(halb, 13)[1] * 2 - _bei(voll, 13)[1]) <= 2


def test_aktive_zeiten_folgen_den_mindesthoehen_morgens_und_abends_getrennt():
    streng_morgens = _rechne(min_hoehe_morgens=40, min_hoehe_abends=5)
    locker = _rechne(min_hoehe_morgens=5, min_hoehe_abends=5)
    def erste(e):
        return _minuten(e["aktiv"][0][0])

    def letzte(e):
        return _minuten(e["aktiv"][-1][1])

    assert erste(streng_morgens) > erste(locker) + 60  # später am Vormittag
    assert abs(letzte(streng_morgens) - letzte(locker)) <= SCHRITT_MIN  # abends unverändert
    streng_abends = _rechne(min_hoehe_morgens=5, min_hoehe_abends=40)
    assert letzte(streng_abends) < letzte(locker) - 60 and abs(erste(streng_abends) - erste(locker)) <= SCHRITT_MIN
    assert _bei(streng_morgens, 7)[2] == 0 and _bei(streng_morgens, 13)[2] == 1


def test_zeitfenster_und_fenster_ausrichtung_begrenzen_die_aktive_zeit():
    erg = _rechne(aktiv_von=Zeitpunkt(art="uhrzeit", wert="09:30"), aktiv_bis=Zeitpunkt(art="uhrzeit", wert="17:00"))
    assert erg["aktiv"] == [["09:30", "17:00"]]
    # Nordfenster: die Sonne scheint im Sommer nur früh und spät auf die Nordseite
    nord = _rechne(geometrie=Geometrie(ausrichtung=0))
    assert _bei(nord, 13)[2] == 0
    assert all(not (s[0] <= "11:00" <= s[1]) for s in nord["aktiv"])


def test_polarer_tag_ohne_sonne_liefert_leere_liste():
    erg = berechne(HitzeschutzEinstellungen(), 80.0, 10.0, ZONE, datetime(2026, 12, 21, 12, 0, tzinfo=ZONE))
    assert erg["punkte"] == [] and erg["aktiv"] == []


def test_aktiv_stimmt_mit_dem_echten_hitzeschutz_ueberein():
    """Gleichlauf mit hitzeschutz._bewerte: aktiv genau dann, wenn der Hitzeschutz nicht wegen Sonne/Zeit passt."""
    from datetime import timedelta

    from custom_components.shuttermind.logic.geometrie import Verschattung
    from custom_components.shuttermind.logic.hitzeschutz import (
        HitzeEingaben,
        HitzeZustand,
        bewerte,
    )
    from custom_components.shuttermind.logic.sonne import sonnenstand

    einst = HitzeschutzEinstellungen(
        min_hoehe_morgens=20, min_hoehe_abends=12,
        geometrie=Geometrie(ausrichtung=200, verschattungen=[Verschattung(typ="einfach", name="Dach", hoehe=1.0, tiefe=0.6)]),
    )
    erg = berechne(einst, BREITE, LAENGE, ZONE, JETZT)
    gleich = 0
    for minute, _klar, aktiv, _h in erg["punkte"]:
        zeit = datetime(2026, 6, 21, minute // 60, minute % 60, tzinfo=ZONE)
        hoehe, az = sonnenstand(zeit, BREITE, LAENGE)
        from custom_components.shuttermind.logic.geometrie import pruefe_sonne

        p = pruefe_sonne(einst.geometrie, hoehe, az)
        ein = HitzeEingaben(
            lux=80000, innen=30, aussen=30, sonnenhoehe=hoehe, sonnenrichtung=az,
            einstrahlung=p.einstrahlung, verschattet=p.verschattet, verschatter=p.verschatter,
        )
        status = bewerte(einst, HitzeZustand(), zeit + timedelta(0), ein).status
        wirkt = status not in ("nacht", "keine_sonne", "verschattet", "zu_tief", "ausserhalb_zeit")
        assert wirkt == bool(aktiv), (minute, status, aktiv)
        gleich += 1
    assert gleich > 50
    assert any(p[2] for p in erg["punkte"]) and not all(p[2] for p in erg["punkte"])
