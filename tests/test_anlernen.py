"""Wandschalter anlernen (reine Logik): Schaltertyp aus drei Drücken je Taste."""
import pytest

from custom_components.shuttermind.logic import anlernen as a
from custom_components.shuttermind.logic.anlernen import Meldung, erkenne, erkenne_taste


def zustand(entity="binary_sensor.t", kurz=0.2, lang=3.0, kurz2=0.3):
    """Taster, der „an“ meldet, solange er gedrückt ist."""
    return {s: [Meldung(entity, t, "on", alt="off"), Meldung(entity, t + d, "off", alt="on")]
            for s, t, d in (("kurz", 0, kurz), ("lang", 10, lang), ("kurz2", 20, kurz2))}


def ereignisse(kurz, lang, kurz2=None, entity="event.t", abstand=0.7):
    folgen = {"kurz": kurz, "lang": lang, "kurz2": kurz if kurz2 is None else kurz2}
    return {s: [Meldung(entity, i * 10 + n * abstand, f"zeit{i}-{n}", e) for n, e in enumerate(folgen[s])]
            for i, s in enumerate(a.SCHRITTE)}


def einzeln(entity, werte):
    """Je Druck genau eine Meldung (``None``: bei diesem Druck keine)."""
    return {s: [] if w is None else [Meldung(entity, i * 10, w)] for i, (s, w) in enumerate(zip(a.SCHRITTE, werte))}


def test_dauer_taster():
    t = erkenne_taste(zustand())
    assert (t.typ, t.entity, t.schwelle_s, t.fertig, t.lang_erkennbar) == (a.DAUER, "binary_sensor.t", 1.65, True, True)


def test_fester_impuls_erst_nach_rueckfrage():
    schritte = zustand(kurz=0.5, lang=0.5, kurz2=0.5)
    t = erkenne_taste(schritte)
    assert (t.typ, t.fragen) == (a.UNKLAR, [a.FRAGE_LANGE_GENUG])
    assert erkenne_taste(schritte, {a.FRAGE_LANGE_GENUG: True}).typ == a.IMPULS
    assert erkenne_taste(schritte, {a.FRAGE_LANGE_GENUG: False}).wiederholen == ["lang"]


@pytest.mark.parametrize(("springt", "typ"), [(True, a.WECHSEL), (False, a.RAST)])
def test_ein_wechsel_je_druck_rast_oder_stromstoss(springt, typ):
    schritte = einzeln("switch.t", ["on", "off", "on"])
    assert erkenne_taste(schritte).fragen == [a.FRAGE_SPRINGT_ZURUECK]
    assert erkenne_taste(schritte, {a.FRAGE_SPRINGT_ZURUECK: springt}).typ == typ


def test_verlorenes_loslassen_wird_wiederholt():
    schritte = zustand()
    schritte["lang"] = schritte["lang"][:1]
    assert erkenne_taste(schritte).wiederholen == ["lang"]


def test_homematic_klassisch():
    t = erkenne_taste(ereignisse(["press_short"], ["press_long", "press_cont", "press_cont", "press_long_release"]))
    assert (t.typ, t.kurz, t.lang, t.beginn) == (a.EREIGNIS, "press_short", "press_long_release", "press_long")


def test_homematic_ip():
    t = erkenne_taste(ereignisse(["press_short"], ["press_long_start", "press_long", "press_long_release"]))
    assert (t.kurz, t.lang, t.beginn) == ("press_short", "press_long_release", "press_long_start")


def test_fremde_namen_mit_gemeinsamem_beginn():
    t = erkenne_taste(ereignisse(["initial_press", "short_release"], ["initial_press", "repeat", "long_release"]))
    assert (t.kurz, t.lang) == ("short_release", "long_release")


def test_nur_gedrueckt_und_losgelassen_ueber_die_zeit():
    schritte = ereignisse(["down", "up"], ["down", "up"], abstand=0.2)
    schritte["lang"] = [Meldung("event.t", 10, "x", "down"), Meldung("event.t", 13, "y", "up")]
    schritte = {s: [Meldung(m.entity_id, m.zeit if s == "lang" else m.zeit * 1.5, m.zustand, m.event_type)
                    for m in ms] for s, ms in schritte.items()}
    t = erkenne_taste(schritte)
    assert (t.typ, t.beginn, t.lang) == (a.EREIGNIS_ZEIT, "down", "up")
    assert 0.3 < t.schwelle_s < 3


def test_gleiche_ereignisse_ergeben_nur_eine_art():
    schritte = ereignisse(["press"], ["press"])
    assert erkenne_taste(schritte).fragen == [a.FRAGE_LANGE_GENUG]
    assert erkenne_taste(schritte, {a.FRAGE_LANGE_GENUG: True}).typ == a.EINE_ART


def test_button_kennt_nur_gedrueckt():
    t = erkenne_taste(einzeln("button.t", ["2026-01-01T10:00:00", "2026-01-01T10:00:10", "2026-01-01T10:00:20"]))
    assert (t.typ, t.lang_erkennbar, t.fertig) == (a.EINE_ART, False, True)


def test_text_sensor_und_messwerte_zaehlen_nicht():
    schritte = einzeln("sensor.aktion", ["up_single", "up_hold", "up_single"])
    for i, s in enumerate(a.SCHRITTE):
        schritte[s].append(Meldung("sensor.temperatur", i * 10 + 1, f"2{i}.5"))
    t = erkenne_taste(schritte)
    assert (t.typ, t.entity, t.kurz, t.lang) == (a.TEXT, "sensor.aktion", "up_single", "up_hold")


