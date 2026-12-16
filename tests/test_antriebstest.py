"""Antriebstest (reine Logik): Ablauf, Aufzeichnung und Vorschläge.

Typische Meldemuster: FRITZ!Box (Position nur alle 30 s,
kein „öffnet/schließt“) und Velux an der KLF200 (Sprung auf „offen 100 %“ und zurück ohne Befehl).
"""
import re
from datetime import datetime, timedelta

from custom_components.shuttermind.logic.antriebstest import (
    _TEXT,
    ANLAUF_S,
    Antriebstest,
)
from custom_components.shuttermind.logic.sprache import setze_sprache
from custom_components.shuttermind.logic.texte_en import EN

T0 = datetime(2026, 12, 9, 10, 0, 0)


class Uhr:
    def __init__(self, test: Antriebstest):
        self.test, self.t, self.aktionen = test, T0, []

    def bei(self, s: float) -> datetime:
        self.t = self.t + timedelta(seconds=s)
        return self.t

    def melde(self, nach_s: float, zustand: str, position=None):
        self.aktionen += self.test.cover(self.bei(nach_s), zustand, position)

    def timer(self, nach_s: float):
        self.aktionen += self.test.zeit(self.bei(nach_s))

    def gesendet(self):
        return [(a.wert, a.daten) for a in self.aktionen if a.art == "sende"]

    def fremd(self):
        return [a.wert for a in self.aktionen if a.art == "fremd"]


def _fritzbox_fahrt(uhr: Uhr, start: int, zwischen: int, ziel: int):
    """Abfrage alle 30 s: Zwischenwert nach 12 s, Endwert 30 s später, dann Ruhe."""
    uhr.melde(12, "open", zwischen)
    uhr.melde(30, "closed" if ziel == 0 else "open", ziel)
    uhr.timer(5)  # Ruhe nach der Ankunft


def test_fritzbox_ohne_fahrstatus_schlaegt_verzoegerung_und_fahrzeiten_vor():
    test = Antriebstest(position_testen=True, beobachten_s=120, einstellung={"position": "auto", "fahrstatus": "auto"})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    assert test.phase == "zu" and uhr.gesendet() == [("close_cover", None)]
    _fritzbox_fahrt(uhr, 100, 65, 0)  # 35 % in 12 s: ganzer Weg etwa 34 s
    assert test.phase == "auf"
    _fritzbox_fahrt(uhr, 0, 36, 100)
    assert test.phase == "position"
    assert uhr.gesendet()[-1] == ("set_cover_position", {"position": 50})
    uhr.melde(12, "open", 62)
    uhr.melde(30, "open", 50)
    uhr.timer(5)
    assert test.phase == "zurueck"
    uhr.melde(30, "open", 100)
    uhr.timer(5)
    assert test.phase == "beobachten"
    uhr.timer(120)
    assert test.status == "fertig"
    e = test.ergebnis
    assert e["fahrstatus"] is False and e["meldeabstand_s"] == 30 and e["spruenge"] == 0
    assert e["fahrzeit_zu_s"] == 34.3 and e["fahrzeit_auf_s"] == 33.3
    vorschlaege = {v["feld"]: v["wert"] for v in e["vorschlaege"]}
    assert vorschlaege == {
        "meldeverzoegerung_s": 30, "fahrzeit_zu_s": 38, "fahrzeit_auf_s": 37,
        # leere bzw. alte „auto“-Felder bekommen immer einen Vorschlag; ohne STOP in HA: „nein“
        "fahrstatus": "nein", "position": "ja", "stopp": "nein",
    }


def test_endlage_ein_prozent_daneben_wird_als_hinweis_genannt():
    test = Antriebstest()
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.melde(12, "open", 60)
    uhr.melde(30, "open", 1)  # Küche EG: bleibt auf 1 % statt „zu“
    uhr.timer(5)
    _fritzbox_fahrt(uhr, 1, 40, 100)
    uhr.timer(120)
    assert any("ganz zu als 1 %" in h for h in test.ergebnis["hinweise"])


