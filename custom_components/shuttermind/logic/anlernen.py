"""Wandschalter anlernen: aus den Meldungen weniger Testdrücke den Schaltertyp bestimmen.

Der Nutzer drückt je Taste dreimal: kurz, lang (etwa 3 s halten), noch einmal kurz (``SCHRITTE``). Aufgezeichnet
werden alle Meldungen, die in diesen Fenstern ankommen. Daraus folgt der Typ; was sich von außen nicht
unterscheiden lässt, kommt als Frage zurück (``FRAGEN``) und wird mit ``antworten`` erneut ausgewertet.

Es werden keine Meldungsnamen vorausgesetzt: gemerkt wird, was der Taster bei „kurz“ und „lang“ sendet.

Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

SCHRITTE = ("kurz", "lang", "kurz2")
RICHTUNGEN = ("auf", "zu")

ZUSTAND_DOMAINS = ("binary_sensor", "switch", "input_boolean")
EREIGNIS_DOMAINS = ("event", "bus")  # „bus“: Ereignis auf dem Home-Assistant-Bus, ohne Entität
TASTEN_DOMAINS = ("button", "input_button")
TEXT_DOMAINS = ("sensor",)
_LEER = (None, "", "unknown", "unavailable", "none")

# Typen der Erkennung
DAUER = "dauer"                      # „an“, solange gedrückt
IMPULS = "impuls"                    # fester Impuls: nur eine Druckart
RAST = "rast"                        # bleibt in der Stellung
WECHSEL = "wechsel"                  # jeder Druck wechselt an/aus
EREIGNIS = "ereignis"                # eigene Meldung für kurz und lang
EREIGNIS_ZEIT = "ereignis_zeit"      # gedrückt/losgelassen, Dauer dazwischen
EINE_ART = "eine_art"                # kurz und lang nicht unterscheidbar
TEXT = "text"                        # Sensor mit Text je Druckart
ZWEI_ENTITAETEN = "zwei_entitaeten"  # eigene Entität für lang
NICHTS = "nichts"                    # keine Meldung
UNKLAR = "unklar"                    # Rückfrage oder Wiederholung nötig

# Rückfragen
FRAGE_SPRINGT_ZURUECK = "springt_zurueck"
FRAGE_LANGE_GENUG = "lange_genug"
FRAGE_EINE_TASTE = "eine_taste"
FRAGE_AM_ANTRIEB = "am_antrieb"
FRAGE_INTEGRATION = "integration"
FRAGE_ENTITAET = "entitaet"
FRAGEN = (FRAGE_SPRINGT_ZURUECK, FRAGE_LANGE_GENUG, FRAGE_EINE_TASTE, FRAGE_AM_ANTRIEB, FRAGE_INTEGRATION,
          FRAGE_ENTITAET)


@dataclass(frozen=True)
class Schwellen:
    """Ab wann sich „lang“ in der Dauer von „kurz“ unterscheidet, und was als doppelt gemeldet gilt."""

    min_unterschied_s: float = 0.6
    faktor: float = 2.0
    doppelt_s: float = 0.2


@dataclass(frozen=True)
class Meldung:
    entity_id: str
    zeit: float                  # Sekunden, beliebiger Nullpunkt
    zustand: str
    event_type: str | None = None
    alt: str | None = None       # Zustand davor

    @property
    def domain(self) -> str:
        return self.entity_id.split(":" if self.entity_id.startswith("bus:") else ".", 1)[0]


@dataclass
class Taste:
    """Ergebnis für eine Richtung."""

    typ: str = UNKLAR
    entity: str | None = None
    entity_lang: str | None = None
    kurz: str | None = None       # Meldung (event_type oder Text), die „kurz“ bedeutet
    lang: str | None = None
    beginn: str | None = None     # erste Meldung eines langen Drucks (für „fahren, solange gedrückt“ und Dauer)
    schwelle_s: float | None = None
    fragen: list[str] = field(default_factory=list)
    wiederholen: list[str] = field(default_factory=list)
    kandidaten: list[str] = field(default_factory=list)

    @property
    def fertig(self) -> bool:
        return self.typ not in (UNKLAR, NICHTS) and not self.fragen

    @property
    def lang_erkennbar(self) -> bool:
        return self.typ in (DAUER, EREIGNIS, EREIGNIS_ZEIT, TEXT, ZWEI_ENTITAETEN)


@dataclass
class Ergebnis:
    tasten: dict[str, Taste]
    fragen: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)
    am_antrieb: bool = False
    unterstuetzt: bool = False

    @property
    def fertig(self) -> bool:
        if self.am_antrieb:
            return True
        return bool(self.tasten) and not self.fragen and all(t.fertig for t in self.tasten.values())


def bereinige(meldungen: Iterable[Meldung], schwellen: Schwellen) -> list[Meldung]:
    """Störungen entfernen: nicht verfügbar, Wiederkehr nach Ausfall, doppelt gefunkte Meldungen."""
    ergebnis: list[Meldung] = []
    letzte: dict[str, Meldung] = {}
    for m in sorted(meldungen, key=lambda x: x.zeit):
        if m.zustand in _LEER or m.alt == "unavailable":
            continue
        if m.domain in ZUSTAND_DOMAINS and m.alt == m.zustand:
            continue  # nur Attribute geändert
        if m.domain in TEXT_DOMAINS and _zahl(m.zustand):
            continue  # Messwerte sind keine Taster
        vorher = letzte.get(m.entity_id)
        letzte[m.entity_id] = m
        wert = m.event_type if m.domain in EREIGNIS_DOMAINS else m.zustand
        if (vorher is not None and m.zeit - vorher.zeit < schwellen.doppelt_s
                and wert == (vorher.event_type if m.domain in EREIGNIS_DOMAINS else vorher.zustand)):
            continue
        ergebnis.append(m)
    return ergebnis


def _zahl(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def bleibt_an(meldungen: Iterable[Meldung], bisher: Iterable[str] = (), schwellen: Schwellen | None = None) -> list[str]:
    """Entitäten, die nach diesem Druck in der Stellung „an“ stehen (Rastschalter?), sonst leer.

    Leer, sobald ein Taster-Ereignis oder ein vollständiges „an“/„aus“ dabei war: Dann ist ein „an“ von etwas
    anderem (Bewegungsmelder, Licht). ``bisher``: Entitäten der früheren Drücke dieser Taste; nur sie zählen.
    """
    sauber = bereinige(meldungen, schwellen or Schwellen())
    if any(m.domain in EREIGNIS_DOMAINS or m.domain in TASTEN_DOMAINS for m in sauber):
        return []
    folgen: dict[str, list[str]] = {}
    for m in sauber:
        if m.domain in ZUSTAND_DOMAINS:
            folgen.setdefault(m.entity_id, []).append(m.zustand)
    if any("on" in f and "off" in f[f.index("on"):] for f in folgen.values()):
        return []
    bisher = set(bisher)
    return sorted(e for e, f in folgen.items() if f[-1] == "on" and (not bisher or e in bisher))


def kandidaten(schritte: Mapping[str, list[Meldung]]) -> tuple[list[str], list[str]]:
    """(Entitäten, die bei beiden kurzen Drücken reagieren; Entitäten, die nur beim langen reagieren)."""
    je = {s: {m.entity_id for m in schritte.get(s, [])} for s in SCHRITTE}
    kurz = je["kurz"] & je["kurz2"]
    # Rast- und Stromstoß-Schalter melden je Druck einmal: auch dann zählt die Entität
    return sorted(kurz), sorted(je["lang"] - je["kurz"] - je["kurz2"])


def _dauer(meldungen: list[Meldung]) -> float | None:
    """Zeit von „an“ bis „aus“, ``None`` ohne beides."""
    an = next((m.zeit for m in meldungen if m.zustand == "on"), None)
    if an is None:
        return None
    return next((m.zeit - an for m in meldungen if m.zustand == "off" and m.zeit > an), None)


def _deutlich_laenger(lang: float, kurz: float, schwellen: Schwellen) -> bool:
    return lang - kurz >= schwellen.min_unterschied_s and lang >= kurz * schwellen.faktor


def _eine_art(taste: Taste, antworten: Mapping[str, object]) -> Taste:
    """Kurz und lang sehen gleich aus: erst fragen, ob lange genug gehalten wurde."""
    antwort = antworten.get(FRAGE_LANGE_GENUG)
    if antwort is True:
        taste.typ = IMPULS if taste.typ == DAUER else EINE_ART
        taste.schwelle_s = taste.lang = None
        return taste
    taste.typ = UNKLAR
    taste.schwelle_s = None
    if antwort is False:
        taste.wiederholen = ["lang"]
    else:
        taste.fragen = [FRAGE_LANGE_GENUG]
    return taste


def _zustand(taste: Taste, schritte: Mapping[str, list[Meldung]], antworten: Mapping[str, object],
             schwellen: Schwellen) -> Taste:
    dauern = {s: _dauer(schritte[s]) for s in SCHRITTE}
    if all(d is None for d in dauern.values()) and all(len(schritte[s]) == 1 for s in SCHRITTE):
        # je Druck nur ein Wechsel: Rastschalter oder Stromstoß-Prinzip, von außen nicht unterscheidbar
        antwort = antworten.get(FRAGE_SPRINGT_ZURUECK)
        if antwort is None:
            taste.fragen = [FRAGE_SPRINGT_ZURUECK]
        else:
            taste.typ = WECHSEL if antwort else RAST
        return taste
    fehlt = [s for s in SCHRITTE if dauern[s] is None]
    if fehlt:  # z. B. „losgelassen“ im Funk verloren
        taste.wiederholen = fehlt
        return taste
    kurz = max(dauern["kurz"], dauern["kurz2"])
    taste.typ = DAUER
    if _deutlich_laenger(dauern["lang"], kurz, schwellen):
        taste.schwelle_s = round((kurz + dauern["lang"]) / 2, 2)
        return taste
    return _eine_art(taste, antworten)


def _meldungen_als_text(taste: Taste, schritte: Mapping[str, list[Meldung]], antworten: Mapping[str, object],
                        schwellen: Schwellen, ereignis: bool) -> Taste:
    def werte(s: str) -> list[str]:
        return [w for m in schritte[s] if (w := (m.event_type if ereignis else m.zustand))]

    fehlt = [s for s in SCHRITTE if not schritte[s]]
    if fehlt:
        taste.wiederholen = fehlt
        return taste
    kurz, lang, kurz2 = werte("kurz"), werte("lang"), werte("kurz2")
    if not kurz or not lang or not kurz2:  # Ereignisse ohne Art
        taste.typ = EINE_ART
        return taste
    bei_kurz = set(kurz) | set(kurz2)
    nur_lang = [w for w in lang if w not in bei_kurz]
    taste.typ = TEXT if not ereignis else EREIGNIS
    if nur_lang:
        taste.lang = nur_lang[-1]  # die abschließende Meldung, z. B. „…_release“
        taste.beginn = nur_lang[0] if len(nur_lang) > 1 else None
        taste.kurz = next((w for w in reversed(kurz) if w not in lang), kurz[-1])
        return taste
    nur_kurz = [w for w in kurz if w not in lang]
    if nur_kurz:
        taste.kurz, taste.lang = nur_kurz[-1], lang[-1]
        return taste
    # gleiche Namen: nur die Zeit zwischen erster und letzter Meldung kann unterscheiden
    zeiten = {s: schritte[s][-1].zeit - schritte[s][0].zeit for s in SCHRITTE}
    laenge_kurz = max(zeiten["kurz"], zeiten["kurz2"])
    if len(lang) > 1 and _deutlich_laenger(zeiten["lang"], laenge_kurz, schwellen):
        taste.typ = EREIGNIS_ZEIT
        taste.beginn, taste.kurz = lang[0], lang[-1]
        taste.lang = lang[-1]
        taste.schwelle_s = round((laenge_kurz + zeiten["lang"]) / 2, 2)
        return taste
    taste.kurz = kurz[-1]
    return _eine_art(taste, antworten)


def erkenne_taste(schritte: Mapping[str, Iterable[Meldung]], antworten: Mapping[str, object] | None = None,
                  schwellen: Schwellen | None = None) -> Taste:
    """Eine Taste aus den Meldungen der drei Drücke bestimmen."""
    antworten = antworten or {}
    schwellen = schwellen or Schwellen()
    alle = {s: bereinige(schritte.get(s, []), schwellen) for s in SCHRITTE}
    if not any(alle.values()):
        return Taste(typ=NICHTS, fragen=[] if FRAGE_INTEGRATION in antworten else [FRAGE_INTEGRATION])

    gleich, nur_lang = kandidaten(alle)
    gewaehlt = antworten.get(FRAGE_ENTITAET)  # eine Entität oder die Liste aller bisher gewählten
    gewaehlt = [gewaehlt] if isinstance(gewaehlt, str) else list(gewaehlt or [])
    gleich = [e for e in gleich if e in gewaehlt][:1] or gleich
    nur_lang = [e for e in nur_lang if e in gewaehlt][:1] or nur_lang
    if len(gleich) > 1:
        return Taste(fragen=[FRAGE_ENTITAET], kandidaten=gleich)
    if not gleich:
        return Taste(wiederholen=list(SCHRITTE))
    entity = gleich[0]
    eigene = {s: [m for m in alle[s] if m.entity_id == entity] for s in SCHRITTE}
    taste = Taste(entity=entity)

    if not eigene["lang"]:
        if len(nur_lang) == 1:
            taste.typ, taste.entity_lang = ZWEI_ENTITAETEN, nur_lang[0]
        elif nur_lang:
            taste.fragen, taste.kandidaten = [FRAGE_ENTITAET], nur_lang
        else:
            taste.wiederholen = ["lang"]
        return taste

    domain = eigene["kurz"][0].domain
    if domain in ZUSTAND_DOMAINS:
        return _zustand(taste, eigene, antworten, schwellen)
    if domain in EREIGNIS_DOMAINS:
        return _meldungen_als_text(taste, eigene, antworten, schwellen, ereignis=True)
    if domain in TEXT_DOMAINS:
        return _meldungen_als_text(taste, eigene, antworten, schwellen, ereignis=False)
    if domain in TASTEN_DOMAINS:
        taste.typ = EINE_ART
        return taste
    return Taste(typ=NICHTS)


def erkenne(tasten: Mapping[str, Mapping[str, Iterable[Meldung]]], antworten: Mapping[str, object] | None = None,
            antrieb_gefahren: bool = False, schwellen: Schwellen | None = None) -> Ergebnis:
    """Den ganzen Schalter auswerten.

    ``tasten``: Richtung („auf“, „zu“) -> Schritt -> Meldungen; eine nicht vorhandene zweite Taste fehlt.
    ``antrieb_gefahren``: Der Rollladen ist beim Drücken ohne Befehl losgefahren.
    """
    antworten = antworten or {}
    if antrieb_gefahren and antworten.get(FRAGE_AM_ANTRIEB) is not False:
        if antworten.get(FRAGE_AM_ANTRIEB) is True:  # was trotzdem gemeldet wurde, bleibt für die Pause nutzbar
            gemeldet = {r: erkenne_taste(tasten[r], antworten, schwellen) for r in RICHTUNGEN if r in tasten}
            return Ergebnis(tasten={r: t for r, t in gemeldet.items() if t.entity}, am_antrieb=True, unterstuetzt=True)
        return Ergebnis(tasten={}, fragen=[FRAGE_AM_ANTRIEB])

    ergebnis = Ergebnis(tasten={
        r: erkenne_taste(tasten[r], antworten, schwellen) for r in RICHTUNGEN if r in tasten
    })
    for taste in ergebnis.tasten.values():
        ergebnis.fragen += [f for f in taste.fragen if f not in ergebnis.fragen]

    if len(ergebnis.tasten) == 1:
        eine = antworten.get(FRAGE_EINE_TASTE)
        if eine is None:
            ergebnis.fragen.append(FRAGE_EINE_TASTE)
        elif eine:
            ergebnis.hinweise.append("eine_taste")

    auf, zu = ergebnis.tasten.get("auf"), ergebnis.tasten.get("zu")
    if auf and zu and auf.entity and auf.entity == zu.entity:
        # eine Entität für beide Richtungen: nur an verschiedenen Meldungen zu unterscheiden
        if auf.kurz is None or auf.kurz == zu.kurz or (auf.lang is not None and auf.lang == zu.lang):
            ergebnis.hinweise.append("richtungen_gleich")
        else:
            ergebnis.hinweise.append("eine_entitaet")

    ergebnis.unterstuetzt = (
        ergebnis.fertig
        and not {"eine_taste", "richtungen_gleich"} & set(ergebnis.hinweise)
        and not any(t.entity and t.entity.startswith("bus:") for t in ergebnis.tasten.values())
    )
    return ergebnis


_NAME = {"auf": "Auf", "zu": "Zu"}
_TEXT = {
    DAUER: "Taster mit Dauer: kurz unter {s} s, lang darüber",
    IMPULS: "Impuls fester Länge: nur eine Druckart",
    RAST: "Rastschalter, bleibt in der Stellung",
    WECHSEL: "Jeder Druck wechselt an/aus",
    EREIGNIS: "Ereignis-Taster: kurz „{kurz}“, lang „{lang}“",
    EREIGNIS_ZEIT: "Gedrückt und losgelassen: lang ab {s} s",
    EINE_ART: "Nur eine Druckart erkennbar",
    TEXT: "Meldung als Text: kurz „{kurz}“, lang „{lang}“",
    ZWEI_ENTITAETEN: "Eigene Entität für lang: {lang_entity}",
    NICHTS: "Keine Meldung angekommen: Dieser Schalter ist noch nicht erkennbar",
    UNKLAR: "Noch nicht eindeutig",
}


def beschreibung(taste: Taste) -> str:
    """Das Ergebnis einer Taste in Klartext."""
    return _TEXT[taste.typ].format(
        s=str(taste.schwelle_s).replace(".", ","), kurz=taste.kurz, lang=taste.lang, lang_entity=taste.entity_lang
    )


def uebernahme(ergebnis: Ergebnis) -> dict | None:
    """Was im Wandschalter gespeichert wird, ``None``, solange nichts Brauchbares vorliegt."""
    if not (ergebnis.fertig and ergebnis.unterstuetzt):
        return None
    angelernt: dict[str, dict] = {}
    felder: dict[str, object] = {"auf_entity": None, "zu_entity": None}
    for richtung, t in ergebnis.tasten.items():
        if not t.entity:
            continue
        felder[f"{richtung}_entity"] = t.entity
        angelernt[richtung] = {
            "quell_entity": t.entity, "typ": t.typ, "kurz": t.kurz, "lang": t.lang, "beginn": t.beginn,
            "schwelle_s": t.schwelle_s, "lang_entity": t.entity_lang, "beschreibung": beschreibung(t),
        }
    return {**felder, "angelernt": angelernt, "am_antrieb": ergebnis.am_antrieb}


def als_dict(ergebnis: Ergebnis) -> dict:
    """Für das Panel."""
    return {
        "fragen": ergebnis.fragen, "hinweise": ergebnis.hinweise, "am_antrieb": ergebnis.am_antrieb,
        "fertig": ergebnis.fertig, "unterstuetzt": ergebnis.unterstuetzt, "uebernahme": uebernahme(ergebnis),
        "tasten": {
            r: {"typ": t.typ, "entity": t.entity, "wiederholen": t.wiederholen, "kandidaten": t.kandidaten,
                "text": beschreibung(t), "richtung": _NAME[r],
                "kurz": t.kurz, "lang": t.lang, "schwelle_s": t.schwelle_s, "lang_entity": t.entity_lang}
            for r, t in ergebnis.tasten.items()
        },
    }
