"""Hitzeschutz: reine Logik (Klarheit, Hysterese, Verzögerungen, Temperaturen, Nacht, Startup, Zeitfenster)."""
from datetime import datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

from custom_components.shuttermind.logic.hitzeschutz import (
    HitzeEingaben,
    HitzeschutzEinstellungen,
    HitzeZustand,
    bewerte,
    klarhimmel_lux,
)
from custom_components.shuttermind.logic.modell import Rollladen, Zeitpunkt

TZ = ZoneInfo("Europe/Berlin")


def _t(stunde, minute=0):
    return datetime(2026, 6, 21, stunde, minute, tzinfo=TZ)


def _einst(**kw):
    return HitzeschutzEinstellungen(**kw)


def _lux(prozent, hoehe=50, einst=None):
    """Helligkeit, die bei dieser Sonnenhöhe ``prozent`` Klarheit ergibt."""
    return (einst or _einst()).klar_lux(hoehe) * prozent / 100


def _ein(klarheit=80, innen=25, aussen=26, hoehe=50, **kw):
    return HitzeEingaben(lux=_lux(klarheit, hoehe), innen=innen, aussen=aussen, sonnenhoehe=hoehe, sonnenrichtung=180, **kw)


# --- Klarhimmel-Modell ----------------------------------------------------------------------------


def test_klarhimmel_ist_null_unter_dem_horizont_stetig_und_waechst_mit_der_sonnenhoehe():
    assert klarhimmel_lux(0) == 0 and klarhimmel_lux(-10) == 0
    werte = [klarhimmel_lux(h) for h in range(1, 91)]
    assert all(b > a for a, b in pairwise(werte))  # streng steigend
    assert max(abs(b - a) for a, b in pairwise(werte)) < 8000  # keine Sprünge
    assert 45000 < klarhimmel_lux(30) < 65000  # grob plausibel für klaren Himmel
    assert 80000 < klarhimmel_lux(60) < 120000


# --- Einstellungen ------------------------------------------------------------------------------


def test_standard_ist_gueltig_und_rundreise_ignoriert_alte_regeln():
    e = HitzeschutzEinstellungen.aus_dict({})
    assert e.position == 5 and (e.schwelle_innen, e.schwelle_aussen) == (22, 20)
    assert (e.zu_klarheit, e.auf_klarheit, e.sensor_faktor) == (65, 45, 100)
    assert (e.min_hoehe_morgens, e.min_hoehe_abends) == (5, 5) and e.aktiv_von is None and e.aktiv_bis is None
    assert e.pruefe() == []
    assert HitzeschutzEinstellungen.aus_dict(e.zu_dict()).zu_dict() == e.zu_dict()
    alt = HitzeschutzEinstellungen.aus_dict({"regeln": [{"zu_lux": 1}], "bewoelkung_entity": "weather.x", "position": 7})
    assert alt.position == 7 and "regeln" not in alt.zu_dict() and "bewoelkung_entity" not in alt.zu_dict()


def test_zeitfenster_wird_gelesen_und_geprueft():
    e = HitzeschutzEinstellungen.aus_dict({"aktiv_von": {"art": "uhrzeit", "wert": "09:30"}, "aktiv_bis": None})
    assert e.aktiv_von == Zeitpunkt(art="uhrzeit", wert="09:30") and e.aktiv_bis is None
    assert HitzeschutzEinstellungen.aus_dict(e.zu_dict()).zu_dict() == e.zu_dict()
    kaputt = HitzeschutzEinstellungen.aus_dict({"aktiv_von": {"art": "uhrzeit", "wert": "25:99"}})
    assert any("Aktiv ab" in f for f in kaputt.pruefe())


def test_pruefung_auf_deutsch():
    texte = " | ".join(HitzeschutzEinstellungen(
        position=150, schwelle_innen=999, verzoegerung_zu_min=-1, innen_temp_entity="kaputt",
        zu_klarheit=40, auf_klarheit=50, sensor_faktor=1, min_hoehe_morgens=95, min_hoehe_abends=-3,
    ).pruefe())
    for erwartet in (
        "Position muss zwischen 0 und 100", "Innentemperatur-Schwelle", "Verzögerung Zufahren",
        "ungültige Entität", "Hysterese", "Sensor-Faktor", "Mindest-Sonnenhöhe morgens", "Mindest-Sonnenhöhe abends",
    ):
        assert erwartet in texte, erwartet
    assert any("Klarheit" in f for f in HitzeschutzEinstellungen(zu_klarheit=0).pruefe())
    rollladen = Rollladen.aus_dict({
        "name": "X", "cover": {"entity_id": "cover.x"},
        "modi": [{"id": "h", "typ": "hitzeschutz", "name": "Hitzeschutz", "einstellungen": {"position": 500}}],
    })
    assert any("Hitzeschutz" in f and "Position" in f for f in rollladen.pruefe())
    schlecht = HitzeschutzEinstellungen.aus_dict({"geometrie": {"ausrichtung": 400}})
    assert any("Ausrichtung" in f for f in schlecht.pruefe())