def test_mit_fahrstatus_keine_verzoegerung_und_gemessene_fahrzeit():
    test = Antriebstest(einstellung={
        "fahrzeit_zu_s": 22, "fahrzeit_auf_s": 30,
        "fahrstatus": "ja", "position": "nein", "stopp": "nein", "handbedienung": "rueckmeldung",
    })
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.melde(1, "closing", 100)
    uhr.melde(10, "closing", 50)
    uhr.melde(9, "closed", 0)  # 20 s
    uhr.timer(5)
    uhr.melde(1, "opening", 0)
    uhr.melde(26, "open", 100)  # 27 s
    uhr.timer(5)
    uhr.timer(120)
    e = test.ergebnis
    assert e["fahrstatus"] is True and e["fahrzeit_zu_s"] == 20 and e["fahrzeit_auf_s"] == 27
    # gespeicherte Zeiten passen (Abweichung unter 15 %): kein Vorschlag
    assert e["vorschlaege"] == []
    assert test.text == "Fertig: Die Einstellungen passen."


def test_vorbereitung_wenn_nicht_ganz_offen_und_invertiert():
    test = Antriebstest(invertiert=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 40)
    assert test.phase == "vorbereitung" and uhr.gesendet() == [("open_cover", None)]
    uhr.melde(20, "open", 0)  # invertiert: 0 % = offen
    uhr.timer(5)
    assert test.phase == "zu" and uhr.gesendet()[-1] == ("close_cover", None)
    assert test.abschnitte["zu"].ziel == 100


def test_ohne_jede_meldung_bricht_der_test_ab_und_stoppt():
    test = Antriebstest()
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.timer(ANLAUF_S)
    assert test.status == "fehler" and "nichts gemeldet" in test.text
    assert uhr.gesendet()[-1] == ("stop_cover", None) and uhr.aktionen[-1].art == "ende"


def test_kann_keine_position_schlaegt_nein_vor():
    test = Antriebstest(position_testen=True, einstellung={"position": "auto"})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _fritzbox_fahrt(uhr, 100, 60, 0)
    _fritzbox_fahrt(uhr, 0, 40, 100)
    uhr.melde(20, "closed", 0)  # fährt bei 50 % ganz zu
    uhr.timer(200)  # Frist für die Position verstrichen
    assert test.phase == "zurueck"
    _fritzbox_fahrt(uhr, 0, 40, 100)
    uhr.timer(120)
    vorschlaege = {v["feld"]: v["wert"] for v in test.ergebnis["vorschlaege"]}
    assert vorschlaege["position"] == "nein"


def test_handbedienung_gemeldet_oder_nicht():
    for melden, erwartet in ((True, "rueckmeldung"), (False, "befehle")):
        test = Antriebstest(hand=True, einstellung={"handbedienung": "befehle" if melden else "rueckmeldung"})
        uhr = Uhr(test)
        uhr.aktionen += test.starten(T0, "open", 100)
        _fritzbox_fahrt(uhr, 100, 60, 0)
        _fritzbox_fahrt(uhr, 0, 40, 100)
        assert test.wartet_auf_hand
        if melden:
            uhr.melde(10, "open", 60)
        uhr.aktionen += test.weiter(uhr.bei(5))
        assert test.phase == "ausrollen"
        if melden:
            uhr.melde(10, "closed", 0)  # spät nachgemeldet: zählt noch zur Hand, nicht als Sprung
        uhr.timer(50)
        assert test.phase == "beobachten"
        uhr.timer(120)
        assert test.ergebnis["hand_gemeldet"] is melden and test.ergebnis["spruenge"] == 0
        assert {v["feld"]: v["wert"] for v in test.ergebnis["vorschlaege"]}["handbedienung"] == erwartet