def test_eigene_entitaet_fuer_lang():
    schritte = einzeln("event.kurz", ["a", None, "b"])
    schritte["lang"] = [Meldung("event.lang", 10, "c")]
    t = erkenne_taste(schritte)
    assert (t.typ, t.entity, t.entity_lang) == (a.ZWEI_ENTITAETEN, "event.kurz", "event.lang")


def test_zufaellig_mitreagierender_sensor_faellt_heraus_zwei_passende_werden_gefragt():
    schritte = zustand()
    schritte["kurz"].append(Meldung("binary_sensor.bewegung", 0.1, "on", alt="off"))
    assert erkenne_taste(schritte).entity == "binary_sensor.t"
    for s, ms in zustand("binary_sensor.zweiter").items():
        schritte[s] = schritte[s] + ms
    t = erkenne_taste(schritte)
    assert (t.fragen, t.kandidaten) == ([a.FRAGE_ENTITAET], ["binary_sensor.t", "binary_sensor.zweiter"])
    assert erkenne_taste(schritte, {a.FRAGE_ENTITAET: "binary_sensor.zweiter"}).typ == a.DAUER


def test_stoerungen_werden_entfernt():
    schritte = zustand()
    schritte["kurz"] += [Meldung("binary_sensor.t", 0.05, "on", alt="off"),   # doppelt gefunkt
                         Meldung("binary_sensor.t", 1, "unavailable", alt="off"),
                         Meldung("binary_sensor.t", 2, "on", alt="unavailable"),  # nach Ausfall
                         Meldung("binary_sensor.t", 3, "off", alt="off")]
    assert erkenne_taste(schritte).schwelle_s == 1.65


def test_nichts_reagiert():
    t = erkenne_taste({})
    assert (t.typ, t.fragen, t.fertig) == (a.NICHTS, [a.FRAGE_INTEGRATION], False)


def test_ganzer_schalter():
    e = erkenne({"auf": zustand("binary_sensor.auf"), "zu": zustand("binary_sensor.zu")})
    assert e.fertig and e.unterstuetzt and not e.fragen and not e.hinweise


def test_eine_entitaet_fuer_beide_richtungen():
    auf = ereignisse(["up_short"], ["up_long"])
    e = erkenne({"auf": auf, "zu": ereignisse(["down_short"], ["down_long"])})
    assert e.hinweise == ["eine_entitaet"] and e.unterstuetzt
    e = erkenne({"auf": auf, "zu": auf})
    assert e.hinweise == ["richtungen_gleich"] and not e.unterstuetzt


def test_nur_eine_taste():
    e = erkenne({"auf": zustand()})
    assert e.fragen == [a.FRAGE_EINE_TASTE] and not e.fertig
    e = erkenne({"auf": zustand()}, {a.FRAGE_EINE_TASTE: True})
    assert e.fertig and not e.unterstuetzt
    assert erkenne({"auf": zustand()}, {a.FRAGE_EINE_TASTE: False}).unterstuetzt  # nur eine Richtung


def test_schalter_am_antrieb():
    assert erkenne({}, antrieb_gefahren=True).fragen == [a.FRAGE_AM_ANTRIEB]
    e = erkenne({}, {a.FRAGE_AM_ANTRIEB: True}, antrieb_gefahren=True)
    assert e.am_antrieb and e.fertig and e.unterstuetzt
    e = erkenne({"auf": zustand("binary_sensor.auf"), "zu": zustand("binary_sensor.zu")},
                {a.FRAGE_AM_ANTRIEB: False}, antrieb_gefahren=True)
    assert e.unterstuetzt and not e.am_antrieb


def test_bus_ereignis_wird_erkannt_aber_noch_nicht_unterstuetzt():
    e = erkenne({"auf": ereignisse(["on"], ["off_hold"], entity="bus:zha_event"),
                 "zu": ereignisse(["down"], ["down_hold"], entity="bus:zha_zwei")})
    assert e.fertig and not e.unterstuetzt


def test_schwellen_kommen_von_aussen():
    streng = a.Schwellen(min_unterschied_s=5)
    assert erkenne_taste(zustand(), schwellen=streng).fragen == [a.FRAGE_LANGE_GENUG]


def test_bleibt_an_nur_beim_schalter_selbst():
    an = lambda entity, zeit=0: Meldung(entity, zeit, "on", alt="off")
    assert a.bleibt_an([an("switch.rast")]) == ["switch.rast"]
    # Ereignis-Taster: das „an“ ist von etwas anderem im Haus
    assert a.bleibt_an([Meldung("event.hm", 0, "t", "press_short"), an("binary_sensor.bewegung", 1)]) == []
    # Taster mit „an“ und „aus“ plus fremdes Licht
    assert a.bleibt_an([an("binary_sensor.t"), Meldung("binary_sensor.t", 0.3, "off", alt="on"), an("switch.licht", 1)]) == []
    # spätere Drücke: nur Entitäten, die schon zu dieser Taste gehörten
    assert a.bleibt_an([an("switch.licht")], bisher=["switch.rast"]) == []
    assert a.bleibt_an([an("switch.rast")], bisher=["switch.rast"]) == ["switch.rast"]