# --- Bewertung ----------------------------------------------------------------------------------------


def test_zufahren_erst_nach_verzoegerung_und_nur_mit_beiden_temperaturen():
    einst, z = _einst(), HitzeZustand()
    e = bewerte(einst, z, _t(12), _ein(), )
    assert (e.aktiv, e.status) == (False, "wartet_zu") and e.naechster == _t(12, 5)
    assert bewerte(einst, z, _t(12, 4), _ein()).aktiv is False
    e = bewerte(einst, z, _t(12, 5), _ein())
    assert (e.aktiv, e.position, e.status) == (True, 5, "zugefahren")
    assert "Klarheit" in e.grund and z.protokoll[-1]["ereignis"] == "zugefahren"
    for innen, aussen in ((20, 26), (25, 18), (20, 18)):  # eine oder beide Temperaturen zu niedrig
        z2 = HitzeZustand()
        bewerte(_einst(), z2, _t(12), _ein(innen=innen, aussen=aussen))
        e = bewerte(_einst(), z2, _t(12, 30), _ein(innen=innen, aussen=aussen))
        assert e.aktiv is False and e.status == "bereit" and "Temperaturen" in e.grund


def test_ergebnis_nennt_klarheit_und_schwellen_zur_anzeige():
    einst = _einst()
    e = bewerte(einst, HitzeZustand(), _t(12), _ein(klarheit=80))
    assert abs(e.klarheit - 80) < 0.01
    assert abs(e.lux_klar - einst.klar_lux(50)) < 0.01
    assert abs(e.schwelle_zu_lux - e.lux_klar * 0.65) < 0.01 and abs(e.schwelle_auf_lux - e.lux_klar * 0.45) < 0.01
    nacht = bewerte(einst, HitzeZustand(), _t(2), HitzeEingaben(lux=0, innen=20, aussen=15, sonnenhoehe=-20))
    assert nacht.klarheit is None and nacht.lux_klar is None


def test_sensor_faktor_gleicht_den_sensor_aus():
    # Der Sensor misst nur 70 % von dem, was das Modell erwartet: mit Faktor 70 gilt die Messung als 100 % klar
    einst = _einst(sensor_faktor=70)
    e = bewerte(einst, HitzeZustand(), _t(12), HitzeEingaben(lux=klarhimmel_lux(50) * 0.7, innen=25, aussen=26, sonnenhoehe=50))
    assert abs(e.klarheit - 100) < 0.01


def test_hysterese_unterbrechung_startet_die_verzoegerung_neu():
    einst, z = _einst(), HitzeZustand()
    bewerte(einst, z, _t(12), _ein())
    bewerte(einst, z, _t(12, 3), _ein(klarheit=55))  # Zwischenbereich der Hysterese (45..65 %)
    e = bewerte(einst, z, _t(12, 6), _ein())  # beginnt neu
    assert e.aktiv is False and e.naechster == _t(12, 11)


def test_entspannen_nach_eigener_verzoegerung_und_zwischenbereich_haelt_zu():
    einst, z = _einst(), HitzeZustand()
    bewerte(einst, z, _t(12), _ein())
    assert bewerte(einst, z, _t(12, 5), _ein()).aktiv is True
    e = bewerte(einst, z, _t(13), _ein(klarheit=30))  # unter „entspannen unter“
    assert (e.aktiv, e.status) == (True, "entspannt_bald") and e.naechster == _t(13, 5)
    e = bewerte(einst, z, _t(13, 5), _ein(klarheit=55))  # Zwischenbereich: Timer zurück, bleibt zu
    assert e.aktiv is True and e.status == "zugefahren"
    bewerte(einst, z, _t(13, 6), _ein(klarheit=30))
    e = bewerte(einst, z, _t(13, 16), _ein(klarheit=30))
    assert e.aktiv is False and z.protokoll[-1]["ereignis"] == "entspannt"


