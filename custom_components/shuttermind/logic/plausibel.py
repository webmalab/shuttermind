"""Plausibilitätshinweise: Einstellungen, die gültig sind, aber nichts bewirken oder sich widersprechen.

Anders als ``Rollladen.pruefe()`` (Fehler, die das Speichern verhindern) sind das Hinweise: Der Rollladen
läuft, aber vermutlich nicht so, wie gedacht. Jeder Hinweis hat einen stabilen ``schluessel`` (zum
Ausblenden) und einen ``text``; ändert sich der Text, gilt ein ausgeblendeter Hinweis wieder als neu.

Arten:
- ``verdeckt``: ein Modus kommt nie zum Zug, weil ein höherer immer eine Position meldet (ein Zeitmodus mit
  Auffahren; eine Grenze/Sperre mit fester Position zählt nicht, er wird über seinen Schalter benutzt)
- ``vor_hand``: ein Modus über „Manuell“ lässt Handbefehle ablehnen, solange er eine Position hält
- ``begrenzer``: eine Grenze/Sperre ohne Wirkung oder zwei Grenzen/Sperren, die sich widersprechen
- ``quelle``: ein Modus braucht einen Sensor, der weder beim Rollladen noch zentral eingetragen ist
- ``zeitpunkt``: Zeitangaben, die sich widersprechen
- ``testbetrieb``: der Rollladen fährt nicht wirklich
- ``zwischenposition``: der Antrieb kann nur ganz auf oder zu, die Einstellungen wollen Zwischenwerte
- ``rueckmeldung``: der Antrieb meldet kein „öffnet/schließt“, und weder Fahrzeit noch Verzögerung der
  Rückmeldung sind eingetragen: eine spät gemeldete eigene Fahrt kann als Handbedienung gelten
- ``fahrverhalten``: Felder der Antriebswerte sind noch offen (Messfahrt)
- ``spruenge``: der Antrieb hat wiederholt die Position ohne Befehl gewechselt und ist zurückgesprungen,
  erkannt wird Handbedienung aber an seinen Rückmeldungen

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .begrenzer import BegrenzerEinstellungen
from .hitzeschutz import HitzeschutzEinstellungen
from .modell import FensterVerhalten, Modus, Rollladen, Zeitpunkt
from .schlummer import SchlummerEinstellungen
from .sonderzeitraum import SonderzeitraumEinstellungen
from .sprache import tr
from .spruenge import STANDARD_HINWEIS_ANZAHL, STANDARD_HINWEIS_TAGE
from .wetterschutz import NAMEN as WETTER_NAMEN
from .wetterschutz import WetterschutzEinstellungen
from .zeit import Plan, ZeitEinstellungen

ARTEN = ("verdeckt", "vor_hand", "begrenzer", "quelle", "zeitpunkt", "testbetrieb", "zwischenposition", "rueckmeldung", "spruenge", "fahrverhalten")
# Modi, die eine Position melden können (Grenze/Sperre nur mit fester Position)
_MIT_POSITION = ("manuell", "zeit", "sonderzeitraum", "schlummer", "hitzeschutz", "wetterschutz")


@dataclass
class Hinweis:
    schluessel: str
    art: str
    text: str
    modus_id: str | None = None  # betroffener Modus (für den Sprung im Panel), sonst der Rollladen

    def als_dict(self) -> dict[str, Any]:
        return asdict(self)


def _lies(typ_klasse, einstellungen: dict[str, Any]):
    try:
        return typ_klasse.aus_dict(einstellungen or {})
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _plaene(einst) -> list:
    """Die Pläne, die je nach Jahreszeit-Einstellung gelten können (Zeit- und Schlummermodus)."""
    if einst.jahreszeit_modus == "sommer":
        return [einst.sommer]
    if einst.jahreszeit_modus == "winter":
        return [einst.winter]
    return [einst.sommer, einst.winter]


def _ist_begrenzer_fest(m: Modus) -> bool:
    b = _lies(BegrenzerEinstellungen, m.einstellungen) if m.typ == "begrenzer" else None
    return b is not None and b.wirk_fest is not None


def _kann_position(m: Modus) -> bool:
    return m.typ in _MIT_POSITION or _ist_begrenzer_fest(m)


def _pausiert_am_fenster(m: Modus, plaene: list[Plan] | None = None) -> bool:
    verhalten: list[FensterVerhalten] = [m.fenster_verhalten]
    for p in plaene or []:
        verhalten += [v for v in (p.fenster_verhalten, p.fenster_verhalten_alternativ) if v is not None]
    return any(
        a.aktion == "pausieren" for v in verhalten for a in (v.standard, *v.pro_zustand.values())
    )


def _immer_position(m: Modus) -> tuple[bool, bool]:
    """(meldet immer eine Position, kann am Fenster aussetzen).

    Nur der Zeitmodus mit Auffahren in jeder Jahreszeit: Er läuft dauerhaft. Eine Grenze/Sperre mit fester Position
    (z. B. Schlafen) ist meist über seinen Schalter aus und verdeckt deshalb nichts.
    """
    if m.typ != "zeit":
        return False, False
    z = _lies(ZeitEinstellungen, m.einstellungen)
    if z is None:
        return False, False
    plaene = _plaene(z)
    return all(p.aktiv and p.auffahren.aktiv for p in plaene), _pausiert_am_fenster(m, plaene)


def _verdeckt(modi: list[Modus]) -> list[Hinweis]:
    hinweise: list[Hinweis] = []
    for i, oben in enumerate(modi):
        immer, fenster = _immer_position(oben)
        if not immer:
            continue
        for unten in modi[i + 1:]:
            if not _kann_position(unten) or any(h.modus_id == unten.id for h in hinweise):
                continue
            ausnahme = tr("„{name}“ ausgeschaltet ist", name=oben.name) + (tr(" oder am offenen Fenster pausiert") if fenster else "")
            if unten.typ == "manuell":
                text = (
                    tr("Handbedienung hält nicht: „{name}“ steht über „{name2}“ und meldet immer eine Position, der Rollladen führe nach jedem Handbefehl zurück. Nur wenn {ausnahme}, wirkt sie.", name=oben.name, name2=unten.name, ausnahme=ausnahme)
                )
            else:
                text = (
                    tr("„{name}“ kommt nie zum Zug: „{name2}“ steht darüber und meldet immer eine Position. Nur wenn {ausnahme}, wirkt „{name}“.", name=unten.name, name2=oben.name, ausnahme=ausnahme)
                )
            hinweise.append(Hinweis(f"verdeckt:{unten.id}", "verdeckt", text, unten.id))
    return hinweise


def _vor_hand(modi: list[Modus], verdeckt: list[Hinweis]) -> list[Hinweis]:
    manuell = next((m for m in modi if m.typ == "manuell"), None)
    if manuell is None:
        return []
    if any(h.modus_id == manuell.id for h in verdeckt):
        return []  # das meldet schon „verdeckt“
    hinweise: list[Hinweis] = []
    for m in modi[: modi.index(manuell)]:
        if m.typ == "wetterschutz" or not _kann_position(m):
            continue  # der Wetterschutz soll vor der Hand gehen
        if m.typ == "schlummer":
            k = _lies(SchlummerEinstellungen, m.einstellungen)
            if k is None or k.aufheben_bei_manuell:
                continue  # die Hand hebt den Schlummermodus auf
        hinweise.append(Hinweis(
            f"vor_hand:{m.id}", "vor_hand",
            tr("„{name}“ steht über „{name2}“: Solange „{name}“ eine Position hält, werden Handbefehle abgelehnt und der Rollladen fährt nicht. Soll die Hand vorgehen, „{name2}“ darüber schieben.", name=m.name, name2=manuell.name),
            m.id,
        ))
    return hinweise


def _aufzaehlung(teile: list[str]) -> str:
    return teile[0] if len(teile) == 1 else tr("{join} und {teile}", join=', '.join(teile[:-1]), teile=teile[-1])


def _prozent(wert: Any) -> str:
    return f"{wert:g} %" if isinstance(wert, (int, float)) else f"{wert} %"


def _begrenzer(modi: list[Modus]) -> list[Hinweis]:
    hinweise: list[Hinweis] = []
    grenzen: list[tuple[Modus, BegrenzerEinstellungen]] = []
    for m in modi:
        if m.typ != "begrenzer":
            continue
        b = _lies(BegrenzerEinstellungen, m.einstellungen)
        if b is None:
            continue
        if b.art == "fest" and b.fest_position is None:
            hinweise.append(Hinweis(f"begrenzer:{m.id}", "begrenzer",
                                    tr("„{name}“ hat keine feste Position eingetragen und bewirkt nichts.", name=m.name), m.id))
        elif b.art == "grenzen":
            ohne_min = b.min_position is None or b.min_position <= 0
            ohne_max = b.max_position is None or b.max_position >= 100
            if ohne_min and ohne_max:
                hinweise.append(Hinweis(f"begrenzer:{m.id}", "begrenzer",
                                        tr("„{name}“ begrenzt nichts: Weder eine Mindest- noch eine Höchstposition schränkt den Bereich 0–100 % ein.", name=m.name), m.id))
            else:
                grenzen.append((m, b))
    for m_max, b_max in grenzen:
        if b_max.max_position is None:
            continue
        for m_min, b_min in grenzen:
            if (m_min is m_max or b_min.min_position is None or b_min.min_position <= b_max.max_position
                    or b_min.min_vorrang):
                continue  # mit „geht vor“ ist der Vorrang der Mindestposition gewollt
            gilt = tr("es gilt höchstens {prozent}", prozent=_prozent(b_max.max_position))
            bedingt = tr(" (falls beide gleichzeitig gelten)") if b_min.bedingung or b_max.bedingung else ""
            hinweise.append(Hinweis(
                f"begrenzer:{m_max.id}:{m_min.id}", "begrenzer",
                tr("„{name}“ (höchstens {prozent}) und „{name2}“ (mindestens {prozent2}) widersprechen sich{bedingt}: {gilt}.", name=m_max.name, prozent=_prozent(b_max.max_position), name2=m_min.name, prozent2=_prozent(b_min.min_position), bedingt=bedingt, gilt=gilt),
                m_max.id,
            ))
    return hinweise


def _quellen(r: Rollladen, modi: list[Modus], optionen: dict[str, Any]) -> list[Hinweis]:
    hinweise: list[Hinweis] = []
    lux_zentral = optionen.get("lux_entity")
    for m in modi:
        if m.typ == "hitzeschutz":
            h = _lies(HitzeschutzEinstellungen, m.einstellungen)
            if h is None:
                continue
            fehlt = [
                name for name, eigen, zentral in (
                    (tr("Helligkeitssensor"), h.lux_entity, lux_zentral),
                    (tr("Außentemperatur"), h.aussentemp_entity, optionen.get("aussentemperatur_entity")),
                    (tr("Innentemperatur"), h.innen_temp_entity, None),
                ) if not (eigen or zentral)
            ]
            if fehlt:
                hinweise.append(Hinweis(
                    f"quelle:{m.id}", "quelle",
                    tr("„{name}“ fährt nie zu: {aufzaehlung} {fehlen_if_len} (weder beim Rollladen noch zentral eingetragen).", name=m.name, aufzaehlung=_aufzaehlung(fehlt), fehlen_if_len=tr('fehlen') if len(fehlt) > 1 else tr('fehlt')),
                    m.id,
                ))
        elif m.typ == "wetterschutz":
            hinweise += _wetter_quellen(m, optionen)
        elif m.typ == "zeit":
            z = _lies(ZeitEinstellungen, m.einstellungen)
            if z is None or z.lux_entity or lux_zentral:
                continue
            if any(
                zp.art == "helligkeit"
                for p in _plaene(z) if p.aktiv
                for zp in (p.zufahren.zeitpunkt, p.auffahren.zeitpunkt, p.auffahren.frei_zeitpunkt)
            ):
                hinweise.append(Hinweis(
                    f"quelle:{m.id}", "quelle",
                    tr("„{name}“ nutzt „Nach der Helligkeit“, aber es ist kein Helligkeitssensor eingetragen (weder beim Modus noch zentral).", name=m.name),
                    m.id,
                ))
    if r.fensterzustaende:
        benutzt = {b.kontakt_id for z in r.fensterzustaende for b in z.bedingungen}
        for k in r.kontakte:
            if k.id not in benutzt:
                hinweise.append(Hinweis(
                    f"kontakt:{k.id}", "quelle",
                    tr("Kontakt „{name}“ kommt in keinem Fensterzustand vor und wirkt deshalb nicht.", name=k.name),
                ))
    return hinweise


def _wetter_quellen(m: Modus, optionen: dict[str, Any]) -> list[Hinweis]:
    w = _lies(WetterschutzEinstellungen, m.einstellungen)
    if w is None:
        return []
    aktiv = [a for a in w.ausloeser if a.aktiv]
    if not aktiv:
        return [Hinweis(f"quelle:{m.id}", "quelle", tr("„{name}“ hat keinen eingeschalteten Auslöser.", name=m.name), m.id)]
    warnungen = bool(w.warn_entities or optionen.get("wetter_warn_entities"))
    sensor = {
        "sturm": w.boeen_entity or optionen.get("wetter_boeen_entity"),
        "regen": w.regen_entity or optionen.get("wetter_regen_entity"),
        "gewitter": w.blitz_entity or optionen.get("wetter_blitz_entity"),
        "hagel": w.hagel_entity or optionen.get("wetter_hagel_entity"),
    }
    fehlt = [
        tr(WETTER_NAMEN.get(a.art, a.art)) for a in aktiv
        if not sensor.get(a.art) and not (warnungen and (a.art == "hagel" or a.bei_warnung))
    ]
    if not fehlt:
        return []
    return [Hinweis(
        f"quelle:{m.id}", "quelle",
        tr("„{name}“: Für {aufzaehlung} ist weder ein Sensor noch eine Warnquelle eingetragen, dieser Auslöser kann nie greifen.", name=m.name, aufzaehlung=_aufzaehlung(fehlt)),
        m.id,
    )]


def _grenzen_text(zp: Zeitpunkt) -> str | None:
    if zp.fruehestens and zp.spaetestens and str(zp.fruehestens) > str(zp.spaetestens):
        return tr("„frühestens {fruehestens}“ liegt nach „spätestens {spaetestens}“, es gilt immer {spaetestens} Uhr", fruehestens=zp.fruehestens, spaetestens=zp.spaetestens)
    return None


def _uhrzeit(zp: Zeitpunkt | None) -> str | None:
    if zp is None or zp.art != "uhrzeit" or zp.versatz_min or zp.zufall_min:
        return None
    return str(zp.wert)


def _zeitpunkte(modi: list[Modus]) -> list[Hinweis]:
    hinweise: list[Hinweis] = []
    for m in modi:
        texte: list[str] = []
        if m.typ == "zeit" and (z := _lies(ZeitEinstellungen, m.einstellungen)) is not None:
            for name, p in ((tr("Sommer"), z.sommer), (tr("Winter"), z.winter)):
                if not p.aktiv:
                    continue
                for was, zp in ((tr("Zufahren"), p.zufahren.zeitpunkt), (tr("Auffahren"), p.auffahren.zeitpunkt)):
                    if was == tr("Auffahren") and not p.auffahren.aktiv:
                        continue
                    if (t := _grenzen_text(zp)) is not None:
                        texte.append(f"{name}, {was}: {t}")
                zu, auf = _uhrzeit(p.zufahren.zeitpunkt), _uhrzeit(p.auffahren.zeitpunkt)
                if p.auffahren.aktiv and zu is not None and zu == auf:
                    texte.append(tr("{name}: Auf- und Zufahren sind beide um {zu} Uhr", name=name, zu=zu))
        elif m.typ == "hitzeschutz" and (h := _lies(HitzeschutzEinstellungen, m.einstellungen)) is not None:
            von, bis = _uhrzeit(h.aktiv_von), _uhrzeit(h.aktiv_bis)
            if von is not None and bis is not None and von >= bis:
                texte.append(tr("das Zeitfenster „aktiv von {von} bis {bis}“ ist leer, der Hitzeschutz wirkt nie", von=von, bis=bis))
        elif m.typ == "schlummer" and (k := _lies(SchlummerEinstellungen, m.einstellungen)) is not None:
            for name, p in ((tr("Sommer"), k.sommer), (tr("Winter"), k.winter)):
                if p.aktiv:
                    texte += [f"{name}: {t}" for zp in p.zeitpunkte if (t := _grenzen_text(zp)) is not None]
        if texte:
            hinweise.append(Hinweis(f"zeitpunkt:{m.id}", "zeitpunkt", tr("„{name}“: {join}.", name=m.name, join='; '.join(texte)), m.id))
    return hinweise


def _gewuenschte_positionen(r: Rollladen) -> list[tuple[str, Any]]:
    """(wer, Position) für alles, was der Rollladen anfahren soll."""
    werte: list[tuple[str, Any]] = [(tr("Standardposition"), r.standardposition)]
    for m in r.modi:
        if not m.aktiv:
            continue
        if m.typ == "zeit" and (z := _lies(ZeitEinstellungen, m.einstellungen)) is not None:
            for p in _plaene(z):
                if p.aktiv:
                    werte += [(m.name, p.zufahren.position), (m.name, p.zufahren.alternative_position)]
                    if p.auffahren.aktiv:
                        werte.append((m.name, p.auffahren.position))
        elif m.typ == "schlummer" and (k := _lies(SchlummerEinstellungen, m.einstellungen)) is not None:
            werte += [(m.name, p.position) for p in _plaene(k) if p.aktiv]
        elif m.typ == "hitzeschutz" and (h := _lies(HitzeschutzEinstellungen, m.einstellungen)) is not None:
            werte.append((m.name, h.position))
        elif m.typ == "sonderzeitraum" and (s := _lies(SonderzeitraumEinstellungen, m.einstellungen)) is not None:
            werte.append((m.name, s.position))
        elif m.typ == "wetterschutz" and (w := _lies(WetterschutzEinstellungen, m.einstellungen)) is not None:
            werte += [(m.name, a.position) for a in w.ausloeser if a.aktiv]
        elif m.typ == "begrenzer" and (b := _lies(BegrenzerEinstellungen, m.einstellungen)) is not None:
            werte += [(m.name, b.wirk_fest), (m.name, b.wirk_min), (m.name, b.wirk_max)]
    return werte


def zwischenwerte(r: Rollladen) -> list[str]:
    """Gewünschte Positionen zwischen ganz zu und ganz auf, z. B. „Hitzeschutz 20 %“."""
    zwischen: list[str] = []
    for wer, wert in _gewuenschte_positionen(r):
        if isinstance(wert, (int, float)) and 0 < wert < 100:
            eintrag = f"{wer} {_prozent(wert)}"
            if eintrag not in zwischen:
                zwischen.append(eintrag)
    return zwischen


def _zwischenpositionen(r: Rollladen, hat_position: bool | None) -> list[Hinweis]:
    kann = (r.cover.position == "ja") if r.cover.position is not None else hat_position
    if kann is not False:
        return []
    zwischen = zwischenwerte(r)
    if not zwischen:
        return []
    return [Hinweis(
        "zwischenposition", "zwischenposition",
        tr("Der Antrieb kann keine Position anfahren, nur ganz auf oder ganz zu (ab 50 % auf, darunter zu). Diese Werte liegen dazwischen: {join}.", join=', '.join(zwischen)),
    )]


def _rueckmeldung(r: Rollladen, meldet_fahrstatus: bool | None) -> list[Hinweis]:
    c = r.cover
    meldet = (c.fahrstatus == "ja") if c.fahrstatus is not None else meldet_fahrstatus
    if meldet is not False or c.handbedienung == "befehle":
        return []
    if c.fahrzeit_auf_s or c.fahrzeit_zu_s or c.meldeverzoegerung_s:
        return []
    return [Hinweis(
        "rueckmeldung", "rueckmeldung",
        tr("Der Antrieb meldet nicht „öffnet/schließt“, und es ist weder eine Fahrzeit noch eine Verzögerung der Rückmeldung eingetragen. Meldet er die Position spät (z. B. FRITZ!Box nur alle 30 Sekunden), hält Shuttermind die eigene Fahrt womöglich für Handbedienung. Fahrzeiten messen oder eintragen; bei abgefragten Antrieben zusätzlich die Verzögerung der Rückmeldung setzen."),
    )]


def _ganzzahl(wert: Any, standard: int) -> int:
    return int(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else standard


def _spruenge(r: Rollladen, anzahl: int | None, optionen: dict[str, Any]) -> list[Hinweis]:
    schwelle = _ganzzahl(optionen.get("sprung_hinweis_anzahl"), STANDARD_HINWEIS_ANZAHL)
    tage = _ganzzahl(optionen.get("sprung_hinweis_tage"), STANDARD_HINWEIS_TAGE)
    if not anzahl or schwelle <= 0 or anzahl < schwelle or r.cover.handbedienung == "befehle":
        return []
    return [Hinweis(
        "spruenge", "spruenge",
        tr("Der Antrieb hat in den letzten {tage} Tagen mindestens {schwelle}-mal ohne Befehl eine andere Position gemeldet und ist kurz darauf zurückgesprungen (falsche Rückmeldung). Solche Sprünge gelten als Handbedienung; besser „Nur über Home Assistant“ bei „Wie wird dieser Rollladen bedient?“ wählen.", tage=tage, schwelle=schwelle),
    )]


def pruefe(
    daten: dict[str, Any],
    optionen: dict[str, Any] | None = None,
    *,
    testbetrieb: bool | None = None,
    hat_position: bool | None = None,
    meldet_fahrstatus: bool | None = None,
    spruenge: int | None = None,
) -> list[Hinweis]:
    """Alle Hinweise zu einem Rollladen.

    ``daten``: gespeicherte Einstellungen (oder der Entwurf im Panel); ``optionen``: die der Zentrale.
    ``testbetrieb``: der laufende Schalter (sonst der gespeicherte Wert); ``hat_position``: ob der Antrieb
    Positionen anfahren kann (``None`` = unbekannt, dann nur bei der Einstellung „nein“);
    ``meldet_fahrstatus``: ob der Antrieb „öffnet/schließt“ meldet (``None`` = noch unbekannt);
    ``spruenge``: erkannte Positionssprünge ohne Befehl im Zeitraum ``sprung_hinweis_tage``.
    """
    try:
        r = Rollladen.aus_dict(daten)
    except (AttributeError, KeyError, TypeError, ValueError):
        return []
    optionen = optionen or {}
    modi = [m for m in r.modi if m.aktiv]
    verdeckt = _verdeckt(modi)
    hinweise = [
        *verdeckt,
        *_vor_hand(modi, verdeckt),
        *_begrenzer(modi),
        *_quellen(r, modi, optionen),
        *_zeitpunkte(modi),
    ]
    if r.testbetrieb if testbetrieb is None else testbetrieb:
        hinweise.append(Hinweis(
            "testbetrieb", "testbetrieb",
            tr("Probebetrieb ist an: Shuttermind entscheidet, fährt den Rollladen aber nicht."),
        ))
    if offen := r.fahrverhalten_offen():
        hinweise.append(Hinweis(
            "fahrverhalten", "fahrverhalten",
            tr("Antriebswerte noch offen: {offen}. Bitte die Messfahrt (Reiter „Testen“) durchführen und die Vorschläge "
               "übernehmen. Solange der Probebetrieb an ist, lässt er sich erst danach ausschalten.", offen=', '.join(offen)),
        ))
    hinweise += _zwischenpositionen(r, hat_position)
    hinweise += _rueckmeldung(r, meldet_fahrstatus)
    hinweise += _spruenge(r, spruenge, optionen)
    return hinweise


def sichtbar(hinweise: list[Hinweis], ausgeblendet: dict[str, str] | None) -> list[Hinweis]:
    """Ohne die ausgeblendeten; ein geänderter Text zählt als neuer Hinweis."""
    ausgeblendet = ausgeblendet or {}
    return [h for h in hinweise if ausgeblendet.get(h.schluessel) != h.text]