def test_hand_ueberspringen_laesst_die_handbedienung_offen():
    test = Antriebstest(hand=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _fritzbox_fahrt(uhr, 100, 60, 0)
    _fritzbox_fahrt(uhr, 0, 40, 100)
    uhr.aktionen += test.weiter(uhr.bei(3), gefahren=False)
    assert test.phase == "beobachten"
    uhr.timer(120)
    assert test.ergebnis["hand_gemeldet"] is None
    assert "handbedienung" not in {v["feld"] for v in test.ergebnis["vorschlaege"]}


def test_velux_sprung_beim_anderen_cover_wird_erkannt():
    test = Antriebstest(fremd="cover.garderobe", fremd_s=90, einstellung={"handbedienung": "rueckmeldung"})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _fritzbox_fahrt(uhr, 100, 60, 0)
    _fritzbox_fahrt(uhr, 0, 40, 100)
    uhr.timer(120)
    assert test.phase == "fremd_hin" and uhr.fremd() == ["hin"]
    uhr.melde(20, "closed", 0)  # springt ohne Befehl …
    uhr.melde(35, "open", 100)  # … und zurück
    uhr.timer(35)
    assert test.phase == "fremd_zurueck" and uhr.fremd() == ["hin", "zurueck"]
    uhr.timer(90)
    e = test.ergebnis
    assert e["spruenge"] == 2 and test.spruenge[0]["phase"] == "fremd_hin"
    assert {v["feld"]: v["wert"] for v in e["vorschlaege"]}["handbedienung"] == "befehle"


def test_abbruch_waehrend_das_andere_cover_unterwegs_ist_faehrt_es_zurueck():
    test = Antriebstest(fremd="cover.garderobe")
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _fritzbox_fahrt(uhr, 100, 60, 0)
    _fritzbox_fahrt(uhr, 0, 40, 100)
    uhr.timer(120)
    aktionen = test.abbrechen()
    assert [(a.art, a.wert) for a in aktionen] == [("fremd", "zurueck"), ("ende", None)]
    assert test.status == "abgebrochen"


def test_meldung_in_der_ruhe_mit_fahrstatus_verlaengert_die_fahrt():
    test = Antriebstest()
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.melde(2, "closed", 0)  # meldet erst das Ziel …
    assert test.ruhe
    uhr.melde(1, "closing", 100)  # … und dann die eigentliche Fahrt
    assert not test.ruhe and test.phase == "zu"
    uhr.melde(20, "closed", 0)
    uhr.timer(5)
    assert test.phase == "auf"


def test_anzeige_listet_die_restlichen_schritte():
    test = Antriebstest(position_testen=True, hand=True, fremd="cover.x")
    test.starten(T0, "open", 100)
    a = test.anzeige()
    assert a["schritte"] == ["zu", "auf", "position", "zurueck", "hand", "ausrollen", "beobachten", "fremd_hin", "fremd_zurueck"]
    assert a["status"] == "laeuft" and a["text"] == "Der Rollladen fährt ganz zu."


# --- Stopp-Test, leeres Fahrverhalten, Fortschrittsanzeige -------------------------------------

def _zu_und_auf_mit_fahrstatus(uhr: Uhr):
    uhr.melde(1, "closing", 100)
    uhr.melde(19, "closed", 0)  # 20 s
    uhr.timer(5)
    uhr.melde(1, "opening", 0)
    uhr.melde(19, "open", 100)
    uhr.timer(5)


def test_stopp_test_haelt_an_und_erkennt_ja():
    test = Antriebstest(stopp_testen=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _zu_und_auf_mit_fahrstatus(uhr)
    assert test.phase == "stopp" and uhr.gesendet()[-1] == ("close_cover", None)
    assert uhr.aktionen[-1].wert == 7  # 35 % von 20 s
    uhr.melde(1, "closing", 90)
    uhr.timer(6)
    assert uhr.gesendet()[-1] == ("stop_cover", None)
    assert uhr.aktionen[-1].wert == 23  # Rest der Fahrt (13 s) + 10 s
    uhr.melde(1, "open", 66)
    uhr.timer(22)
    assert test.stopp_ergebnis is True and test.phase == "zurueck"
    uhr.melde(20, "open", 100)
    uhr.timer(5)
    uhr.timer(120)
    vorschlaege = {v["feld"]: v["wert"] for v in test.ergebnis["vorschlaege"]}
    assert vorschlaege["stopp"] == "ja" and test.ergebnis["stopp"] is True


def test_stopp_test_faehrt_weiter_ergibt_nein():
    test = Antriebstest(stopp_testen=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _zu_und_auf_mit_fahrstatus(uhr)
    uhr.timer(7)
    assert uhr.gesendet()[-1] == ("stop_cover", None)
    uhr.melde(12, "closed", 0)  # hat den Stopp ignoriert
    uhr.timer(11)
    assert test.stopp_ergebnis is False


def test_stopp_nicht_pruefbar_wenn_schon_unten():
    test = Antriebstest(stopp_testen=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _zu_und_auf_mit_fahrstatus(uhr)
    uhr.melde(3, "closed", 0)  # sehr schnell unten
    uhr.timer(4)
    assert test.phase == "zurueck" and test.stopp_ergebnis is None
    assert ("stop_cover", None) not in uhr.gesendet()
    uhr.melde(20, "open", 100)
    uhr.timer(5)
    uhr.timer(120)
    assert not any(v["feld"] == "stopp" for v in test.ergebnis["vorschlaege"])
    assert any("Stopp ließ sich nicht prüfen" in h for h in test.ergebnis["hinweise"])


def test_test_position_weicht_aus_wenn_er_schon_bei_50_steht():
    test = Antriebstest(stopp_testen=True, position_testen=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _zu_und_auf_mit_fahrstatus(uhr)
    uhr.timer(7)
    uhr.melde(1, "open", 55)
    uhr.timer(22)
    assert test.phase == "position" and uhr.gesendet()[-1] == ("set_cover_position", {"position": 30})
    assert test.text == "Der Rollladen fährt auf 30 %."


def test_leeres_fahrverhalten_bekommt_vorschlaege_und_ha_fehlt():
    test = Antriebstest(ha_position=False, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.melde(5, "open", 70)
    uhr.melde(5, "open", 40)
    uhr.melde(5, "closed", 0)
    uhr.timer(5)
    uhr.melde(5, "open", 30)
    uhr.melde(5, "open", 60)
    uhr.melde(5, "open", 100)
    uhr.timer(5)
    uhr.timer(120)
    e = test.ergebnis
    vorschlaege = {v["feld"]: v["wert"] for v in e["vorschlaege"]}
    assert vorschlaege["fahrstatus"] == "nein" and vorschlaege["meldeverzoegerung_s"] == 0  # meldet alle 5 s
    assert vorschlaege["position"] == "nein" and vorschlaege["stopp"] == "nein"
    grund = {v["feld"]: v["grund"] for v in e["vorschlaege"]}
    assert "„Position setzen“ nicht an" in grund["position"]
    assert any("Handbedienung wurde nicht getestet" in h for h in e["hinweise"])


def test_anzeige_fuer_den_fortschritt():
    test = Antriebstest(beobachten_s=60)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    a = test.anzeige()
    assert a["phase_seit"] == T0.isoformat() and a["phase_dauer_s"] is None and a["erledigt"] == []
    _zu_und_auf_mit_fahrstatus(uhr)
    a = test.anzeige()
    assert a["phase"] == "beobachten" and a["phase_dauer_s"] == 60 and a["erledigt"] == ["zu", "auf"]
    assert a["phase_seit"] == uhr.t.isoformat()
    uhr.timer(60)
    a = test.anzeige()
    assert a["status"] == "fertig" and a["phase_seit"] is None and a["erledigt"] == []


def test_keine_bedienung_am_rollladen_schlaegt_befehle_vor():
    test = Antriebstest(keine_bedienung=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    assert "hand" not in test._plan
    _zu_und_auf_mit_fahrstatus(uhr)
    uhr.timer(60)
    v = {x["feld"]: x for x in test.ergebnis["vorschlaege"]}
    assert v["handbedienung"]["wert"] == "befehle" and "keine eigene Bedienung" in v["handbedienung"]["grund"]
    assert not any("Handbedienung wurde nicht getestet" in h for h in test.ergebnis["hinweise"])


def test_fertig_zu_frueh_gedrueckt_wartet_bis_keine_meldung_mehr_kommt():
    test = Antriebstest(hand=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _zu_und_auf_mit_fahrstatus(uhr)
    assert test.phase == "hand"
    uhr.melde(5, "closing", 90)
    uhr.aktionen += test.weiter(uhr.bei(1))  # „Fertig“, obwohl er noch fährt
    assert test.phase == "ausrollen"
    for pos in (70, 50, 30, 10):  # alle 10 s eine Meldung: länger als die Nachlaufzeit (15 s) insgesamt
        uhr.melde(10, "closing", pos)
        assert test.phase == "ausrollen" and uhr.aktionen[-1].art == "timer"
    uhr.melde(10, "closed", 0)
    uhr.timer(15)  # jetzt Ruhe: weiter zum Beobachten
    assert test.phase == "beobachten" and test.hand_ergebnis is True
    uhr.timer(60)
    assert test.ergebnis["spruenge"] == 0


def test_fritzbox_nur_eine_meldung_je_fahrt():
    """Abfrage alle 30 s, ganze Fahrt kürzer -> je Fahrt eine Meldung."""
    from custom_components.shuttermind.logic.antriebstest import mit_puffer

    test = Antriebstest(position_testen=True, stopp_testen=True, keine_bedienung=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.melde(30, "open", 1)  # zu: erst nach 30 s, steht auf 1 %
    uhr.timer(5)
    uhr.melde(30, "open", 100)  # auf
    uhr.timer(5)
    # nur eine Meldung je Fahrt: er kann nach 30 − 30 s schon unten sein -> früh anhalten (mindestens 3 s)
    assert test.phase == "stopp" and uhr.aktionen[-1].wert == 3
    uhr.timer(3)
    assert uhr.gesendet()[-1] == ("stop_cover", None)
    warten = uhr.aktionen[-1].wert  # Rest der Fahrt + Abfrageabstand + 10 s
    uhr.melde(0.4, "open", 87)  # die FRITZ!Box fragt nach dem Stopp gleich ab
    uhr.timer(warten - 0.4)
    assert test.phase == "position" and test.stopp_ergebnis is True
    assert uhr.gesendet()[-1] == ("set_cover_position", {"position": 50})
    uhr.melde(1, "open", 85)
    uhr.melde(30, "open", 50)
    uhr.timer(5)
    uhr.melde(30, "open", 100)  # zurück
    uhr.timer(5)
    uhr.timer(60)
    e = test.ergebnis
    assert e["meldeabstand_s"] == 30
    assert e["fahrzeit_zu_s"] == 23.1 and e["fahrzeit_auf_s"] == 23.1  # 13 % in 3 s
    v = {x["feld"]: x for x in e["vorschlaege"]}
    assert v["meldeverzoegerung_s"]["wert"] == 30
    assert v["fahrzeit_zu_s"]["wert"] == mit_puffer(23.1) and "Stopp-Test" in v["fahrzeit_zu_s"]["grund"]
    assert v["stopp"]["wert"] == "ja" and v["position"]["wert"] == "ja" and v["handbedienung"]["wert"] == "befehle"


def test_nur_eine_meldung_ohne_stopp_test_gibt_obergrenze():
    test = Antriebstest(beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.melde(30, "closed", 0)
    uhr.timer(5)
    uhr.melde(30, "open", 100)
    uhr.timer(5)
    uhr.timer(60)
    e = test.ergebnis
    assert e["fahrzeit_zu_s"] == 30 and e["meldeabstand_s"] == 30
    v = {x["feld"]: x for x in e["vorschlaege"]}
    assert "höchstens" in v["fahrzeit_zu_s"]["grund"]
    assert any("Obergrenze" in h for h in e["hinweise"])


def _bis_zum_stopp(test, uhr, zu_meldungen, auf_meldungen=((1, "opening", 0), (19, "open", 100))):
    uhr.aktionen += test.starten(T0, "open", 100)
    for nach, zustand, pos in zu_meldungen:
        uhr.melde(nach, zustand, pos)
    uhr.timer(5)
    for nach, zustand, pos in auf_meldungen:
        uhr.melde(nach, zustand, pos)
    uhr.timer(5)
    assert test.phase == "stopp"


def test_stopp_unten_bei_nur_einer_meldung_nach_3_s_ist_nein():
    """Bei nur einer Meldung je Fahrt kommt der Stopp nach 3 s; ganz zu ist er dann nicht von allein."""
    test = Antriebstest(stopp_testen=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    _bis_zum_stopp(test, uhr, [(30, "closed", 0)], [(30, "open", 100)])
    uhr.timer(uhr.aktionen[-1].wert)  # Stopp
    uhr.melde(5, "closed", 0)
    uhr.timer(80)
    assert test._stopp_s == 3.0 and test.stopp_ergebnis is False
    uhr.melde(20, "open", 100)
    uhr.timer(5)
    uhr.timer(60)
    assert any(v["feld"] == "stopp" and v["wert"] == "nein" for v in test.ergebnis["vorschlaege"])
    assert not any("ließ sich nicht prüfen" in h for h in test.ergebnis["hinweise"])


def test_stopp_ohne_losfahren_ist_nicht_ja():
    test = Antriebstest(stopp_testen=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    _bis_zum_stopp(test, uhr, [(1, "closing", 100), (19, "closed", 0)])
    uhr.timer(uhr.aktionen[-1].wert)
    uhr.timer(uhr.aktionen[-1].wert)  # keine Meldung: steht weiter ganz offen
    assert test.stopp_ergebnis is None and "nicht losgefahren" in test._stopp_grund


def test_stopp_ohne_position_braucht_eine_fahrmeldung():
    test = Antriebstest(stopp_testen=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", None)
    uhr.melde(1, "closing", None)
    uhr.melde(19, "closed", None)
    uhr.timer(5)
    uhr.melde(1, "opening", None)
    uhr.melde(19, "open", None)
    uhr.timer(5)
    uhr.timer(uhr.aktionen[-1].wert)
    uhr.melde(0.5, "closing", None)
    uhr.melde(1, "open", None)  # angehalten: ohne Position „offen“
    uhr.timer(30)
    assert test.stopp_ergebnis is True


def test_stopp_invertiert():
    test = Antriebstest(stopp_testen=True, invertiert=True, beobachten_s=60, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 0)  # invertiert: 0 % = offen
    uhr.melde(1, "closing", 0)
    uhr.melde(19, "closed", 100)
    uhr.timer(5)
    uhr.melde(1, "opening", 100)
    uhr.melde(19, "open", 0)
    uhr.timer(5)
    uhr.timer(uhr.aktionen[-1].wert)
    uhr.melde(1, "open", 40)
    uhr.timer(30)
    assert test.stopp_ergebnis is True


# --- Umfang: was gemessen wird, bestimmt Schritte und Vorschläge ---------------------------------------


def _plan(**kw):
    test = Antriebstest(position_testen=True, stopp_testen=True, hand=True, fremd="cover.anderes", **kw)
    test.starten(T0, "open", 100)
    return test.anzeige()["schritte"]


def test_umfang_bestimmt_die_schritte():
    assert _plan() == ["zu", "auf", "stopp", "position", "zurueck", "hand", "ausrollen", "beobachten",
                       "fremd_hin", "fremd_zurueck"]
    assert _plan(umfang="komplett", durchlaeufe=2) == ["zu", "auf", "pause2", "zu2", "auf2", "stopp", "position",
                                                        "zurueck", "hand", "ausrollen", "beobachten", "fremd_hin",
                                                        "fremd_zurueck"]
    assert _plan(umfang="fahrzeit", durchlaeufe=3) == ["zu", "auf", "pause2", "zu2", "auf2", "pause3", "zu3", "auf3"]
    assert _plan(umfang="faehigkeiten", durchlaeufe=3) == ["zu", "auf", "stopp", "position", "zurueck"]
    assert _plan(umfang="hand") == ["hand", "ausrollen", "beobachten"]
    assert _plan(umfang="spruenge") == ["beobachten", "fremd_hin", "fremd_zurueck"]
    assert _plan(umfang="unbekannt")[0] == "zu"  # Fallback: komplett


def test_nur_handbedienung_fragt_nur_die_handbedienung_ab():
    test = Antriebstest(hand=True, umfang="hand", einstellung={"meldeverzoegerung_s": 30})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    assert test.phase == "hand" and not uhr.gesendet()  # ohne Fahrten keine Vorbereitung
    uhr.melde(3, "closing", 100)
    uhr.melde(20, "closed", 0)
    uhr.aktionen += test.weiter(uhr.bei(1))
    assert uhr.aktionen[-1].wert == 45  # Ausrollen: eingestellte Verzögerung + 15 s
    uhr.timer(45)
    uhr.timer(120)
    assert test.status == "fertig"
    assert [(v["feld"], v["wert"]) for v in test.ergebnis["vorschlaege"]] == [("handbedienung", "rueckmeldung")]
    assert test.ergebnis["hinweise"] == []


def test_nur_spruenge_ohne_sprung_schlaegt_nichts_vor():
    test = Antriebstest(umfang="spruenge", stopp_testen=True)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.timer(120)
    assert test.status == "fertig" and test.ergebnis["vorschlaege"] == [] and test.ergebnis["hinweise"] == []
    assert test.text == "Fertig: Die Einstellungen passen."


def test_faehigkeiten_schlagen_nur_stopp_und_position_vor():
    test = Antriebstest(umfang="faehigkeiten", stopp_testen=False, ha_position=False)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    _fritzbox_fahrt(uhr, 100, 60, 0)
    _fritzbox_fahrt(uhr, 0, 40, 100)
    assert test.status == "fertig"
    assert sorted(v["feld"] for v in test.ergebnis["vorschlaege"]) == ["position", "stopp"]


def test_stoppuhr_nur_bei_fahrzeit_und_ohne_meldungen_messbar():
    test = Antriebstest(umfang="komplett", stoppuhr=True)
    test.starten(T0, "open", 100)
    assert not test.stoppuhr and not test.wartet_auf_ankunft  # nur bei „Nur Fahrzeiten“

    test = Antriebstest(umfang="fahrzeit", stoppuhr=True, durchlaeufe=1)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    assert test.wartet_auf_ankunft and "Angekommen" in test.text
    uhr.melde(10, "closed", 0)  # Meldungen beenden die Fahrt nicht
    assert test.phase == "zu"
    uhr.aktionen += test.angekommen(uhr.bei(12))
    assert test.phase == "auf"
    uhr.aktionen += test.angekommen(uhr.bei(20))
    assert test.status == "fertig" and test.ergebnis["messwerte"] == {"zu": [22.0], "auf": [20.0]}
    assert test.ergebnis["hinweise"] == []


def test_stoppuhr_ohne_bestaetigung_bricht_nach_hoechstdauer_ab():
    test = Antriebstest(umfang="fahrzeit", stoppuhr=True, durchlaeufe=1)
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    uhr.timer(ANLAUF_S + 1)
    assert test.laeuft  # ohne Meldungen kein Abbruch nach der Anlaufzeit
    uhr.timer(300)
    assert test.status == "fehler" and ("stop_cover", None) in uhr.gesendet()


def test_stoppuhr_ohne_position_faehrt_immer_erst_ganz_auf():
    """Ohne Position heißt „open“ nur „nicht zu“ – sonst würde „zu“ ab der Mitte gemessen."""
    test = Antriebstest(umfang="fahrzeit", stoppuhr=True, durchlaeufe=1)
    test.starten(T0, "open", None)
    assert test.phase == "vorbereitung"
    ohne = Antriebstest(umfang="fahrzeit", durchlaeufe=1)  # ohne Stoppuhr: würde nichts melden und abbrechen
    ohne.starten(T0, "open", None)
    assert ohne.phase == "zu"


def test_komplett_mit_zwei_durchlaeufen_nimmt_die_laengste_fahrzeit():
    test = Antriebstest(durchlaeufe=2, pause_s=30, einstellung={})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    for zu, auf in ((20, 22), (21, 21)):
        if test.phase.startswith("pause"):
            uhr.timer(30)
        uhr.melde(1, "closing", 100)
        uhr.melde(zu - 1, "closed", 0)
        uhr.timer(5)
        uhr.melde(1, "opening", 0)
        uhr.melde(auf - 1, "open", 100)
        uhr.timer(5)
    uhr.timer(120)  # beobachten
    assert test.status == "fertig" and test.ergebnis["messwerte"] == {"zu": [20.0, 21.0], "auf": [22.0, 21.0]}
    v = {x["feld"]: x for x in test.ergebnis["vorschlaege"]}
    assert v["fahrzeit_zu_s"]["wert"] == 24 and "längste von 2 Fahrten" in v["fahrzeit_zu_s"]["grund"]  # 21 + 2,1
    assert v["fahrzeit_auf_s"]["wert"] == 25  # 22 + 2,2


def test_englische_texte_mit_englischer_systemsprache():
    setze_sprache("en")
    assert not [t for t in _TEXT.values() if t not in EN]
    test = Antriebstest(position_testen=True, beobachten_s=120, einstellung={"position": "auto", "fahrstatus": "auto"})
    uhr = Uhr(test)
    uhr.aktionen += test.starten(T0, "open", 100)
    assert test.text == "The roller shutter closes fully."
    _fritzbox_fahrt(uhr, 100, 65, 0)
    _fritzbox_fahrt(uhr, 0, 36, 100)
    assert test.text == "The roller shutter is moving to 50 %."
    uhr.melde(12, "open", 62)
    uhr.melde(30, "open", 50)
    uhr.timer(5)
    uhr.melde(30, "open", 100)
    uhr.timer(5)
    uhr.timer(120)
    assert test.text == f"Done: {len(test.ergebnis['vorschlaege'])} suggestions."
    gruende = [v["grund"] for v in test.ergebnis["vorschlaege"]] + test.ergebnis["hinweise"]
    assert "Closing: 34.3 s extrapolated from the intermediate reports, with margin 38 s." in gruende
    assert not [g for g in gruende if re.search(r"[äöüÄÖÜß„]|\b(der|die|das|und|nicht|ist|mit|Antrieb)\b", g)], gruende

    test = Antriebstest()
    test.starten(T0, "open", 100)
    test.abbrechen()
    assert test.text == "Cancelled by hand."