def test_zugefahren_bleibt_bei_kalten_temperaturen_solange_es_hell_ist():
    einst, z = _einst(), HitzeZustand()
    bewerte(einst, z, _t(12), _ein())
    bewerte(einst, z, _t(12, 5), _ein())
    assert bewerte(einst, z, _t(15), _ein(innen=19, aussen=18)).aktiv is True


def test_fehlende_daten_tun_nichts():
    einst, z = _einst(), HitzeZustand()
    bewerte(einst, z, _t(12), _ein())
    bewerte(einst, z, _t(12, 5), _ein())
    for ein in (
        HitzeEingaben(lux=None, innen=25, aussen=26, sonnenhoehe=50),
        HitzeEingaben(lux=_lux(80), innen=None, aussen=26, sonnenhoehe=50),
        HitzeEingaben(lux=_lux(80), innen=25, aussen=None, sonnenhoehe=50),
    ):
        e = bewerte(einst, z, _t(13), ein)
        assert e.status == "daten" and e.aktiv is False
    assert bewerte(einst, z, _t(13), HitzeEingaben(sonnenhoehe=None)).status == "daten"


def test_nacht_setzt_den_zustand_zurueck():
    einst, z = _einst(), HitzeZustand()
    bewerte(einst, z, _t(12), _ein())
    bewerte(einst, z, _t(12, 5), _ein())
    e = bewerte(einst, z, _t(23), HitzeEingaben(lux=0, innen=25, aussen=26, sonnenhoehe=-5))
    assert e.status == "nacht" and not z.zugefahren and z.protokoll[-1]["grund"] == "Sonne unter dem Horizont"


def test_keine_sonne_am_fenster_wie_zu_dunkel_ohne_flattern():
    einst, z = _einst(), HitzeZustand()
    bewerte(einst, z, _t(12), _ein())
    bewerte(einst, z, _t(12, 5), _ein())
    e = bewerte(einst, z, _t(12, 8), _ein(einstrahlung=False))
    assert (e.aktiv, e.status) == (True, "entspannt_bald") and e.naechster == _t(12, 13)
    bewerte(einst, z, _t(12, 9), _ein())  # Sonne kommt zurück: bleibt zugefahren
    assert z.zugefahren
    bewerte(einst, z, _t(12, 20), _ein(verschattet=True, verschatter="Nachbarhaus"))
    e = bewerte(einst, z, _t(12, 25), _ein(verschattet=True, verschatter="Nachbarhaus"))
    assert e.aktiv is False and e.status == "verschattet" and "Nachbarhaus" in e.grund


def test_startup_verkuerzt_die_verzoegerung():
    einst = _einst(startup_fenster_min=10, startup_verzoegerung_min=0)
    e = bewerte(einst, HitzeZustand(), _t(12), _ein(startup_seit=_t(11, 55)))
    assert e.aktiv is True  # Startphase: sofort
    assert bewerte(einst, HitzeZustand(), _t(12), _ein(startup_seit=_t(11, 30))).aktiv is False  # Fenster vorbei


# --- Kein Flattern am Abend (der Anlass der Umstellung) ---------------------------------------------


def test_klarer_abend_flattert_nicht_obwohl_die_helligkeit_stark_faellt():
    einst, z = _einst(), HitzeZustand()
    ereignisse = []
    zeit, hoehe = _t(16), 40.0
    bewerte(einst, z, zeit, _ein(klarheit=75, hoehe=hoehe))
    bewerte(einst, z, zeit + timedelta(minutes=5), _ein(klarheit=75, hoehe=hoehe))
    assert z.zugefahren
    for i in range(1, 25):  # zwei Stunden, die Sonne sinkt von 40 auf ca. 8 Grad, der Himmel bleibt gleich klar
        hoehe = 40 - i * 1.3
        zeit = _t(16) + timedelta(minutes=10 * i)
        e = bewerte(einst, z, zeit, HitzeEingaben(
            lux=_lux(75, hoehe), innen=25, aussen=26, sonnenhoehe=hoehe, sonnenrichtung=270,
        ))
        ereignisse.append((e.status, z.zugefahren))
    assert all(zu for _status, zu in ereignisse), ereignisse  # nie entspannt
    assert not any(eintrag["ereignis"] == "entspannt" for eintrag in z.protokoll)


def test_gleichbleibende_klarheit_im_zwischenbereich_loest_nichts_aus():
    einst, z = _einst(), HitzeZustand()
    for i in range(20):
        hoehe = 55 - i * 2.0
        bewerte(einst, z, _t(14) + timedelta(minutes=10 * i), HitzeEingaben(
            lux=_lux(55, hoehe), innen=25, aussen=26, sonnenhoehe=hoehe, sonnenrichtung=250,
        ))
    assert not z.zugefahren and z.protokoll == []


# --- Mindest-Sonnenhöhe morgens/abends und Zeitfenster -------------------------------------------------


def test_mindest_sonnenhoehe_getrennt_fuer_morgens_und_abends():
    einst = _einst(min_hoehe_morgens=15, min_hoehe_abends=5)
    morgens = HitzeEingaben(lux=_lux(80, 10), innen=25, aussen=26, sonnenhoehe=10, sonnenrichtung=100)
    abends = HitzeEingaben(lux=_lux(80, 10), innen=25, aussen=26, sonnenhoehe=10, sonnenrichtung=260)
    e = bewerte(einst, HitzeZustand(), _t(8), morgens)
    assert e.status == "zu_tief" and "morgens" in e.grund
    e = bewerte(einst, HitzeZustand(), _t(19), abends)
    assert e.status == "wartet_zu"  # abends reicht schon 5 Grad
    morgens.sonnenhoehe, morgens.lux = 16, _lux(80, 16)
    assert bewerte(einst, HitzeZustand(), _t(9), morgens).status == "wartet_zu"


def test_zu_tiefe_sonne_entspannt_erst_nach_der_verzoegerung():
    einst, z = _einst(min_hoehe_abends=8), HitzeZustand()
    bewerte(einst, z, _t(16), _ein(klarheit=80))
    bewerte(einst, z, _t(16, 5), _ein(klarheit=80))
    assert z.zugefahren
    tief = HitzeEingaben(lux=_lux(80, 6), innen=25, aussen=26, sonnenhoehe=6, sonnenrichtung=280)
    e = bewerte(einst, z, _t(19), tief)
    assert (e.aktiv, e.status) == (True, "entspannt_bald") and e.naechster == _t(19, 5)
    e = bewerte(einst, z, _t(19, 5), tief)
    assert e.aktiv is False and e.status == "zu_tief" and not z.zugefahren


def test_zeitfenster_aktiv_von_und_bis():
    einst = _einst()
    ein = lambda: _ein(zeit_von=_t(9, 30), zeit_bis=_t(18))
    assert bewerte(einst, HitzeZustand(), _t(9), ein()).status == "ausserhalb_zeit"
    assert bewerte(einst, HitzeZustand(), _t(9, 30), ein()).status == "wartet_zu"
    assert bewerte(einst, HitzeZustand(), _t(18, 1), ein()).status == "ausserhalb_zeit"
    # nur eine Grenze gesetzt
    assert bewerte(einst, HitzeZustand(), _t(9), _ein(zeit_von=_t(9, 30))).status == "ausserhalb_zeit"
    assert bewerte(einst, HitzeZustand(), _t(23), _ein(zeit_bis=_t(18))).status == "ausserhalb_zeit"
    assert bewerte(einst, HitzeZustand(), _t(12), _ein()).status == "wartet_zu"


def test_zustand_rundreise_und_vergessen():
    z = HitzeZustand()
    bewerte(_einst(), z, _t(12), _ein())
    bewerte(_einst(), z, _t(12, 5), _ein())
    kopie = HitzeZustand.aus_dict(z.zu_dict())
    assert kopie.zu_dict() == z.zu_dict()
    z.vergiss_alles(_t(13), "Reset")
    assert not z.zugefahren and z.ueber_seit is None and z.protokoll[-1]["grund"] == "Reset"


def test_protokoll_ist_begrenzt():
    z = HitzeZustand()
    for i in range(50):
        z.logge(_t(12) + timedelta(minutes=i), "zugefahren", f"Grund {i}")
    assert len(z.protokoll) == 30 and z.protokoll[-1]["grund"] == "Grund 49"


# --- Temperatur-Hysterese (optional) --------------------------------------------------------------


def _zugefahren(einst, z):
    bewerte(einst, z, _t(12), _ein())
    return bewerte(einst, z, _t(12, 6), _ein())


def test_temperatur_hysterese_ist_standardmaessig_aus_und_wird_geprueft():
    e = HitzeschutzEinstellungen.aus_dict({})
    assert e.halten_innen is None and e.halten_aussen is None and e.pruefe() == []
    assert HitzeschutzEinstellungen.aus_dict({"halten_innen": 21, "halten_aussen": 19}).pruefe() == []
    assert any("unter der Zufahr-Schwelle" in f for f in HitzeschutzEinstellungen.aus_dict({"halten_innen": 22}).pruefe())
    assert any("Haltewert" in f for f in HitzeschutzEinstellungen.aus_dict({"halten_aussen": 99}).pruefe())
    assert HitzeschutzEinstellungen.aus_dict({"halten_innen": 21}).zu_dict()["halten_innen"] == 21


def test_ohne_hysterese_haelt_der_hitzeschutz_auch_bei_kuehler_luft():
    e, z = _einst(), HitzeZustand()
    assert _zugefahren(e, z).status == "zugefahren"
    kalt = _ein(innen=15, aussen=10)  # hell bleibt es, nur die Temperaturen fallen
    assert bewerte(e, z, _t(13), kalt).status == "zugefahren"
    assert bewerte(e, z, _t(14), kalt).status == "zugefahren"


def test_mit_hysterese_entspannt_der_hitzeschutz_erst_nach_der_verzoegerung_wenn_es_zu_kuehl_wird():
    e, z = _einst(halten_innen=20, halten_aussen=18), HitzeZustand()
    assert _zugefahren(e, z).status == "zugefahren"
    # Innen zwischen Haltewert (20) und Zufahr-Schwelle (22): bleibt zu – das ist die Hysterese
    assert bewerte(e, z, _t(13), _ein(innen=21)).status == "zugefahren"
    # Innen unter dem Haltewert: Verzögerung läuft, dann wird entspannt
    erg = bewerte(e, z, _t(13, 10), _ein(innen=19))
    assert erg.status == "entspannt_bald" and "zu kühl" in erg.grund and erg.naechster == _t(13, 15)
    assert bewerte(e, z, _t(13, 14), _ein(innen=19)).aktiv is True
    erg = bewerte(e, z, _t(13, 15), _ein(innen=19))
    assert erg.aktiv is False and z.zugefahren is False and "zu kühl" in str(z.protokoll[-1])
    # danach fährt er bei gleicher Lage nicht sofort wieder zu (Innen 19 < 22), auch nicht bei 21
    assert bewerte(e, z, _t(13, 20), _ein(innen=21)).status == "bereit"


def test_kurze_kuehle_unterbrechung_startet_die_verzoegerung_neu():
    e, z = _einst(halten_aussen=18), HitzeZustand()
    _zugefahren(e, z)
    assert bewerte(e, z, _t(13), _ein(aussen=17)).status == "entspannt_bald"
    assert bewerte(e, z, _t(13, 3), _ein(aussen=24)).status == "zugefahren"  # wieder warm: Timer weg
    assert bewerte(e, z, _t(13, 5), _ein(aussen=17)).status == "entspannt_bald"
    assert bewerte(e, z, _t(13, 8), _ein(aussen=17)).aktiv is True  # erst 5 Min. nach dem *neuen* Beginn
    assert bewerte(e, z, _t(13, 10), _ein(aussen=17)).aktiv is False


def test_hysterese_wirkt_nur_im_zugefahrenen_zustand():
    e, z = _einst(halten_innen=20), HitzeZustand()
    # nicht zugefahren: Innen 21 liegt unter der Zufahr-Schwelle (22) – wartet nicht, ist „bereit“
    assert bewerte(e, z, _t(12), _ein(innen=21)).status == "bereit"


def test_nie_auffahren_haelt_die_tiefere_position():
    e, z = _einst(position=30, nie_auffahren=True, verzoegerung_zu_min=0), HitzeZustand()
    assert HitzeschutzEinstellungen.aus_dict(e.zu_dict()).nie_auffahren is True
    tiefer = bewerte(e, z, _t(12), _ein(position=0))
    assert tiefer.aktiv and tiefer.position == 0 and "nie weiter auffahren" in tiefer.grund
    assert bewerte(e, z, _t(12, 1), _ein(position=100)).position == 30
    assert bewerte(e, z, _t(12, 2), _ein(position=None)).position == 30  # Cover ohne Position
    assert bewerte(_einst(position=30, verzoegerung_zu_min=0), HitzeZustand(), _t(12), _ein(position=0)).position == 30
