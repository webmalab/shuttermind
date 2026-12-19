/* Shuttermind – Verwaltungs-Panel (reines JavaScript, keine Abhängigkeiten).
 *
 * Liest/schreibt die Rollladen-Konfigurationen über die WebSocket-Befehle der Integration
 * (shuttermind/info, liste, speichern, loeschen, zentrale, zentrale_speichern).
 *
 *
 * Aufbau der Oberfläche:
 *   Liste der Rollläden  ->  Editor mit Reitern  Allgemein | Fenster | Modi
 *   Modi: Übersicht/Reihenfolge + je Modus ein eigener Reiter mit Erklärungen und Zusammenfassung.
 */

const DOMAIN = "shuttermind";

// --- Sprache ---------------------------------------------------------------------------------------------
// Wie in den Karten: Der deutsche Text ist der Schlüssel, ``EN`` (unten) liefert Englisch. ``tr`` statt ``t``,
// weil ``t`` im Panel als Variablenname vorkommt. Nur innerhalb von Funktionen aufrufen, nie beim Laden.
let SPRACHE = "de";
let ORTSFORMAT = "de-DE"; // für Uhrzeit und Datum

export const spracheVon = (hass) => (String(hass?.locale?.language || hass?.language || "de").toLowerCase().startsWith("de") ? "de" : "en");

export function setzeSprache(hass) {
  SPRACHE = spracheVon(hass);
  ORTSFORMAT = SPRACHE === "de" ? "de-DE" : String(hass.locale?.language || hass.language);
}

/** Waagerechte Position einer Reiterleiste nach dem Neuzeichnen: die alte, aber der gewählte Reiter bleibt ganz sichtbar. */
export function leisteScroll(alt, breite, aktivLinks, aktivBreite) {
  if (aktivLinks < alt) return aktivLinks;
  if (aktivLinks + aktivBreite > alt + breite) return Math.max(0, aktivLinks + aktivBreite - breite);
  return alt;
}

/** Text in der eingestellten Sprache; ``{name}`` wird aus ``werte`` ersetzt. */
export function tr(text, werte) {
  const roh = (SPRACHE === "en" && EN[text]) || text;
  return werte ? roh.replace(/\{(\w+)\}/g, (_, k) => String(werte[k] ?? "")) : roh;
}

/** Reiterleisten, die sich auf schmalen Bildschirmen waagerecht schieben lassen. */
const LEISTEN = "nav.tabs, nav.modus-tabs, nav.unter-tabs";
/** Trennt das Symbol vom Namen eines Reiters („🔧 Testen“): auf schmalen Bildschirmen zeigt nur der gewählte Reiter den Namen. */
export function reiterTeile(text) {
  const t = String(text ?? "");
  const m = t.match(/^(\S+)\s+(.+)$/s);
  return m && !/[\p{L}\p{N}]/u.test(m[1]) ? { symbol: m[1], name: m[2] } : { symbol: "", name: t };
}

/** Innenleben eines Reiter-Knopfs: Symbol und Name getrennt, damit sich der Name schmal ausblenden lässt. */
export function reiterInhalt(text) {
  const { symbol, name } = reiterTeile(text);
  const roh = (x) => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  return symbol ? `<span class="r-symbol">${roh(symbol)}</span><span class="r-name"> ${roh(name)}</span>` : roh(name);
}

/**
 * Wohin beim Neuzeichnen gescrollt wird: gleiche Seite = wie bisher; neue Seite = nach oben,
 * nur die Liste springt zurück an die Stelle, an der man sie verlassen hat.
 */
export function scrollZiel(alt, neu, jetzt, merker) {
  if (alt === undefined || alt === neu) return jetzt;
  if (alt === "liste") merker._listeOben = jetzt;
  return neu === "liste" ? merker._listeOben || 0 : 0;
}

/** „fehlt“: Antriebswerte noch offen; „bereit“: bekannt, aber noch im Probebetrieb; sonst „“. */
export function antriebstestStand(daten, testbetrieb) {
  if (fahrverhaltenOffen(daten?.cover).length) return "fehlt";
  return testbetrieb ? "bereit" : "";
}

/** Einstellungen für alle Rollläden, die zur Einrichtung gehören: Text und Reiter, in dem man sie einstellt. */
const NOCH_ZU_TUN = {
  aussentemperatur: { text: "Außentemperatur wählen: Hitzeschutz, Jahreszeit und Frost-Schutz brauchen sie.", reiter: "wetter" },
  bundesland: { text: "Bundesland wählen: für regionale Feiertage im Zeit-Modus und im Sonderzeitraum.", reiter: "allgemein" },
};

/** Zeilen des Hinweises „Noch zu tun“; leer, solange noch kein Rollladen angelegt ist (dort führt der Willkommenstext). */
export function nochZuTun(offen, anzahlRollladen, brauchtTemperatur = true) {
  if (!anzahlRollladen || !Array.isArray(offen)) return [];
  return offen.filter((k) => NOCH_ZU_TUN[k] && (k !== "aussentemperatur" || brauchtTemperatur)).map((k) => ({ schluessel: k, ...NOCH_ZU_TUN[k] }));
}

/** Alle Reiterleisten, auch die der Modi; für den Rand-Verlauf, der zeigt, dass es seitlich weitergeht. */
const ALLE_LEISTEN = "nav.tabs, nav.modus-tabs, nav.unter-tabs";

/** Setzt die Klassen „mehr-links“ und „mehr-rechts“, solange die Leiste seitlich weiterläuft. */
export function leistenRand(leiste) {
  const max = leiste.scrollWidth - leiste.clientWidth;
  const links = leiste.scrollLeft > 2;
  const rechts = max > 2 && leiste.scrollLeft < max - 2;
  for (const el of [leiste, leiste.parentElement?.classList.contains("leiste-huelle") ? leiste.parentElement : null]) {
    el?.classList.toggle("mehr-links", links);
    el?.classList.toggle("mehr-rechts", rechts);
  }
}

/** Legt Pfeil-Knöpfe ‹ › neben eine Leiste; sie erscheinen nur, solange es in die Richtung weitergeht. */
function leistenPfeile(leiste) {
  if (leiste.parentElement?.classList.contains("leiste-huelle")) return;
  const huelle = document.createElement("div");
  huelle.className = "leiste-huelle";
  leiste.replaceWith(huelle);
  huelle.append(leiste);
  for (const [richtung, zeichen] of [[-1, "‹"], [1, "›"]]) {
    const knopf = document.createElement("button");
    knopf.type = "button";
    knopf.className = `leiste-pfeil ${richtung < 0 ? "links" : "rechts"}`;
    knopf.textContent = zeichen;
    knopf.setAttribute("aria-hidden", "true");
    knopf.tabIndex = -1;
    knopf.addEventListener("click", () => leiste.scrollBy({ left: richtung * leiste.clientWidth * 0.7, behavior: "smooth" }));
    huelle.append(knopf);
  }
}

/** Was beim Anlernen erkannt wurde, in der Sprache des Benutzers (Sätze wie in logic/anlernen.py). */
export function anlernText(g) {
  const vorlage = ANLERN_TEXT[g?.typ];
  if (!vorlage) return g?.beschreibung || g?.text || g?.typ || "";
  const s = g.schwelle_s == null ? "" : String(g.schwelle_s).replace(".", SPRACHE === "de" ? "," : ".");
  return tr(vorlage, { s, kurz: g.kurz, lang: g.lang, lang_entity: g.lang_entity });
}

const ANLERN_TEXT = {
  dauer: "Taster mit Dauer: kurz unter {s} s, lang darüber",
  impuls: "Impuls fester Länge: nur eine Druckart",
  rast: "Rastschalter, bleibt in der Stellung",
  wechsel: "Jeder Druck wechselt an/aus",
  ereignis: "Ereignis-Taster: kurz „{kurz}“, lang „{lang}“",
  ereignis_zeit: "Gedrückt und losgelassen: lang ab {s} s",
  eine_art: "Nur eine Druckart erkennbar",
  text: "Meldung als Text: kurz „{kurz}“, lang „{lang}“",
  zwei_entitaeten: "Eigene Entität für lang: {lang_entity}",
  nichts: "Keine Meldung angekommen: Dieser Schalter ist noch nicht erkennbar",
  unklar: "Noch nicht eindeutig",
};

const AKTION_TEXT = {
  standard: "Standard (wie im Reiter „Fenster“)",
  ignorieren: "Nichts ändern",
  position: "Feste Position fahren",
  min_position: "Mindestposition halten",
  pausieren: "Modus pausieren",
};
// Im Reiter „Fenster“ selbst gibt es nur diese (kein „Standard“ und kein „Modus pausieren“)
const FENSTER_AKTIONEN = [
  ["position", "Feste Position fahren"],
  ["min_position", "Mindestposition halten"],
  ["ignorieren", "Nichts ändern"],
];
const FENSTER_NICHTS_ERKLAERUNG = "Hier passiert bei diesem Zustand nichts. Ein einzelner Modus kann trotzdem etwas Eigenes festlegen.";
const ANLERN_PAUSE_MS = 1500; // zwischen zwei Aufnahmen beim Anlernen der Wandschalter
const fensterNichtsWarnung = () => `<div class="info-hinweis" data-aussperr-warnung>⚠ <b>${tr("Bei Türen kannst du dich aussperren:")}</b> ${tr("Ohne Einstellung fährt der Rollladen auch bei offener Tür zu – durch die Automatik (jeder Modus auf „Standard“), eine Gruppenfahrt oder den Wandtaster „Zu“.")}</div>`;
const AKTION_ERKLAERUNG = {
  standard: "Es gilt, was du im Reiter „Fenster“ für diesen Zustand eingestellt hast (Feste Position, Mindestposition oder nichts).",
  ignorieren: "Der Modus fährt, egal ob das Fenster offen ist.",
  min_position: "Der Rollladen darf nicht weiter zufahren als diese Position (Lüftungsspalt, z. B. 50 %). Fährt der Modus weiter zu, wird er auf diese Position begrenzt.",
  pausieren: "Solange das Fenster offen ist, tut dieser Modus nichts. Ein anderer Modus oder die Standardposition übernimmt.",
  position: "Bei offenem Fenster fährt der Rollladen stattdessen auf diese feste Position (z. B. 100 % = ganz auf, damit niemand ausgesperrt wird).",
};

const MODUS_INFO = {
  zeit: {
    icon: "🕒", label: "Zeit", verfuegbar: true, satz: "Auf und zu nach Uhrzeit oder Sonne.",
    kurz: "Fährt abends zu und morgens wieder auf – nach Sonnenstand oder Uhrzeit, getrennt für Winter und Sommer, am Wochenende auf Wunsch später.",
  },
  sonderzeitraum: {
    icon: "📅", label: "Sonderzeitraum", verfuegbar: true, satz: "Eigene Zeiten in einem Zeitraum.",
    kurz: "Gilt nur in einem festen Zeitraum (z. B. ab 1. Advent) mit eigenem Zeitfenster und eigener Position – etwa abends länger offen halten.",
  },
  manuell: {
    icon: "✋", label: "Manuell", verfuegbar: true, satz: "Merkt Handbedienung und pausiert.",
    kurz: "Erkennt Bedienung von Hand (Raum-Cover, Wandschalter, App) und pausiert dann die Automatik – bis zu einem Sonnen-Zeitpunkt, spätestens nach einigen Stunden.",
  },
  schlummer: {
    icon: "🧸", label: "Schlummermodus", verfuegbar: true, satz: "Bleibt zu, bis jemand ihn aufhebt.",
    kurz: "Fährt zu festen Zeiten zu und bleibt zu, bis jemand ihn aufhebt – durch Öffnen von Hand, per Schalter, Reset oder automatisch zu einer Uhrzeit (z. B. Kinderzimmer).",
  },
  schlaf: {
    icon: "🌙", label: "Schlafmodus", verfuegbar: false, veraltet: true,
    kurz: "Der Schlafmodus ist jetzt Teil der Grenze/Sperre (Feste Position).",
  },
  hitzeschutz: {
    icon: "☀️", label: "Hitzeschutz", verfuegbar: true, satz: "Schatten bei Sonne und Hitze.",
    kurz: "Fährt bei starker Sonne und Hitze auf eine niedrige Position und entspannt, wenn es wieder dunkler wird – nach der Klarheit des Himmels (Helligkeit im Verhältnis zum Klarhimmel-Wert) und der Sonnenhöhe. Fährt nie von selbst auf.",
  },
  wetterschutz: {
    icon: "🌪️", label: "Wetterschutz", verfuegbar: true, satz: "Schützt bei Sturm, Regen, Hagel.",
    kurz: "Fährt bei Sturm, Regen, Gewitter oder Hagel auf eine je Auslöser eingestellte Position – mit Freigabe-Schwellen und Ruhezeiten, damit nichts hin- und herfährt. Stelle ihn in der Modus-Liste weit nach oben.",
  },
  begrenzer: {
    icon: "🚧", label: "Grenze/Sperre", verfuegbar: true, satz: "Feste Position, Grenze oder Sperre.",
    kurz: "Hält eine feste Position (z. B. Mittagsschlaf) oder begrenzt den Rollladen auf einen Bereich mit Mindest- und/oder Höchstposition (z. B. Katzenschutz) oder sperrt automatische Fahrten (z. B. Frost) – per Schalter, optional nur wenn eine Bedingung erfüllt ist.",
  },
};
const MODUS_TEXT = Object.fromEntries(Object.entries(MODUS_INFO).map(([k, v]) => [k, v.label]));
const FAEHIGKEIT_TEXT = { "": "– noch offen (Messfahrt) –", ja: "Ja", nein: "Nein" };
/** Farbe des Zustandspunkts auf der Rollladenkarte. */
export function punktKlasse(zustand) {
  if (zustand === "open") return "offen";
  if (zustand === "closed") return "zu";
  if (zustand === "opening" || zustand === "closing") return "faehrt";
  return "fehlt";
}

/** Ab dieser Länge wird ein Hilfetext im Expertenmodus auf den ersten Satz gekürzt. */
export const HILFE_LANG = 140;

/** Teilt einen Hilfetext in den ersten Satz und den Rest; null, wenn es nichts zu kürzen gibt. */
export function hilfeTeilen(text) {
  const t = String(text);
  const re = /[.?!:]\s(?=[A-ZÄÖÜ„0-9])/g;
  let m;
  while ((m = re.exec(t))) {
    const ende = m.index + 1;
    const kurz = t.slice(0, ende);
    if (kurz.length < 20) continue;
    if ((kurz.match(/\(/g) || []).length > (kurz.match(/\)/g) || []).length) continue; // nicht mitten in einer Klammer
    const wort = /(\S+)[.?!:]$/.exec(kurz)?.[1] || "";
    if (t[m.index] === "." && (wort.length <= 3 || /^(bzw|usw|ggf|inkl|evtl|Sek|Min|Std|Nr)$/.test(wort))) continue; // Abkürzung wie „z. B.“
    if (t.length - ende < 30) return null;
    return { kurz, rest: t.slice(ende) };
  }
  return null;
}

/** Felder der Antriebswerte, die die Messfahrt füllen muss (leer = noch offen). */
export const FAHRVERHALTEN = { fahrstatus: "Meldet „öffnet/schließt“", position: "Position anfahrbar", stopp: "Stopp möglich", handbedienung: "Art der Bedienung" };
/** Namen der noch offenen Felder der Antriebswerte („auto“ aus alten Ständen zählt als offen). */
export function fahrverhaltenOffen(cover) {
  return Object.entries(FAHRVERHALTEN).filter(([feld]) => [undefined, null, "", "auto"].includes(cover?.[feld])).map(([, name]) => name);
}

// --- Hilfsfunktionen (exportiert, getestet) -----------------------------------------------------

export function slug(text) {
  const s = String(text || "")
    .toLowerCase()
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return s || "x";
}

/** Entity-ID-Namensteil, wie Home Assistant ihn aus einem Gerätenamen bildet (ä -> a ...). */
function haSlug(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/ä/g, "a").replace(/ö/g, "o").replace(/ü/g, "u").replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

/**
 * Assistent, Schritt „Fenster“: Zustände „Offen“ (irgendein Sensor offen) und „Gekippt“ (ein Griff gekippt) aus allen
 * Sensoren bilden. „Offen“ steht vorn: Der erste passende Zustand gilt. Gewählte Positionen bleiben erhalten.
 */
export function asFensterZustaende(e) {
  const zustand = (id, name) => e.fensterzustaende.find((z) => z.id === id)
    || { id, name, verknuepfung: "und", bedingungen: [], verhalten: { aktion: id === "offen" ? "position" : "min_position", wert: null } };
  const offen = zustand("offen", tr("Offen"));
  offen.bedingungen = e.kontakte.map((k) => ({ kontakt_id: k.id, ist: "offen" }));
  offen.verknuepfung = e.kontakte.length > 1 ? "oder" : "und";
  const griffe = e.kontakte.filter((k) => k.typ === "griff");
  const liste = [offen];
  if (griffe.length) {
    const gekippt = zustand("gekippt", tr("Gekippt"));
    gekippt.bedingungen = griffe.map((k) => ({ kontakt_id: k.id, ist: "gekippt" }));
    gekippt.verknuepfung = griffe.length > 1 ? "oder" : "und";
    liste.push(gekippt);
  }
  e.fensterzustaende = [...liste, ...e.fensterzustaende.filter((z) => !["offen", "gekippt"].includes(z.id))];
}

export function eindeutigeId(name, vorhanden) {
  const basis = slug(name);
  let kandidat = basis;
  let n = 1;
  while (vorhanden.includes(kandidat)) {
    n += 1;
    kandidat = `${basis}_${n}`;
  }
  return kandidat;
}

// --- Einrichtungsassistent: reine Hilfsfunktionen (exportiert, getestet) ------------------------------------------

/** Vorbelegte Reihenfolge der Modi (oben gewinnt). */
export const MODUS_RANG = ["begrenzer", "wetterschutz", "manuell", "sonderzeitraum", "schlummer", "zeit", "hitzeschutz"];

/** Fährt ein Zeit-Modus über dem Hitzeschutz aktiv auf, meldet er den ganzen Tag eine Position. */
export function hitzeVerdeckt(modi) {
  const zeit = (modi || []).findIndex((m) => m.typ === "zeit" && m.aktiv !== false
    && Object.values(m.einstellungen?.plaene || {}).some((p) => p?.aktiv !== false && p?.auffahren?.aktiv));
  return zeit >= 0 && modi.some((m, i) => i > zeit && m.typ === "hitzeschutz" && m.aktiv !== false);
}
const hitzeVerdecktWarnung = () => `<div class="info-hinweis" data-hitze-verdeckt>⚠ <b>${tr("Der Hitzeschutz kommt tagsüber nicht zum Zug:")}</b> ${tr("Der Zeit-Modus steht über ihm und fährt aktiv auf, damit gilt seine Position den ganzen Tag. Schieb den Hitzeschutz über den Zeit-Modus oder schalte das aktive Auffahren ab.")}</div>`;

/** Neuen Modus an seinem üblichen Platz einreihen; eine von Hand geänderte Reihenfolge bleibt. */
export function modusEinreihen(modi, modus) {
  const rang = (m) => MODUS_RANG.indexOf(m.typ);
  const stelle = modi.findIndex((m) => rang(m) > rang(modus));
  modi.splice(stelle < 0 ? modi.length : stelle, 0, modus);
  return modus;
}

const ENTITAET_NAMEN = {
  sperr_entity: "Sperr-Entität", lux_entity: "Lux-Sensor", aussentemp_entity: "Außentemperatur", innen_temp_entity: "Innentemperatur",
  boeen_entity: "Windböen", regen_entity: "Niederschlagsrate", blitz_entity: "Blitzentfernung", blitz_zeit_entity: "Zeit des letzten Blitzes",
  hagel_entity: "Hagelsensor", warn_entities: "Warnsensor", auf_entity: "Wandschalter auf", zu_entity: "Wandschalter zu", jahreszeit_entitaet: "Jahreszeit",
};
const istEntitaetsSchluessel = (k) => k === "entity_id" || k === "jahreszeit_entitaet" || k.endsWith("_entity") || k.endsWith("_entities");

/** Alle Entitäten eines Rollladens außer dem Antrieb: [{entity_id, verwendungen: ["Innentemperatur (Hitzeschutz)", ...]}]. */
export function raumEntitaeten(daten) {
  const gefunden = new Map();
  const merke = (id, text) => {
    if (typeof id !== "string" || !id) return;
    if (!gefunden.has(id)) gefunden.set(id, []);
    if (!gefunden.get(id).includes(text)) gefunden.get(id).push(text);
  };
  const lauf = (wert, wo, oben) => {
    if (Array.isArray(wert)) { wert.forEach((x) => lauf(x, wo, oben)); return; }
    if (!wert || typeof wert !== "object") return;
    for (const [k, v] of Object.entries(wert)) {
      if (!istEntitaetsSchluessel(k)) { lauf(v, wo, k); continue; }
      const art = tr(k !== "entity_id" ? ENTITAET_NAMEN[k] || k : oben === "konditionen" ? tr("Bedingung") : tr("Entität"));
      for (const id of [v].flat()) merke(id, wo ? `${art} (${wo})` : art);
    }
  };
  for (const k of daten.kontakte || []) merke(k.entity_id, tr("Kontakt „{name}“", { name: k.name }));
  merke(daten.sperr_entity, tr("Sperr-Entität"));
  for (const m of daten.modi || []) lauf(m.einstellungen, m.name, "");
  return [...gefunden].map(([entity_id, verwendungen]) => ({ entity_id, verwendungen }));
}

/** Fensterzustand überall austragen, wo ein Modus oder Plan eigenes Verhalten dafür hat. */
function zustandAustragen(daten, id) {
  for (const m of daten.modi) {
    delete m.fenster_verhalten?.pro_zustand?.[id];
    for (const p of Object.values(m.einstellungen?.plaene || {})) {
      delete p.fenster_verhalten?.pro_zustand?.[id];
      delete p.fenster_verhalten_alternativ?.pro_zustand?.[id];
    }
  }
}

/** Schritt des Assistenten -> Art des Modus, den er abfragt. */
const AS_TYPEN = { zeit: "zeit", manuell: "manuell", schlummer: "schlummer", hitze: "hitzeschutz", wetter: "wetterschutz", begrenzer: "begrenzer", sonder: "sonderzeitraum" };

/**
 * Kopie eines Rollladens für einen anderen Raum: abgewählte Modi fallen weg, jede Entität wird durch die
 * Zuordnung ersetzt (``null`` = weglassen, nicht genannt = unverändert).
 */
export function kopieAnwenden(entwurf, abgewaehlt = [], zuordnung = {}) {
  const d = JSON.parse(JSON.stringify(entwurf));
  d.modi = d.modi.filter((m) => !abgewaehlt.includes(m.id));
  delete d.gruppen_regeln; // Gruppen werden für den neuen Rollladen eigens eingestellt
  const neu = (id) => (typeof id === "string" && Object.prototype.hasOwnProperty.call(zuordnung, id) ? zuordnung[id] : id);

  const weg = new Set(d.kontakte.filter((k) => neu(k.entity_id) === null).map((k) => k.id));
  d.kontakte = d.kontakte.filter((k) => !weg.has(k.id)).map((k) => ({ ...k, entity_id: neu(k.entity_id) }));
  if (weg.size) {
    const bleibt = [];
    for (const z of d.fensterzustaende) {
      const vorher = z.bedingungen.length;
      z.bedingungen = z.bedingungen.filter((b) => !weg.has(b.kontakt_id));
      if (vorher && !z.bedingungen.length) zustandAustragen(d, z.id);
      else bleibt.push(z);
    }
    d.fensterzustaende = bleibt;
  }
  d.sperr_entity = neu(d.sperr_entity);

  const lauf = (wert) => {
    if (Array.isArray(wert)) { wert.forEach(lauf); return; }
    if (!wert || typeof wert !== "object") return;
    for (const k of Object.keys(wert)) {
      const v = wert[k];
      if (k === "konditionen" && Array.isArray(v)) {
        wert[k] = v.filter((x) => neu(x.entity_id) !== null);
        lauf(wert[k]);
      } else if (istEntitaetsSchluessel(k)) {
        wert[k] = Array.isArray(v) ? v.map(neu).filter(Boolean) : neu(v);
      } else {
        lauf(v);
        if (v && Array.isArray(v.konditionen) && !v.konditionen.length) wert[k] = null;
      }
    }
  };
  for (const m of d.modi) {
    lauf(m.einstellungen);
    const e = m.einstellungen;
    if (e.wandschalter) e.wandschalter = e.wandschalter.filter((w) => w.auf_entity || w.zu_entity);
    if (e.jahreszeit_modus === "entitaet" && !e.jahreszeit_entitaet) e.jahreszeit_modus = "automatisch";
  }
  return d;
}

/** Meint dieser Zeitpunkt den Morgen? Auffahr-Pfade immer, Zufahren nie, sonst entscheidet der bisherige Wert. */
function istMorgens(pfad, bisher) {
  if (/\.(auffahren|frei)\./.test(pfad)) return true;
  if (/\.zufahren\./.test(pfad)) return false;
  if (bisher?.art === "sonne") return /Dawn|sunrise/.test(String(bisher.wert));
  if (bisher?.art === "uhrzeit") return String(bisher.wert) >= "04:00" && String(bisher.wert) < "12:00";
  return /\.einstellungen\.ende\.art$/.test(pfad); // Ende des Schlummermodus: morgens
}

/** Wo „weglassen“ eine „und“-Bedingung nur teilweise entfernt, greift sie danach öfter. Liefert die Namen. */
export function abgeschwaecht(entwurf, abgewaehlt = [], zuordnung = {}) {
  const fehlt = (id) => Object.prototype.hasOwnProperty.call(zuordnung, id) && zuordnung[id] === null;
  const teils = (liste, weg) => { const n = liste.filter(weg).length; return n > 0 && n < liste.length; };
  const weg = new Set((entwurf.kontakte || []).filter((k) => fehlt(k.entity_id)).map((k) => k.id));
  const namen = (entwurf.fensterzustaende || [])
    .filter((z) => z.verknuepfung !== "oder" && teils(z.bedingungen, (b) => weg.has(b.kontakt_id))).map((z) => tr("Fensterzustand „{name}“", { name: z.name }));
  const lauf = (wert) => {
    if (!wert || typeof wert !== "object") return false;
    if (Array.isArray(wert.konditionen) && wert.verknuepfung !== "oder" && teils(wert.konditionen, (x) => fehlt(x.entity_id))) return true;
    return Object.values(wert).some(lauf);
  };
  for (const m of entwurf.modi) if (!abgewaehlt.includes(m.id) && lauf(m.einstellungen)) namen.push(tr("Bedingung bei „{name}“", { name: m.name }));
  return namen;
}

/** Ziehen und Ablegen: Zielplatz für ``verschiebe``, wenn vor (``dahinter`` = false) oder hinter dem Kärtchen ``ziel`` abgelegt wird. */
export function ablageZiel(von, ziel, dahinter) {
  const platz = ziel + (dahinter ? 1 : 0); // Einfügestelle in der Liste, solange das gezogene Kärtchen noch drin ist
  return platz > von ? platz - 1 : platz;
}

/** Liste mit dem Eintrag ``von`` an Platz ``nach`` (Ränder werden begrenzt). */
export function verschiebe(liste, von, nach) {
  const neu = [...liste];
  if (von < 0 || von >= neu.length) return neu;
  const ziel = Math.max(0, Math.min(neu.length - 1, nach));
  const [eintrag] = neu.splice(von, 1);
  neu.splice(ziel, 0, eintrag);
  return neu;
}

/**
 * Eigene Modi und die Regeln aller Gruppen des Rollladens in einer Liste (wie logic/gruppen.py ``anordnen``).
 * Einträge: ``{ art: "modus", modus, i }`` oder ``{ art: "regel", mid, gruppe, regel, aus }``; abgeschaltete Regeln
 * stehen mit ``aus: true`` an ihrem Platz.
 */
export function gemischteReihenfolge(daten, gruppen, rollladenId) {
  const modi = daten.modi || [];
  const abweichung = daten.gruppen_regeln || {};
  const regeln = [];
  for (const g of rollladenId ? gruppen || [] : []) {
    if (!(g.rollladen || []).includes(rollladenId)) continue;
    for (const r of g.regeln || []) {
      const mid = `g_${g.id}_${r.id}`;
      if (regeln.some((x) => x.mid === mid)) continue;
      const a = abweichung[mid] || {};
      regeln.push({ art: "regel", mid, gruppe: g, regel: r, aus: Boolean(a.aus), nach: a.nach });
    }
  }
  const eigene = new Set(modi.map((m) => m.id).filter(Boolean));
  const regelIds = new Set(regeln.map((r) => r.mid));
  const anker = {};
  for (const r of regeln) {
    const p = typeof r.nach === "string" ? r.nach : "";
    anker[r.mid] = p !== r.mid && (eigene.has(p) || regelIds.has(p)) ? p : "";
  }
  const schlummer = (von) => regeln.filter((r) => anker[r.mid] === von);
  for (;;) { // Ringe auflösen: Unerreichbares rutscht nach oben
    const erreicht = new Set();
    const stapel = ["", ...eigene];
    while (stapel.length) {
      for (const r of schlummer(stapel.pop())) {
        if (!erreicht.has(r.mid)) {
          erreicht.add(r.mid);
          stapel.push(r.mid);
        }
      }
    }
    const rest = regeln.find((r) => !erreicht.has(r.mid));
    if (!rest) break;
    anker[rest.mid] = "";
  }
  const aus = [];
  const folge = (von) => {
    for (const r of schlummer(von)) {
      aus.push(r);
      folge(r.mid);
    }
  };
  folge("");
  modi.forEach((m, i) => {
    aus.push({ art: "modus", modus: m, i });
    if (m.id) folge(m.id);
  });
  return aus;
}

/** Schreibt eine (umsortierte) gemischte Liste zurück: Reihenfolge der eigenen Modi und ``nach`` jeder Regel. */
export function reihenfolgeAnwenden(daten, liste) {
  const abweichung = JSON.parse(JSON.stringify(daten.gruppen_regeln || {}));
  let vorher = "";
  for (const x of liste) {
    if (x.art === "regel") {
      const a = abweichung[x.mid] || {};
      if (vorher) a.nach = vorher;
      else delete a.nach;
      if (Object.keys(a).length) abweichung[x.mid] = a;
      else delete abweichung[x.mid];
      vorher = x.mid;
    } else if (x.modus.id) vorher = x.modus.id;
  }
  return { ...daten, modi: liste.filter((x) => x.art === "modus").map((x) => x.modus), gruppen_regeln: abweichung };
}

/** Einen Eintrag aus der gemischten Reihenfolge nehmen, ohne dass die Gruppenregeln dahinter nach oben rutschen
 * (sie hängen dann am Vorgänger des entfernten Eintrags). */
export function ohneEintrag(daten, liste, weg) {
  const neu = reihenfolgeAnwenden(daten, liste.filter((x) => !weg(x)));
  for (const x of liste) if (x.art === "regel" && weg(x)) delete neu.gruppen_regeln[x.mid];
  return neu;
}

/** Ein Rollladen verliert alle Regeln einer Gruppe (Gruppe gelöscht oder er ist kein Mitglied mehr): Regeln anderer
 * Gruppen, die „nach“ einer davon standen, rücken an deren Stelle. ``null`` = nichts zu ändern. */
export function ohneGruppe(daten, gruppen, rollladenId, gruppenId) {
  const praefix = `g_${gruppenId}_`;
  const betroffen = Object.values(daten.gruppen_regeln || {}).some((a) => a && typeof a.nach === "string" && a.nach.startsWith(praefix));
  if (!betroffen) return null;
  const neu = ohneEintrag(daten, gemischteReihenfolge(daten, gruppen, rollladenId), (x) => x.art === "regel" && x.mid.startsWith(praefix));
  return { ...daten, gruppen_regeln: neu.gruppen_regeln };
}

export const GRUPPEN_TYPEN = ["begrenzer", "zeit", "schlummer"];
export const ANPASSUNGEN = ["position_zu", "position_auf", "versatz_min"];
const MAX_VERSATZ_MIN = 720;

function prozentOderNull(w) {
  return typeof w === "number" && Number.isFinite(w) && w >= 0 && w <= 100 ? Math.round(w) : null;
}

function versatzOderNull(w) {
  return typeof w === "number" && Number.isFinite(w) && w !== 0 && Math.abs(w) <= MAX_VERSATZ_MIN ? Math.trunc(w) : null;
}

/** Zeit-/Schlummermodus einer Gruppe mit den Anpassungen eines Rollladens (wie logic/gruppen.py ``angepasst``). */
export function regelAngepasst(regel, a = {}) {
  if (!["zeit", "schlummer"].includes(regel.typ) || !regel.einstellungen) return regel;
  const zu = prozentOderNull(a.position_zu);
  const auf = prozentOderNull(a.position_auf);
  const versatz = versatzOderNull(a.versatz_min) || 0;
  if (zu === null && auf === null && !versatz) return regel;
  const schiebe = (zp) => (zp && typeof zp === "object" && versatz
    ? { ...zp, versatz_min: Math.max(-MAX_VERSATZ_MIN, Math.min(MAX_VERSATZ_MIN, (Number(zp.versatz_min) || 0) + versatz)) } : zp);
  const plaene = {};
  for (const [name, alt] of Object.entries(regel.einstellungen.plaene || {})) {
    const p = { ...alt };
    if (regel.typ === "schlummer") {
      if (zu !== null) p.position = zu;
      if (Array.isArray(p.zeitpunkte)) p.zeitpunkte = p.zeitpunkte.map(schiebe);
    } else {
      // nur vorhandene Zeitpunkte verschieben – ein fehlender bleibt fehlend (wie logic/gruppen.py)
      const mitZp = (d) => ("zeitpunkt" in d ? { ...d, zeitpunkt: schiebe(d.zeitpunkt) } : { ...d });
      if (p.zufahren) p.zufahren = { ...mitZp(p.zufahren), ...(zu !== null ? { position: zu } : {}) };
      if (p.auffahren) {
        p.auffahren = { ...mitZp(p.auffahren), ...(auf !== null ? { position: auf } : {}) };
        if (p.auffahren.frei) p.auffahren.frei = mitZp(p.auffahren.frei);
      }
    }
    plaene[name] = p;
  }
  return { ...regel, einstellungen: { ...regel.einstellungen, plaene } };
}

/** Fensterverhalten einer Gruppenregel: nur „Standard“ (wie logic/gruppen.py ``ohne_fensterzustaende``). */
export function ohneFensterzustaende(regel) {
  const ohne = (fv) => (fv && typeof fv === "object" ? { ...fv, pro_zustand: {} } : fv);
  const neu = { ...regel };
  if ("fenster_verhalten" in regel) neu.fenster_verhalten = ohne(regel.fenster_verhalten);
  if (regel.typ === "zeit" && regel.einstellungen?.plaene) {
    neu.einstellungen = { ...regel.einstellungen, plaene: Object.fromEntries(Object.entries(regel.einstellungen.plaene).map(([k, p]) =>
      [k, p && typeof p === "object" ? { ...p, fenster_verhalten: ohne(p.fenster_verhalten), fenster_verhalten_alternativ: ohne(p.fenster_verhalten_alternativ) } : p])) };
  }
  return neu;
}

/** Gruppen so, wie der Server sie liest: nur Regeln erlaubter Art mit Kennung, ohne Fensterzustände. */
export function gruppenLesen(roh) {
  return (Array.isArray(roh) ? roh : []).filter((g) => g && typeof g === "object" && g.id).map((g) => ({
    ...g,
    rollladen: Array.isArray(g.rollladen) ? g.rollladen : [],
    regeln: (Array.isArray(g.regeln) ? g.regeln : [])
      .filter((r) => r && typeof r === "object" && r.id && GRUPPEN_TYPEN.includes(r.typ)).map(ohneFensterzustaende),
  }));
}

/** Kurzfassung der Anpassungen, z. B. „zu 0 %, auf 80 %, −15 Min.“ (leer = keine). */
export function anpassungText(regel, a = {}) {
  if (!["zeit", "schlummer"].includes(regel.typ)) return "";
  const teile = [];
  const zu = prozentOderNull(a.position_zu);
  const auf = regel.typ === "zeit" ? prozentOderNull(a.position_auf) : null;
  const v = versatzOderNull(a.versatz_min);
  if (zu !== null) teile.push(tr("zu {wert} %", { wert: zu }));
  if (auf !== null) teile.push(tr("auf {wert} %", { wert: auf }));
  if (v) teile.push(`${v > 0 ? "+" : "−"}${Math.abs(v)} ${tr("Min.")}`);
  return teile.join(", ");
}

/** Regel ``mid`` bei diesem Rollladen an- oder abschalten (``gilt`` = true heißt: Regel wirkt hier). */
export function regelGilt(daten, mid, gilt) {
  const abweichung = { ...(daten.gruppen_regeln || {}) };
  const a = { ...(abweichung[mid] || {}) };
  if (gilt) delete a.aus;
  else a.aus = true;
  if (Object.keys(a).length) abweichung[mid] = a;
  else delete abweichung[mid];
  return { ...daten, gruppen_regeln: abweichung };
}

/** Zielplatz beim Ziehen: die Zeile, über deren Mitte der Zeiger steht (``rects``: Rechtecke der Zeilen). */
export function zielPlatz(rects, y, von) {
  if (!rects.length) return von;
  for (let i = 0; i < rects.length; i += 1) {
    if (y < rects[i].top + rects[i].height / 2) return i > von ? i - 1 : i;
  }
  return rects.length - 1;
}

/** Vorgaben der Zentrale für Sprünge und Messfahrt (wie in zentrale.py / logic/spruenge.py). */
const ZENTRALE_SPRUNG_VORGABEN = {
  sprung_schwelle_prozent: 20, sprung_rueckkehr_s: 90, sprung_hinweis_anzahl: 2, sprung_hinweis_tage: 7,
  antriebstest_beobachten_s: 120, antriebstest_fremd_s: 90,
};

/** Schritte der Messfahrt (Anzeige „Danach: …“). */
const AT_SCHRITTE = {
  vorbereitung: "ganz auf", zu: "ganz zu", auf: "ganz auf", stopp: "Stopp", position: "Position", zurueck: "ganz auf",
  hand: "von Hand", ausrollen: "von Hand", beobachten: "beobachten", fremd_hin: "anderes Cover", fremd_zurueck: "anderes Cover",
};

/**
 * Schritte für die Fortschrittsanzeige: erledigte, laufender und kommende Schritt mit Namen;
 * gleiche Namen direkt hintereinander werden zusammengefasst (z. B. „von Hand“ + Ausrollen).
 */
export function fortschrittSchritte(erledigt, aktuell, rest, name = (x) => x) {
  const liste = [
    ...(erledigt || []).map((x) => [name(x), "fertig"]),
    ...(aktuell ? [[name(aktuell), "aktiv"]] : []),
    ...(rest || []).map((x) => [name(x), "offen"]),
  ].filter(([n]) => n);
  const schritte = [];
  for (const [label, zustand] of liste) {
    const letzter = schritte[schritte.length - 1];
    if (letzter && letzter.label === label) {
      if (zustand === "aktiv" || letzter.zustand === "aktiv") letzter.zustand = "aktiv";
      else if (zustand === "offen") letzter.zustand = "offen";
    } else schritte.push({ label, zustand });
  }
  return schritte;
}

/** Sekunden als „m:ss“. */
export function mmss(sekunden) {
  const s = Math.max(0, Math.floor(Number(sekunden) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Sekunden seit einem ISO-Zeitpunkt (nie negativ). */
function seitIso(iso) {
  const t = Date.parse(iso);
  return Number.isFinite(t) ? Math.max(0, (Date.now() - t) / 1000) : 0;
}

/** Name eines Schritts der Messfahrt; weitere Durchläufe („zu2“, „pause2“) mit Nummer. */
export function atSchrittName(x, mehrere = false) {
  const m = /^(zu|auf|pause)(\d+)$/.exec(x || "");
  if (!m) {
    const text = AT_SCHRITTE[x] ? tr(AT_SCHRITTE[x]) : "";
    return mehrere && (x === "zu" || x === "auf") ? `1. ${text}` : text;
  }
  return m[1] === "pause" ? tr("Pause") : `${m[2]}. ${tr(AT_SCHRITTE[m[1]])}`;
}

/** Was die Messfahrt messen kann (Auswahl „Was soll gemessen werden?“). */
export const AT_UMFAENGE = {
  komplett: ["Komplett", "Alles: Fahrten mit allen Meldungen, Stopp, Position, Handbedienung und Beobachten. Ergibt Vorschläge für alle Antriebswerte."],
  fahrzeit: ["Nur Fahrzeiten", "Mehrere Durchläufe ganz zu und ganz auf mit Pause gegen Überhitzung; vorgeschlagen wird die längste Zeit plus Puffer (10\u00a0%, mindestens 2 Sekunden)."],
  faehigkeiten: ["Nur Stopp und Position", "Ganz zu und auf (als Grundlage), dann unterwegs anhalten und eine Position anfahren."],
  hand: ["Nur Handbedienung", "Du fährst den Rollladen einmal selbst; danach wird kurz beobachtet."],
  spruenge: ["Nur Sprünge beobachten", "Der Rollladen steht; gemeldet wird jede Bewegung ohne Befehl, auf Wunsch während ein anderes Cover fährt."],
};

/** Ungefähre Dauer der Messfahrt in Minuten (zur Anzeige vor dem Start). */
export function atDauerMin({ umfang = "komplett", durchlaeufe = 1, pause_s = 120, fremd = false, fahrzeit_s = null } = {}) {
  const f = (Number(fahrzeit_s) > 0 ? Number(fahrzeit_s) : 30) + 10;
  const n = Math.max(1, Number(durchlaeufe) || 1);
  const fahrten = (k) => k * 2 * f + (k - 1) * (Number(pause_s) || 0);
  const fremdS = fremd ? 180 : 0;
  const s = {
    komplett: fahrten(n) + 3 * f + 60 + 120 + fremdS,
    fahrzeit: fahrten(n),
    faehigkeiten: fahrten(1) + 3 * f,
    hand: 60 + 120,
    spruenge: 120 + fremdS,
  }[umfang] ?? fahrten(1);
  return Math.max(1, Math.round(s / 60));
}

/** Felder, die die Messfahrt vorschlagen kann (alle unter ``cover``). */
const AT_FELDER = {
  fahrstatus: "Meldet „öffnet/schließt“", meldeverzoegerung_s: "Verzögerung der Rückmeldung",
  fahrzeit_zu_s: "Fahrzeit zu", fahrzeit_auf_s: "Fahrzeit auf", position: "Position anfahrbar",
  stopp: "Stopp möglich", handbedienung: "Art der Bedienung",
};

/** Wert eines Vorschlags lesbar machen. */
export function atWert(feld, wert) {
  if (wert == null || wert === "" || wert === "auto") return SPRACHE === "de" ? "offen" : "not set"; // „offen“ heißt sonst „open“
  if (feld === "handbedienung") return wert === "befehle" ? tr("Nur über Home Assistant") : tr("Auch am Antrieb selbst");
  if (["fahrstatus", "position", "stopp"].includes(feld)) return { ja: tr("ja"), nein: tr("nein") }[wert] || String(wert);
  return `${wert} s`;
}

/** Andere Cover derselben Plattform wie ``eigenes`` (ohne es selbst), sortiert. */
export function andereCoverDerPlattform(hass, eigenes) {
  const plattform = hass?.entities?.[eigenes]?.platform;
  if (!plattform) return [];
  return Object.entries(hass.entities || {})
    .filter(([eid, e]) => eid.startsWith("cover.") && eid !== eigenes && e?.platform === plattform && hass.states?.[eid])
    .map(([eid]) => eid)
    .sort();
}

/** Antriebe, deren Position nur abgefragt wird: Plattform -> vorgeschlagene Verzögerung der Rückmeldung (Sek.). */
export const ABGEFRAGTE_PLATTFORMEN = { fritzbox: 30 };

/** Schlägt beim Wählen des Covers die Verzögerung der Rückmeldung vor (nur wenn noch keine eingetragen ist). */
export function schlageMeldeverzoegerungVor(entwurf, hass) {
  const eid = entwurf?.cover?.entity_id;
  const vorschlag = ABGEFRAGTE_PLATTFORMEN[hass?.entities?.[eid]?.platform];
  if (!vorschlag || Number(entwurf.cover.meldeverzoegerung_s) > 0) return false;
  entwurf.cover.meldeverzoegerung_s = vorschlag;
  return true;
}

export function leererRollladen() {
  return {
    name: "",
    anzeigename: "",
    // Antriebswerte bleiben leer, bis die Messfahrt es füllt
    cover: { entity_id: "", position: null, stopp: null, fahrstatus: null, fahrzeit_auf_s: null, fahrzeit_zu_s: null, invertiert: false, handbedienung: null, meldeverzoegerung_s: null },
    bereich: null,
    behangtyp: "rollladen",
    standardposition: null, // Positionen füllt man bei einem neuen Rollladen bewusst selbst aus
    testbetrieb: true,
    start_wartezeit_s: 60,
    mindest_aenderung_prozent: 2,
    neustart_korrektur_prozent: 8,
    mindest_abstand_s: 5,
    motorschutz_min: 10,
    reset_umfang: [],
    sperr_entity: null,
    kontakte: [],
    fensterzustaende: [],
    fenster_entprellung_offen_s: 0,
    fenster_entprellung_zu_s: 0,
    fenster_standard: { aktion: "position", wert: null },
    fenster_bei_automatik_aus: true,
    modi: [],
    schema_version: 1,
  };
}

export function zeitpunktVorgabe(art, wert) {
  return { art, wert, versatz_min: 0, fruehestens: null, spaetestens: null, zufall_min: 0 };
}

export function leereZeitEinstellungen() {
  const plan = (aktiv, zu, morgens) => ({
    aktiv,
    zufahren: { zeitpunkt: zeitpunktVorgabe("sonne", zu), position: null, alternative_position: null },
    auffahren: {
      aktiv: false,
      zeitpunkt: zeitpunktVorgabe("sonne", morgens),
      position: null,
      frei: { art: "gleich", zeitpunkt: zeitpunktVorgabe("sonne", morgens) },
    },
    fenster_verhalten: null,
    fenster_verhalten_alternativ: null,
  });
  return {
    jahreszeit_modus: "automatisch",
    jahreszeit_entitaet: null,
    sommer_wie_winter: false,
    plaene: { sommer: plan(false, "blueHourDuskStart", "goldenHourDawnEnd"), winter: plan(true, "blueHourDuskEnd", "goldenHourDawnStart") },
    alternative_bedingung: null,
    pause_nach_schlummer_latch: true,
  };
}

export function leereManuellEinstellungen() {
  return { ende_art: "sonne", ende_ereignisse: ["sunriseStart", "sunsetEnd"], max_stunden: 12, ende_bei_automatik: true, wandschalter: [], wandschalter_fahren: true, nach_latch_s: 60, spielschutz: { aktiv: false, anzahl: 5, zeitraum_s: 30, sperre_min: 10 } };
}

const WANDSCHALTER_ART = {
  event: "Ereignis-Entität (jede Meldung zählt)",
  button: "Taster (jedes Drücken zählt)",
  input_button: "Taster-Helfer (jedes Drücken zählt)",
  switch: "Schalter (Wechsel auf „an“ zählt)",
  input_boolean: "Schalter-Helfer (Wechsel auf „an“ zählt)",
  binary_sensor: "Binärsensor (Wechsel auf „an“ zählt)",
};

export function wandschalterArt(entityId) {
  const art = WANDSCHALTER_ART[String(entityId || "").split(".")[0]];
  return art ? tr(art) : null;
}

export function neuerWandschalter(vorhandeneIds) {
  return { id: eindeutigeId("wandschalter", vorhandeneIds), name: `${tr("Wandschalter")} ${vorhandeneIds.length + 1}`, auf_entity: "", zu_entity: "" };
}

export function bereinigeManuell(e) {
  e.max_stunden = Number(e.max_stunden) || 12;
  if (e.nach_latch_s !== undefined) e.nach_latch_s = e.nach_latch_s === "" || e.nach_latch_s === null ? 60 : Number(e.nach_latch_s);
  e.ende_ereignisse = (e.ende_ereignisse || []).filter(Boolean);
  if (e.spielschutz) {
    e.spielschutz.anzahl = Math.trunc(Number(e.spielschutz.anzahl)) || 5;
    e.spielschutz.zeitraum_s = Number(e.spielschutz.zeitraum_s) || 30;
    e.spielschutz.sperre_min = Number(e.spielschutz.sperre_min) || 10;
  }
  for (const w of e.wandschalter || []) {
    w.name = String(w.name || "").trim();
    w.auf_entity = w.auf_entity || null;
    w.zu_entity = w.zu_entity || null;
  }
}

export function leereSchlummerEinstellungen() {
  const plan = (ereignis) => ({ aktiv: true, zeitpunkte: [zeitpunktVorgabe("sonne", ereignis)], position: null });
  return {
    jahreszeit_modus: "automatisch",
    jahreszeit_entitaet: null,
    sommer_wie_winter: false,
    plaene: { sommer: plan("nauticalDawn"), winter: plan("blueHourDuskEnd") },
    gueltig_bis: "goldenHourDawnEnd",
    ende: null,
    aufheben_bei_manuell: true,
  };
}

export function bereinigeSchlummer(e) {
  e.jahreszeit_entitaet = e.jahreszeit_modus === "entitaet" ? e.jahreszeit_entitaet || null : null;
  for (const p of Object.values(e.plaene)) {
    p.position = zahlOderNull(p.position);
    bereinigeLamellen(p, "lamellen");
    for (const z of p.zeitpunkte) bereinigeZeitpunkt(z);
  }
  if (e.ende) bereinigeZeitpunkt(e.ende);
  else e.ende = null;
}

const gesetzt = (v) => v !== null && v !== undefined && v !== "";
/** Prozentwert für Texte; noch leer = „…“. */
const proz = (v) => (gesetzt(v) ? v : "?"); // „auf ? %“: Position noch nicht eingestellt

/** Was in einem Assistenten-Schritt noch leer ist, obwohl es wirken würde (Positionen und Uhrzeiten haben keine Vorgabe). */
export function fehlendeAngaben(entwurf, schritt) {
  const fehlt = [];
  const pruefe = (wert, name) => { if (!gesetzt(wert)) fehlt.push(name); };
  if (schritt === "antrieb") pruefe(entwurf.standardposition, tr("Standardposition"));
  if (schritt === "antrieb" && entwurf.behangtyp === "jalousie") pruefe(entwurf.montage, tr("Außen oder innen"));
  if (schritt === "fenster") {
    for (const z of entwurf.fensterzustaende) {
      if (["position", "min_position"].includes(z.verhalten?.aktion)) pruefe(z.verhalten.wert, tr("Position bei „{name}“", { name: z.name }));
    }
  }
  for (const m of entwurf.modi.filter((x) => x.typ === AS_TYPEN[schritt])) {
    const e = m.einstellungen;
    if (m.typ === "zeit" || m.typ === "schlummer") {
      for (const [k, name] of [["winter", tr("Winter")], ["sommer", tr("Sommer")]]) {
        const p = planVon(e, k);
        if (!p.aktiv) continue;
        if (m.typ === "schlummer") { pruefe(p.position, `${name}: ${tr("Position")}`); continue; }
        pruefe(p.zufahren.position, `${name}: ${tr("Position beim Zufahren")}`);
        if (p.auffahren.aktiv) pruefe(p.auffahren.position, `${name}: ${tr("Position beim Auffahren")}`);
      }
    }
    if (m.typ === "hitzeschutz") pruefe(e.position, tr("Position beim Zufahren"));
    if (m.typ === "wetterschutz") for (const a of e.ausloeser) if (a.aktiv) pruefe(a.position, `${tr(WETTER_NAMEN[a.art])}: ${tr("Position")}`);
    if (m.typ === "sonderzeitraum") {
      for (const [k, name] of [["von", tr("Uhrzeit „von“")], ["bis", tr("Uhrzeit „bis“")]]) if (e[k].art === "uhrzeit") pruefe(e[k].wert, name);
      pruefe(e.position, tr("Position im Zeitfenster"));
    }
  }
  return fehlt;
}

export function leereGeometrie() {
  return { ausrichtung: null, neigung: 90, fensterbreite: 1, min_einstrahlung: 0.1, verschattungen: [] };
}

export function leereVerschattung(typ = "einfach") {
  return {
    typ, name: "", hoehe: 1, tiefe: 0.5,
    first_hoehe: 2, ueberstand: 1, dach_neigung: 30, first_abstand: 0, dach_breite: 4,
    bereiche: typ === "horizont" ? [leererBereich()] : [],
  };
}

export function leererBereich() {
  return { von: 90, bis: 150, hoehe: 20 };
}

const HIMMELSRICHTUNGEN = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"];

export function himmelsrichtung(grad) {
  const g = Number(grad);
  if (!Number.isFinite(g)) return "";
  return tr(HIMMELSRICHTUNGEN[Math.round((((g % 360) + 360) % 360) / 45) % 8]);
}

// --- Sonnenverlauf-Grafik (Hitzeschutz) -------------------------------------------------------------------

const BAHN_FARBEN = ["#ff9800", "#e53935", "#43a047", "#1e88e5"]; // heute, Sommer, Tag-und-Nachtgleiche, Winter

/** SVG des Sonnenverlaufs: Himmelsfelder (verschattet / Sonne aufs Fenster), Sonnenbahnen, Sonne jetzt. */
export function sonnenverlaufSvg(d) {
  const B = 720, H = 300, links = 34, unten = 26, oben = 8, rechts = 10;
  const hoechste = Math.max(0, d.jetzt?.hoehe || 0, ...d.bahnen.flatMap((b) => b.punkte.map((p) => p[1])));
  const maxHoehe = Math.max(40, Math.ceil((hoechste + 6) / 10) * 10);
  const x = (az) => links + (az / 360) * (B - links - rechts);
  const y = (h) => H - unten - (h / maxHoehe) * (H - unten - oben);
  const teile = [];
  // Himmelsfelder (waagerechte Läufe je Zeile zusammenfassen)
  const sch = d.schritt;
  d.gitter.forEach((zeile, zi) => {
    if (zi * sch >= maxHoehe) return;
    let k = 0;
    while (k < zeile.length) {
      const c = zeile[k];
      let l = k;
      while (l + 1 < zeile.length && zeile[l + 1] === c) l++;
      if (c !== "0") {
        const klasse = c === "1" ? "sv-schatten" : "sv-frei";
        const oben_ = y(Math.min(maxHoehe, (zi + 1) * sch));
        teile.push(`<rect class="${klasse}" x="${x(k * sch).toFixed(1)}" y="${oben_.toFixed(1)}" width="${(x((l + 1) * sch) - x(k * sch)).toFixed(1)}" height="${(y(zi * sch) - oben_).toFixed(1)}"></rect>`);
      }
      k = l + 1;
    }
  });
  // Achsen
  for (let h = 0; h <= maxHoehe; h += 10) {
    teile.push(`<line class="sv-gitter" x1="${links}" x2="${B - rechts}" y1="${y(h).toFixed(1)}" y2="${y(h).toFixed(1)}"></line><text class="sv-text" x="${links - 4}" y="${(y(h) + 3).toFixed(1)}" text-anchor="end">${h}°</text>`);
  }
  for (let az = 0; az <= 360; az += 45) {
    const name = az === 360 ? tr("N") : himmelsrichtung(az);
    teile.push(`<line class="sv-gitter" y1="${oben}" y2="${H - unten}" x1="${x(az).toFixed(1)}" x2="${x(az).toFixed(1)}"></line><text class="sv-text" x="${x(az).toFixed(1)}" y="${H - 8}" text-anchor="middle">${name}</text>`);
  }
  // Ausrichtung des Fensters
  if (d.ausrichtung !== null && d.ausrichtung !== undefined) {
    teile.push(`<line class="sv-ausrichtung" y1="${oben}" y2="${H - unten}" x1="${x(d.ausrichtung).toFixed(1)}" x2="${x(d.ausrichtung).toFixed(1)}"></line>`);
  }
  // Sonnenbahnen
  d.bahnen.forEach((b, i) => {
    if (b.punkte.length < 2) return;
    const punkte = b.punkte.map((p) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
    teile.push(`<polyline class="sv-bahn" points="${punkte}" stroke="${BAHN_FARBEN[i % 4]}" ${i === 0 ? 'stroke-width="3"' : ""}></polyline>`);
  });
  if (d.jetzt && d.jetzt.hoehe > 0) {
    teile.push(`<circle cx="${x(d.jetzt.richtung).toFixed(1)}" cy="${y(d.jetzt.hoehe).toFixed(1)}" r="6" fill="#ffd600" stroke="#333" stroke-width="1.5"></circle>`);
  }
  return `<svg class="sv" viewBox="0 0 ${B} ${H}" role="img" aria-label="${tr("Sonnenverlauf")}">${teile.join("")}</svg>`;
}

/** Sichtbarer Zeitraum (Minuten) einer Helligkeitsgrafik: Sonnenaufgang −30 min bis Sonnenuntergang +30 min, volle Stunden. */
function hvZeitraum(d) {
  const punkte = d.punkte || [];
  const schritt = d.schritt || 10;
  return {
    von: Math.max(0, Math.floor((punkte[0][0] - 30) / 60) * 60),
    bis: Math.min(1440, Math.ceil((punkte[punkte.length - 1][0] + schritt + 30) / 60) * 60),
  };
}

/** Leiste unter der Grafik: wann der Hitzeschutz nach den Messwerten zugefahren sein sollte (berechnet) und
 * wie der Rollladen wirklich stand (Verlauf der Position). Gleiche Zeitachse wie die Grafik darüber. */
export function helligkeitsLeisteSvg(d) {
  if (!(d.punkte || []).length || (!d.sim && !d.fahrten)) return "";
  const B = 720, links = 54, rechts = 22, H = 78;
  const { von, bis } = hvZeitraum(d);
  const x = (min) => links + ((Math.min(Math.max(min, von), bis) - von) / (bis - von)) * (B - links - rechts);
  const zahl = (v) => v.toFixed(1);
  const mi = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
  const teile = [];
  teile.push(`<text class="sv-text" x="${links - 4}" y="16" text-anchor="end">${tr("berechnet")}</text>`);
  teile.push(`<text class="sv-text" x="${links - 4}" y="${H - 22}" text-anchor="end">${tr("Ist")}</text>`);
  teile.push(`<rect class="hv-tag" x="${links}" y="4" width="${B - links - rechts}" height="18"></rect>`);
  for (const sp of d.sim || []) {
    teile.push(`<rect class="hv-sim" x="${zahl(x(mi(sp[0])))}" y="4" width="${zahl(Math.max(2, x(mi(sp[1]) + 5) - x(mi(sp[0]))))}" height="18"></rect>`);
  }
  const f = d.fahrten || [];
  const y0 = 30, hoehe = H - 30 - 16; // 0 % unten, 100 % oben
  const y = (pos) => y0 + hoehe - (Math.min(100, Math.max(0, pos)) / 100) * hoehe;
  teile.push(`<rect class="hv-tag" x="${links}" y="${y0}" width="${B - links - rechts}" height="${hoehe}"></rect>`);
  if (f.length) {
    const ende = d.jetzt != null ? Math.min(d.jetzt, bis) : bis;
    const pfad = [];
    f.forEach((q, k) => {
      const m = Math.min(Math.max(q[0], von), bis);
      if (k === 0) pfad.push(`M${zahl(x(m))},${zahl(y(q[1]))}`);
      else pfad.push(`H${zahl(x(m))}V${zahl(y(q[1]))}`);
    });
    pfad.push(`H${zahl(x(ende))}`);
    const flaeche = `${pfad.join("")}V${zahl(y(0))}H${zahl(x(Math.min(Math.max(f[0][0], von), bis)))}Z`;
    teile.push(`<path class="hv-ist-flaeche" d="${flaeche}"></path><path class="hv-ist" d="${pfad.join("")}"></path>`);
  }
  teile.push(`<text class="sv-text" x="${links + 3}" y="${y0 + 9}">100 %</text><text class="sv-text" x="${links + 3}" y="${y0 + hoehe - 2}">0 %</text>`);
  for (let m = von; m <= bis; m += 120) {
    teile.push(`<text class="sv-text" x="${zahl(x(m))}" y="${H - 3}" text-anchor="middle">${String(Math.floor(m / 60) % 24).padStart(2, "0")}:00</text>`);
  }
  return `<svg class="sv hv-leiste" viewBox="0 0 ${B} ${H}" role="img" aria-label="${tr("Berechnete und tatsächliche Fahrten")}">${teile.join("")}</svg>`;
}

/** SVG des Helligkeitsverlaufs: Klar-Kurve, Schwellen (nur in den aktiven Zeiten), gemessene Lux, jetzt. */
export function helligkeitsverlaufSvg(d, zuProzent, aufProzent) {
  const B = 720, H = 300, links = 54, unten = 26, oben = 10, rechts = 22;
  const punkte = d.punkte || [];
  if (!punkte.length) return `<p class="hinweis">${tr("An diesem Ort steht die Sonne an diesem Tag nicht über dem Horizont.")}</p>`;
  const schritt = d.schritt || 10;
  const { von, bis } = hvZeitraum(d);
  const gemessen = (d.gemessen || []).filter((g) => g[0] + schritt / 2 >= von && g[0] + schritt / 2 <= bis).map((g) => [g[0] + schritt / 2, g[1]]);
  const hoechste = Math.max(1, ...punkte.map((p) => p[1]), ...gemessen.map((g) => g[1]));
  const roh = (hoechste * 1.08) / 5;
  const zehner = 10 ** Math.floor(Math.log10(Math.max(roh, 1)));
  const stufe = [1, 2, 2.5, 5, 10].map((f) => f * zehner).find((k) => k >= roh) || 10 * zehner;
  const maxLux = Math.ceil((hoechste * 1.08) / stufe) * stufe;
  const x = (min) => links + ((min - von) / (bis - von)) * (B - links - rechts);
  const y = (lux) => H - unten - (Math.min(lux, maxLux) / maxLux) * (H - unten - oben);
  const zahl = (v) => v.toFixed(1);
  const teile = [];
  // Tageslicht (grau) und aktive Zeiten (grün)
  teile.push(`<rect class="hv-tag" x="${zahl(x(punkte[0][0]))}" y="${oben}" width="${zahl(x(punkte[punkte.length - 1][0] + schritt) - x(punkte[0][0]))}" height="${H - unten - oben}"></rect>`);
  const laeufe = [];
  let lauf = null;
  for (const p of punkte) {
    if (p[2] === 1) {
      if (!lauf) { lauf = []; laeufe.push(lauf); }
      lauf.push(p);
    } else lauf = null;
  }
  for (const l of laeufe) {
    teile.push(`<rect class="hv-aktiv" x="${zahl(x(l[0][0]))}" y="${oben}" width="${zahl(x(l[l.length - 1][0] + schritt) - x(l[0][0]))}" height="${H - unten - oben}"></rect>`);
  }
  // Achsen
  for (let l = 0; l <= maxLux; l += stufe) {
    teile.push(`<line class="sv-gitter" x1="${links}" x2="${B - rechts}" y1="${zahl(y(l))}" y2="${zahl(y(l))}"></line><text class="sv-text" x="${links - 4}" y="${zahl(y(l) + 3)}" text-anchor="end">${l >= 1000 ? `${l / 1000}k` : l} lx</text>`);
  }
  for (let m = von; m <= bis; m += 120) {
    teile.push(`<line class="sv-gitter" y1="${oben}" y2="${H - unten}" x1="${zahl(x(m))}" x2="${zahl(x(m))}"></line><text class="sv-text" x="${zahl(x(m))}" y="${H - 8}" text-anchor="middle">${String(Math.floor(m / 60) % 24).padStart(2, "0")}:00</text>`);
  }
  const linie = (liste, klasse) => (liste.length > 1 ? `<polyline class="${klasse}" points="${liste.map((q) => `${zahl(x(q[0]))},${zahl(y(q[1]))}`).join(" ")}"></polyline>` : "");
  teile.push(linie(punkte.map((p) => [p[0], p[1]]), "hv-klar"));
  const prozent = (v) => (v === "" || v === null || v === undefined || !(Number(v) > 0) ? NaN : Number(v)); // leer/ungültig: keine Linie
  const zu = prozent(zuProzent), auf = prozent(aufProzent);
  // Schwellen den ganzen Tag blass (damit sie immer zu sehen sind), in den aktiven Zeiten kräftig
  if (Number.isFinite(zu)) teile.push(linie(punkte.map((p) => [p[0], (p[1] * zu) / 100]), "hv-zu hv-blass"));
  if (Number.isFinite(auf)) teile.push(linie(punkte.map((p) => [p[0], (p[1] * auf) / 100]), "hv-auf hv-blass"));
  for (const l of laeufe) {
    if (Number.isFinite(zu)) teile.push(linie(l.map((p) => [p[0], (p[1] * zu) / 100]), "hv-zu"));
    if (Number.isFinite(auf)) teile.push(linie(l.map((p) => [p[0], (p[1] * auf) / 100]), "hv-auf"));
  }
  teile.push(linie(gemessen, "hv-gemessen"));
  for (const g of gemessen) teile.push(`<circle cx="${zahl(x(g[0]))}" cy="${zahl(y(g[1]))}" r="2.2" class="hv-messpunkt"></circle>`);
  if (d.jetzt != null && d.jetzt >= von && d.jetzt <= bis) {
    teile.push(`<line class="hv-jetzt" y1="${oben}" y2="${H - unten}" x1="${zahl(x(d.jetzt))}" x2="${zahl(x(d.jetzt))}"></line>`);
  }
  return `<svg class="sv" viewBox="0 0 ${B} ${H}" role="img" aria-label="${tr("Helligkeitsverlauf heute")}">${teile.join("")}</svg>`;
}

function spannenText(spannen) {
  return spannen && spannen.length ? spannen.map((s) => `${s[0]}–${s[1]}`).join(" · ") : "–";
}

export const VERSCHATTUNG_ARTEN = [
  ["einfach", "Vordach (Kante)"],
  ["dach", "Dach (First)"],
  ["horizont", "Horizont (Bereiche)"],
];

export function geometrieText(g) {
  if (!g) return "";
  const teile = [];
  if (gesetzt(g.ausrichtung)) teile.push(`${tr("Fenster nach {richtung}", { richtung: himmelsrichtung(g.ausrichtung) })} (${g.ausrichtung}°)`);
  const n = (g.verschattungen || []).length;
  if (n) teile.push(tr(n === 1 ? "{n} Verschattung" : "{n} Verschattungen", { n }));
  return teile.join(", ");
}

export function leereHitzeschutzEinstellungen() {
  return {
    geometrie: leereGeometrie(),
    position: null, nie_auffahren: true, innen_temp_entity: null, schwelle_innen: 22, schwelle_aussen: 20, halten_innen: null, halten_aussen: null,
    verzoegerung_zu_min: 5, verzoegerung_auf_min: 5,
    zu_klarheit: 65, auf_klarheit: 45, min_hoehe_morgens: 5, min_hoehe_abends: 5,
    aktiv_von: null, aktiv_bis: null, lux_entity: null, aussentemp_entity: null,
  };
}

export function bereinigeHitzeschutz(e) {
  bereinigeLamellen(e, "lamellen");
  e.position = zahlOderNull(e.position);
  for (const k of ["schwelle_innen", "schwelle_aussen", "verzoegerung_zu_min", "verzoegerung_auf_min"]) {
    e[k] = Number(e[k]);
  }
  for (const k of ["zu_klarheit", "auf_klarheit", "min_hoehe_morgens", "min_hoehe_abends"]) e[k] = Number(e[k]);
  zentralOderZahl(e, ["sensor_faktor", "startup_fenster_min", "startup_verzoegerung_min"]);
  for (const k of ["halten_innen", "halten_aussen"]) e[k] = zahlOderNull(e[k]);
  for (const k of ["innen_temp_entity", "lux_entity", "aussentemp_entity"]) e[k] = e[k] || null;
  for (const k of ["aktiv_von", "aktiv_bis"]) e[k] = e[k] || null;
  // alte Angaben (Regelliste, Bewölkung, Sonnenhöhe ohne morgens/abends) gibt es nicht mehr
  delete e.regeln;
  delete e.bewoelkung_entity;
  const g = e.geometrie || (e.geometrie = leereGeometrie());
  g.ausrichtung = zahlOderNull(g.ausrichtung);
  for (const k of ["neigung", "fensterbreite", "min_einstrahlung"]) g[k] = Number(g[k]);
  g.verschattungen = (g.verschattungen || []).map((v) => {
    const art = v.typ || "einfach";
    const neu = { typ: art, name: String(v.name || "").trim() };
    if (art === "einfach") {
      neu.hoehe = zahlOderNull(v.hoehe);
      neu.tiefe = zahlOderNull(v.tiefe);
    } else if (art === "dach") {
      for (const k of ["first_hoehe", "ueberstand", "dach_neigung", "dach_breite"]) neu[k] = zahlOderNull(v[k]);
      neu.first_abstand = zahlOderNull(v.first_abstand) ?? 0;
    } else {
      neu.bereiche = (v.bereiche || []).map((b) => ({ von: Number(b.von), bis: Number(b.bis), hoehe: Number(b.hoehe) }));
    }
    return neu;
  });
}

export function hitzeschutzText(info, e) {
  const fenster = geometrieText(e.geometrie);
  const hoehe = Number(e.min_hoehe_morgens) === Number(e.min_hoehe_abends)
    ? tr("ab {grad}° Sonnenhöhe", { grad: e.min_hoehe_morgens })
    : tr("ab {morgens}° Sonnenhöhe morgens bzw. {abends}° abends", { morgens: e.min_hoehe_morgens, abends: e.min_hoehe_abends });
  const zeit = [e.aktiv_von && `${tr("ab")} ${zeitpunktText(info, e.aktiv_von)}`, e.aktiv_bis && `${tr("bis")} ${zeitpunktText(info, e.aktiv_bis)}`].filter(Boolean).join(" ");
  const halten = [gesetzt(e.halten_innen) && tr("innen über {grad} °C", { grad: e.halten_innen }), gesetzt(e.halten_aussen) && tr("außen über {grad} °C", { grad: e.halten_aussen })].filter(Boolean).join(` ${tr("und")} `);
  const start = tr("Fährt auf {position} %{lamellen}, wenn die Helligkeit mindestens {minuten} Min. ununterbrochen bei {klarheit} % des Klarhimmel-Werts oder darüber liegt und beide Temperaturen über ihren Schwellen sind", {
    position: proz(e.position), lamellen: lamellenZusatz(e.lamellen), minuten: e.verzoegerung_zu_min, klarheit: e.zu_klarheit,
  });
  const bleibt = halten ? ` ${tr("(bleibt zu, solange {bedingungen}; fällt eine darunter, entspannt er)", { bedingungen: halten })}` : "";
  const ende = tr("Entspannt, wenn sie {minuten} Min. ununterbrochen unter {klarheit} % liegt, und fährt nie selbst auf – dann übernimmt der nächste Modus bzw. die Standardposition.", { minuten: e.verzoegerung_auf_min, klarheit: e.auf_klarheit });
  return `${fenster ? `${fenster}. ` : ""}${start}${bleibt} (${hoehe}${zeit ? `, ${zeit}` : ""}). ${ende}`;
}

export const WETTER_ARTEN = ["hagel", "sturm", "gewitter", "regen"];
// wie logic/warnungen.py (Hagel steht davor, er liegt unter „wetter_stichwort“)
const WARN_ARTEN = [["sturm", "Sturm", "Sturm, Orkan"], ["gewitter", "Gewitter", "Gewitter"], ["regen", "Starkregen", "Starkregen, Dauerregen"], ["frost", "Frost", "Frost"],
  ["glaette", "Glätte", "Glätte, Glatteis"], ["schnee", "Schnee", "Schnee"], ["hitze", "Hitze", "Hitze"], ["uv", "UV", "UV"]];
const WETTER_NAMEN = { hagel: "Hagel", sturm: "Sturm", gewitter: "Gewitter", regen: "Regen" };
const SCHWELLEN_NAMEN = {
  sturm: ["Auslösen über", "Freigeben unter"], regen: ["Auslösen über", "Freigeben unter"], gewitter: ["Auslösen, wenn näher als", "Freigeben, wenn weiter als"],
};
const WETTER_VORGABEN = {
  hagel: { aktiv: false, position: 0, ausloesen: null, freigeben: null, ausloesen_nach_min: 0, freigeben_nach_min: 15 },
  sturm: { aktiv: false, position: 100, ausloesen: 50, freigeben: 35, ausloesen_nach_min: 0, freigeben_nach_min: 15 },
  gewitter: { aktiv: false, position: 100, ausloesen: 15, freigeben: 20, ausloesen_nach_min: 0, freigeben_nach_min: 15 },
  regen: { aktiv: false, position: 0, ausloesen: 1, freigeben: 0.2, ausloesen_nach_min: 2, freigeben_nach_min: 15 },
};
const WETTER_QUELLEN = ["boeen_entity", "regen_entity", "blitz_entity", "blitz_zeit_entity", "hagel_entity"];

/** Je Auslöser bleiben nur „an“ und Position beim Rollladen; Schwellen und Verzögerungen gelten zentral. */
function eigenerAusloeser(art) {
  return { art, aktiv: WETTER_VORGABEN[art].aktiv, position: null };
}

export function leereWetterschutzEinstellungen() {
  return {
    ausloeser: WETTER_ARTEN.map(eigenerAusloeser),
    warn_entities: [],
    boeen_entity: null, regen_entity: null, blitz_entity: null, blitz_zeit_entity: null, hagel_entity: null,
  };
}

/** Gespeicherte Auslöser behalten ihre Reihenfolge, fehlende kommen mit Vorgaben dazu. */
export function ergaenzeWetterschutz(e) {
  const vorgabe = leereWetterschutzEinstellungen();
  const liste = [];
  for (const a of e.ausloeser || []) {
    if (WETTER_ARTEN.includes(a.art) && !liste.some((x) => x.art === a.art)) liste.push({ ...eigenerAusloeser(a.art), ...a });
  }
  for (const art of WETTER_ARTEN) if (!liste.some((x) => x.art === art)) liste.push(eigenerAusloeser(art));
  return { ...vorgabe, ...e, ausloeser: liste };
}

export function bereinigeWetterschutz(e) {
  for (const a of e.ausloeser) {
    a.position = zahlOderNull(a.position);
    if (a.art === "hagel") { delete a.ausloesen; delete a.freigeben; }
    if (a.art === "hagel" || !a.bei_warnung) delete a.bei_warnung;
    zentralOderZahl(a, ["ausloesen", "freigeben", "ausloesen_nach_min", "freigeben_nach_min"].filter((k) => k in a));
    a.aktiv = !!a.aktiv;
  }
  zentralOderZahl(e, ["blitz_max_alter_min", "ausfall_nach_min"]);
  e.stichwort = String(e.stichwort ?? "").trim();
  if (!e.stichwort) delete e.stichwort;
  e.warn_entities = (Array.isArray(e.warn_entities) ? e.warn_entities : String(e.warn_entities || "").split(",")).map((x) => String(x).trim()).filter(Boolean);
  for (const k of WETTER_QUELLEN) e[k] = e[k] || null;
}

export function wetterschutzText(e, zentral = null, markise = false) {
  const wert = (a, k) => a[k] ?? zentral?.ausloeser?.[a.art]?.[k] ?? WETTER_VORGABEN[a.art][k];
  const stichwort = e.stichwort || zentral?.stichwort || "Hagel";
  const an = (e.ausloeser || []).filter((a) => a.aktiv);
  if (!an.length) return tr("Noch kein Auslöser eingeschaltet – der Wetterschutz tut nichts.");
  const je = an.map((a) => {
    const was = a.art === "sturm" ? tr("Böen über {wert} km/h", { wert: wert(a, "ausloesen") }) : a.art === "regen" ? tr("Regen über {wert} mm/h", { wert: wert(a, "ausloesen") }) : a.art === "gewitter" ? tr("Blitz näher als {wert} km", { wert: wert(a, "ausloesen") }) : tr("Warnung mit „{wort}“", { wort: stichwort });
    return `${tr(WETTER_NAMEN[a.art])} (${was}${a.bei_warnung && a.art !== "hagel" ? ` ${tr("oder Warnung")}` : ""}): ${proz(a.position)} %`;
  });
  const frist = zahlOderNull(e.ausfall_nach_min) ?? 5;
  const ausfall = markise
    ? tr(markise === "raffstore" ? "fehlt ein Sensor länger als {minuten} Min., fährt der Raffstore ganz hoch" : "fehlt ein Sensor länger als {minuten} Min., fährt sie ein", { minuten: frist >= 0 && frist <= 1440 ? frist : 5 })
    : tr("ist ein Sensor weg, bleibt ein laufender Schutz bestehen");
  return `${je.join("; ")}. ${tr("Bei mehreren gilt der oberste Auslöser; {ausfall}.", { ausfall })}`;
}

export function leereBegrenzerEinstellungen() {
  return { art: "grenzen", min_position: null, max_position: null, fest_position: null, bedingung: null, sperr_richtung: "alle", sperr_wetter: false, ignorieren_s: 0, min_vorrang: false };
}

/** Ältere Grenze/Sperre ohne Art: war eine feste Position gesetzt, bleibt es dabei. */
export function begrenzerArtErgaenzen(e) {
  if (!e.art) e.art = gesetzt(e.fest_position) ? "fest" : "grenzen";
}

export function bereinigeBegrenzer(e) {
  bereinigeLamellen(e, "fest_lamellen");
  if (e.art !== "fest" && "fest_lamellen" in e) e.fest_lamellen = null;
  for (const k of ["min_position", "max_position", "fest_position"]) e[k] = zahlOderNull(e[k]);
  // nur die Positionen der gewählten Art bleiben
  if (e.art === "fest") {
    e.min_position = null;
    e.max_position = null;
  } else if (e.art === "grenzen") {
    e.fest_position = null;
  } else {
    e.min_position = e.max_position = e.fest_position = null;
  }
  e.min_vorrang = e.art === "grenzen" && e.min_position !== null && e.min_vorrang === true;
  e.bedingung = bereinigeKonditionen(e.bedingung);
}

const ZUSTAND_DEUTSCH = {
  open: "offen", closed: "geschlossen", opening: "öffnet", closing: "schließt", on: "an", off: "aus",
  unavailable: "nicht verfügbar", unknown: "unbekannt",
};
/** Zustand einer Entität zum Anzeigen: bekannte Wörter übersetzt, Kommazahlen mit Komma. */
/** Weicht ein eingegebener Wert vom Standard ab? Leer zählt als Standard. */
export const abweichend = (wert, standard) => {
  if (wert === null || wert === undefined || wert === "") return false;
  if (standard === null || standard === undefined) return true;
  return typeof standard === "number" ? Number(wert) !== standard : String(wert) !== String(standard);
};

/** Zahl mit Dezimalkomma bzw. -punkt, je nach Sprache. */
const dezimal = (x) => (SPRACHE === "de" ? String(x).replace(".", ",") : String(x));
const zustandDeutsch = (s) => (ZUSTAND_DEUTSCH[s] ? tr(ZUSTAND_DEUTSCH[s]) : SPRACHE === "de" && /^-?\d+\.\d+$/.test(String(s)) ? String(s).replace(".", ",") : s);

const grossAnfang = (t) => String(t).replace(/^./, (c) => c.toUpperCase());

export function begrenzerText(e) {
  const wann = tr(e.bedingung && e.bedingung.konditionen.length ? "Gilt nur, solange der Schalter an ist und die Bedingung erfüllt ist." : "Gilt, solange der Schalter an ist.");
  if (e.art === "sperre") {
    const was = tr({ auf: "nicht automatisch auffahren", zu: "nicht automatisch zufahren" }[e.sperr_richtung] || "nicht automatisch fahren");
    return `${tr("Sperre")}: ${was}${e.sperr_wetter ? ` ${tr("(der Wetterschutz darf trotzdem)")}` : ""}. ${wann}`;
  }
  const teile = [];
  if (e.art === "fest") {
    if (gesetzt(e.fest_position)) teile.push(tr("fährt auf {wert} %{lamellen} und hält diese Position", { wert: e.fest_position, lamellen: lamellenZusatz(e.fest_lamellen) }));
  } else {
    if (gesetzt(e.min_position)) teile.push(`${tr("darf nicht unter {wert} % zufahren", { wert: e.min_position })}${e.min_vorrang ? ` ${tr("(geht vor jeder Höchstposition und dem Alarm)")}` : ""}`);
    if (gesetzt(e.max_position)) teile.push(tr("darf nicht über {wert} % auffahren", { wert: e.max_position }));
  }
  if (!teile.length) return tr("Noch keine Position eingestellt – die Grenze/Sperre tut nichts.");
  return `${teile.join("; ")}. ${wann}`;
}

export function leereSonderzeitraumEinstellungen() {
  return {
    start: { art: "termin", wert: "advent1", versatz_tage: 0 },
    ende: { art: "termin", wert: "dreikoenige", versatz_tage: 0 },
    jaehrlich: true,
    von: zeitpunktVorgabe("uhrzeit", ""),
    bis: zeitpunktVorgabe("uhrzeit", ""),
    position: null,
    karte_nur_im_zeitraum: true,
  };
}

export function neueKondition(vorhandeneIds) {
  return {
    id: eindeutigeId("bedingung", vorhandeneIds),
    entity_id: "",
    art: "binaer",
    erwartet: "on",
    richtung: "ueber",
    schwelle: null,
    freigabe: null,
    zustaende: [],
    mindestalter_min: 0,
    mindestdauer_min: 0,
    verzoegerung_aus_min: 0,
    bei_ausfall: "nicht_erfuellt",
  };
}

// --- Markise: Wörter (steht gleich in panel.js und shuttermind-karten.js, ein Test vergleicht beide) --------------
const MARKISE_ZUSTAND = { open: "Ausgefahren", closed: "Eingefahren", opening: "Fährt aus", closing: "Fährt ein" };

const MARKISE_WORTE = [
  [/bevor der Rollladen wieder zufährt/g, "bevor die Markise wieder fährt"],
  [/einmal ganz zu und ganz auf/g, "einmal ganz ein- und ganz ausfahren"],
  [/Rollladenkarte/g, "Markisenkarte"],
  [/ \(z\. B\. im Sommer bleibt abends offen, damit Wärme entweichen kann\)/g, ""],
  [/ \(z\. B\. nur auf 50 % zufahren, wenn niemand auf dem Balkon ist\)/g, ""],
  [/auf eine je Auslöser eingestellte Position/g, "ein"],
  [/\bRollladen-/g, "Markisen-"],
  [/\b([Dd])en neuen Rollladen\b/g, "$1ie neue Markise"],
  [/\b([Ee])inen neuen Rollladen\b/g, "$1ine neue Markise"],
  [/\b([Ee])inem neuen Rollladen\b/g, "$1iner neuen Markise"],
  [/\b([Jj])edem Rollladen\b/g, "$1eder Markise"],
  [/\b([Dd])er jeweilige Rollladen\b/g, "$1ie jeweilige Markise"],
  [/\beinen festgefrorenen Rollladen\b/g, "eine festgefrorene Markise"],
  [/\bein vorhandener Rollladen\b/g, "eine vorhandene Markise"],
  [/\bkann ein Rollladen festfrieren\. Erreicht er sein\b/g, "kann eine Markise festfrieren. Erreicht sie ihr"],
  [/\bfährt die Automatik ihn neu\b/g, "fährt die Automatik sie neu"],
  [/\bNamen öffnet dessen Diagnose\b/g, "Namen öffnet deren Diagnose"],
  [/\bDer Rollladen schließt nie weiter als bis hierher\b/g, "Die Markise fährt nie weiter als bis hierher ein"],
  [/\bAuf und zu nach\b/g, "Aus und ein nach"],
  [/\bim Sommer bleibt abends offen\b/g, "im Sommer bleibt die Markise abends ausgefahren"],
  [/\babends länger offen\b/g, "abends länger ausgefahren"],
  [/\bGanz auf\/zu\b/g, "Ganz aus/ein"],
  [/Öffnen bei offenem Fenster/g, "Ausfahren bei offenem Fenster"],
  [/An: Öffnen hebt/g, "An: Ausfahren hebt"],
  [/Taste „Auf“/g, "Taste „Ausfahren“"],
  [/Taste „Zu“/g, "Taste „Einfahren“"],
  [/„Zu“ und „Stopp“/g, "„Einfahren“ und „Stopp“"],
  [/„Auf“ hebt ihn auf, „Zu“ tut nichts/g, "„Ausfahren“ hebt ihn auf, „Einfahren“ tut nichts"],
  [/\bBei Türen kannst du dich aussperren\b/g, "Offene Tür beachten"],
  [/, damit niemand ausgesperrt wird/g, ""],
  [/ – dann wird niemand ausgesperrt/g, ""],
  [/Lüftungsspalt, (?=z\.)/g, ""],
  [/auf eine niedrige Position und/g, "aus und"],
  [/Sonnenhöhe\. Fährt nie von selbst auf\./g, "Sonnenhöhe. Fährt nie von selbst ein."],
  [/und fährt nie selbst auf\b/g, "und fährt nie selbst ein"],
  [/aufzufahren/g, "auszufahren"],
  [/\b([Kk])ein(?:en)? Rollladen\b/g, "$1eine Markise"],
  [/\b([Dd])ieses Rollladens?\b/g, "$1ieser Markise"],
  [/\b([Nn])eue[rn] Rollladen\b/g, "$1eue Markise"],
  [/\b([Nn])ächster Rollladen\b/g, "$1ächste Markise"],
  [/\b([Ww])elcher Rollladen\b/g, "$1elche Markise"],
  [/\b([Jj])eder Rollladen\b/g, "$1ede Markise"],
  [/\bdesselben Rollladens\b/g, "derselben Markise"],
  [/\bim Rollladen\b/g, "bei der Markise"],
  [/\bein festgefrorener Rollladen\b/g, "eine festgefrorene Markise"],
  [/\bder fahrende Rollladen\b/g, "die fahrende Markise"],
  [/\bden stehenden Rollladen\b/g, "die stehende Markise"],
  [/\b([Dd])er Rollladen\b/g, "$1ie Markise"],
  [/\b([Dd])en Rollladen\b/g, "$1ie Markise"],
  [/\b([Dd])em Rollladen\b/g, "$1er Markise"],
  [/\b([Dd])es Rollladens\b/g, "$1er Markise"],
  [/\b([Ee])in(?:en)? Rollladen\b/g, "$1ine Markise"],
  [/\b([Ee])ines Rollladens\b/g, "$1iner Markise"],
  [/\b([Ee])inem Rollladen\b/g, "$1iner Markise"],
  [/\b([Dd])iesem Rollladen\b/g, "$1ieser Markise"],
  [/\b([Dd])iese[nr] Rollladen\b/g, "$1iese Markise"],
  [/\bNeuen Rollladen\b/g, "Neue Markise"],
  [/\b([Zz])um Rollladen\b/g, "$1ur Markise"],
  [/\b([Aa])m Rollladen\b/g, "$1n der Markise"],
  [/\b([Bb])eim Rollladen\b/g, "$1ei der Markise"],
  [/\b([Vv])om Rollladen\b/g, "$1on der Markise"],
  [/\bRollladens?\b/g, "Markise"],
  [/\bbis ihn jemand von Hand öffnet\b/g, "bis sie jemand von Hand ausfährt"],
  [/\bso fährt er\b/g, "so fährt sie"],
  [/\bfährt er danach\b/g, "fährt sie danach"],
  [/\bdamit er nicht (ständig|ganz)\b/g, "damit sie nicht $1"],
  [/\bwenn er wieder steht\b/g, "wenn sie wieder steht"],
  [/\bangehalten, ist er\b/g, "angehalten, ist sie"],
  [/\bMarkise öffnet nie weiter als bis hierher\b/g, "Markise fährt nie weiter als bis hierher aus"],
  [/\bganz hochfährt\b/g, "ganz ausfährt"],
  [/\bzu festen Zeiten zu\b/g, "zu festen Zeiten ein"],
  [/\bmorgens wieder auf\b/g, "morgens wieder aus"],
  [/\baktiv auf\b/g, "aktiv aus"],
  [/\bnie von selbst auf\b/g, "nie von selbst aus"],
  [/\bTür zu –/g, "Tür ein –"],
  [/\bauf-, zu- und\b/g, "aus-, ein- und"],
  [/\bzu- und\b/g, "ein- und"],
  [/\bzu \/ auf\b/g, "ein / aus"],
  [/\bFahrzeit auf\b/g, "Fahrzeit aus"],
  [/\bFahrzeit zu\b/g, "Fahrzeit ein"],
  [/\bzu ab(?= \d)/g, "Einfahren ab"],
  [/\bauf ab(?= \d)/g, "Ausfahren ab"],
  [/^Markise auf$/g, "Markise ausfahren"],
  [/^Markise zu$/g, "Markise einfahren"],
  [/\bMarkise auf\/zu\b/g, "Markise aus/ein"],
  [/\b(Tagen|Wochenende) zu\b/g, "$1 eingefahren"],
  [/\bMarkise bleibt abends offen\b/g, "Markise bleibt abends ausgefahren"],
  [/\b([Dd]urch|[Ee]in) Öffnen\b/g, "$1 Ausfahren"],
  [/Öffnen von Hand\b/g, "Ausfahren von Hand"],
  [/\bStandardposition öffnet\b/g, "Standardposition gilt"],
  [/\bwann er wieder aufhört\b/g, "wann sie wieder aufhört"],
  [/\bohne dass Shuttermind ihn\b/g, "ohne dass Shuttermind sie"],
  [/\bfährt er ganz\b/g, "fährt sie ganz"],
  [/\brückwirkend zu\b/g, "rückwirkend ein"],
  [/\bganz auf oder zu fahren\b/g, "ganz aus- oder einfahren"],
  [/\bbis ganz zu weitergefahren\b/g, "bis ganz hinein weitergefahren"],
  [/\bfährt( wieder)? ganz auf\b/g, "fährt$1 ganz aus"],
  [/\bfährt( wieder)? ganz zu\b/g, "fährt$1 ganz ein"],
  [/\b([Bb])leibt (die Markise )?zu\b/g, "$1leibt $2eingefahren"],
  [/\bzubleiben\b/g, "eingefahren bleiben"],
  [/\b([Ff]ährt(?: (?!auf\b|zu\b)[^ .,;]+){0,4}?) zu(?= und\b|[.,;)]|$)/g, "$1 ein"],
  [/zugefahr/g, "eingefahr"],
  [/Zugefahr/g, "Eingefahr"],
  [/aufgefahr/g, "ausgefahr"],
  [/Aufgefahr/g, "Ausgefahr"],
  [/zufahr(?!t)/g, "einfahr"],
  [/Zufahr(?!t)/g, "Einfahr"],
  [/auffahr(?!t)/g, "ausfahr"],
  [/Auffahr(?!t)/g, "Ausfahr"],
  [/zufährt/g, "einfährt"],
  [/auffährt/g, "ausfährt"],
  [/\bganz aus bzw\. zu\b/g, "ganz aus bzw. ein"],
  [/% offen\b/g, "% ausgefahren"],
  [/\bganz offen\b/g, "ganz ausgefahren"],
  [/\bganz zu\b/g, "ganz eingefahren"],
  [/\bganz auf\b/g, "ganz ausgefahren"],
];
// Beim Hitzeschutz beschattet die Markise durch Ausfahren: diese Liste läuft vor der allgemeinen
const HITZE_WORTE = [
  [/meist fast ganz zu \(z\.\sB\.\s5\s%\)/g, "meist ganz ausgefahren (z. B. 100 %)"],
  [/aufzufahren/g, "einzufahren"],
  [/zugefahr/g, "ausgefahr"],
  [/Zugefahr/g, "Ausgefahr"],
  [/zufahr(?!t)/g, "ausfahr"],
  [/Zufahr(?!t)/g, "Ausfahr"],
  [/zufährt/g, "ausfährt"],
  [/\bfährt nicht zu\b/g, "fährt nicht aus"],
  [/\b([Bb])leibt zu\b/g, "$1leibt ausgefahren"],
  [/\bfährt der Rollladen zu\b/g, "fährt die Markise aus"],
];
const HITZE_ERKANNT = /Hitzeschutz(:| zufahr| zugefahr| entspannt)/;

export function markiseText(text, hitze = false) {
  const t = String(text ?? "");
  const regeln = hitze || HITZE_ERKANNT.test(t) ? [...HITZE_WORTE, ...MARKISE_WORTE] : MARKISE_WORTE;
  return regeln.reduce((x, [muster, neu]) => x.replace(muster, neu), t);
}

// Gemeinsame Seiten, wenn es Rollläden und Markisen gibt: beide nennen (Sätze mit „er“ bekommen „Behang“)
const GEMISCHT_WORTE = [
  [/\bRollläden\b(?! (?:und|\/) Markisen)/g, "Rollläden und Markisen"],
  [/^(\s*)Rollladen(\s*)$/, "$1Rollladen / Markise$2"],
  [/\bEin Rollladen (darf|kann im)\b/g, "Ein Rollladen oder eine Markise $1"],
  [/\beinen Rollladen auf oder heraus\b/g, "einen Rollladen oder eine Markise auf oder heraus"],
  [/\bjeder Rollladen bekommt\b/g, "jeder Behang bekommt"],
  [/\bje Rollladen\b(?! bzw)/g, "je Rollladen bzw. Markise"],
  [/\bbeim Rollladen angepasst\b/g, "beim Behang angepasst"],
  [/\bkann ein Rollladen festfrieren\b/g, "kann ein Behang festfrieren"],
  [/\bsich der Rollladen ein Stück\b/g, "sich der Behang ein Stück"],
  [/\beinen festgefrorenen Rollladen\b/g, "einen festgefrorenen Behang"],
  [/\bden stehenden Rollladen\b/g, "den stehenden Behang"],
  [/\bdesselben Rollladens\b/g, "desselben Behangs"],
  [/\bDer Rollladen fährt wirklich\b/g, "Der Behang fährt wirklich"],
  [/\bName des Rollladens bzw\./g, "Name des Rollladens, der Markise bzw."],
  [/0 % = ganz zu, 100 % = ganz auf\.$/g, "Rollladen: 0 % = ganz zu, 100 % = ganz auf. Markise: 0 % = eingefahren, 100 % = ganz ausgefahren."],
];

// Englisch: Hauptwort tauschen, „open/close“ wird „extend/retract“; Fenster-, Tür- und offene Angaben bleiben stehen
// (dieselben Listen wie in logic/markise.py)
const EN_SCHUTZ = [
  /opening\/closing/gi,
  /\b(?:windows?|doors?|sensors?|contacts?|handles?)\b[^.;:,()]{0,25}?\bopen(?:ed|s)?\b/gi,
  /\bwindows?:? (?:is |are |counts as )?closed\b/gi,
  /\bopen(?:ed)?(?: or tilted)? (?:patio |balcony )?(?:windows?|doors?)\b/gi,
  /\btilted\b[^.;]{0,25}?\bopen\b/gi,
  /\bopen\b[^.;]{0,15}?\btilted\b/gi,
  /\b(?:reports?|means?) “(?:open|closed)”/gi,
  /\b(?:none|one) is open\b/gi,
  /\b(?:still|is set to) open\b|\bsomething is open\b/gi,
  /\bbehaviour is open\b/gi,
  /\bopen (?:the diagnostics|them\b|the integration)/gi,
  /\breopen\w*/gi,
  /\bclose the group\b/gi,
  /\bclose gear settings\b/gi,
  /\bstay open this long\b/gi,
  /\bContact \(closed \/ open\)/gi,
  /\bbehaviour open\b/gi,
  /\bopens its diagnostics\b/gi,
  /\broller shutter \/ awning\b/gi,
  /\broller shutter \(or awning\)/gi,
  /\broller shutter or awning\b/gi,
  /\bHandle \(closed \/ tilted \/ open\)/gi,
];
const EN_REGELN = [
  [/\ba roller shutter\b/gi, "an awning"],
  [/\broller shutter\b(?!s)/gi, "awning"],
  [/\b(movement|travel) time up\b/gi, "$1 time out"],
  [/\b(movement|travel) time down\b/gi, "$1 time in"],
  [/\bwall switch up\b/gi, "wall switch extend"],
  [/\bwall switch down\b/gi, "wall switch retract"],
  [/^up$/gi, "extend"],
  [/^down$/gi, "retract"],
  [/(?<=\bfully )open\b/gi, "extended"],
  [/(?<= = )open\b/gi, "extended"],
  [/(?<=% )open\b/gi, "extended"],
  [/(?<=\bposition )open\b/gi, "extended"],
  [/(?<=closed \/ )open\b/gi, "extended"],
  [/(?<=\bwhat is )open\b/gi, "extended"],
  [/\bkeep open\b/gi, "keep extended"],
  [/\b(stays?|stayed|remains?) open\b/gi, "$1 extended"],
  [/\bopen longer\b/gi, "extended longer"],
  [/\bopened\b/gi, "extended"],
  [/\bopening\b/gi, "extending"],
  [/\bopens\b/gi, "extends"],
  [/\bopen\b/gi, "extend"],
  [/\bclosed\b/gi, "retracted"],
  [/\bcloses\b/gi, "retracts"],
  [/\bclosing\b/gi, "retracting"],
  [/\bclose\b/gi, "retract"],
];
const EN_HITZE = [
  [/\bstays? closed\b/gi, "stays extended"],
  [/\bclosed\b/gi, "extended"],
  [/\bcloses\b/gi, "extends"],
  [/\bclosing\b/gi, "extending"],
  [/\bclose\b/gi, "extend"],
];
const EN_JALOUSIE = [
  [/\broller shutter\b(?!s)/gi, "venetian blind"],
];
const EN_HITZE_ERKANNT = /Heat protection(?::| closing| closed| relax)/;
const EN_GEMISCHT = [
  [/\broller shutters\b(?! and awnings)/gi, "$& and awnings"],
  [/^(\s*)Roller shutter(\s*)$/g, "$1Roller shutter / Awning$2"],
];

/** Englische Fassung von {@link behangText}. */
export function englischText(text, art, namen = [], hitze = false) {
  let t = String(text ?? "");
  if (!art) return t;
  const geschuetzt = [];
  const merke = (treffer) => `\u0001${geschuetzt.push(treffer) - 1}\u0001`;
  const beschattet = hitze || EN_HITZE_ERKANNT.test(t);
  t = t.replace(/\b[a-z_]+\.[a-z0-9_]+\b/g, merke);
  const eigene = [...new Set(namen.filter((n) => typeof n === "string" && n.trim()))].sort((a, b) => b.length - a.length);
  for (const n of eigene) {
    const roh = n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    t = t.replace(new RegExp(`(?<![\\p{L}\\p{N}_])${roh}(?![\\p{L}\\p{N}_])`, "gu"), merke);
  }
  if (art === "gemischt") t = EN_GEMISCHT.reduce((x, [muster, neu]) => x.replace(muster, neu), t);
  else {
    if (art === "markise") for (const muster of EN_SCHUTZ) t = t.replace(muster, merke);
    const regeln = art === "jalousie" ? EN_JALOUSIE : beschattet ? [...EN_HITZE, ...EN_REGELN] : EN_REGELN;
    for (const [muster, neu] of regeln) {
      t = t.replace(muster, (...a) => {
        const wort = neu.replace("$1", typeof a[1] === "string" ? a[1] : "");
        return /^\p{Lu}/u.test(a[0]) ? wort[0].toUpperCase() + wort.slice(1) : wort;
      });
    }
  }
  for (let i = geschuetzt.length - 1; i >= 0; i--) t = t.split(`\u0001${i}\u0001`).join(geschuetzt[i]);
  return t;
}

/** ``art``: „markise“ (nur Markisen gemeint), „gemischt“ (beides) oder leer. Kennungen und eigene Namen bleiben. */
export function behangText(text, art, namen = [], hitze = false) {
  if (SPRACHE === "en") return englischText(text, art, namen, hitze);
  let t = String(text ?? "");
  if (!art) return t;
  const beschattet = hitze || HITZE_ERKANNT.test(t);
  const geschuetzt = [];
  const merke = (treffer) => `\u0001${geschuetzt.push(treffer) - 1}\u0001`;
  t = t.replace(/\b[a-z_]+\.[a-z0-9_]+\b/g, merke);
  const eigene = [...new Set(namen.filter((n) => typeof n === "string" && n.trim()))].sort((a, b) => b.length - a.length);
  for (const n of eigene) {
    const roh = n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    t = t.replace(new RegExp(`(?<![\\p{L}\\p{N}_])${roh}(?![\\p{L}\\p{N}_])`, "gu"), merke);
  }
  if (art === "markise") t = markiseText(t, beschattet);
  else if (art === "jalousie") t = jalousieWorte().reduce((x, [muster, neu]) => x.replace(muster, neu), t);
  else t = GEMISCHT_WORTE.reduce((x, [muster, neu]) => x.replace(muster, neu), t);
  for (let i = geschuetzt.length - 1; i >= 0; i--) t = t.split(`\u0001${i}\u0001`).join(geschuetzt[i]);
  return t;
}

/** Beschriftungen unter ``wurzel`` ersetzen. Eingaben und alles, was ``auslassen`` trifft, bleiben.
 * ``uebersetze(text, hitze)``: ``hitze`` gilt unterhalb von ``[data-hitze]``. */
function ersetzeTexte(wurzel, uebersetze, auslassen) {
  if (!wurzel) return;
  const gehe = (knoten, hitze) => {
    if (knoten.nodeType === 3) {
      const neu = uebersetze(knoten.nodeValue, hitze);
      if (neu !== knoten.nodeValue) knoten.nodeValue = neu;
      return;
    }
    if (knoten.nodeType !== 1 && knoten.nodeType !== 11) return;
    let innen = hitze;
    if (knoten.nodeType === 1) {
      if (["STYLE", "TEXTAREA"].includes(knoten.tagName) || knoten.matches(auslassen)) return;
      innen = hitze || knoten.hasAttribute("data-hitze");
      for (const a of ["title", "placeholder", "aria-label"]) {
        if (knoten.hasAttribute(a)) knoten.setAttribute(a, uebersetze(knoten.getAttribute(a), innen));
      }
    }
    for (const kind of [...knoten.childNodes]) gehe(kind, innen);
  };
  gehe(wurzel, Boolean(wurzel.closest?.("[data-hitze]")));
}

/** „Alle Rollläden“ meint hier nur diesen Behang. */
function mehrzahlText(t, deutsch, englisch) {
  if (SPRACHE !== "en") return t.replace(/\bRollläden\b(?! und Markisen)/g, deutsch);
  return t.replace(/\broller shutters\b(?! and awnings)/gi, (w) => (/^R/.test(w) ? englisch[0].toUpperCase() + englisch.slice(1) : englisch));
}

/** Markise: ``mehrzahl`` nur, wenn mit „Rollläden“ wirklich nur Markisen gemeint sind. */
export function uebersetzeMarkise(wurzel, namen = [], mehrzahl = false) {
  ersetzeTexte(wurzel, (text, hitze) => {
    const t = behangText(text, "markise", namen, hitze);
    return mehrzahl ? mehrzahlText(t, "Markisen", "awnings") : t;
  }, "[data-behang-wahl]");
}

/** Jalousie: dieselben Regeln zum Hauptwort wie bei der Markise, die Fahrworte bleiben. */
export function jalousieWorte() {
  const ab = (teil) => MARKISE_WORTE.findIndex(([muster]) => muster.source.includes(teil));
  const fuerwort = ["festfrieren", "fährt die Automatik ihn", "so fährt er", "fährt er danach", "damit er nicht", "wenn er wieder steht", "angehalten, ist er", "wann er wieder aufhört", "ohne dass Shuttermind ihn", "fährt er ganz"]; // „er/ihn“ wird „sie“, wie bei der Markise
  return [
    [/\bbis ihn jemand von Hand öffnet\b/g, "bis sie jemand von Hand öffnet"],
    [/\bbleibt er dort\b/g, "bleibt sie dort"],
    ...MARKISE_WORTE.filter(([muster]) => fuerwort.some((teil) => muster.source.includes(teil))),
    ...MARKISE_WORTE.filter(([muster]) => ["Rollladenkarte", "\\bRollladen-"].includes(muster.source)),
    ...MARKISE_WORTE.slice(ab("en neuen Rollladen"), ab("ein vorhandener Rollladen") + 1),
    ...MARKISE_WORTE.slice(ab("([Kk])ein"), ab("\\bRollladens?\\b") + 1), // danach folgen die Fahrworte
  ].map(([muster, neu]) => [muster, neu.replaceAll("Markisen", "Jalousien").replaceAll("Markise", "Jalousie")]);
}

export function uebersetzeJalousie(wurzel, namen = [], mehrzahl = false) {
  ersetzeTexte(wurzel, (text) => {
    const t = behangText(text, "jalousie", namen);
    return mehrzahl ? mehrzahlText(t, "Jalousien", "venetian blinds") : t;
  }, "[data-behang-wahl]");
}

export function uebersetzeGemischt(wurzel, namen = []) {
  ersetzeTexte(wurzel, (text) => behangText(text, "gemischt", namen), "[data-behang-wahl], [data-behang]");
}

/** Vorgaben eines Modus an den Behang anpassen. Die Zahlen sind die von Home Assistant: Markise 100 % = ausgefahren. */
export function passeModusAnBehang(modus, behang, montage = null) {
  if (behang === "jalousie" && montage === "aussen" && modus.typ === "wetterschutz") {
    for (const a of modus.einstellungen.ausloeser) a.position = 100;
  }
  if (behang !== "markise") return modus;
  const e = modus.einstellungen;
  if (modus.typ === "wetterschutz") for (const a of e.ausloeser) a.position = 0;
  if (modus.typ === "hitzeschutz") {
    e.position = e.position ?? 100;
    e.nie_auffahren = false;
  }
  return modus;
}

/** Behangtyp eines Entwurfs setzen und die Grundstellung mitziehen (Markise: eingefahren). */
export function stelleBehangUm(entwurf, behang) { // nur für neue Entwürfe
  entwurf.behangtyp = behang;
  const s = entwurf.standardposition;
  if (behang === "markise") {
    if (s === null || s === undefined || s === 100) entwurf.standardposition = 0;
    for (const m of entwurf.modi) if (m.typ === "hitzeschutz") m.einstellungen.nie_auffahren = false;
  } else if (s === 0) entwurf.standardposition = null;
  if (behang === "jalousie") {
    entwurf.lamellen_standard ??= 0;
    entwurf.lamellen_leer ??= "standard";
  }
}

/** Geht der Wetterschutz bei diesem Behang allem vor? „markise“ (fährt ein), „raffstore“ (fährt hoch) oder null. */
export function wetterVorrang(e) {
  if (e?.behangtyp === "markise") return "markise";
  return e?.behangtyp === "jalousie" && e.montage !== "innen" ? "raffstore" : null;
}

export const behangVon = (daten) => daten?.behangtyp || "rollladen";

export function leererModus(typ, vorhandeneIds) {
  const name = tr(MODUS_TEXT[typ] || typ);
  return {
    id: eindeutigeId(typ, vorhandeneIds),
    typ,
    name,
    aktiv: true,
    automatik_gesteuert: typ !== "manuell" && typ !== "wetterschutz", // Sicherheit wirkt auch bei Automatik aus
    mindest_abstand_s: typ === "wetterschutz" ? 0 : null,
    fenster_verhalten: { standard: { aktion: "standard", wert: null }, pro_zustand: {} },
    einstellungen:
      typ === "zeit" ? leereZeitEinstellungen()
        : typ === "sonderzeitraum" ? leereSonderzeitraumEinstellungen()
          : typ === "manuell" ? leereManuellEinstellungen()
            : typ === "schlummer" ? leereSchlummerEinstellungen()
              : typ === "begrenzer" ? leereBegrenzerEinstellungen()
                : typ === "hitzeschutz" ? leereHitzeschutzEinstellungen()
                  : typ === "wetterschutz" ? leereWetterschutzEinstellungen() : {},
  };
}

/** Lesbarer Text eines Fehlers; Home Assistant liefert bei Verbindungsverlust ein Objekt ohne eigene „message“. */
export function fehlertext(err) {
  const text = err?.message || err?.error?.message;
  if (text) return text === "Connection lost" ? "Die Verbindung zu Home Assistant war unterbrochen." : text;
  const code = err?.code ?? err?.error?.code;
  return code !== undefined ? `Fehler ${code}` : String(err);
}

/** Wartezeiten (ms), nach denen ein fehlgeschlagenes Laden von selbst wiederholt wird. */
const NEU_LADEN_MS = [1000, 3000, 8000, 20000];

function esc(text) {
  return String(text ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** Vorgaben mit gespeicherten Werten überlagern (tief), damit das Formular nie auf fehlende Felder trifft. */
export function tiefMischen(vorgabe, wert) {
  if (wert === null || wert === undefined) return JSON.parse(JSON.stringify(vorgabe));
  if (typeof vorgabe !== "object" || vorgabe === null || Array.isArray(vorgabe)) return wert;
  const ergebnis = { ...vorgabe };
  for (const [k, v] of Object.entries(wert)) {
    ergebnis[k] = k in vorgabe ? tiefMischen(vorgabe[k], v) : v;
  }
  for (const k of Object.keys(vorgabe)) {
    if (!(k in wert)) ergebnis[k] = JSON.parse(JSON.stringify(vorgabe[k]));
  }
  return ergebnis;
}

function zahlOderNull(text) {
  if (text === "" || text === null || text === undefined) return null;
  const n = Number(text);
  return Number.isFinite(n) ? n : null;
}

/** Leer = zentraler Wert: dann wird nichts gespeichert. */
function zentralOderZahl(ziel, schluessel) {
  for (const k of schluessel) {
    const n = zahlOderNull(ziel[k]);
    if (n === null) delete ziel[k];
    else ziel[k] = n;
  }
}

function bereinigeZeitpunkt(zp) {
  zp.versatz_min = Number(zp.versatz_min) || 0;
  zp.zufall_min = Number(zp.zufall_min) || 0;
  zp.fruehestens = zp.fruehestens || null;
  zp.spaetestens = zp.spaetestens || null;
}

export function bereinigeKonditionen(gruppe) {
  if (!gruppe) return null;
  for (const k of gruppe.konditionen) {
    k.mindestalter_min = Number(k.mindestalter_min) || 0;
    k.mindestdauer_min = Number(k.mindestdauer_min) || 0;
    k.verzoegerung_aus_min = Number(k.verzoegerung_aus_min) || 0;
    k.schwelle = k.art === "zahl" ? zahlOderNull(k.schwelle) : null;
    k.freigabe = k.art === "zahl" ? zahlOderNull(k.freigabe) : null;
    if (k.art !== "text") k.zustaende = [];
  }
  return gruppe.konditionen.length ? gruppe : null;
}

/** Leere Lamellen-Felder als „nicht angegeben“ speichern; nur vorhandene Schlüssel anfassen. */
function bereinigeLamellen(ziel, ...namen) {
  for (const n of namen) if (n in ziel) ziel[n] = zahlOderNull(ziel[n]);
}

export function bereinigeZeit(e) {
  e.jahreszeit_entitaet = e.jahreszeit_modus === "entitaet" ? e.jahreszeit_entitaet || null : null;
  e.alternative_bedingung = bereinigeKonditionen(e.alternative_bedingung);
  for (const p of Object.values(e.plaene)) {
    bereinigeZeitpunkt(p.zufahren.zeitpunkt);
    p.zufahren.position = zahlOderNull(p.zufahren.position);
    p.zufahren.alternative_position = zahlOderNull(p.zufahren.alternative_position);
    bereinigeLamellen(p.zufahren, "lamellen", "alternative_lamellen");
    bereinigeLamellen(p.auffahren, "lamellen");
    bereinigeZeitpunkt(p.auffahren.zeitpunkt);
    p.auffahren.position = zahlOderNull(p.auffahren.position);
    bereinigeZeitpunkt(p.auffahren.frei.zeitpunkt);
    if (p.fenster_verhalten) bereinigeFensterVerhalten(p.fenster_verhalten);
    if (p.fenster_verhalten_alternativ) bereinigeFensterVerhalten(p.fenster_verhalten_alternativ);
  }
}

/** Lamellen gibt es nur zur festen Position; leer oder unpassend wird nicht gespeichert. */
function bereinigeAktionsLamellen(a) {
  if (a.aktion === "position" && zahlOderNull(a.lamellen) !== null) a.lamellen = Number(a.lamellen);
  else delete a.lamellen;
}

export function bereinigeFensterVerhalten(fv) {
  for (const a of [fv.standard, ...Object.values(fv.pro_zustand)]) {
    a.wert = a.aktion === "min_position" || a.aktion === "position" ? zahlOderNull(a.wert) : null;
    bereinigeAktionsLamellen(a);
  }
}

export function bereinigeSonderzeitraum(e) {
  for (const t of [e.start, e.ende]) t.versatz_tage = Math.trunc(Number(t.versatz_tage) || 0);
  bereinigeZeitpunkt(e.von);
  bereinigeZeitpunkt(e.bis);
  e.position = zahlOderNull(e.position);
  bereinigeLamellen(e, "lamellen");
  e.karte_nur_im_zeitraum = e.karte_nur_im_zeitraum !== false;
}

// --- Zusammenfassungen in einfachen Worten ---------------------------------------------------------

function minuten(hhmm) {
  const [h, m] = String(hhmm).split(":").map(Number);
  return h * 60 + m;
}
function alsUhrzeit(min) {
  const m = ((Math.round(min) % 1440) + 1440) % 1440;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

/** Berechnete Uhrzeit des Zeitpunkts heute (ohne Zufall), z. B. "16:46"; null = nicht bestimmbar. */
export function zeitpunktHeute(info, zp) {
  let basis;
  if (zp.art === "helligkeit") return null; // steht nicht vorher fest
  if (zp.art === "sonne") {
    const e = (info?.sonnenereignisse || []).find((x) => x.schluessel === zp.wert);
    if (!e || !e.zeit) return null;
    basis = minuten(e.zeit);
  } else if (/^\d{2}:\d{2}$/.test(String(zp.wert))) {
    basis = minuten(zp.wert);
  } else {
    return null;
  }
  let t = basis + (Number(zp.versatz_min) || 0);
  if (zp.fruehestens) t = Math.max(t, minuten(zp.fruehestens));
  if (zp.spaetestens) t = Math.min(t, minuten(zp.spaetestens));
  return alsUhrzeit(t);
}

function sonnenName(info, schluessel) {
  return (info?.sonnenereignisse || []).find((x) => x.schluessel === schluessel)?.name || schluessel;
}

export function zeitpunktText(info, zp, zu = false) {
  const heute = zeitpunktHeute(info, zp);
  const versatz = Number(zp.versatz_min) || 0;
  const vers = versatz ? ` ${versatz > 0 ? "+" : "−"}${Math.abs(versatz)} ${tr("Min.")}` : "";
  if (zp.art === "helligkeit") {
    const grenzen = [zp.fruehestens && tr("frühestens {zeit}", { zeit: zp.fruehestens }), zp.spaetestens && tr("spätestens {zeit}", { zeit: zp.spaetestens })].filter(Boolean).join(", ");
    return `${tr(zu ? "dunkler als {wert} Lux" : "heller als {wert} Lux", { wert: zp.wert })}${grenzen ? ` (${grenzen})` : ""}`;
  }
  if (zp.art === "sonne") {
    return `${sonnenName(info, zp.wert)}${vers} ${heute ? tr("(heute {zeit} Uhr)", { zeit: heute }) : tr("(heute nicht vorhanden)")}`;
  }
  return `${tr("{zeit} Uhr", { zeit: zp.wert || "…" })}${vers}`;
}

/** Fährt ein Zeit-Modus nach Helligkeit auf, ohne eine späteste Uhrzeit zu haben? */
export function bleibtBeiTruebeZu(daten) {
  return (daten?.modi || []).some((m) => m.typ === "zeit" && m.aktiv !== false && Object.values(m.einstellungen?.plaene || {}).some((p) => {
    if (p.aktiv === false) return false;
    const zeiten = [p.auffahren?.zeitpunkt, p.auffahren?.frei?.art === "spaeter" ? p.auffahren.frei.zeitpunkt : null];
    return zeiten.some((zp) => zp?.art === "helligkeit" && !zp.spaetestens);
  }));
}

/** „ab 20:00 Uhr“ bzw. „, sobald es dunkler als 20 Lux ist,“ */
function abWann(info, zp, zu = false) {
  const t = zeitpunktText(info, zp, zu);
  return zp.art === "helligkeit" ? `, ${tr("sobald es {wann}", { wann: luxIst(t) })},` : ` ${tr("ab")} ${t}`;
}

const luxIst = (t) => t.replace(/ (Lux|lux)/, ` ${tr("Lux ist")}`);

function lamellenZusatz(wert) {
  return wert === null || wert === undefined || wert === "" ? "" : ` ${tr("(Lamellen {wert} %)", { wert })}`;
}

/** Der Plan, der für die Jahreszeit gilt: mit „Sommer wie Winter“ der Winter-Plan. */
const LAENDER_CODES = ["DE", "AT", "CH", "LI", "LU", "BE", "NL", "FR", "IT", "ES", "PT", "PL", "CZ", "SK", "HU", "SI", "HR", "DK", "SE", "NO", "FI", "IE", "GB"];

/** Auswahl für „Land“: häufige Länder mit Namen in der Sprache des Benutzers; ein anderer gespeicherter Code bleibt wählbar. */
export function landOptionen(aktuell, vorgabe) {
  let namen = null;
  try { namen = new Intl.DisplayNames([SPRACHE], { type: "region" }); } catch { namen = null; }
  const name = (c) => (namen ? namen.of(c) || c : c);
  const codes = [...LAENDER_CODES];
  for (const c of [String(aktuell || "").toUpperCase(), String(vorgabe || "").toUpperCase()]) if (/^[A-Z]{2}$/.test(c) && !codes.includes(c)) codes.push(c);
  return [["", tr("– Standard von Home Assistant –")], ...codes.map((c) => [c, `${name(c)} (${c})`])];
}

export function planVon(e, k) {
  return k === "sommer" && e.sommer_wie_winter ? e.plaene.winter : e.plaene[k];
}

export function planText(info, jahreszeit, p) {
  if (!p.aktiv) return tr("Der {plan}-Plan ist ausgeschaltet – in dieser Jahreszeit meldet der Modus nichts.", { plan: tr(grossAnfang(jahreszeit)) });
  const z = p.zufahren;
  let text = tr("Zufahren{wann} auf {position} %", { wann: abWann(info, z.zeitpunkt, true), position: proz(z.position) }) + lamellenZusatz(z.lamellen);
  if (z.alternative_position !== null && z.alternative_position !== "" && z.alternative_position !== undefined) {
    text += `, ${tr("bei erfüllter Bedingung auf {position} %", { position: z.alternative_position })}`;
  }
  text += ". ";
  if (p.auffahren.aktiv) {
    text += tr("Auffahren{wann} auf {position} %", { wann: abWann(info, p.auffahren.zeitpunkt), position: proz(p.auffahren.position) }) + `${lamellenZusatz(p.auffahren.lamellen)}.`;
  } else {
    text += p.auffahren.zeitpunkt.art === "helligkeit"
      ? tr("Sobald es {wann}, meldet der Modus nichts mehr, die Standardposition übernimmt.", { wann: luxIst(zeitpunktText(info, p.auffahren.zeitpunkt)) })
      : tr("Ab {wann} meldet der Modus nichts mehr, die Standardposition übernimmt.", { wann: zeitpunktText(info, p.auffahren.zeitpunkt) });
  }
  const frei = p.auffahren.frei;
  if (frei.art === "spaeter") text += ` ${tr("An Wochenenden und Feiertagen erst{wann}.", { wann: abWann(info, frei.zeitpunkt).replace(/,$/, "") })}`;
  if (frei.art === "nicht") text += ` ${tr("An Wochenenden und Feiertagen wird nicht aufgefahren.")}`;
  return text;
}

export function sonderText(info, e, termine) {
  const tagText = (t) => {
    let name = t.wert;
    if (t.art === "termin") name = (termine || []).find((x) => x.schluessel === t.wert)?.name || t.wert;
    const v = Number(t.versatz_tage) || 0;
    return `${name}${v ? ` ${v > 0 ? "+" : "−"}${Math.abs(v)} ${tr("Tage")}` : ""}`;
  };
  return tr("Vom {start} bis {ende} {wiederholung}, täglich von {von} bis {bis}: Rollladen auf {position} %{lamellen}. Außerhalb meldet der Modus nichts.", {
    start: tagText(e.start), ende: tagText(e.ende), wiederholung: tr(e.jaehrlich ? "(jedes Jahr)" : "(einmalig, danach schaltet sich der Modus aus)"),
    von: zeitpunktText(info, e.von), bis: zeitpunktText(info, e.bis), position: proz(e.position), lamellen: lamellenZusatz(e.lamellen),
  });
}

export function schlummerText(info, e) {
  const teil = (name, p) => {
    if (!p.aktiv) return `${tr(name)}: ${tr("ausgeschaltet.")}`;
    const zeiten = p.zeitpunkte.map((z) => zeitpunktText(info, z)).join(` ${tr("oder")} `);
    return `${tr(name)}: ${tr("zufahren ab {zeiten} auf {position} %", { zeiten: zeiten || tr("(kein Zeitpunkt)"), position: proz(p.position) })}${lamellenZusatz(p.lamellen)}.`;
  };
  let text = `${teil("Winter", e.plaene.winter)} ${teil("Sommer", planVon(e, "sommer"))} ${tr("Danach bleibt der Rollladen zu, bis jemand ihn aufhebt")}`;
  const gebraucht = [e.aufheben_bei_manuell ? tr("durch Öffnen von Hand") : null, tr("per Schalter"), tr("per Reset")].filter(Boolean);
  if (e.ende) gebraucht.push(tr("automatisch ab {zeit}", { zeit: zeitpunktText(info, e.ende) }));
  text += ` – ${gebraucht.slice(0, -1).join(", ")}${gebraucht.length > 1 ? ` ${tr("oder")} ` : ""}${gebraucht.at(-1)}.`;
  return text;
}

function manuellText(info, e) {
  const namen = (e.ende_ereignisse || []).map((k) => (info?.sonnenereignisse || []).find((x) => x.schluessel === k)?.name || k);
  const roh = String(Number(e.max_stunden) || 12);
  const stunden = SPRACHE === "de" ? roh.replace(".", ",") : roh;
  const bis = e.ende_art === "naechste_fahrt"
    ? tr("bis zur nächsten Fahrt der Automatik (ein Modus wird neu aktiv oder ändert seine Position) – spätestens nach {stunden} Stunden", { stunden })
    : namen.length ? tr("bis zum nächsten dieser Ereignisse: {namen} – spätestens aber nach {stunden} Stunden", { namen: namen.join(", "), stunden }) : tr("nach {stunden} Stunden", { stunden });
  const sp = e.spielschutz?.aktiv
    ? ` ${tr("Spielschutz: {anzahl} Betätigungen innerhalb von {sekunden} Sekunden sperren das Raum-Cover für {minuten} Minuten.", { anzahl: e.spielschutz.anzahl, sekunden: e.spielschutz.zeitraum_s, minuten: e.spielschutz.sperre_min })}`
    : "";
  return `${tr("Wird der Rollladen von Hand bedient (Raum-Cover, Wandschalter, App), pausiert die Automatik {bis}.", { bis })}${e.ende_bei_automatik ? ` ${tr("Die Pause endet auch, wenn der Automatik-Schalter aus- und wieder eingeschaltet wird.")}` : ""}${sp}`;
}

const istSperre = (m) => m.typ === "begrenzer" && m.einstellungen?.art === "sperre";

function aktionText(a) {
  if (a.aktion === "standard") return tr("folgt dem Reiter „Fenster“");
  if (a.aktion === "position") return tr("fährt auf {wert} %", { wert: a.wert ?? "?" });
  if (a.aktion === "min_position") return tr("fährt höchstens bis {wert} % zu", { wert: a.wert ?? "?" });
  if (a.aktion === "pausieren") return tr("pausiert");
  return tr("fährt unverändert weiter");
}

function fvSatz(fv, zustaende) {
  if (!zustaende.length) return `${aktionText(fv.standard)}.`;
  return zustaende.map((z) => `${tr("Bei „{zustand}“", { zustand: z.name || z.id })}: ${aktionText(fv.pro_zustand[z.id] || fv.standard)}.`).join(" ");
}

function fensterVerhaltenText(m, zustaende) {
  const eigene = [];
  if (m.typ === "zeit") {
    for (const [k, name] of [["winter", "Winter"], ["sommer", "Sommer"]]) {
      if (k === "sommer" && m.einstellungen.sommer_wie_winter) continue;
      const p = m.einstellungen.plaene[k];
      if (p.fenster_verhalten) eigene.push([tr("Im {name}-Plan", { name: tr(name) }), p.fenster_verhalten]);
      if (p.fenster_verhalten_alternativ) eigene.push([tr("Im {name}-Plan bei der Alternativen Position", { name: tr(name) }), p.fenster_verhalten_alternativ]);
    }
  }
  const satz = fvSatz(m.fenster_verhalten, zustaende);
  let text = zustaende.length ? `${eigene.length ? `${tr("Allgemein")}: ` : ""}${satz}` : `${tr(eigene.length ? "Bei offenem Fenster (allgemein)" : "Bei offenem Fenster")}: ${satz}`;
  for (const [titel, fv] of eigene) text += ` ${titel}: ${fvSatz(fv, zustaende)}`;
  return text;
}

// --- Das Panel -----------------------------------------------------------------------------------------

// Attribute kommen englisch an; intern rechnet diese Datei mit den deutschen Namen (Tabellen wie logic/bezeichner.py).
const ATTRIBUTE = {"aktuell": "current", "anzahl": "count", "anzeige": "display", "art": "kind", "auf": "up", "auf2": "up2", "ausloeser": "trigger", "aussentemperatur": "outdoor_temperature", "automatik": "automation", "automatik_gesperrt": "automation_locked", "beobachten": "observe", "blockaden": "blockers", "diagnose": "diagnosis", "durchlaeufe": "runs", "einstrahlung": "irradiance", "einstrahlung_kosinus": "irradiance_cosine", "eintraege": "entries", "ende_grund": "end_reason", "endlage_auf": "end_position_open", "endlage_zu": "end_position_closed", "ereignis": "event", "ergebnis": "result", "erledigt": "completed", "faehrt": "moves", "fahrplan": "schedule", "fahrstatus": "movement_status", "fahrzeit_auf_s": "travel_time_up_s", "fahrzeit_zu_s": "travel_time_down_s", "feld": "field", "fremd": "external", "fremd_hin": "external_out", "fremd_zurueck": "external_back", "gesetzt_um": "set_at", "gesperrt_bis": "locked_until", "gewinner": "winner", "grund": "reason", "hand": "manual", "hand_gemeldet": "manual_reported", "hand_vorrang": "manual_priority", "handbedienung": "manual_detection", "hat_kontakt": "has_contact", "hinweis": "hint", "hinweise": "hints", "innentemperatur": "indoor_temperature", "jahreszeit": "season", "klarheit": "clearness", "lux_klar": "clear_sky_lux", "manuell_bis": "paused_until", "meldeabstand_s": "report_interval_s", "meldeverzoegerung_s": "report_delay_s", "meldungen": "messages", "messwerte": "measurements", "modus": "mode", "nach_pause": "after_pause", "naechste_bewertung": "next_evaluation", "naechste_fahrt": "next_move", "naechste_fahrt_modus": "next_move_mode", "ohne_uhrzeit": "without_time", "phase_dauer_s": "phase_duration_s", "phase_seit": "phase_since", "protokoll": "log", "schlummer_latch": "slumber_latch", "schritte": "steps", "schwelle_auf_lux": "open_threshold_lux", "schwelle_zu_lux": "close_threshold_lux", "sonnenhoehe": "sun_elevation", "sonnenrichtung": "sun_azimuth", "sperre_art": "lock_type", "sperre_blockiert": "lock_blocking", "sperren": "locks", "spruenge": "jumps", "spur": "trace", "stichwort": "keyword", "stopp": "stop", "stoppuhr": "stopwatch", "stufe": "level", "test_bis": "test_until", "testbetrieb": "test_mode", "um": "at", "umfang": "scope", "verbraucht_ab": "used_from", "verlauf": "history", "verschatter": "shading_source", "verschattet": "shaded", "vorbereitung": "preparation", "vorher": "before", "vorschlaege": "suggestions", "warnungen": "warnings", "wartet_auf_ankunft": "waiting_for_arrival", "wartet_auf_hand": "waiting_for_manual", "was": "what", "wert": "value", "wetterschutz": "weather_protection", "zeit": "time", "ziel": "target", "ziel_position": "target_position", "zu": "down", "zu2": "down2", "zugefahren": "closed_by_protection", "zurueck": "back", "zustand": "state", "shuttermind_alte_rolle": "shuttermind_old_role", "shuttermind_an": "shuttermind_on_count", "shuttermind_anzeigename": "shuttermind_display_name", "shuttermind_aus_gruppe": "shuttermind_from_group", "shuttermind_aus_gruppe_name": "shuttermind_from_group_name", "shuttermind_ausblenden": "shuttermind_hidden", "shuttermind_behang": "shuttermind_cover_type", "shuttermind_bis": "shuttermind_until", "shuttermind_farbe": "shuttermind_color", "shuttermind_gesamt": "shuttermind_total", "shuttermind_gruppe": "shuttermind_group", "shuttermind_gruppe_name": "shuttermind_group_name", "shuttermind_im_zeitraum": "shuttermind_in_period", "shuttermind_karte_bestaetigen": "shuttermind_card_confirm", "shuttermind_karte_bestaetigen_art": "shuttermind_card_confirm_kind", "shuttermind_karte_immer": "shuttermind_card_always", "shuttermind_karte_nur_im_zeitraum": "shuttermind_card_only_in_period", "shuttermind_kurz": "shuttermind_short", "shuttermind_mitglieder": "shuttermind_members", "shuttermind_modus": "shuttermind_mode", "shuttermind_modus_name": "shuttermind_mode_name", "shuttermind_namen": "shuttermind_names", "shuttermind_rolle": "shuttermind_role", "shuttermind_rollladen": "shuttermind_cover", "shuttermind_symbol": "shuttermind_icon", "shuttermind_typ": "shuttermind_type", "shuttermind_zuklappen_s": "shuttermind_collapse_s"};
const ATTRIBUT_WERTE = {"art": {"hagel": "hail", "sturm": "storm", "gewitter": "thunderstorm", "regen": "heavy_rain", "glaette": "ice", "schnee": "snow", "hitze": "heat"}, "ereignis": {"gesetzt": "set", "aufgehoben": "cleared", "entspannt": "relaxed", "zugefahren": "closed"}, "phase": {"auf": "up", "auf2": "up2", "zu": "down", "zu2": "down2", "beobachten": "observe", "fremd_hin": "external_out", "fremd_zurueck": "external_back", "hand": "manual", "stopp": "stop", "vorbereitung": "preparation", "zurueck": "back"}, "erledigt": {"auf": "up", "auf2": "up2", "zu": "down", "zu2": "down2", "beobachten": "observe", "fremd_hin": "external_out", "fremd_zurueck": "external_back", "hand": "manual", "stopp": "stop", "vorbereitung": "preparation", "zurueck": "back"}, "schritte": {"auf": "up", "auf2": "up2", "zu": "down", "zu2": "down2", "beobachten": "observe", "fremd_hin": "external_out", "fremd_zurueck": "external_back", "hand": "manual", "stopp": "stop", "vorbereitung": "preparation", "zurueck": "back"}, "status": {"abgebrochen": "aborted", "bereit": "ready", "fehler": "error", "fertig": "done", "laeuft": "running", "fenster": "window", "gewinner": "winner", "grenzen": "limits", "inaktiv": "inactive", "sperre": "lock", "stumm": "silent", "ueberstimmt": "overruled"}, "spur": {"abgebrochen": "aborted", "bereit": "ready", "fehler": "error", "fertig": "done", "laeuft": "running", "fenster": "window", "gewinner": "winner", "grenzen": "limits", "inaktiv": "inactive", "sperre": "lock", "stumm": "silent", "ueberstimmt": "overruled"}, "schlummer_latch": {"gesetzt": "set", "frei": "clear"}, "sperre_art": {"motorschutz": "motor_protection"}, "umfang": {"fahrzeit": "travel_time", "hand": "manual", "komplett": "full", "spruenge": "jumps"}, "wert": {"befehle": "commands", "ja": "yes", "nein": "no"}, "aktuell": {"befehle": "commands", "ja": "yes", "nein": "no"}, "feld": {"fahrstatus": "movement_status", "fahrzeit_auf_s": "travel_time_up_s", "fahrzeit_zu_s": "travel_time_down_s", "handbedienung": "manual_detection", "meldeverzoegerung_s": "report_delay_s", "stopp": "stop"}, "shuttermind_behang": {"jalousie": "venetian_blind", "markise": "awning"}};
const ATTRIBUTE_INTERN = Object.fromEntries(Object.entries(ATTRIBUTE).map(([d, e]) => [e, d]));
const WERTE_INTERN = Object.fromEntries(Object.entries(ATTRIBUT_WERTE).map(([f, w]) => [f, Object.fromEntries(Object.entries(w).map(([d, e]) => [e, d]))]));
const ZUSTAENDE_INTERN = { schlummer_latch: { set: "gesetzt", clear: "frei" }, jahreszeit: { summer: "sommer" } };
const uebersetzteZustaende = new WeakMap();
const eigen = (tabelle, k) => (Object.prototype.hasOwnProperty.call(tabelle, k) ? tabelle[k] : undefined);
function wertIntern(wert, feld) {
  if (Array.isArray(wert)) return wert.map((v) => wertIntern(v, feld));
  if (wert && typeof wert === "object") {
    return Object.fromEntries(Object.entries(wert).map(([k, v]) => {
      if (feld === "spur") return [k, wertIntern(v, feld)]; // Schlüssel sind Modus-Kennungen
      const name = eigen(ATTRIBUTE_INTERN, k) ?? k;
      return [name, wertIntern(v, name)];
    }));
  }
  if (typeof wert !== "string") return wert;
  const tabelle = eigen(WERTE_INTERN, feld);
  return (tabelle && eigen(tabelle, wert)) ?? wert;
}
function zustandIntern(z) {
  const a = z?.attributes;
  if (!a || !Object.keys(a).some((k) => eigen(ATTRIBUTE_INTERN, k) !== undefined && k.startsWith("shuttermind_"))) return z;
  let neu = uebersetzteZustaende.get(z);
  if (!neu) {
    const attributes = wertIntern(a, "");
    const tabelle = eigen(ZUSTAENDE_INTERN, attributes.shuttermind_rolle);
    neu = { ...z, attributes, state: (tabelle && eigen(tabelle, z.state)) ?? z.state };
    uebersetzteZustaende.set(z, neu);
  }
  return neu;
}
/** Sicht auf ``hass.states``, die erst beim Lesen übersetzt. */
function sichtAuf(states) {
  const hat = (k) => Object.prototype.hasOwnProperty.call(states, k);
  return new Proxy({}, {
    get: (_, k) => (hat(k) ? zustandIntern(states[k]) : undefined),
    has: (_, k) => hat(k),
    set: (_, k, v) => { states[k] = v; return true; },
    deleteProperty: (_, k) => delete states[k],
    ownKeys: () => Reflect.ownKeys(states),
    getOwnPropertyDescriptor: (_, k) => (hat(k) ? { configurable: true, enumerable: true, writable: true, value: zustandIntern(states[k]) } : undefined),
  });
}
const schonHass = new WeakSet();
function eingangHass(hass) {
  if (!hass?.states || schonHass.has(hass)) return hass;
  let roh = null;
  let sicht = null;
  const neu = Object.create(hass);
  Object.defineProperty(neu, "states", { get: () => (hass.states === roh ? sicht : (sicht = sichtAuf((roh = hass.states)))) });
  schonHass.add(neu);
  return neu;
}

export class ShuttermindPanel extends HTMLElement {
  // Rollläden überall im Panel alphabetisch (Umlaute wie im Deutschen, „2“ vor „10“)
  get _liste() { return this._rollladenListe; }
  set _liste(liste) {
    const name = (r) => String(r.daten?.name ?? r.id ?? "");
    this._rollladenListe = [...(liste || [])].sort((a, b) => name(a).localeCompare(name(b), "de", { numeric: true }));
  }

  constructor() {
    super();
    this._hass = null;
    this._ansicht = "laden"; // laden | liste | bearbeiten | zentrale | gruppe | assistent
    this._pb = null; // langes Protokoll: Filter und geladene Einträge
    this._liste = [];
    this._info = null;
    this._entwurf = null; // aktueller Rollladen im Editor
    this._entwurfId = null; // null = neu
    this._fehler = [];
    this._meldung = "";
    this._geladen = false;
    this._tab = "allgemein"; // allgemein | fenster | modi | testen | diagnose
    this._zTab = "allgemein"; // Reiter der Einstellungen für alle Rollläden
    this._modusTab = "uebersicht"; // "uebersicht" oder Index des Modus
    this._unterTab = {}; // Reiter innerhalb eines Modus, z. B. {zeit: "winter"}
    this._offen = {};
    this._ungespeichert = false;
  }

  set hass(hass) {
    hass = eingangHass(hass);
    const erste = !this._hass;
    const sprache = SPRACHE;
    this._hass = hass;
    setzeSprache(hass);
    if (!erste && sprache !== SPRACHE) this._zeichne();
    // damit die Symbole in Zeit- und Datumsfeldern zum hellen bzw. dunklen Design passen
    if (hass?.themes) this.style.colorScheme = hass.themes.darkMode ? "dark" : "light";
    if (erste) this._laden();
    else if (this._ansicht === "liste") {
      const signatur = this._liste.map((x) => `${this._testbetriebAn(x)}|${this._statusZustand(x)}|${this._testLaeuft(x)}`).join(";");
      if (signatur !== this._listeSignatur) {
        this._listeSignatur = signatur;
        this._zeichne();
      }
    } else if (this._ansicht === "bearbeiten" && (this._tab === "testen" || this._tab === "diagnose")) {
      const at = this._atSensor();
      const signatur = `${this._protokollSensor()?.attributes?.anzahl}`
        + `|${at?.state}|${at?.attributes?.phase}|${at?.attributes?.text}|${at?.attributes?.phase_seit}|${JSON.stringify(at?.attributes?.messwerte || null)}`;
      if (signatur !== this._testSignatur) {
        this._testSignatur = signatur;
        this._zeichne();
      }
      const d = this._diagnoseSensor();
      const diagSignatur = d ? `${d.state}|${JSON.stringify(d.attributes?.diagnose)}|${d.attributes?.ziel_position}|${d.attributes?.manuell_bis}|${d.attributes?.gesperrt_bis}|${this._hass.states?.[this._entwurf?.cover?.entity_id]?.attributes?.current_position}` : "";
      if (diagSignatur !== this._diagSignatur) {
        this._diagSignatur = diagSignatur;
        const feld = this._root?.querySelector("[data-diag]");
        if (feld) feld.innerHTML = this._diagnoseInhalt(); // nur dieser Bereich, Eingaben bleiben erhalten
        this._behangWorte();
      }
      for (const el of this._root?.querySelectorAll?.("[data-letzte]") || []) el.innerHTML = this._letzteMeldung();
      this._behangWorte();
    }
  }

  set panel(_p) {}
  set narrow(_n) {}
  set route(_r) {}

  connectedCallback() {
    if (!this._root) {
      this._root = this.attachShadow ? this.attachShadow({ mode: "open" }) : this;
    }
    this._zeichne();
  }

  // --- Daten --------------------------------------------------------------------------------------

  async _ws(typ, felder = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${typ}`, ...felder });
  }

  disconnectedCallback() {
    clearTimeout(this._ladeTimer);
    clearInterval(this._uhr);
    this._uhr = null;
  }

  async _laden() {
    clearTimeout(this._ladeTimer);
    try {
      this._info = await this._ws("info");
      try { this._stand = await this._ws("stand"); } catch { this._stand = null; } // nur Anzeige: nie am Laden scheitern
      const antwort = await this._ws("liste");
      this._liste = antwort.rollladen;
      await this._gruppenLaden();
      // beim Nachladen nach einem Fehler niemanden aus dem Assistenten oder Editor werfen
      if (!this._ladeFehlgeschlagen || this._ansicht === "liste") this._ansicht = "liste";
      this._fehler = [];
      this._ladeFehlgeschlagen = false;
      this._ladeVersuche = 0;
    } catch (err) {
      this._fehler = [`${tr("Laden fehlgeschlagen")}: ${fehlertext(err)}`];
      if (!this._ladeFehlgeschlagen) this._ansicht = "liste";
      this._ladeFehlgeschlagen = true;
      // meist ist nur die Verbindung gerade weg (Browser-Tab geruht, Home Assistant startet): von selbst wiederholen
      const warte = (this._ladeWarten || NEU_LADEN_MS)[this._ladeVersuche || 0];
      this._ladeVersuche = (this._ladeVersuche || 0) + 1;
      if (warte !== undefined) this._ladeTimer = setTimeout(() => this._laden(), warte);
    }
    this._geladen = true;
    this._zeichne();
  }

  _entitaeten(domains) {
    if (!this._hass) return [];
    return Object.keys(this._hass.states)
      .filter((id) => !domains || domains.includes(id.split(".")[0]))
      .sort();
  }

  _anzeigeName(entityId) {
    return this._hass?.states?.[entityId]?.attributes?.friendly_name || "";
  }

  /**
   * Entität eines Rollladens: die ID aus der Registry, die der Server in der Liste mitschickt (stimmt auch nach einer
   * Umbenennung); sonst aus dem Namen geraten (z. B. frisch angelegter Rollladen, dessen Entitäten es noch nicht gibt).
   */
  _rollladenEntitaet(rollladenId, name, domain, rolle) {
    const eintrag = (this._liste || []).find((x) => x.id === rollladenId);
    const id = eintrag?.entitaeten?.[rolle] || (name ? `${domain}.${haSlug(name)}_${rolle}` : null);
    const z = id ? this._hass?.states?.[id] : null;
    // neu angelegte Schalter heißen „…_probebetrieb“ (früher „…_testbetrieb“)
    if (!z && !eintrag?.entitaeten?.[rolle] && name && rolle === "testbetrieb") return this._hass?.states?.[`${domain}.${haSlug(name)}_probebetrieb`] || null;
    return z;
  }

  /** Echter Zustand des Schalters „Probebetrieb“ (nicht der Startwert aus den Einstellungen); ohne Schalter der Startwert. */
  _testbetriebAn(rollladen) {
    const z = this._rollladenEntitaet(rollladen.id, rollladen.daten.name, "switch", "testbetrieb");
    if (z && (z.state === "on" || z.state === "off")) return z.state === "on";
    return Boolean(rollladen.daten.testbetrieb);
  }

  _statusZustand(rollladen) {
    const s = this._rollladenEntitaet(rollladen.id, rollladen.daten.name, "sensor", "status");
    return s ? s.state : "";
  }

  // --- Aktionen auf Listenebene -----------------------------------------------------------------------

  // --- Gruppen --------------------------------------------------------------------------------------------

  async _gruppenLaden() {
    try {
      const antwort = await this._ws("zentrale");
      this._gruppen = gruppenLesen(antwort.einstellungen?.gruppen);
    } catch (err) {
      this._gruppen = [];
    }
  }

  _gruppeOeffnen(id) {
    const g = (this._gruppen || []).find((x) => x.id === id);
    // dieselbe Ergänzung wie beim Rollladen (Zeit, Schlummer, Grenze/Sperre)
    const regeln = this._entwurfAus({ modi: g?.regeln || [] }).modi;
    // die Regeln liegen unter „modi“, damit die Grenze/Sperre-Formulare unverändert funktionieren
    this._entwurf = { name: g?.name || "", rollladen: [...(g?.rollladen || [])], staffelung_s: g?.staffelung_s || 0, modi: regeln, fensterzustaende: [], kontakte: [], cover: {} };
    this._entwurfId = null;
    this._gruppeId = g?.id || null;
    this._grTab = "gruppe";
    this._grRollladen = {}; // Rollladen-id -> geänderte Daten (Gilt für, Reihenfolge), gespeichert mit der Gruppe
    this._grStand = {}; // Rollladen-id -> Daten beim ersten Ändern (JSON), um fremde Änderungen zu erkennen
    this._grWahl = null;
    this._fehler = [];
    this._meldung = "";
    this._ungespeichert = false;
    this._ansicht = "gruppe";
    this._zeichne();
  }

  async _gruppeSpeichern() {
    if (this._gruppeSpeichertGerade) return; // zweiter Klick, während noch gespeichert wird
    this._gruppeSpeichertGerade = true;
    try {
      await this._gruppeSpeichernJetzt();
    } finally {
      this._gruppeSpeichertGerade = false;
    }
  }

  async _gruppeSpeichernJetzt() {
    this._fehler = [];
    const e = JSON.parse(JSON.stringify(this._entwurf));
    const regeln = this._bereinigt({ ...leererRollladen(), modi: e.modi }).modi; // ohne Fensterzustände: nur „Standard“ bleibt
    const gruppe = { name: String(e.name || "").trim(), rollladen: e.rollladen, staffelung_s: Number(e.staffelung_s) || 0, regeln };
    if (this._gruppeId) gruppe.id = this._gruppeId;
    // Rollläden, die nicht mehr Mitglied sind: Regeln anderer Gruppen hinter dieser Gruppe bleiben an ihrem Platz
    const vorher = (this._gruppen || []).find((g) => g.id === this._gruppeId)?.rollladen || [];
    for (const id of vorher.filter((x) => !e.rollladen.includes(x) && (this._liste || []).some((r) => r.id === x))) {
      const d = ohneGruppe(this._grDaten(id), this._gruppen || [], id, this._gruppeId);
      if (d) this._grSetze(id, d);
    }
    const geaendert = Object.keys(this._grRollladen || {});
    if (!geaendert.length) {
      await this._gruppeSenden("gruppe_speichern", { gruppe }, tr("Gruppe gespeichert."));
      return;
    }
    // „Gilt für“ und Reihenfolge stehen am Rollladen: nur speichern, wenn ihn inzwischen niemand anders geändert hat
    try {
      const aktuell = (await this._ws("liste")).rollladen;
      const fremd = geaendert.filter((id) => {
        const r = aktuell.find((x) => x.id === id);
        return !r || JSON.stringify(r.daten) !== this._grStand[id];
      });
      if (fremd.length) {
        const namen = fremd.map((id) => tr("„{name}“", { name: this._grName(id) })).join(", ");
        this._fehler = [tr("{namen} wurde inzwischen anderswo geändert. Nichts gespeichert – bitte die Gruppe schließen, neu öffnen und „Gilt für“ bzw. die Reihenfolge noch einmal einstellen.", { namen })];
        this._zeichne();
        return;
      }
      const antwort = await this._ws("gruppe_speichern", { gruppe });
      if (!antwort.ok) {
        this._fehler = antwort.fehler;
        this._zeichne();
        return;
      }
      const fehler = [];
      const offen = [];
      for (const id of geaendert) {
        const a = await this._ws("speichern", { daten: this._grRollladen[id], rollladen_id: id });
        if (!a.ok) {
          fehler.push(...a.fehler.map((f) => `${this._grName(id)}: ${f}`));
          offen.push(id);
        }
      }
      this._liste = (await this._ws("liste")).rollladen;
      await this._gruppenLaden();
      if (offen.length) {
        // Gruppe ist gespeichert; was bei einzelnen Rollläden scheiterte, bleibt im Editor stehen
        if (!this._gruppeId) this._gruppeId = antwort.id;
        this._grRollladen = Object.fromEntries(offen.map((id) => [id, this._grRollladen[id]]));
        this._grStand = Object.fromEntries(offen.map((id) => [id, JSON.stringify(this._liste.find((r) => r.id === id)?.daten || {})]));
        this._fehler = [tr("Die Gruppe ist gespeichert, aber nicht alle Rollläden:"), ...fehler];
        this._zeichne();
        return;
      }
      this._ungespeichert = false;
      this._ansicht = "liste";
      this._meldung = tr("Gruppe und Rollläden gespeichert.");
    } catch (err) {
      this._fehler = [`${tr("Speichern fehlgeschlagen")}: ${fehlertext(err)}`];
    }
    this._zeichne();
  }

  /** Kurzfassung einer Gruppenregel (Grenze/Sperre, Zeit oder Schlummer). */
  _regelKurz(r) {
    const e = r.einstellungen || {};
    if (r.typ === "zeit") {
      return ["winter", "sommer"].filter((k) => e.plaene?.[k]?.aktiv)
        .map((k) => `${tr(k === "winter" ? "Winter" : "Sommer")}: ${planText(this._info, k, planVon(e, k))}`).join(" · ") || tr("kein Plan aktiv");
    }
    if (r.typ === "schlummer") return schlummerText(this._info, e);
    return begrenzerText(e);
  }

  _regelIcon(r) {
    return r.typ === "begrenzer" ? "🚧" : MODUS_INFO[r.typ]?.icon || "•";
  }

  _grName(id) {
    return (this._liste || []).find((r) => r.id === id)?.daten.name || id;
  }

  /** Daten eines Mitglieds, wie sie mit der Gruppe gespeichert würden. */
  _grDaten(id) {
    return this._grRollladen?.[id] || (this._liste || []).find((r) => r.id === id)?.daten || { modi: [] };
  }

  _grSetze(id, daten) {
    if (!this._grStand[id]) this._grStand[id] = JSON.stringify((this._liste || []).find((r) => r.id === id)?.daten || {});
    this._grRollladen[id] = daten;
    this._ungespeichert = true;
  }

  /** Alle Gruppen mit dem Entwurf statt der gespeicherten Fassung dieser Gruppe. */
  _grGruppen() {
    const e = this._entwurf;
    const entwurf = { id: this._gruppeId, name: e.name, rollladen: e.rollladen, regeln: e.modi };
    const alle = this._gruppen || [];
    return alle.some((g) => g.id === this._gruppeId) ? alle.map((g) => (g.id === this._gruppeId ? entwurf : g)) : [...alle, entwurf];
  }

  _grMitglieder() {
    return this._entwurf.rollladen.filter((id) => (this._liste || []).some((r) => r.id === id));
  }

  _grReihe(id) {
    return gemischteReihenfolge(this._grDaten(id), this._grGruppen(), id);
  }

  _grSchieben(id, pos, nach) {
    const liste = this._grReihe(id);
    if (pos < 0 || pos >= liste.length || nach < 0 || nach >= liste.length || nach === pos) return;
    const neu = reihenfolgeAnwenden(this._grDaten(id), verschiebe(liste, pos, nach));
    this._grSetze(id, neu);
    if (this._grWahl?.id === id) this._grWahl = { id, pos: nach };
    this._zeichne();
  }

  async _gruppeLoeschen() {
    const name = (this._gruppen || []).find((g) => g.id === this._gruppeId)?.name || "";
    if (typeof window !== "undefined" && window.confirm && !this._bestaetige(name ? tr("Gruppe „{name}“ löschen? Die Rollläden selbst bleiben, die Regeln der Gruppe entfallen.", { name }) : tr("Gruppe löschen? Die Rollläden selbst bleiben, die Regeln der Gruppe entfallen."))) return;
    // Regeln anderer Gruppen, die bei einem Rollladen hinter einer Regel dieser Gruppe stehen, rücken an deren Stelle
    const gid = this._gruppeId;
    const umhaengen = (this._liste || []).map((r) => [r, ohneGruppe(r.daten, this._gruppen || [], r.id, gid)]).filter(([, d]) => d);
    if (!(await this._gruppeSenden("gruppe_loeschen", { gruppe_id: gid }, tr("Gruppe gelöscht."))) || !umhaengen.length) return;
    const fehler = [];
    try {
      for (const [r, daten] of umhaengen) {
        const a = await this._ws("speichern", { daten, rollladen_id: r.id });
        if (!a.ok) fehler.push(...a.fehler.map((f) => `${r.daten.name}: ${f}`));
      }
      this._liste = (await this._ws("liste")).rollladen;
    } catch (err) {
      fehler.push(fehlertext(err));
    }
    if (fehler.length) this._fehler = [tr("Gruppe gelöscht, aber die Reihenfolge nicht bei allen Rollläden angepasst:"), ...fehler];
    this._zeichne();
  }

  async _gruppeSenden(typ, felder, meldung) {
    try {
      const antwort = await this._ws(typ, felder);
      if (!antwort.ok) {
        this._fehler = antwort.fehler;
      } else {
        await this._gruppenLaden();
        this._ansicht = "liste";
        this._ungespeichert = false;
        this._meldung = meldung;
        this._zeichne();
        return true;
      }
    } catch (err) {
      this._fehler = [`${tr("Speichern fehlgeschlagen")}: ${fehlertext(err)}`];
    }
    this._zeichne();
    return false;
  }

  /** Gruppentaste auf der Übersicht: drückt die Taste am Gerät der Gruppe. */
  /** Gelöschte Rollläden stehen noch in der Gruppe, zählen aber nicht. */
  _anzahlMitglieder(g) {
    return g.rollladen.filter((id) => this._liste.some((r) => r.id === id)).length;
  }

  _htmlGruppenListe() {
    if (!this._liste.length) return "";
    const namen = Object.fromEntries(this._liste.map((r) => [r.id, r.daten.name]));
    const abc = (a, b) => String(a).localeCompare(String(b), "de", { numeric: true });
    const karten = [...(this._gruppen || [])].sort((a, b) => abc(a.name || "", b.name || "")).map((g) => {
      const n = this._anzahlMitglieder(g);
      const info = g.staffelung_s ? tr("Versetzt fahren {s} s", { s: SPRACHE === "de" ? String(g.staffelung_s).replace(".", ",") : g.staffelung_s }) : tr("nicht versetzt");
      // gemeinsame Modi als violette Badges (wie die Gruppenmodi auf den Rollladen-Karten); abgeschaltete grau
      const modi = (g.regeln || []).map((r) => `<span class="chip chip-gruppe${r.aktiv === false ? " chip-aus" : ""}" title="${esc(r.aktiv === false ? tr("Modus der Gruppe (abgeschaltet)") : tr("Modus der Gruppe"))}">${this._regelIcon(r)} ${esc(r.name || tr("Modus"))}</span>`).join("");
      const mitglieder = g.rollladen.filter((id) => namen[id]).sort((a, b) => abc(namen[a], namen[b])).map((id) => `<span class="chip">${esc(namen[id])}</span>`).join("");
      return `<article class="rollladen-karte gruppen-karte"${this._behangMarke(g.rollladen)}>
          <div class="rk-kopf"><h3>${this._behangMarke(g.rollladen).includes("markise") ? "⛱" : "👥"} ${esc(g.name)}</h3><span class="etikett">${n} ${tr(n === 1 ? "Rollladen" : "Rollläden")}</span></div>
          <div class="klein">${esc(info)}</div>
          ${modi ? `<div class="chips gruppen-modi" aria-label="${tr("Modi der Gruppe")}">${modi}</div>` : ""}
          <div class="chips">${mitglieder || `<span class="klein">${tr("Noch keine Rollläden")}</span>`}</div>
          <div class="rk-knoepfe">
            <button class="primaer" data-aktion="gruppe-bearbeiten" data-id="${esc(g.id)}">${tr("Bearbeiten")}</button>
            <button class="gefahr" data-aktion="gruppe-loeschen-liste" data-id="${esc(g.id)}">${tr("Löschen")}</button>
          </div></article>`;
    }).join("");
    return this._block("👥", tr("Gruppen"), (this._gruppen || []).length,
      tr("Mehrere Rollläden gemeinsam bedienen und mit gemeinsamen Regeln versehen, z. B. alle Dachfenster. Bedient werden sie über die Gruppenkarte im Dashboard."),
      `<button class="primaer" data-aktion="gruppe-bearbeiten">+ ${tr("Gruppe")}</button>`,
      karten ? `<div class="karten-raster">${karten}</div>` : `<p class="hinweis">${tr("Noch keine Gruppe.")}</p>`);
  }

  /** Block der Übersicht: Überschrift mit Anzahl, Knopf oben rechts, darunter der Inhalt. */
  _block(icon, titel, anzahl, intro, knopf, inhalt) {
    return `<section class="karte block"><header class="block-kopf"><h3><span class="icon">${icon}</span>${esc(titel)}${anzahl !== null ? ` <span class="klein">(${anzahl})</span>` : ""}</h3>${knopf}</header>
      ${intro ? `<p class="intro block-intro">${esc(intro)}</p>` : ""}<div class="karte-inhalt">${inhalt}</div></section>`;
  }

  _htmlGruppe(fehler) {
    const e = this._entwurf;
    const anzahl = e.rollladen.filter((id) => this._liste.some((r) => r.id === id)).length;
    // Gruppen mischen nicht: sobald ein Mitglied gewählt ist, steht nur noch sein Behang zur Wahl
    const erstes = this._liste.find((r) => e.rollladen.includes(r.id));
    const passt = (r) => !erstes || e.rollladen.includes(r.id) || behangVon(r.daten) === behangVon(erstes.daten);
    const mitglieder = `<div class="chips chip-wahl-liste">${this._liste
      .filter(passt)
      .map((r) => {
        const an = e.rollladen.includes(r.id);
        return `<label class="chip chip-wahl${an ? " an" : ""}"><input type="checkbox" data-aktion="gruppe-mitglied" data-id="${esc(r.id)}" ${an ? "checked" : ""}><span class="label">${an ? "✓ " : ""}${esc(r.daten.name)}</span></label>`;
      })
      .join("")}</div>`;
    this._regelOffen = this._regelOffen || new Set();
    const regeln = e.modi
      .map((m, i) => {
        const text = esc(grossAnfang(this._regelKurz(m)));
        const offen = this._regelOffen.has(m.id);
        const gilt = this._giltFuerText(m);
        // aufgeklappt nur Titel und „gilt für“ – die Zusammenfassung steht dann im Modus selbst
        const kopf = `<div class="zeile-kopf"><span class="mz-text"><b>${this._regelIcon(m)} ${esc(m.name || tr("Regel"))}</b> ${offen ? (gilt ? `<span class="klein">· ${esc(gilt)}</span>` : "") : `<span class="klein zwei-zeilen">· ${text}${gilt ? ` · ${esc(gilt)}` : ""}</span>`}</span>
          <span class="knoepfe"><button class="klein-knopf" data-aktion="regel-auf" data-id="${esc(m.id)}" aria-expanded="${offen}">${tr(offen ? tr("Zuklappen") : tr("Bearbeiten"))}</button>
          <button class="gefahr klein-knopf" data-aktion="regel-weg" data-i="${i}" title="${tr("Regel entfernen")}">✕</button></span></div>`;
        if (!offen) return `<div class="zeile-karte regel-zu">${kopf}</div>`;
        if (m.typ !== "begrenzer") return `<div class="zeile-karte regel regel-modus">${kopf}${this._htmlGiltFuer(m)}${this._htmlModus(i, m)}</div>`;
        const teile = this._htmlBegrenzer(i, m);
        return `<div class="zeile-karte regel">${kopf}<div class="raster">${this._feld(tr("Name der Regel"), `modi.${i}.name`, m.name)}</div>
          ${this._htmlGiltFuer(m)}${teile.panels.positionen}${teile.panels.bedingung}</div>`;
      })
      .join("");
    const tab = this._grTab || "gruppe";
    const reiter = [["gruppe", tr("👥 Gruppe")], ["regeln", tr("🧩 Modi ({n})", { n: e.modi.length })], ["reihenfolge", tr("☰ Reihenfolge")]]
      .map(([k, t]) => `<button class="tab ${tab === k ? "aktiv" : ""}" data-aktion="gr-tab" data-tab="${k}" title="${esc(t)}">${reiterInhalt(t)}</button>`).join("");
    let inhalt;
    if (tab === "regeln") {
      const neu = [["begrenzer", tr("+ Grenze/Sperre")], ["zeit", tr("+ Zeit")], ["schlummer", tr("+ Schlummer")]]
        .map(([typ, t]) => `<button class="primaer" data-aktion="regel-neu" data-typ="${typ}">${t}</button>`).join("");
      inhalt = this._karte(tr("Gemeinsame Modi"), tr("Grenze/Sperre, Zeit- und Schlummermodus für die Rollläden dieser Gruppe; jeder Rollladen bekommt einen eigenen Schalter dafür. Wo er gilt, steht unter „Gilt für“, seinen Platz stellst du unter „☰ Reihenfolge“ ein. Eine Gruppenregel ersetzt nicht die Modi des Rollladens: Sie steht im Reiter „Modi“ jedes Mitglieds als violette Zeile zwischen dessen eigenen Modi, und es gilt immer der oberste Modus, der etwas will. Hat ein Rollladen zusätzlich einen eigenen Modus derselben Art, laufen beide; die Reihenfolge entscheidet."),
        regeln ? `<div class="regel-liste">${regeln}</div>` : `<p class="hinweis">${tr("Noch kein gemeinsamer Modus.")}</p>`, { icon: "🧩", knopf: `<span class="knoepfe">${neu}</span>` });
    } else if (tab === "reihenfolge") {
      inhalt = this._htmlGruppeModiReihenfolge();
    } else {
      inhalt = `${this._karte(tr("Gruppe"), tr("Ein Rollladen darf in mehreren Gruppen sein."),
          `<div class="raster">${this._feld(tr("Name"), "name", e.name, { hinweis: tr("Auch der Name des Geräts in Home Assistant.") })}
           ${this._feld(tr("Versetzt fahren: Abstand zwischen den Fahrten"), "staffelung_s", e.staffelung_s, { typ: "zahl", min: 0, max: 60, einheit: tr("Sek."), hinweis: tr("Gilt für Automatik und Gruppentasten, nicht für Alarm, Wetterschutz und einzelne Handbedienung. 0 = nur der „Abstand zwischen Rollläden“.") })}</div>
           <h4 class="zwischen">🏠 ${tr("Rollläden in dieser Gruppe")} <span class="klein">(${anzahl})</span></h4>
           <p class="hinweis">${tr("Antippen nimmt einen Rollladen auf oder heraus.")}</p>${mitglieder}${this._htmlReihenfolge(e)}`, { icon: "👥" })}
        ${this._gruppeId ? this._karte(tr("Gruppe löschen"), tr("Die Rollläden selbst bleiben, die Regeln der Gruppe entfallen."), "", { icon: "⚠️", klasse: "gefahrbereich", knopf: `<button class="gefahr" data-aktion="gruppe-loeschen">${tr("Löschen")}</button>` }) : ""}`;
    }
    return `${this._datalisten()}
      <div class="editor-kopf">
        <div class="ek-titel"><button class="zurueck" data-aktion="abbrechen" title="${tr("Zurück")}">←</button>
          <div><div class="klein">${this._gruppeId ? tr("Gruppe bearbeiten") : tr("Neue Gruppe")}</div><h2>${esc(e.name || tr("Gruppe"))}</h2></div>
          ${this._ungespeichert ? `<span class="etikett warn">${tr("ungespeichert")}</span>` : ""}</div>
        <div class="ek-knoepfe"><button data-aktion="abbrechen">${tr("Abbrechen")}</button><button class="primaer" data-aktion="gruppe-speichern">${tr("Speichern")}</button></div>
      </div>
      ${fehler}
      <nav class="tabs">${reiter}</nav>
      <div class="stapel">${inhalt}</div>`;
  }

  /** „Gilt für“ einer Regel: je Mitglied ein Chip (gespeichert am Rollladen unter ``gruppen_regeln``). */
  _htmlGiltFuer(m) {
    if (!this._gruppeId) return `<p class="hinweis">${tr("Nach dem ersten Speichern lässt sich hier wählen, für welche Rollläden die Regel gilt.")}</p>`;
    const ids = this._grMitglieder();
    if (!ids.length) return `<p class="hinweis">${tr("Noch keine Rollläden in der Gruppe.")}</p>`;
    const mid = `g_${this._gruppeId}_${m.id}`;
    const doppelt = [];
    const chips = ids.map((id) => {
      const daten = this._grDaten(id);
      const an = !daten.gruppen_regeln?.[mid]?.aus;
      const eigen = m.typ !== "begrenzer" && (daten.modi || []).some((x) => x.typ === m.typ);
      if (eigen && an) doppelt.push(this._grName(id));
      const angepasst = anpassungText(m, daten.gruppen_regeln?.[mid] || {});
      return `<label class="chip chip-wahl${an ? " an" : ""}" ${angepasst ? `title="${tr("angepasst")}: ${esc(angepasst)}"` : ""}><input type="checkbox" data-aktion="gr-gilt" data-id="${esc(id)}" data-regel="${esc(m.id)}" ${an ? "checked" : ""}><span class="label">${an ? "✓ " : ""}${esc(this._grName(id))}${eigen ? " ⚠" : ""}${angepasst ? " ✎" : ""}</span></label>`;
    }).join("");
    const zeilen = [
      doppelt.length ? `⚠ ${esc(tr(doppelt.length === 1 ? "{namen} hat schon einen eigenen Modus „{modus}“; beide gelten, die Reihenfolge entscheidet." : "{namen} haben schon einen eigenen Modus „{modus}“; beide gelten, die Reihenfolge entscheidet.", { namen: doppelt.join(", "), modus: tr(MODUS_INFO[m.typ]?.label || m.typ) }))}` : "",
      m.typ !== "begrenzer" ? tr("✎ = beim Rollladen angepasst (Position oder Zeitpunkte).") : "",
    ].filter(Boolean);
    return `<div class="gilt-fuer"><h4 class="zwischen">🏠 ${tr("Gilt für")}</h4><div class="chips chip-wahl-liste">${chips}</div>${zeilen.length ? `<p class="hinweis">${zeilen.join("<br>")}</p>` : ""}</div>`;
  }

  _giltFuerText(m) {
    if (!this._gruppeId) return "";
    const ids = this._grMitglieder();
    const mid = `g_${this._gruppeId}_${m.id}`;
    const an = ids.filter((id) => !this._grDaten(id).gruppen_regeln?.[mid]?.aus).length;
    return an === ids.length ? tr("gilt für alle") : tr("gilt für {an} von {gesamt}", { an, gesamt: ids.length });
  }

  /** Reiter „Reihenfolge“: je Mitglied alle Modi als verschiebbare Kärtchen (links gewinnt). */
  _htmlGruppeModiReihenfolge() {
    if (!this._gruppeId) return this._karte(tr("Reihenfolge der Modi"), tr("Erst die Gruppe speichern, dann lässt sich hier die Reihenfolge je Rollladen einstellen."), "", { icon: "☰" });
    const ids = this._grMitglieder();
    if (!ids.length) return this._karte(tr("Reihenfolge der Modi"), tr("Noch keine Rollläden in der Gruppe."), "", { icon: "☰" });
    const abc = (a, b) => this._grName(a).localeCompare(this._grName(b), "de", { numeric: true });
    const karten = [...ids].sort(abc).map((id) => {
      const daten = this._grDaten(id);
      const reihe = this._grReihe(id);
      const wahl = this._grWahl?.id === id ? this._grWahl.pos : -1;
      let steuer = "";
      if (wahl >= 0 && reihe[wahl]) {
        const x = reihe[wahl];
        const umschalten = x.art === "regel"
          ? `<button class="klein-knopf" data-aktion="gr-hier" data-id="${esc(id)}" data-mid="${esc(x.mid)}">${x.aus ? tr("für diesen Rollladen an") : tr("für diesen Rollladen aus")}</button>` : "";
        steuer = `<div class="rb-steuer"><button class="klein-knopf" data-aktion="gr-schieb" data-id="${esc(id)}" data-pos="${wahl}" data-wert="-1" ${wahl === 0 ? "disabled" : ""} aria-label="${tr("nach links")}">◀</button>
          <button class="klein-knopf" data-aktion="gr-schieb" data-id="${esc(id)}" data-pos="${wahl}" data-wert="1" ${wahl === reihe.length - 1 ? "disabled" : ""} aria-label="${tr("nach rechts")}">▶</button>${umschalten}</div>`;
      }
      const badges = reihe.map((x, p) => {
        let klasse; let titel; let info;
        if (x.art === "regel") {
          const eigene = x.gruppe.id === this._gruppeId;
          klasse = `rb-regel${eigene ? "" : " fremd"}${x.aus ? " aus" : ""}`;
          titel = `${this._regelIcon(x.regel)} ${x.regel.name || tr("Regel")}`;
          const angepasst = anpassungText(x.regel, daten.gruppen_regeln?.[x.mid] || {});
          if (angepasst) {
            klasse += " angepasst";
            titel += " ✎";
          }
          info = `${eigene ? "" : `👥 ${x.gruppe.name} · `}${angepasst ? `${tr("angepasst")}: ${angepasst} · ` : ""}${this._regelKurz(x.regel)}${x.aus ? ` · ${tr("hier aus")}` : ""}`;
        } else {
          const m = x.modus;
          const mi = MODUS_INFO[m.typ] || { icon: "•", label: m.typ };
          klasse = `rb-modus${m.aktiv === false ? " aus" : ""}`;
          titel = `${mi.icon} ${m.name}`;
          info = tr(mi.label);
        }
        return `<button class="rb ${klasse}${p === wahl ? " gewaehlt" : ""}" draggable="true" data-aktion="gr-wahl" data-rb="${esc(id)}" data-pos="${p}" title="${esc(info)}">
          <span class="rb-nr">${p + 1}</span><span class="rb-text"><b>${esc(titel)}</b><span class="klein">${esc(info)}</span></span></button>${p === wahl ? steuer : ""}`;
      }).join("");
      const ende = `<span class="rb rb-standard"><span class="rb-nr">⇣</span><span class="rb-text"><b>🏠 ${tr("Standard")}</b><span class="klein">${esc(proz(daten.standardposition))} %</span></span></span>`;
      const geaendert = this._grRollladen[id] ? ` <span class="etikett warn">${tr("geändert")}</span>` : "";
      return `<div class="zeile-karte rb-karte"${this._behangMarke([id])}><div class="zeile-kopf"><span class="mz-text"><b>${esc(this._grName(id))}</b>${geaendert}</span>
          <span class="knoepfe"><button class="klein-knopf" data-aktion="gr-rollladen" data-id="${esc(id)}">${tr("Rollladen öffnen")}</button></span></div>
        <div class="rb-leiste" data-rb-leiste="${esc(id)}">${badges}${ende}</div></div>`;
    }).join("");
    return this._karte(tr("Reihenfolge der Modi je Rollladen"),
      tr("Links gewinnt: Wollen mehrere Modi gleichzeitig etwas, gilt der weiter links. Ziehen zum Verschieben oder antippen und mit ◀ ▶ bewegen. Violett: Regeln aus Gruppen, blau: eigene Modi des Rollladens, grau: aus. Wird mit der Gruppe gespeichert."),
      `${karten}<p class="hinweis">${tr("Details eines Modus stehen beim Rollladen (Reiter „Modi“).")}</p>`, { icon: "☰" });
  }

  /** Reihenfolge der Mitglieder: ziehen (Griff ⠿) oder mit ▲▼ verschieben. */
  _htmlReihenfolge(e) {
    const namen = Object.fromEntries((this._liste || []).map((r) => [r.id, r.daten.name]));
    const ids = e.rollladen.filter((id) => namen[id] !== undefined);
    if (ids.length < 2) return "";
    const zeilen = ids.map((id, i) => `<li class="rf-zeile" data-rf="${i}">
        <span class="rf-griff" data-rf-griff="${i}" title="${tr("Ziehen zum Verschieben")}" aria-hidden="true">⠿</span>
        <span class="rf-nr">${i + 1}.</span><span class="rf-name">${esc(namen[id])}</span>
        <button class="klein-knopf" data-aktion="rf-hoch" data-i="${i}" title="${tr("Nach oben")}" aria-label="${esc(namen[id])} ${tr("nach oben")}" ${i === 0 ? "disabled" : ""}>▲</button>
        <button class="klein-knopf" data-aktion="rf-runter" data-i="${i}" title="${tr("Nach unten")}" aria-label="${esc(namen[id])} ${tr("nach unten")}" ${i === ids.length - 1 ? "disabled" : ""}>▼</button></li>`).join("");
    return `<p class="label">${tr("Reihenfolge beim Fahren")}</p>
      <ol class="reihenfolge" data-reihenfolge>${zeilen}</ol>
      <p class="hinweis">${tr("Am Griff ⠿ ziehen oder mit ▲▼ verschieben. Gruppentasten fahren in dieser Reihenfolge; die Automatik auch, wenn versetztes Fahren eingestellt ist.")}</p>`;
  }

  /** Mitglied von Platz ``von`` nach ``nach`` verschieben (nur die sichtbaren Mitglieder zählen). */
  _rfVerschiebe(von, nach) {
    const namen = new Set((this._liste || []).map((r) => r.id));
    const sichtbar = this._entwurf.rollladen.filter((id) => namen.has(id));
    const rest = this._entwurf.rollladen.filter((id) => !namen.has(id));
    const neu = verschiebe(sichtbar, von, nach);
    if (neu.join("|") === sichtbar.join("|")) return;
    this._entwurf.rollladen = [...neu, ...rest];
    this._ungespeichert = true;
    this._zeichne();
  }

  /** Ziehen am Griff (Maus und Finger): Zielplatz aus der Zeigerhöhe, beim Loslassen verschieben. */
  _rfZiehen(ev, von, art = "") {
    const liste = this._root.querySelector("[data-reihenfolge]");
    if (!liste) return;
    ev.preventDefault();
    const zeilen = [...liste.querySelectorAll("[data-rf]")];
    zeilen[von]?.classList.add("zieht");
    let nach = von;
    const markiere = () => zeilen.forEach((z, i) => z.classList.toggle("rf-ziel", i === nach && i !== von));
    const bewegt = (e) => {
      nach = zielPlatz(zeilen.map((z) => z.getBoundingClientRect()), e.clientY, von);
      markiere();
    };
    const ende = () => {
      window.removeEventListener("pointermove", bewegt);
      window.removeEventListener("pointerup", ende);
      window.removeEventListener("pointercancel", abbruch);
      if (nach !== von) {
        if (art === "modi") {
          this._entwurf.modi = verschiebe(this._entwurf.modi, von, nach);
          this._ungespeichert = true;
          this._zeichne();
        } else this._rfVerschiebe(von, nach);
      } else zeilen.forEach((z) => z.classList.remove("zieht", "rf-ziel"));
    };
    const abbruch = () => {
      nach = von;
      ende();
    };
    window.addEventListener("pointermove", bewegt);
    window.addEventListener("pointerup", ende);
    window.addEventListener("pointercancel", abbruch);
  }

  /** Modi und Gruppenregeln dieses Rollladens in einer Liste (Priorität von oben nach unten). */
  _reihe() {
    return gemischteReihenfolge(this._entwurf, this._gruppen, this._entwurfId);
  }

  /** Eintrag ``pos`` der gemischten Liste um ``schritt`` verschieben; der offene Modus-Reiter wandert mit. */
  _reiheSchieben(pos, schritt) {
    const e = this._entwurf;
    const offen = typeof this._modusTab === "number" ? e.modi[this._modusTab] : null;
    const liste = this._reihe();
    if (pos < 0 || pos >= liste.length || pos + schritt < 0 || pos + schritt >= liste.length) return;
    const neu = reihenfolgeAnwenden(e, verschiebe(liste, pos, pos + schritt));
    e.modi = neu.modi;
    e.gruppen_regeln = neu.gruppen_regeln;
    if (offen) this._modusTab = e.modi.indexOf(offen);
  }

  _anpassFeld(mid, feld, titel, a, einheit, hinweis) {
    const wert = a[feld] ?? "";
    const grenzen = feld === "versatz_min" ? 'min="-720" max="720" step="1"' : 'min="0" max="100" step="1"';
    return `<label class="feld"><span class="label">${esc(titel)}</span>
      <span class="mit-einheit"><input type="number" ${grenzen} data-ga="${feld}" data-mid="${esc(mid)}" value="${esc(String(wert))}" placeholder="${tr("wie in der Gruppe")}"><span class="einheit">${esc(einheit)}</span></span>
      <span class="hinweis">${esc(hinweis)}</span></label>`;
  }

  /** Anpassung eines Gruppenmodus (Zeit/Schlummer) für diesen Rollladen; leer oder ungültig = wie in der Gruppe. */
  _anpassungGeaendert(el) {
    const mid = el.getAttribute("data-mid");
    const feld = el.getAttribute("data-ga");
    if (!ANPASSUNGEN.includes(feld)) return;
    const alle = { ...(this._entwurf.gruppen_regeln || {}) };
    const a = { ...(alle[mid] || {}) };
    const roh = String(el.value ?? "").trim().replace(",", ".");
    const zahl = Number(roh);
    const ok = roh !== "" && Number.isFinite(zahl) && (feld === "versatz_min" ? Math.abs(zahl) <= 720 : zahl >= 0 && zahl <= 100);
    if (ok && !(feld === "versatz_min" && zahl === 0)) a[feld] = Math.round(zahl);
    else delete a[feld];
    if (Object.keys(a).length) alle[mid] = a;
    else delete alle[mid];
    this._entwurf.gruppen_regeln = alle;
    this._ungespeichert = true;
    this._zeichne();
  }

  /** Gruppenmodus als eigenen Modus übernehmen: Kopie (mit Anpassungen) direkt dahinter, der Gruppenmodus gilt hier nicht mehr. */
  _regelUebernehmen(mid) {
    const e = this._entwurf;
    const liste = this._reihe();
    const pos = liste.findIndex((x) => x.art === "regel" && x.mid === mid);
    if (pos < 0) return;
    const x = liste[pos];
    const kopie = JSON.parse(JSON.stringify(regelAngepasst(x.regel, (e.gruppen_regeln || {})[mid] || {})));
    // eigener Name: in Karten und Listen von der Regel der Gruppe unterscheidbar
    const name = `${kopie.name || tr(MODUS_INFO[kopie.typ]?.label || tr("Modus"))} ${tr("(eigen)")}`;
    const modus = this._entwurfAus({ modi: [{ ...kopie, name, id: eindeutigeId(kopie.typ, e.modi.map((m) => m.id)), aktiv: true }] }).modi[0];
    const neu = [...liste.slice(0, pos + 1), { art: "modus", modus }, ...liste.slice(pos + 1)];
    const daten = regelGilt(reihenfolgeAnwenden(e, neu), mid, false);
    e.modi = daten.modi;
    e.gruppen_regeln = daten.gruppen_regeln;
    this._anpassenOffen?.delete(mid);
    this._ungespeichert = true;
    this._modusTab = e.modi.indexOf(modus); // die Kopie gleich zeigen
    this._zeichne();
  }

  /** Vom Rollladen in die Gruppe springen (die Regel steht dort aufgeklappt). */
  _gruppeAusRollladen(gruppeId, regelId) {
    if (this._ungespeichert && typeof window !== "undefined" && window.confirm &&
        !this._bestaetige(tr("Nicht gespeicherte Änderungen an diesem Rollladen verwerfen?"))) return;
    this._gruppeOeffnen(gruppeId);
    if (regelId) {
      this._grTab = "regeln";
      (this._regelOffen = this._regelOffen || new Set()).add(regelId);
      this._zeichne();
    }
  }

  _gruppenRegelGeaendert(el) {
    const mid = el.getAttribute("data-mid");
    this._entwurf.gruppen_regeln = regelGilt(this._entwurf, mid, el.checked).gruppen_regeln;
    this._ungespeichert = true;
    this._zeichne();
  }

  /** Neuer Entwurf mit festgelegtem Behang. */
  _leererBehang(behang) {
    const entwurf = leererRollladen();
    if (behang && behang !== "rollladen") stelleBehangUm(entwurf, behang);
    return entwurf;
  }

  _neu() {
    this._hvTag = 0;
    this._entwurf = this._leererBehang(this._entwurf?.behangtyp); // aus dem Assistenten: dessen Behang bleibt
    this._entwurfId = null;
    this._startEditor();
  }

  _bearbeiten(id) {
    this._testNachWechsel = true;
    this._hvTag = 0;
    const eintrag = this._liste.find((r) => r.id === id);
    if (!eintrag) return;
    this._entwurf = this._entwurfAus(eintrag.daten);
    this._entwurfStand = JSON.stringify(eintrag.daten); // um Änderungen von anderswo (z. B. der Gruppe) zu erkennen
    this._editorGeoeffnet = Date.now();
    this._entwurfId = id;
    this._startEditor();
  }

  /** Gespeicherte Daten als bearbeitbarer Entwurf (fehlende Angaben ergänzt, alte Formen umgestellt). */
  _entwurfAus(daten) {
    const entwurf = { ...leererRollladen(), ...JSON.parse(JSON.stringify(daten)) };
    entwurf.cover = { ...leererRollladen().cover, ...entwurf.cover };
    for (const m of entwurf.modi) {
      if (m.typ === "zeit") m.einstellungen = tiefMischen(leereZeitEinstellungen(), m.einstellungen);
      if (m.typ === "sonderzeitraum") m.einstellungen = tiefMischen(leereSonderzeitraumEinstellungen(), m.einstellungen);
      if (m.typ === "manuell") m.einstellungen = tiefMischen(leereManuellEinstellungen(), m.einstellungen);
      if (m.typ === "schlummer") m.einstellungen = tiefMischen(leereSchlummerEinstellungen(), m.einstellungen);
      if (m.typ === "schlaf") m.typ = "begrenzer"; // Schlafmodus ist jetzt Teil der Grenze/Sperre
      if (m.typ === "hitzeschutz") m.einstellungen = tiefMischen(leereHitzeschutzEinstellungen(), { nie_auffahren: false, ...m.einstellungen });
      if (m.typ === "wetterschutz") m.einstellungen = ergaenzeWetterschutz(m.einstellungen || {});
      if (m.typ === "begrenzer") {
        begrenzerArtErgaenzen(m.einstellungen);
        m.einstellungen = tiefMischen(leereBegrenzerEinstellungen(), m.einstellungen);
      }
    }
    this._fensterMigrieren(entwurf);
    return entwurf;
  }

  /** Nach dem Speichern: fragen, wenn der Rollladen woanders steht, als die Automatik ihn will. */
  async _pruefeAnfahrt(id, name) {
    const lauf = (this._anfahrtLauf = (this._anfahrtLauf || 0) + 1);
    for (let versuch = 0; versuch < 5; versuch += 1) {
      await new Promise((fertig) => setTimeout(fertig, this._anfahrtWarten ?? 2500)); // die Integration lädt gerade neu
      if (lauf !== this._anfahrtLauf) return;
      let antwort;
      try {
        antwort = await this._ws("abweichung", { rollladen_id: id });
      } catch {
        return; // die Abfrage ist nur ein Angebot
      }
      if (antwort?.warten) continue;
      if (lauf !== this._anfahrtLauf || !antwort?.abweichung) return;
      this._anfahrt = { id, name, ...antwort.abweichung };
      if (this._ansicht === "liste") this._zeichne();
      return;
    }
  }

  async _anfahrtAntwort(ja) {
    const { id, name } = this._anfahrt || {};
    this._anfahrt = null;
    if (ja && id) {
      try {
        await this._ws("anfahren", { rollladen_id: id });
        this._meldung = tr("„{name}“ fährt auf die berechnete Position.", { name });
      } catch (err) {
        this._meldung = "";
        this._fehler = [`Anfahren fehlgeschlagen: ${fehlertext(err)}`];
      }
    }
    this._zeichne();
  }

  _startEditor() {
    this._anfahrt = null;
    this._anfahrtLauf = (this._anfahrtLauf || 0) + 1;
    this._fehler = [];
    this._meldung = "";
    this._ansicht = "bearbeiten";
    this._tab = "allgemein";
    this._modusTab = "uebersicht";
    this._unterTab = {};
    this._hvStelle = null;
    this._testMeldung = "";
    this._testFehler = false;
    this._vorschau = null;
    this._vorschauFehler = "";
    this._ungespeichert = false;
    this._pl = { sig: null, hinweise: [], lauf: 0, timer: null };
    this._zeichne();
  }

  _setzeTab(tab) {
    this._tab = tab;
    if (tab === "diagnose" && this._entwurfId) this._dgLaden(this._entwurfId);
    else this._zeichne();
  }

  _waehleModus(index) {
    this._tab = "modi";
    this._modusTab = index === "uebersicht" ? "uebersicht" : Number(index);
    this._zeichne();
  }

  async _speichern() {
    this._fehler = [];
    try {
      if (this._entwurfId && this._entwurfStand) {
        const jetzt = (await this._ws("liste")).rollladen.find((r) => r.id === this._entwurfId);
        if (jetzt && JSON.stringify(jetzt.daten) !== this._entwurfStand && typeof window !== "undefined" && window.confirm &&
            !this._bestaetige(tr("„{name}“ wurde inzwischen anderswo gespeichert (z. B. „Gilt für“ oder die Reihenfolge in einer Gruppe). Trotzdem mit diesem Stand überschreiben?", { name: jetzt.daten.name }))) return;
      }
      const felder = { daten: this._bereinigt(this._entwurf) };
      if (this._entwurfId) felder.rollladen_id = this._entwurfId;
      if (this._alterCover() && this._testNachWechsel !== false) felder.testbetrieb_ein = true;
      const antwort = await this._ws("speichern", felder);
      if (!antwort.ok) {
        this._fehler = antwort.fehler;
        this._zeichne();
        return;
      }
      const l = await this._ws("liste");
      this._liste = l.rollladen;
      this._ansicht = "liste";
      this._ungespeichert = false;
      this._meldung = bleibtBeiTruebeZu(felder.daten)
        ? tr("Gespeichert. Hinweis: Auffahren nach Helligkeit ohne „Spätestens um“ – an sehr trüben Tagen bleibt der Rollladen zu.")
        : tr("Gespeichert.");
      this._anfahrt = null;
      if (felder.rollladen_id) this._pruefeAnfahrt(felder.rollladen_id, felder.daten.anzeigename || felder.daten.name);
    } catch (err) {
      this._fehler = [`${tr("Speichern fehlgeschlagen")}: ${fehlertext(err)}`];
    }
    this._zeichne();
  }

  /** Das bisherige Cover, falls bei einem vorhandenen Rollladen gerade ein anderes gewählt ist, sonst null. */
  _alterCover() {
    if (!this._entwurfId) return null;
    const alt = this._liste.find((r) => r.id === this._entwurfId)?.daten?.cover?.entity_id;
    const neu = this._entwurf?.cover?.entity_id;
    return alt && neu && alt !== neu ? alt : null;
  }

  /** Prüfliste nach dem Wechsel des Covers: was zum alten Antrieb gehört. */
  _htmlCoverWechsel(e) {
    const alt = this._alterCover();
    if (!alt) return "";
    const c = e.cover;
    const WERT = { ja: tr("Ja"), nein: tr("Nein") };
    const punkte = [];
    if (gesetzt(c.fahrzeit_auf_s)) punkte.push([tr("Fahrzeit auf"), `${c.fahrzeit_auf_s} ${tr("Sek.")}`]);
    if (gesetzt(c.fahrzeit_zu_s)) punkte.push([tr("Fahrzeit zu"), `${c.fahrzeit_zu_s} ${tr("Sek.")}`]);
    if (c.invertiert) punkte.push([tr("Richtung invertiert"), tr("an")]);
    if (Number(c.meldeverzoegerung_s) > 0) punkte.push([tr("Verzögerung der Rückmeldung"), `${c.meldeverzoegerung_s} ${tr("Sek.")}`]);
    for (const [feld, name] of [["position", tr("Position anfahrbar")], ["stopp", tr("Stopp möglich")], ["fahrstatus", tr("Meldet „öffnet/schließt“")]]) {
      if (WERT[c[feld]]) punkte.push([name, WERT[c[feld]]]);
    }
    return `<div class="meldung warn cover-wechsel">
      <b>${tr("Anderes Cover gewählt")}</b> ${esc(tr("(bisher {cover}).", { cover: alt }))}
      ${punkte.length
    ? `<div>${tr("Diese Einstellungen gehören zum alten Antrieb, bitte unter „Antriebswerte“ prüfen:")}</div><ul>${punkte.map(([n, w]) => `<li>${esc(n)}: <b>${esc(w)}</b></li>`).join("")}</ul>`
    : `<div>${tr("Für den alten Antrieb ist nichts Besonderes eingestellt (keine Fahrzeiten, Antriebswerte offen, nicht invertiert).")}</div>`}
      ${punkte.some(([n]) => n !== tr("Richtung invertiert")) ? `<p><button class="klein-knopf" data-aktion="fahrzeiten-leeren">${tr("Antriebswerte leeren")}</button> <span class="klein">${tr("Leert Fahrzeiten, Verzögerung, Fähigkeiten und „Wie wird dieser Rollladen bedient?“ des alten Antriebs. Danach die Messfahrt durchführen.")}</span></p>` : ""}
      <label class="haken"><input type="checkbox" data-aktion="test-nach-wechsel" ${this._testNachWechsel !== false ? "checked" : ""}><span><b>${tr("Nach dem Speichern in den Probebetrieb schalten")}</b><span class="hinweis">${tr("Dann fährt nichts, bis du alles geprüft und den Probebetrieb wieder ausgeschaltet hast.")}</span></span></label>
    </div>`;
  }

  async _loeschen(id) {
    const eintrag = this._liste.find((r) => r.id === id);
    if (!eintrag) return;
    if (typeof window !== "undefined" && window.confirm && !this._bestaetige(tr("„{name}“ wirklich löschen?", { name: eintrag.daten.name }))) return;
    try {
      await this._ws("loeschen", { rollladen_id: id });
      const l = await this._ws("liste");
      this._liste = l.rollladen;
      this._meldung = tr("Gelöscht.");
      this._fehler = [];
    } catch (err) {
      this._fehler = [`${tr("Löschen fehlgeschlagen")}: ${fehlertext(err)}`];
    }
    this._zeichne();
  }

  _abbrechen() {
    if (this._ungespeichert && typeof window !== "undefined" && window.confirm &&
        !this._bestaetige(tr("Nicht gespeicherte Änderungen verwerfen?"))) return;
    this._ansicht = "liste";
    this._fehler = [];
    this._ungespeichert = false;
    this._zeichne();
  }

  /** Entwurf in die Form bringen, die der Server erwartet (leere Zahlen -> null). */
  _bereinigt(e) {
    const d = JSON.parse(JSON.stringify(e));
    d.name = String(d.name || "").trim();
    d.sperr_entity = d.sperr_entity || null;
    d.standardposition = zahlOderNull(d.standardposition);
    if ("lamellen_standard" in d) d.lamellen_standard = String(d.lamellen_standard ?? "").trim() === "" ? 0 : Number(d.lamellen_standard);
    for (const k of ["start_wartezeit_s", "neustart_korrektur_prozent", "mindest_aenderung_prozent", "mindest_abstand_s", "motorschutz_min", "fenster_entprellung_offen_s", "fenster_entprellung_zu_s"]) {
      if (String(d[k] ?? "").trim() === "") delete d[k]; // leeres Feld: es gilt die Vorgabe, nie 0
      else d[k] = Number(d[k]);
    }
    d.cover.fahrzeit_auf_s = zahlOderNull(d.cover.fahrzeit_auf_s);
    d.cover.fahrzeit_zu_s = zahlOderNull(d.cover.fahrzeit_zu_s);
    d.cover.meldeverzoegerung_s = zahlOderNull(d.cover.meldeverzoegerung_s); // leer = offen, 0 = meldet sofort
    for (const k of Object.keys(FAHRVERHALTEN)) if ([undefined, "", "auto"].includes(d.cover[k])) d.cover[k] = null;
    delete d.fenster_modus; // alter „Fenster-Modus“: steckt jetzt im Fensterzustand selbst
    d.fenster_standard = { aktion: d.fenster_standard?.aktion || "position", wert: zahlOderNull(d.fenster_standard?.wert), lamellen: d.fenster_standard?.lamellen };
    bereinigeAktionsLamellen(d.fenster_standard);
    d.fenster_bei_automatik_aus = d.fenster_bei_automatik_aus !== false;
    for (const z of d.fensterzustaende) {
      z.verhalten = { aktion: z.verhalten?.aktion || "position", wert: zahlOderNull(z.verhalten?.wert), lamellen: z.verhalten?.lamellen };
      bereinigeAktionsLamellen(z.verhalten);
    }
    for (const m of d.modi) {
      if (m.typ === "zeit") bereinigeZeit(m.einstellungen);
      if (m.typ === "sonderzeitraum") bereinigeSonderzeitraum(m.einstellungen);
      if (m.typ === "manuell") bereinigeManuell(m.einstellungen);
      if (m.typ === "schlummer") bereinigeSchlummer(m.einstellungen);
      if (m.typ === "begrenzer") bereinigeBegrenzer(m.einstellungen);
      if (m.typ === "hitzeschutz") bereinigeHitzeschutz(m.einstellungen);
      if (m.typ === "wetterschutz") bereinigeWetterschutz(m.einstellungen);
      if (m.fenster_verhalten) bereinigeFensterVerhalten(m.fenster_verhalten); // ältere Gruppenregeln haben keins
      m.mindest_abstand_s = zahlOderNull(m.mindest_abstand_s);
      m.symbol = m.symbol || null;
      m.farbe = m.farbe || null;
    }
    // Regeln für Fensterzustände, die es nicht (mehr) gibt (Kontakt im Assistenten abgewählt), fallen weg
    const gueltig = new Set([...d.fensterzustaende.map((z) => z.id), "geschlossen"]);
    const regeln = d.modi.flatMap((m) => [m.fenster_verhalten,
      ...Object.values(m.einstellungen?.plaene || {}).flatMap((p) => [p.fenster_verhalten, p.fenster_verhalten_alternativ])]);
    for (const fv of regeln) {
      for (const id of Object.keys(fv?.pro_zustand || {})) if (!gueltig.has(id)) delete fv.pro_zustand[id];
    }
    return d;
  }

  // --- Änderungen am Entwurf --------------------------------------------------------------------------------

  /** Fenster-Verhalten eines Modus - oder, mit ``plan``, eines Plans im Zeit-Modus. */
  _fvBei(i, plan) {
    const m = this._entwurf.modi[i];
    if (!plan) return m.fenster_verhalten;
    const [name, alt] = plan.split("_");
    return m.einstellungen.plaene[name][alt ? "fenster_verhalten_alternativ" : "fenster_verhalten"];
  }

  /** Alter „Fenster-Modus“ (Position je Zustand) und fehlende Angaben in die neue Form bringen. */
  _fensterMigrieren(d) {
    const alt = d.fenster_modus || {};
    for (const z of d.fensterzustaende) {
      if (!z.verhalten) z.verhalten = { aktion: "position", wert: typeof alt[z.id] === "number" ? alt[z.id] : 100 };
    }
    if (!d.fenster_standard) d.fenster_standard = { aktion: "position", wert: 100 };
    if (d.fenster_bei_automatik_aus === undefined) d.fenster_bei_automatik_aus = true;
    delete d.fenster_modus;
  }

  _zustandsIds() {
    return [...this._entwurf.fensterzustaende.map((z) => z.id), "geschlossen"];
  }

  _tausche(liste, a, b) {
    if (b < 0 || b >= liste.length) return;
    [liste[a], liste[b]] = [liste[b], liste[a]];
  }

  _gruppeBei(pfad) {
    const teile = pfad.split(".");
    const letzter = teile.pop();
    let ziel = this._entwurf;
    for (const t of teile) ziel = Array.isArray(ziel) ? ziel[Number(t)] : ziel[t];
    return { eltern: ziel, schluessel: letzter };
  }

  // --- Wandschalter anlernen ----------------------------------------------------------------------------------

  /** Läuft gerade das Anlernen dieses Wandschalters (im selben Entwurf)? */
  _anlernSitzung(w) {
    const s = this._anl;
    return s && s.entwurf === this._entwurf && (!w || s.wid === w.id) ? s : null;
  }

  async _anlernen(aktion, daten) {
    if (aktion === "anl-start") {
      this._anl = {
        entwurf: this._entwurf, i: Number(daten.i), wid: daten.wid, k: 0, aufnahmen: {}, antworten: {}, antrieb: false,
        schritte: ["auf", "zu"].flatMap((r) => ["kurz", "lang", "kurz2"].map((s) => [r, s])),
        ergebnis: null, laeuft: false, meldung: "", lauf: 0, ansicht: this._ansicht,
      };
      this._zeichne();
      return;
    }
    const s = this._anlernSitzung();
    if (!s || ((s.laeuft || s.pause) && aktion !== "anl-abbrechen" && aktion !== "anl-keine-zu")) return;
    switch (aktion) {
      case "anl-aufnehmen": await this._anlernAufnehmen(s); return;
      case "anl-ohne": {
        const [r, schritt] = s.schritte[s.k];
        (s.aufnahmen[r] ||= {})[schritt] = [];
        s.k += 1;
        s.meldung = "";
        if (s.k < s.schritte.length) {
          await this._anlernAufnehmen(s);
          return;
        }
        break;
      }
      case "anl-keine-zu":
        s.lauf += 1;
        Object.assign(s, { laeuft: false, pause: false, zurueck: false, leer: false, meldung: "" });
        delete s.aufnahmen.zu;
        s.schritte = s.schritte.filter(([r]) => r !== "zu");
        s.k = s.schritte.length;
        break;
      case "anl-frage": {
        const { frage, wert } = daten;
        if (frage === "entitaet") s.antworten.entitaet = [...(s.antworten.entitaet || []), wert];
        else s.antworten[frage] = wert === "ja";
        break;
      }
      case "anl-wiederholen": {
        const tasten = s.ergebnis?.tasten || {};
        s.schritte = Object.entries(tasten).flatMap(([r, t]) => t.wiederholen.map((x) => [r, x]));
        s.k = 0;
        s.ergebnis = null;
        delete s.antworten.lange_genug;
        await this._anlernAufnehmen(s);
        return;
      }
      case "anl-uebernehmen": {
        const neu = s.ergebnis?.uebernahme;
        const einst = this._entwurf.modi[s.i].einstellungen;
        const w = einst.wandschalter.find((x) => x.id === s.wid);
        if (!neu || !w) return;
        // am Antrieb ohne gemeldete Entität: die eingetragenen bleiben
        for (const r of ["auf", "zu"]) if (neu[`${r}_entity`] || !neu.am_antrieb) w[`${r}_entity`] = neu[`${r}_entity`] || "";
        w.angelernt = neu.angelernt;
        w.rollen = {};
        w.betrieb = {};
        if (neu.am_antrieb) einst.wandschalter_fahren = false;
        this._ungespeichert = true;
        this._anlernEnde();
        return;
      }
      case "anl-abbrechen": this._anlernEnde(); return;
      default: return;
    }
    if (s.k >= s.schritte.length && !s.ergebnis) await this._anlernAuswerten(s);
    else if (aktion === "anl-frage") await this._anlernAuswerten(s);
    else this._zeichne();
  }

  _anlernEnde() {
    this._anl = null;
    this._ws("anlernen", { aktion: "beenden" }).catch(() => {});
    this._zeichne();
  }

  /** Aufnahme des anstehenden Schritts; danach läuft die nächste von selbst an. */
  async _anlernAufnehmen(s) {
    const lauf = ++s.lauf; // „Diese Taste gibt es nicht“ oder Abbrechen machen alte Antworten ungültig
    Object.assign(s, { laeuft: true, pause: false, zurueck: false, leer: false, meldung: "" });
    this._zeichne();
    let a;
    try {
      const taste = s.aufnahmen[s.schritte[s.k][0]] || {};
      const bisher = [...new Set(Object.values(taste).flat().map((m) => m.entity_id))];
      a = await this._ws("anlernen", { aktion: "aufnehmen", rollladen_id: this._entwurfId, bisher });
    } catch (err) {
      a = { ok: false, fehler: err?.message || String(err) };
    }
    if (this._anl !== s || s.lauf !== lauf) return;
    s.laeuft = false;
    if (!a.ok) {
      s.meldung = a.fehler;
    } else if (!a.meldungen.length) {
      s.meldung = tr("Es ist keine Meldung angekommen. Noch einmal versuchen, oder ohne Meldung weiter.");
      s.leer = true;
    } else {
      const [r, schritt] = s.schritte[s.k];
      (s.aufnahmen[r] ||= {})[schritt] = a.meldungen;
      s.antrieb ||= a.antrieb_gefahren;
      s.k += 1;
      if (s.k >= s.schritte.length) {
        await this._anlernAuswerten(s);
        return;
      }
      // bleibt etwas „an“ (Rastschalter), muss erst zurückgestellt werden, sonst sähe das wie ein Druck aus
      if (a.bleibt_an?.length) {
        s.zurueck = true;
        s.steht = a.bleibt_an;
      }
      else {
        s.pause = true; // kurz warten, damit Nachzügler dieses Drucks nicht in den nächsten Schritt geraten
        this._zeichne();
        await new Promise((fertig) => setTimeout(fertig, this._anlPause ?? ANLERN_PAUSE_MS));
        if (this._anl !== s || s.lauf !== lauf) return;
        if (s.entwurf !== this._entwurf || s.ansicht !== this._ansicht || !this.isConnected) {
          this._anlernEnde(); // der Editor wurde verlassen
          return;
        }
        await this._anlernAufnehmen(s);
        return;
      }
    }
    this._zeichne();
  }

  async _anlernAuswerten(s) {
    const a = await this._ws("anlernen", {
      aktion: "auswerten", aufnahmen: s.aufnahmen, antworten: s.antworten, antrieb_gefahren: s.antrieb,
    });
    if (this._anl !== s) return;
    if (a.ok) s.ergebnis = a.ergebnis;
    else s.meldung = a.fehler;
    this._zeichne();
  }

  _htmlAnlernen(i, w) {
    const s = this._anlernSitzung(w);
    if (!s) {
      const angelernt = ["auf", "zu"].some((r) => w.angelernt?.[r] && w.angelernt[r].quell_entity === w[`${r}_entity`]);
      return `<button class="klein-knopf" data-aktion="anl-start" data-i="${i}" data-wid="${esc(w.id)}">🎓 ${angelernt ? tr("Neu anlernen") : tr("Anlernen")}</button>`;
    }
    const knopf = (aktion, text, extra = "") => `<button class="klein-knopf" data-aktion="${aktion}" ${extra}>${esc(text)}</button>`;
    const teile = [`<p class="hinweis">${tr("Während des Anlernens fährt Shuttermind auf keinen Wandschalter.")}</p>`];
    if (s.k < s.schritte.length) {
      const [r, schritt] = s.schritte[s.k];
      const taste = r === "auf" ? tr("„Auf“") : tr("„Zu“");
      const auftrag = schritt === "lang" ? tr("Halte die Taste {taste} etwa 3 Sekunden und lass dann los.", { taste })
        : tr(schritt === "kurz2" ? "Drücke die Taste {taste} noch einmal kurz." : "Drücke die Taste {taste} einmal kurz.", { taste });
      teile.push(`<p><b>${tr("Schritt {n} von {gesamt}:", { n: s.k + 1, gesamt: s.schritte.length })}</b> ${auftrag}</p>`);
      const ohneZu = r === "zu" && schritt === "kurz" ? knopf("anl-keine-zu", tr("Diese Taste gibt es nicht")) : "";
      if (s.laeuft) teile.push(`<p class="info-hinweis">⏺ <b>${tr("Jetzt drücken.")}</b> ${tr("Die Aufnahme endet von selbst.")}</p>${ohneZu}`);
      else if (s.pause) teile.push(`<p class="info-hinweis">${tr("✓ Angekommen. Gleich geht es weiter – noch nicht drücken.")}</p>${ohneZu}`);
      else if (s.zurueck) teile.push(`<p class="info-hinweis">${esc(tr("{namen} steht noch auf „an“. Bleibt der Schalter in der Stellung stehen, stelle ihn zurück. Dann „Weiter“.", { namen: (s.steht || []).join(", ") }))}</p>${knopf("anl-aufnehmen", tr("▶ Weiter"))}${ohneZu}`);
      else if (s.leer || s.meldung) teile.push(`${knopf("anl-aufnehmen", tr("▶ Noch einmal"))}${s.leer ? knopf("anl-ohne", tr("Ohne Meldung weiter")) : ""}${ohneZu}`);
      else teile.push(`<p class="hinweis">${tr("Nach „Los“ läuft die Aufnahme für jeden Schritt von selbst an. Drücke, sobald „Jetzt drücken“ erscheint.")}</p>${knopf("anl-aufnehmen", tr("▶ Los"))}`);
    }
    if (s.meldung) teile.push(`<p class="info-hinweis">⚠ ${esc(s.meldung)}</p>`);
    const e = s.k >= s.schritte.length ? s.ergebnis : null;
    if (e) teile.push(this._htmlAnlernErgebnis(s, e, knopf));
    teile.push(knopf("anl-abbrechen", tr("Abbrechen")));
    return `<div class="anlernen" data-anlernen>${teile.join("")}</div>`;
  }

  _htmlAnlernErgebnis(s, e, knopf) {
    const tasten = Object.values(e.tasten);
    const teile = [];
    if (tasten.length) {
      teile.push(`<ul class="liste-text">${tasten.map((t) => `<li><b>${esc(tr(t.richtung))}:</b> ${esc(anlernText(t))}${t.entity ? ` <small>(${esc(t.entity)})</small>` : ""}</li>`).join("")}</ul>`);
    }
    const jaNein = (frage, text, ja = tr("Ja"), nein = tr("Nein")) => `<p><b>${text}</b></p>${knopf("anl-frage", ja, `data-frage="${frage}" data-wert="ja"`)}${knopf("anl-frage", nein, `data-frage="${frage}" data-wert="nein"`)}`;
    const wiederholen = tasten.some((t) => t.wiederholen.length);
    // eine Frage nach der anderen
    const frage = e.fragen.find((f) => f !== "integration");
    if (frage === "springt_zurueck") teile.push(jaNein(frage, tr("Springt die Taste nach dem Drücken von selbst zurück?")));
    else if (frage === "lange_genug") teile.push(jaNein(frage, tr("Kurz und lang sehen gleich aus. Hast du bei „lang“ etwa 3 Sekunden gehalten?"), tr("Ja"), tr("Nein, noch einmal")));
    else if (frage === "eine_taste") teile.push(jaNein(frage, tr("Hat der Schalter nur diese eine Taste (für auf, stopp und zu)?")));
    else if (frage === "am_antrieb") teile.push(jaNein(frage, tr("Der Rollladen ist beim Drücken losgefahren. Hängt der Schalter direkt am Antrieb?")));
    else if (frage === "entitaet") {
      const namen = [...new Set(tasten.flatMap((t) => t.kandidaten))];
      teile.push(`<p><b>${tr("Mehrere Entitäten haben reagiert. Welche gehört zur Taste?")}</b></p>${namen.map((n) => knopf("anl-frage", n, `data-frage="entitaet" data-wert="${esc(n)}"`)).join("")}`);
    }
    if (wiederholen) teile.push(`<p>${tr("Ein Druck kam nicht vollständig an.")}</p>${knopf("anl-wiederholen", tr("Schritte wiederholen"))}`);
    if (e.fragen.includes("integration")) teile.push(`<p class="info-hinweis">${tr("Es kam keine Meldung an. Dieser Schalter liefert vermutlich keine Entität (nur Geräte-Auslöser) und ist noch nicht erkennbar.")}</p>`);
    if (e.hinweise.includes("eine_taste")) teile.push(`<p class="info-hinweis">${tr("Ein-Taster-Bedienung wird noch nicht unterstützt.")}</p>`);
    if (e.hinweise.includes("richtungen_gleich")) teile.push(`<p class="info-hinweis">${tr("„Auf“ und „Zu“ senden dasselbe und lassen sich nicht unterscheiden.")}</p>`);
    if (tasten.some((t) => t.entity?.startsWith("bus:"))) teile.push(`<p class="info-hinweis">${tr("Erkannt als Ereignis ohne Entität. Solche Schalter werden noch nicht unterstützt.")}</p>`);
    if (e.am_antrieb && e.fertig) teile.push(`<p class="info-hinweis">${tr("Der Schalter hängt am Antrieb: Beim Übernehmen wird „Shuttermind fährt den Rollladen auf Tastendruck“ ausgeschaltet (gilt für alle Wandschalter dieses Rollladens).")}</p>`);
    if (e.uebernahme) teile.push(`${knopf("anl-uebernehmen", tr("✔ Übernehmen"))}<p class="hinweis">${tr("Danach noch speichern.")}</p>`);
    return teile.join("");
  }

  _aktion(aktion, daten) {
    const e = this._entwurf;
    const i = Number(daten.i);
    const j = Number(daten.j);
    switch (aktion) {
      case "symbol-waehlen": {
        const m = e.modi[i];
        m.symbol = m.symbol === daten.wert ? "" : daten.wert;
        break;
      }
      case "kontakt-neu": {
        const ids = e.kontakte.map((k) => k.id);
        e.kontakte.push({ id: eindeutigeId("kontakt", ids), name: "Kontakt", entity_id: "", typ: "kontakt" });
        break;
      }
      case "kontakt-weg": {
        const id = e.kontakte[i].id;
        e.kontakte.splice(i, 1);
        for (const z of e.fensterzustaende) z.bedingungen = z.bedingungen.filter((b) => b.kontakt_id !== id);
        break;
      }
      case "zustand-neu": {
        const ids = [...e.fensterzustaende.map((z) => z.id), "geschlossen"];
        e.fensterzustaende.push({ id: eindeutigeId("zustand", ids), name: tr("Neuer Zustand"), verknuepfung: "und", bedingungen: [], verhalten: { aktion: "position", wert: null } });
        break;
      }
      case "zustand-weg": {
        const id = e.fensterzustaende[i].id;
        e.fensterzustaende.splice(i, 1);
        for (const m of e.modi) {
          delete m.fenster_verhalten.pro_zustand[id];
          for (const p of Object.values(m.einstellungen?.plaene || {})) {
            delete p.fenster_verhalten?.pro_zustand[id];
            delete p.fenster_verhalten_alternativ?.pro_zustand[id];
          }
        }
        break;
      }
      case "zustand-hoch": this._tausche(e.fensterzustaende, i, i - 1); break;
      case "zustand-runter": this._tausche(e.fensterzustaende, i, i + 1); break;
      case "bedingung-neu": {
        const z = e.fensterzustaende[i];
        const k = e.kontakte[0];
        z.bedingungen.push({ kontakt_id: k ? k.id : "", ist: "offen" });
        break;
      }
      case "bedingung-weg": e.fensterzustaende[i].bedingungen.splice(j, 1); break;
      case "ws-hoch": this._tausche(e.modi[i].einstellungen.ausloeser, j, j - 1); break;
      case "ws-runter": this._tausche(e.modi[i].einstellungen.ausloeser, j, j + 1); break;
      case "modus-neu": {
        const typ = daten.typ;
        if (typ) {
          e.modi.push(passeModusAnBehang(leererModus(typ, e.modi.map((m) => m.id)), e.behangtyp, e.montage));
          this._modusTab = e.modi.length - 1;
          this._tab = "modi";
        }
        break;
      }
      case "modus-weg": {
        // Gruppenregeln „nach“ diesem Modus bleiben an ihrer Stelle (statt ganz nach oben zu rutschen)
        const neu = ohneEintrag(e, this._reihe(), (x) => x.art === "modus" && x.i === i);
        e.modi = neu.modi;
        if (Object.keys(neu.gruppen_regeln).length || e.gruppen_regeln) e.gruppen_regeln = neu.gruppen_regeln;
        this._modusTab = "uebersicht";
        break;
      }
      case "modus-hoch":
      case "modus-runter": {
        // über die gemischte Liste: ein Schritt kann auch an einer Gruppenregel vorbei gehen
        const pos = this._reihe().findIndex((x) => x.art === "modus" && x.i === i);
        this._reiheSchieben(pos, aktion === "modus-hoch" ? -1 : 1);
        break;
      }
      case "reihe-hoch": this._reiheSchieben(i, -1); break;
      case "reihe-runter": this._reiheSchieben(i, 1); break;
      case "ende-neu": {
        const liste = e.modi[i].einstellungen.ende_ereignisse;
        const frei = (this._info?.sonnenereignisse || []).find((x) => !liste.includes(x.schluessel));
        liste.push(frei ? frei.schluessel : "sunsetEnd");
        break;
      }
      case "ende-weg": e.modi[i].einstellungen.ende_ereignisse.splice(j, 1); break;
      case "hv-tag": {
        this._hvTag = daten.wert === "heute" ? 0 : Math.min(9, Math.max(0, (this._hvTag || 0) + Number(daten.wert)));
        this._hv = null;
        this._hvKey = null;
        this._hvFehler = "";
        this._zeichne();
        return;
      }
      case "hz-zeit": {
        const ez = e.modi[i].einstellungen;
        const feld = daten.wert; // aktiv_von | aktiv_bis
        ez[feld] = ez[feld] ? null : zeitpunktVorgabe("uhrzeit", feld === "aktiv_von" ? "09:00" : "18:00");
        break;
      }
      case "verschattung-neu": e.modi[i].einstellungen.geometrie.verschattungen.push(leereVerschattung(daten.wert || "einfach")); break;
      case "verschattung-weg": e.modi[i].einstellungen.geometrie.verschattungen.splice(j, 1); break;
      case "bereich-neu": {
        const liste = e.modi[i].einstellungen.geometrie.verschattungen[j].bereiche;
        const letzter = liste[liste.length - 1];
        liste.push(letzter ? { von: letzter.bis, bis: Math.min(360, Number(letzter.bis) + 30), hoehe: letzter.hoehe } : leererBereich());
        break;
      }
      case "bereich-weg": e.modi[i].einstellungen.geometrie.verschattungen[j].bereiche.splice(Number(daten.k), 1); break;
      case "kz-neu": {
        const liste = e.modi[i].einstellungen.plaene[daten.plan].zeitpunkte;
        liste.push(zeitpunktVorgabe("uhrzeit", "20:00"));
        break;
      }
      case "kz-weg": e.modi[i].einstellungen.plaene[daten.plan].zeitpunkte.splice(j, 1); break;
      case "latch-ende": {
        const ez = e.modi[i].einstellungen;
        ez.ende = ez.ende ? null : zeitpunktVorgabe("uhrzeit", "08:00");
        break;
      }
      case "wand-neu": {
        const liste = e.modi[i].einstellungen.wandschalter;
        liste.push(neuerWandschalter(liste.map((w) => w.id)));
        break;
      }
      case "wand-weg": e.modi[i].einstellungen.wandschalter.splice(j, 1); break;
      case "plan-fv-an": {
        const [name, alt] = daten.plan.split("_");
        const plan = e.modi[i].einstellungen.plaene[name];
        const feld = alt ? "fenster_verhalten_alternativ" : "fenster_verhalten";
        // Startwert: das, was ohne eigenes Verhalten gelten würde
        const vorlage = alt ? plan.fenster_verhalten || e.modi[i].fenster_verhalten : e.modi[i].fenster_verhalten;
        plan[feld] = plan[feld] ? null : JSON.parse(JSON.stringify(vorlage));
        break;
      }
      case "kond-neu": {
        const { eltern, schluessel } = this._gruppeBei(daten.gruppe);
        if (!eltern[schluessel]) eltern[schluessel] = { verknuepfung: "und", konditionen: [] };
        const g = eltern[schluessel];
        g.konditionen.push(neueKondition(g.konditionen.map((k) => k.id)));
        break;
      }
      case "kond-weg": {
        const { eltern, schluessel } = this._gruppeBei(daten.gruppe);
        eltern[schluessel].konditionen.splice(i, 1);
        if (!eltern[schluessel].konditionen.length) eltern[schluessel] = null;
        break;
      }
      default: return;
    }
    this._ungespeichert = true;
    this._zeichne();
  }

  // --- Zeichnen -----------------------------------------------------------------------------------------------

  _scrollBehaelter() {
    let el = this;
    while (el) {
      const wurzel = el.getRootNode ? el.getRootNode() : null;
      el = el.parentElement || (wurzel && wurzel.host) || null;
      if (el && el.scrollHeight > el.clientHeight + 1 && /(auto|scroll)/.test(getComputedStyle(el).overflowY || "")) return el;
    }
    return typeof document !== "undefined" ? document.scrollingElement : null;
  }

  /** Kennung der gezeigten Seite: ein Wechsel (Liste → Rollladen, Assistent-Schritt) beginnt oben, nicht mitten im Text. */
  _seite() {
    return this._ansicht === "assistent" ? `assistent:${this._as?.schritt}` : this._ansicht === "bearbeiten" ? `bearbeiten:${this._entwurfId}` : this._ansicht;
  }

  _zeichne() {
    if (!this._root) return;
    const aktiv = this._root.activeElement;
    const fokus = aktiv ? aktiv.getAttribute?.("data-feld") : null;
    const behaelter = this._scrollBehaelter();
    const jetztOben = behaelter ? behaelter.scrollTop : 0;
    const oben = scrollZiel(this._seitenKennung, this._seitenKennung = this._seite(), jetztOben, this);
    const leisten = [...this._root.querySelectorAll(LEISTEN)].map((x) => x.scrollLeft);
    this._root.innerHTML = `<style>${STIL}</style><div class="seite">${this._html()}</div>`;
    this._behangWorte();
    this._verdrahte();
    this._vorschlaege();
    this._fortschrittUhr();
    this._asZeigeZuordnung();
    this._hvSchieben();
    if (behaelter) behaelter.scrollTop = oben;
    this._root.querySelectorAll(LEISTEN).forEach((leiste, i) => {
      const aktiver = leiste.querySelector(".aktiv");
      let links = leisten[i] || 0;
      if (aktiver && leiste.clientWidth) {
        const abstand = aktiver.getBoundingClientRect().left - leiste.getBoundingClientRect().left + leiste.scrollLeft;
        links = leisteScroll(links, leiste.clientWidth, abstand, aktiver.offsetWidth);
      }
      leiste.scrollLeft = links;
    });
    this._root.querySelectorAll(ALLE_LEISTEN).forEach((leiste) => {
      leistenPfeile(leiste);
      leistenRand(leiste);
      leiste.addEventListener("scroll", () => leistenRand(leiste), { passive: true });
    });
    if (fokus) {
      const el = this._root.querySelector(`[data-feld="${fokus}"]`);
      if (el && el.focus) el.focus({ preventScroll: true });
    }
    if (this._ansicht === "bearbeiten") this._plPlanen();
  }

  _html() {
    return this._htmlSeite();
  }

  _htmlSeite() {
    const fehler = this._fehler.length
      ? `<div class="meldung fehler"><b>${tr("Bitte prüfen:")}</b><ul>${this._fehler.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>`
      : "";
    const frage = this._anfahrt
      ? `<div class="meldung warn" data-anfahrt>${esc(tr("„{name}“ steht auf {position} %, die Automatik will {ziel} %. Jetzt dorthin fahren?", this._anfahrt))}${this._anfahrt.pause ? ` ${tr("Die manuelle Pause wird dafür beendet.")}` : ""}
          <div class="as-janein"><button class="primaer" data-aktion="anfahrt-ja">${tr("Ja, fahren")}</button><button data-aktion="anfahrt-nein">${tr("Nein")}</button></div></div>`
      : "";
    const meldung = `${this._meldung ? `<div class="meldung ok">${esc(this._meldung)}</div>` : ""}${frage}`;
    if (this._ansicht === "laden") return `<h1>Shuttermind</h1><p>${tr("Lade …")}</p>`;
    if (this._ansicht === "liste") return `${this._htmlListe(fehler, meldung)}`;
    if (this._ansicht === "zentrale") return `${this._htmlZentrale(fehler)}`;
    if (this._ansicht === "gruppe") return this._htmlGruppe(fehler);
    if (this._ansicht === "assistent") return this._htmlAssistent(fehler);
    return `${this._htmlEditor(fehler)}`;
  }

  // ----- kleine Bausteine -----------------------------------------------------------------------------------

  /** Expertenmodus? In den Einstellungen gilt der Entwurf (Umschalten wirkt sofort), sonst der gespeicherte Stand. */
  _experte() {
    if (this._ansicht === "zentrale" && this._zentraleEntwurf) return !!this._zentraleEntwurf.expertenmodus;
    return !!this._info?.ansicht?.experte;
  }

  /** Experimentelle Funktionen sichtbar? Nur in Beta-Versionen und nur zusammen mit dem Expertenmodus. */
  _experimentell() {
    return !!this._info?.ansicht?.experimentell;
  }

  /** Nur im Expertenmodus; im einfachen Modus nur, wenn vom Standard abweichend (dann markiert, damit nichts unbemerkt wirkt). */
  _nurExperte(html, abweichend = false) {
    if (!html || this._experte()) return html;
    if (!abweichend) return "";
    return `<div class="experte-markiert">${html}<span class="experte-hinweis">🎓 ${tr("Experteneinstellung, vom Standard abweichend")}</span></div>`;
  }

  /** Ohne Expertenmodus: Hinweis, dass es ausgeblendete Feineinstellungen gibt und wo man sie einschaltet. */
  _expertenTipp() {
    return this._experte() ? "" : `<p class="hinweis experten-tipp" data-expertentipp>🎓 ${tr("Weitere Feineinstellungen (z. B. Pausen, Mindeständerung, Symbole) sind ausgeblendet und stehen im Expertenmodus bereit: ⚙ Einstellungen → Reiter „Allgemein“ → Karte „Darstellung“.")}</p>`;
  }

  /** Fehlende Positionen („? %“) im schon escapten Text auffällig machen. */
  _lueckenZeigen(html) {
    return html.replace(/(?:auf |bis |to )?\? %(?: zu)?/g, '<b class="fehlt">⚠ Position fehlt</b>');
  }

  /** Lange Hilfetexte dürfen zwei Spalten breit umbrechen; das Feld selbst bleibt eine Spalte breit. */
  _weit(hinweis) {
    return String(hinweis || "").length >= HILFE_LANG && !this._experte() ? "weit" : "";
  }

  _hinweis(text) {
    if (!text) return "";
    const teile = HILFE_LANG <= String(text).length && this._experte() ? hilfeTeilen(text) : null;
    if (!teile) return `<span class="hinweis">${esc(text)}</span>`;
    // Im Expertenmodus nur der erste Satz; „?“ klappt den Rest auf (bleibt beim Neuzeichnen offen)
    const offen = this._hilfeOffen?.has(teile.kurz);
    return `<span class="hinweis hilfe-lang${offen ? " offen" : ""}"><span class="hilfe-kurz">${esc(teile.kurz)}</span><span class="hilfe-rest">${esc(teile.rest)}</span><button type="button" class="hilfe-knopf" data-aktion="hilfe" data-kurz="${esc(teile.kurz)}" title="${offen ? tr("Weniger") : tr("Mehr dazu")}" aria-expanded="${offen ? "true" : "false"}">${offen ? "–" : "?"}</button></span>`;
  }

  /** Platzhalter für ein leeres Feld, das den zentralen Wert übernimmt. */
  _zentral(schluessel, art = null) {
    const werte = this._info?.zentrale_werte;
    const wert = art ? werte?.ausloeser?.[art]?.[schluessel] : werte?.[schluessel];
    return wert === undefined || wert === null ? tr("zentral") : `${tr("zentral")}: ${wert}`;
  }

  _feld(label, pfad, wert, o = {}) {
    const typ = o.typ || "text";
    const attrs = [`data-feld="${esc(pfad)}"`, `data-pfad="${esc(pfad)}"`, `data-typ="${typ}"`];
    let htmlTyp = "text";
    if (typ === "zahl" || typ === "prozent") htmlTyp = "number";
    if (typ === "zeit") htmlTyp = "time";
    if (o.min !== undefined) attrs.push(`min="${o.min}"`);
    if (o.max !== undefined) attrs.push(`max="${o.max}"`);
    if (o.step !== undefined) attrs.push(`step="${o.step}"`);
    if (o.liste) attrs.push(`list="${o.liste}"`);
    if (o.placeholder) attrs.push(`placeholder="${esc(o.placeholder)}"`);
    if (o.leerNull) attrs.push('data-leer-null="1"');
    const einheit = o.einheit || (typ === "prozent" ? "%" : "");
    const eingabe = `<input type="${htmlTyp}" value="${esc(wert ?? "")}" ${attrs.join(" ")}>`;
    const mitEinheit = einheit ? `<span class="mit-einheit">${eingabe}<span class="einheit">${esc(einheit)}</span></span>` : eingabe;
    return `<label class="feld ${o.klasse || ""} ${this._weit(o.hinweis)}"><span class="label">${esc(label)}</span>${mitEinheit}${this._hinweis(o.hinweis)}${o.nach || ""}</label>`;
  }

  /** Wessen Wörter gelten auf dieser Seite: „markise“, „gemischt“ (gemeinsame Seite) oder keine besonderen. */
  _behangArt() {
    const e = this._entwurf;
    if (["bearbeiten", "assistent"].includes(this._ansicht)) return ["markise", "jalousie"].includes(e?.behangtyp) ? e.behangtyp : null;
    const daten = (this._liste || []).map((r) => r.daten);
    if (this._ansicht === "gruppe") {
      const mitglieder = (e?.rollladen || []).map((id) => daten[(this._liste || []).findIndex((r) => r.id === id)]).filter(Boolean);
      if (mitglieder.length) return ["markise", "jalousie"].find((b) => mitglieder.every((d) => d.behangtyp === b)) || null;
    }
    const markisen = daten.filter((d) => d.behangtyp === "markise").length;
    if (daten.length && daten.every((d) => d.behangtyp === "jalousie")) return "jalousie";
    if (!markisen) return null;
    return markisen === daten.length ? "markise" : "gemischt";
  }

  /** Eigene Namen: Die Wortliste lässt sie, wie sie sind. */
  _behangNamen() {
    const e = this._entwurf;
    const alle = [...(this._liste || []).map((r) => r.daten), ...(e ? [e] : [])];
    return [
      ...alle.flatMap((d) => [d.name, d.anzeigename, this._anzeigeName(d.cover?.entity_id), ...(d.modi || []).map((m) => m.name)]),
      ...(this._gruppen || []).map((g) => g.name),
    ];
  }

  /** Texte außerhalb der Seite (Rückfragen) in denselben Wörtern. */
  _worte(text) {
    return behangText(text, this._behangArt(), this._behangNamen());
  }

  _bestaetige(text) {
    return window.confirm(this._worte(text));
  }

  _behangWorte() {
    const seite = this._root?.querySelector?.(".seite");
    if (!seite) return;
    const art = this._behangArt();
    const namen = this._behangNamen();
    if (art === "markise") {
      // im Editor einer Markise meint „alle Rollläden“ auch die Rollläden, die es daneben gibt
      const daneben = ["bearbeiten", "assistent"].includes(this._ansicht) && (this._liste || []).some((r) => r.daten.behangtyp !== "markise" && r.id !== this._entwurfId);
      uebersetzeMarkise(seite, namen, !daneben);
      if (daneben) uebersetzeGemischt(seite, namen);
      return;
    }
    if (art === "jalousie") {
      uebersetzeJalousie(seite, namen, !["bearbeiten", "assistent"].includes(this._ansicht));
      return;
    }
    for (const el of seite.querySelectorAll('[data-behang="markise"]')) uebersetzeMarkise(el, namen, true);
    for (const el of seite.querySelectorAll('[data-behang="jalousie"]')) uebersetzeJalousie(el, namen, true);
    if (art === "gemischt") uebersetzeGemischt(seite, namen);
  }

  /** Attribut für Zeilen und Kacheln, die genau einen Behangtyp meinen. */
  _behangMarke(ids) {
    const typen = new Set(ids.map((id) => (this._liste || []).find((r) => r.id === id)?.daten).filter(Boolean).map(behangVon));
    return typen.size === 1 ? ` data-behang="${[...typen][0]}"` : "";
  }

  /** Zustand des Antriebs in Worten; beim Cover einer Markise „ausgefahren/eingefahren“. */
  _coverWort(z, pfad) {
    const markise = pfad === "cover.entity_id" && this._entwurf?.behangtyp === "markise";
    return (markise && MARKISE_ZUSTAND[z.state] && tr(MARKISE_ZUSTAND[z.state].toLowerCase())) || zustandDeutsch(z.state);
  }

  _auswahl(label, pfad, wert, optionen, o = {}) {
    const opts = optionen.map(([v, t]) => `<option value="${esc(v)}" ${v === wert ? "selected" : ""}>${esc(t)}</option>`).join("");
    return `<label class="feld ${o.klasse || ""} ${this._weit(o.hinweis)}"><span class="label">${esc(label)}</span><select data-feld="${esc(pfad)}" data-pfad="${esc(pfad)}" data-typ="auswahl" ${o.gesperrt ? "disabled" : ""}>${opts}</select>${o.voll ? `<span class="auswahl-voll">${esc(o.voll)}</span>` : ""}${this._hinweis(o.hinweis)}</label>`;
  }

  _haken(label, pfad, wert, hinweis = "") {
    return `<label class="haken"><input type="checkbox" data-feld="${esc(pfad)}" data-pfad="${esc(pfad)}" data-typ="haken" ${wert ? "checked" : ""}><span><span class="label">${esc(label)}</span>${this._hinweis(hinweis)}</span></label>`;
  }

  /** Entitäts-Eingabe mit Vorschlägen und Rückmeldung, ob die Entität gefunden wurde. */
  _entitaet(label, pfad, wert, liste, o = {}) {
    let nach = "";
    if (wert) {
      const z = this._hass?.states?.[wert];
      nach = z
        ? `<span class="gefunden">✓ ${esc(this._anzeigeName(wert) || wert)} – ${esc(tr("aktuell „{wert}“", { wert: this._coverWort(z, pfad) }))}</span>`
        : `<span class="fehlt">⚠ ${tr("Entität nicht gefunden")}: ${esc(wert)}</span>`;
      nach += o.nachZusatz || "";
    }
    return this._feld(label, pfad, wert, { ...o, liste, nach, placeholder: o.placeholder || tr("Entität wählen") });
  }

  /** Warnsensoren: je Zeile eine Entität, mit Hinzufügen und Entfernen. ``pfad`` zeigt in ``wurzel``. */
  _warnListe(pfad, wurzel, leerText) {
    const teile = pfad.split(".");
    const letzter = teile.pop();
    const eltern = teile.reduce((o, t) => o[t], wurzel);
    if (!Array.isArray(eltern[letzter])) eltern[letzter] = String(eltern[letzter] || "").split(",").map((t) => t.trim()).filter(Boolean);
    const zeilen = eltern[letzter].map((id, j) => `<div class="warn-zeile">${this._entitaet(tr("Warnsensor {n}", { n: j + 1 }), `${pfad}.${j}`, id, "dl-alle", { nachZusatz: this._ueberschriftZeile(id) })}
      <button class="gefahr klein-knopf" data-aktion="warn-weg" data-liste="${esc(pfad)}" data-j="${j}" title="${tr("Warnsensor entfernen")}" aria-label="${tr("Warnsensor {n} entfernen", { n: j + 1 })}">✕</button></div>`).join("");
    return `<div class="warn-liste">${zeilen || `<p class="hinweis">${esc(leerText)}</p>`}
      <button class="klein-knopf" data-aktion="warn-neu" data-liste="${esc(pfad)}">+ ${tr("Warnsensor hinzufügen")}</button></div>`;
  }

  /** NINA: welche Überschrift zu diesem Warnsensor gehört und was sie gerade sagt. */
  _ueberschriftZeile(entityId) {
    const paar = this._info?.nina_ueberschriften?.[entityId];
    if (!paar) return "";
    if (paar.deaktiviert) return `<span class="fehlt">⚠ ${tr("Überschrift-Sensor ist deaktiviert, die Art der Warnung wird nicht erkannt. Bitte in Home Assistant aktivieren:")} ${esc(paar.ueberschrift)}</span>`;
    const text = this._hass?.states?.[paar.ueberschrift]?.state;
    if (text && !["unavailable", "unknown"].includes(text)) return `<span class="gefunden">✓ ${tr("Überschrift")}: ${tr("„{name}“", { name: esc(text) })}</span>`;
    if (this._hass?.states?.[entityId]?.state === "on") return `<span class="fehlt">⚠ ${tr("Warnung aktiv, aber ohne Überschrift")}: ${esc(paar.ueberschrift)}</span>`;
    return `<span class="gefunden">✓ ${tr("Überschrift zugeordnet (erscheint mit einer Warnung)")}</span>`;
  }

  _warnListeAendern(aktion, daten) {
    const wurzel = this._ansicht === "zentrale" ? this._zentraleEntwurf : this._entwurf;
    const liste = daten.liste.split(".").reduce((o, t) => o[t], wurzel);
    if (aktion === "warn-neu") liste.push("");
    else liste.splice(Number(daten.j), 1);
    if (this._ansicht !== "zentrale") this._ungespeichert = true;
    this._zeichne();
  }

  /** Kasten „Antriebswerte unvollständig“ mit dem Weg zur Messfahrt. */
  _htmlFahrverhaltenOffen(e) {
    const offen = fahrverhaltenOffen(e.cover);
    if (!offen.length) return "";
    const knopf = this._entwurfId && this._ansicht === "bearbeiten" && this._tab !== "testen"
      ? ` <button class="klein-knopf" data-aktion="zum-antriebstest">${tr("🔧 Zur Messfahrt")}</button>`
      : "";
    return `<div class="meldung warn" data-fahrverhalten-offen><b>${tr("Antriebswerte unvollständig:")}</b>
      <ul class="fv-offen">${offen.map((x) => `<li>${esc(tr(x))}</li>`).join("")}</ul>
      <div class="klein">${tr("Am einfachsten mit der Messfahrt (Reiter „Testen“) ermitteln und die Vorschläge übernehmen. Solange etwas offen ist, lässt sich der Probebetrieb nicht ausschalten.")}</div>${knopf}</div>`;
  }

  /** Zeigt, was Home Assistant über das gewählte Cover meldet, und warnt bei fehlender Fahrzeit. */
  _fahigkeitenInfo(e) {
    const eid = e.cover.entity_id;
    const z = this._hass?.states?.[eid];
    let kasten = `🔎 ${tr("Wähle zuerst das Cover aus – dann zeigt Shuttermind hier, was es kann.")}`;
    if (z) {
      const f = Number(z.attributes?.supported_features) || 0;
      // Das Gelernte gehört zum gespeicherten Cover, nicht zu einem gerade neu eingetippten
      const gespeichert = this._liste.find((r) => r.id === this._entwurfId);
      const gesehen = ["opening", "closing"].includes(z.state) ||
        (gespeichert?.daten?.cover?.entity_id === eid && !!gespeichert.fahrstatus_gesehen);
      const zeile = (name, wahl, klasse, text) => {
        const fest = wahl && wahl !== "auto" ? ` <span class="fest">· ${tr(wahl === "ja" ? "von dir festgelegt: ja" : "von dir festgelegt: nein")}</span>` : "";
        return `<li><span class="merkmal">${tr(name)}</span><span><span class="${klasse}">${text}</span>${fest}</span></li>`;
      };
      const kann = (bit) => (f & bit ? ["gefunden", tr("✓ ja")] : ["fehlt", tr("✗ nein")]);
      const zeilen = [
        zeile(tr("Position anfahrbar"), e.cover.position, ...kann(4)),
        zeile(tr("Stopp möglich"), e.cover.stopp, ...kann(8)),
        zeile(tr("Meldet „öffnet/schließt“"), e.cover.fahrstatus,
          ...(gesehen ? ["gefunden", tr("✓ ja, bei einer Fahrt gesehen")] : ["offen", tr("⏳ noch nicht gesehen")])),
        ...[[1, "Auf"], [2, "Zu"]].filter(([bit]) => !(f & bit)).map(([bit, name]) => zeile(tr(`${name}fahren`), null, ...kann(bit))),
      ];
      const position = z.attributes?.current_position !== undefined
        ? `${tr("Position")} ${esc(z.attributes.current_position)} %` : tr("ohne Positionsrückmeldung");
      kasten = `🔎 ${esc(tr("Home Assistant meldet für „{entity}“ (aktuell „{zustand}“, {position}):", { entity: eid, zustand: this._coverWort(z, "cover.entity_id"), position }))}
        <ul class="erkannt">${zeilen.join("")}</ul>
        ${gesehen ? "" : `<div class="klein">${tr("„öffnet/schließt“ erkennt Shuttermind bei der nächsten Fahrt. Steht hier danach noch immer „noch nicht gesehen“, meldet der Antrieb es nicht: dann unten die Fahrzeit eintragen.")}</div>`}`;
    }
    const ohneStatus = e.cover.fahrstatus === "nein";
    const ohneZeit = !e.cover.fahrzeit_auf_s && !e.cover.fahrzeit_zu_s;
    const warnung = ohneStatus && ohneZeit
      ? `<p class="warn-text">⚠ ${tr("Ohne Fahrstatus und ohne Fahrzeit erkennt Shuttermind laufende Fahrten nicht: Das Raum-Cover zeigt dann nie „öffnet/schließt“ und Handbedienung am Cover wird schlechter erkannt. Trage unten die Fahrzeit ein.")}</p>`
      : "";
    return `<div class="info-hinweis" data-faehigkeiten>${kasten}</div>${warnung}`;
  }

  _datalisten() {
    const liste = (id, domains) => {
      const opts = this._entitaeten(domains)
        .map((eid) => {
          const n = this._anzeigeName(eid);
          return `<option value="${esc(eid)}"${n ? ` label="${esc(n)}"` : ""}></option>`;
        })
        .join("");
      return `<datalist id="${id}">${opts}</datalist>`;
    };
    return (
      liste("dl-cover", ["cover"]) +
      liste("dl-kontakt", ["binary_sensor", "sensor", "cover", "input_boolean", "switch", "event"]) +
      liste("dl-alle", null) +
      liste("dl-sensor", ["sensor"]) +
      liste("dl-wetter", ["weather", "sensor"]) +
      liste("dl-wand", ["event", "button", "input_button", "switch", "input_boolean", "binary_sensor"])
    );
  }

  /** Platzhalter einer Schwelle: der wirksame Wert, falls nur die andere Schwelle des Paars eingetragen ist. */
  _wetterPlatz(art, feld, eigene, basis) {
    const werte = { ...basis };
    const andere = feld === "ausloesen" ? "freigeben" : "ausloesen";
    const gegen = eigene?.[andere];
    if (gesetzt(gegen) && !gesetzt(eigene?.[feld]) && gesetzt(werte[feld])) {
      const nimm = (art === "gewitter") === (feld === "freigeben") ? Math.max : Math.min;
      werte[feld] = nimm(Number(werte[feld]), Number(gegen));
    }
    return werte[feld];
  }

  _zentralPaar(feld, a) {
    const basis = this._info?.zentrale_werte?.ausloeser?.[a.art];
    return basis ? `${tr("zentral")}: ${this._wetterPlatz(a.art, feld, a, basis)}` : tr("zentral");
  }

  _karte(titel, intro, inhalt, o = {}) {
    return `<section class="karte ${o.klasse || ""}${inhalt ? "" : " nur-kopf"}">
      <header>${o.knopf ? '<div class="kopf-mit-knopf">' : ""}<h3>${o.icon ? `<span class="icon">${o.icon}</span>` : ""}${esc(titel)}</h3>${o.knopf ? `${o.knopf}</div>` : ""}${intro ? `<p class="intro">${intro}</p>` : ""}</header>
      ${inhalt ? `<div class="karte-inhalt">${inhalt}</div>` : ""}</section>`;
  }

  // ----- Listenansicht ------------------------------------------------------------------------------------------

  /** Probebetrieb an oder aus, mit Knopf zum Umschalten (im Reiter „Allgemein“ des Rollladens). */
  _htmlProbebetriebZeile(id) {
    const r = (this._liste || []).find((x) => x.id === id);
    if (!r) return "";
    const an = this._testbetriebAn(r);
    const offen = fahrverhaltenOffen(r.daten?.cover).length > 0;
    const knopf = an
      ? `<button class="klein-knopf" data-aktion="testbetrieb-schalten" data-id="${esc(id)}" data-an="0" ${offen ? "disabled" : ""}>${tr("Probebetrieb beenden")}</button>`
      : `<button class="klein-knopf" data-aktion="testbetrieb-schalten" data-id="${esc(id)}" data-an="1">${tr("Probebetrieb einschalten")}</button>`;
    const text = an
      ? (offen ? tr("Probebetrieb: an – der Rollladen berechnet nur und fährt nicht. Beenden geht erst, wenn die Antriebswerte bekannt sind (Reiter „Testen“, Messfahrt).")
        : tr("Probebetrieb: an – der Rollladen berechnet nur und fährt nicht."))
      : tr("Probebetrieb: aus – der Rollladen fährt nach seinen Modi.");
    return `<p class="hinweis" data-testbetrieb-zeile>🔧 ${text} ${knopf}</p>`;
  }

  /** Probebetrieb eines Rollladens ein- oder ausschalten (Schalter des Geräts); Fehler erscheinen als Meldung. */
  async _testbetriebSchalten(id, an) {
    const r = (this._liste || []).find((x) => x.id === id);
    const geraten = r ? ["probebetrieb", "testbetrieb"].map((n) => `switch.${haSlug(r.daten.name)}_${n}`).find((i) => this._hass?.states?.[i]) : "";
    const schalter = r?.entitaeten?.testbetrieb || geraten || "";
    if (!schalter) {
      this._meldung = tr("Der Schalter „Probebetrieb“ ist noch nicht angelegt. Bitte kurz warten und die Seite neu laden.");
      this._zeichne();
      return;
    }
    try {
      await this._hass.callService("switch", an ? "turn_on" : "turn_off", { entity_id: schalter });
      this._meldung = an ? tr("Probebetrieb eingeschaltet.") : tr("Probebetrieb beendet – der Rollladen fährt jetzt nach seinen Modi.");
    } catch (err) {
      this._meldung = fehlertext(err);
    }
    this._zeichne();
  }

  /** Zeile an der Rollladenkarte: fehlt die Messfahrt, oder ist die Antriebswerte bekannt und der Probebetrieb kann aus. */
  _htmlAntriebstestZeile(r) {
    const art = antriebstestStand(r.daten, this._testbetriebAn(r));
    if (art === "fehlt") {
      return `<div class="rk-zeile at-fehlt">🔧 <b>${tr("Messfahrt fehlt")}</b> <span class="klein">${tr("– so weiß Shuttermind, wie der Antrieb meldet und wie lange er fährt.")}</span>
        <button class="klein-knopf" data-aktion="antriebstest-karte" data-id="${esc(r.id)}">${tr("Zur Messfahrt")}</button></div>`;
    }
    if (art === "bereit") return `<div class="rk-zeile at-ok">✓ ${tr("Antriebswerte bekannt")} <span class="klein">${tr("– der Probebetrieb kann beendet werden.")}</span>
        <button class="klein-knopf" data-aktion="testbetrieb-schalten" data-id="${esc(r.id)}" data-an="0">${tr("Probebetrieb beenden")}</button></div>`;
    return "";
  }

  /** Kasten „Noch zu tun“ mit Sprung in die Einstellungen für alle Rollläden. */
  _htmlNochZuTun() {
    const brauchtTemperatur = this._liste.some((x) => (x.daten?.modi || []).some((m) => (m.typ === "hitzeschutz" || m.typ === "wetterschutz") && m.aktiv !== false));
    const zeilen = nochZuTun(this._info?.zentrale_offen, this._liste.length, brauchtTemperatur);
    if (!zeilen.length) return "";
    return `<div class="meldung warn noch-zu-tun" data-noch-zu-tun><b>${tr("Noch zu tun")}</b>
      <ul>${zeilen.map((z) => `<li>${esc(tr(z.text))} <button class="klein-knopf" data-aktion="noch-zu-tun" data-tab="${esc(z.reiter)}">${tr("Jetzt einstellen")}</button></li>`).join("")}</ul></div>`;
  }

  _htmlListe(fehler, meldung) {
    const karten = this._liste
      .map((r) => {
        const d = r.daten;
        const cover = d.cover?.entity_id || "";
        const coverZustand = this._hass?.states?.[cover];
        // in der Reihenfolge der Priorität, samt den Modi aus Gruppen (violett)
        const modi = gemischteReihenfolge(d, this._gruppen, r.id)
          .filter((x) => (x.art === "regel" ? !x.aus : x.modus.aktiv))
          .map((x) => (x.art === "regel"
            ? `<span class="chip chip-gruppe" title="${esc(tr("aus Gruppe „{gruppe}“", { gruppe: x.gruppe.name || x.gruppe.id }))}">${this._regelIcon(x.regel)} ${esc(x.regel.name || tr("Regel"))}</span>`
            : `<span class="chip">${MODUS_INFO[x.modus.typ]?.icon || "•"} ${esc(x.modus.name)}</span>`))
          .join("");
        const status = this._statusZustand(r);
        const wort = !coverZustand ? "" : (d.behangtyp === "markise" && MARKISE_ZUSTAND[coverZustand.state] && tr(MARKISE_ZUSTAND[coverZustand.state].toLowerCase())) || zustandDeutsch(coverZustand.state);
        return `<article class="rollladen-karte" data-id="${esc(r.id)}"${this._behangMarke([r.id])}>
          <div class="rk-kopf"><h3>${esc(d.name)}</h3>${r.hinweise ? `<span class="etikett hinweise" title="${tr("Hinweise zu den Einstellungen – beim Bearbeiten oben zu sehen")}">⚠ ${r.hinweise}</span>` : ""}${{ test: `<span class="etikett laeuft">🔧 ${tr("Test läuft")}</span>` }[this._testLaeuft(r)] || ""}${this._testbetriebAn(r) ? `<span class="etikett warn">${tr("Probebetrieb")}</span>` : `<span class="etikett gruen">${tr("Aktiv")}</span>`}</div>
          <div class="rk-zeile"><span class="zustand-punkt ${esc(punktKlasse(coverZustand?.state))}" title="${esc(coverZustand ? wort : tr("unbekannt"))}"></span>${esc(this._anzeigeName(cover) || cover)}${coverZustand ? ` <span class="klein">· ${esc(wort)}${coverZustand.attributes?.current_position != null ? `, ${coverZustand.attributes.current_position} %` : ""}${d.behangtyp === "jalousie" && coverZustand.attributes?.current_tilt_position != null ? `, ${tr("Lamellen {pos} %", { pos: coverZustand.attributes.current_tilt_position })}` : ""}</span>` : ""}</div>
          ${status ? `<div class="rk-zeile"><span class="klein">${tr("Status")}</span> ${esc(status)}</div>` : ""}
          ${this._htmlAntriebstestZeile(r)}
          <div class="chips">${modi || `<span class="klein">${tr("Keine Modi eingerichtet")}</span>`}</div>
          <div class="rk-knoepfe">
            <button class="primaer" data-aktion="bearbeiten" data-id="${esc(r.id)}">${tr("Bearbeiten")}</button>
            <button class="gefahr klein-knopf" data-aktion="loeschen" data-id="${esc(r.id)}">${tr("Löschen")}</button>
          </div></article>`;
      });
    const arten = [["rollladen", "🏠", tr("Rollläden"), tr("Rollladen")], ["markise", "⛱", tr("Markisen"), tr("Markise")], ["jalousie", "🪟", tr("Jalousien"), tr("Jalousie")]]
      .map(([behang, icon, titel, einzahl]) => ({ behang, icon, titel, einzahl, liste: this._liste.filter((r) => (["markise", "jalousie"].includes(r.daten.behangtyp) ? r.daten.behangtyp : "rollladen") === behang) }));
    const knopf = (a) => `<button class="primaer" data-aktion="assistent" data-wert="${a.behang}" data-behang-wahl>+ ${a.einzahl}</button>`;
    // Markise und Jalousie sind experimentell: neu anlegen nur, wenn das eingeschaltet ist oder es schon eine gibt
    const waehlbar = arten.filter((a) => a.behang === "rollladen" || a.liste.length || this._experimentell());
    const block = (icon, titel, liste, knoepfe, inhalt = `<div class="karten-raster">${liste.map((r) => karten[this._liste.indexOf(r)]).join("")}</div>`) =>
      this._block(icon, titel, this._liste.length ? liste.length : null, "", `<span class="kopf-knoepfe">${knoepfe}</span>`, inhalt);
    const vorhanden = arten.filter((a) => a.liste.length);
    let rolllaeden;
    if (!this._liste.length) rolllaeden = block("🏠", tr("Rollläden"), [], waehlbar.map(knopf).join(""), this._ladeFehlgeschlagen ? this._htmlNichtGeladen() : this._htmlLeer());
    else if (vorhanden.length > 1) {
      // mehrere Blöcke; jeder spricht nur von seinem Behang, Arten ohne Eintrag hängen am ersten
      const ohne = waehlbar.filter((a) => !a.liste.length).map(knopf).join("");
      rolllaeden = vorhanden.map((a, i) => `<div data-behang="${a.behang}">${block(a.icon, a.titel, a.liste, knopf(a) + (i ? "" : ohne))}</div>`).join("");
    } else rolllaeden = block(vorhanden[0].icon, vorhanden[0].titel, vorhanden[0].liste, waehlbar.map(knopf).join(""));
    return `<div class="kopfzeile"><div><h1>Shuttermind</h1>${this._htmlStand()}</div>
        <div class="kopf-knoepfe"><button data-aktion="zentrale">⚙️ ${tr("Einstellungen")}</button></div></div>
      ${fehler}${meldung}
      ${this._htmlNochZuTun()}
      ${rolllaeden}
      ${this._htmlGruppenListe()}`;
  }

  /** Kleine Zeile unter der Überschrift: Version, auf der eigenen Instanz Zwischenstand und fehlender Neustart. */
  _htmlStand() {
    const s = this._stand;
    if (!s || !s.version) return "";
    const teile = ["v" + s.version];
    if (s.dev) teile.push("dev");
    if (s.commit) teile.push(s.commit);
    const hinweis = s.neustart
      ? ` · <b class="stand-neustart">${esc(s.laeuft ? tr("Neustart nötig (läuft noch: {commit})", { commit: s.laeuft }) : tr("Neustart nötig"))}</b>`
      : "";
    return `<div class="klein stand">${esc(teile.join(" · "))}${hinweis}</div>`;
  }

  _htmlNichtGeladen() {
    return `<p><b>${tr("Noch nicht geladen.")}</b> ${tr("Deine Rollläden sind nicht weg, sie konnten gerade nur nicht abgefragt werden.")}</p>
      <p><button class="primaer" data-aktion="neu-laden">${tr("Erneut laden")}</button></p>`;
  }

  _htmlLeer() {
    return `<p><b>${tr("Willkommen bei Shuttermind!")}</b> ${tr("Noch kein Rollladen angelegt. So geht es los:")}</p>
      <ol class="schritte">
        <li><b>${tr("Einstellungen")}</b> ${tr("öffnen: im Reiter „Allgemein“ das Bundesland wählen, im Reiter „Wetter“ den Außentemperatur-Sensor eintragen.")}</li>
        <li><b>+ ${tr("Rollladen")}</b>: ${tr("Der Assistent fragt der Reihe nach, was der Rollladen können soll.")}</li>
        <li>${tr("Neue Rollläden starten im <b>Probebetrieb</b>: Es wird berechnet und angezeigt, aber noch nicht gefahren.")}</li>
      </ol>`;
  }

  // ----- Einrichtungsassistent ------------------------------------------------------------------------------------

  async _assistentStart(behang = "rollladen") {
    this._entwurf = this._leererBehang(behang);
    this._entwurfId = null;
    this._as = { weg: null, schritt: "start", nein: {}, gemerkt: {}, zuordnung: {}, vorlage: null, hinweis: "", neueId: null };
    this._fehler = [];
    this._meldung = "";
    this._ungespeichert = false;
    this._unterTab = {};
    this._hvTag = 0;
    this._hvStelle = null;
    this._ansicht = "assistent";
    this._zeichne();
    try {
      this._asZentrale = (await this._ws("zentrale")).einstellungen || {};
    } catch (_err) {
      this._asZentrale = null; // dann gibt es nur keine Hinweise auf fehlende zentrale Angaben
    }
    if (this._ansicht === "assistent") this._zeichne();
  }

  _asSchritte() {
    return ["antrieb", "fenster", "zeit", "manuell", "schlummer", "hitze", "wetter", "begrenzer", "sonder", "reihenfolge", "pruefen"];
  }

  /** Entitäten aus der Vorlage, die in diesem Schritt vorkommen: dafür muss man sich ausdrücklich entscheiden. */
  _asSchrittEntitaeten(schritt = this._as.schritt) {
    const a = this._as;
    if (!a.vorlage) return [];
    const e = this._entwurf;
    const typ = AS_TYPEN[schritt];
    let teil = null;
    if (schritt === "fenster") teil = { kontakte: e.kontakte, sperr_entity: e.sperr_entity };
    else if (typ) teil = { modi: e.modi.filter((m) => m.typ === typ) };
    return teil ? raumEntitaeten(teil).filter((x) => a.vorlage.ids.includes(x.entity_id)) : [];
  }

  /** „Leer anfangen“ (vorlageId leer) oder Kopie eines vorhandenen Rollladens. */
  _asWaehle(vorlageId) {
    const a = this._as;
    a.nein = {};
    a.gemerkt = {};
    a.zuordnung = {};
    a.vorlage = null;
    if (vorlageId) {
      const vorlage = this._liste.find((r) => r.id === vorlageId);
      if (!vorlage) return;
      this._entwurf = this._entwurfAus(vorlage.daten);
      a.vorlage = { name: vorlage.daten.name, geometrie: {} };
      this._entwurf.name = "";
      this._entwurf.anzeigename = "";
      // Antrieb, Fahrzeiten und Antriebswerte gehören nicht zur Kopie: das klärt die Messfahrt des neuen Antriebs
      this._entwurf.cover = { ...leererRollladen().cover };
      this._entwurf.testbetrieb = true;
      for (const m of this._entwurf.modi) {
        const g = m.einstellungen.geometrie;
        if (!g) continue;
        a.vorlage.geometrie[m.id] = { ausrichtung: g.ausrichtung, neigung: g.neigung };
        g.ausrichtung = null; // jedes Fenster zeigt woanders hin
        g.verschattungen = [];
      }
      a.vorlage.ids = raumEntitaeten(this._entwurf).map((x) => x.entity_id);
      a.vorlage.kontakte = this._entwurf.kontakte.length > 0;
      for (const [schritt, typ] of Object.entries(AS_TYPEN)) a.nein[schritt] = !this._entwurf.modi.some((m) => m.typ === typ);
      a.nein.fenster = !a.vorlage.kontakte;
      a.weg = "kopie";
    } else {
      this._entwurf = this._leererBehang(this._entwurf?.behangtyp);
      a.weg = "leer";
    }
    a.schritt = "antrieb";
    this._ungespeichert = true;
    this._zeichne();
  }

  _asEndstand() {
    return this._as.weg === "kopie" ? kopieAnwenden(this._entwurf, [], this._as.zuordnung) : this._entwurf;
  }

  /** Was am aktuellen Schritt noch fehlt (leer = weiter). */
  _asFehlt() {
    const e = this._entwurf;
    const a = this._as;
    const fehlt = [];
    if (a.schritt === "antrieb") {
      if (!String(e.name || "").trim()) fehlt.push(tr("Bitte einen Namen eintragen."));
      if (!e.cover.entity_id) fehlt.push(tr("Bitte den Rollladen (Cover) wählen."));
    }
    if (a.schritt === "fenster" && e.kontakte.some((k) => !k.entity_id)) fehlt.push(tr("Bitte den Sensor wählen oder „Nein“ antippen."));
    if (a.schritt === "wetter" && e.modi.some((m) => m.typ === "wetterschutz" && !m.einstellungen.ausloeser.some((x) => x.aktiv))) fehlt.push(tr("Bitte mindestens einen Auslöser einschalten oder „Nein“ antippen."));
    if (a.schritt === "begrenzer") {
      for (const m of e.modi.filter((x) => x.typ === "begrenzer")) {
        if ((m.einstellungen.bedingung?.konditionen || []).some((k) => !k.entity_id)) fehlt.push(tr("„{name}“: Bei der Bedingung fehlt die Entität.", { name: m.name }));
      }
    }
    const leer = fehlendeAngaben(e, a.schritt);
    if (leer.length) fehlt.push(tr("Bitte noch ausfüllen: {felder}.", { felder: leer.join(", ") }));
    const offen = this._asSchrittEntitaeten().filter((x) => a.zuordnung[x.entity_id] === undefined || a.zuordnung[x.entity_id] === "");
    if (offen.length) fehlt.push(tr("Noch {n} aus der Vorlage ohne Angabe: wählen, „wie Vorlage“ oder „weglassen“.", { n: offen.length }));
    return fehlt;
  }

  _asBlaettern(richtung) {
    const a = this._as;
    if (richtung > 0) {
      const fehlt = this._asFehlt();
      if (fehlt.length) {
        this._fehler = fehlt;
        this._zeichne();
        return;
      }
    }
    this._fehler = [];
    const schritte = this._asSchritte();
    const neu = schritte.indexOf(a.schritt) + richtung;
    a.schritt = neu < 0 ? "start" : schritte[Math.min(neu, schritte.length - 1)];
    this._zeichne();
  }

  _asAntwort(ja) {
    const a = this._as;
    const e = this._entwurf;
    const typ = AS_TYPEN[a.schritt];
    a.nein[a.schritt] = !ja;
    this._fehler = [];
    if (a.schritt === "fenster") {
      if (!ja) {
        if (e.kontakte.length) a.gemerkt.fenster = { kontakte: e.kontakte, fensterzustaende: e.fensterzustaende };
        e.kontakte = [];
        e.fensterzustaende = [];
      } else if (!e.kontakte.length) {
        Object.assign(e, a.gemerkt.fenster || {
          kontakte: [{ id: "fenster", name: tr("Fenster"), entity_id: "", typ: "kontakt" }],
          fensterzustaende: [{ id: "offen", name: tr("Offen"), verknuepfung: "und", bedingungen: [{ kontakt_id: "fenster", ist: "offen" }], verhalten: { aktion: "position", wert: null } }],
        });
      }
    } else if (typ) {
      if (!ja) {
        const weg = e.modi.map((m, i) => [i, m]).filter(([, m]) => m.typ === typ);
        if (weg.length) a.gemerkt[typ] = weg;
        e.modi = e.modi.filter((m) => m.typ !== typ);
      } else if (!e.modi.some((m) => m.typ === typ)) {
        if (a.gemerkt[typ]) for (const [i, m] of a.gemerkt[typ]) e.modi.splice(i, 0, m); // an die alte Stelle der Reihenfolge
        else modusEinreihen(e.modi, passeModusAnBehang(leererModus(typ, e.modi.map((m) => m.id)), e.behangtyp, e.montage));
      }
    }
    this._ungespeichert = true;
    this._zeichne();
  }

  _asBegrenzerNeu(art) {
    const e = this._entwurf;
    const vorgabe = { fest: [tr("Mittagsschlaf"), { art: "fest", fest_position: 10 }], grenzen: [tr("Haustierschutz"), { art: "grenzen", min_position: 15 }], sperre: [tr("Frostsperre"), { art: "sperre" }] }[art];
    if (!vorgabe) return;
    const modus = leererModus("begrenzer", e.modi.map((m) => m.id));
    modus.name = vorgabe[0];
    modus.start_an = art !== "fest"; // „Schlafen“ schaltet man erst beim Schlafengehen ein
    Object.assign(modus.einstellungen, vorgabe[1]);
    modusEinreihen(e.modi, modus);
    this._ungespeichert = true;
    this._zeichne();
  }

  async _asAnlegen() {
    this._fehler = [];
    try {
      const daten = this._bereinigt(this._asEndstand());
      const antwort = await this._ws("speichern", { daten });
      if (!antwort.ok) {
        this._fehler = antwort.fehler;
      } else {
        this._liste = (await this._ws("liste")).rollladen;
        this._as.neueId = antwort.id;
        this._as.schritt = "fertig";
        this._ungespeichert = false;
      }
    } catch (err) {
      this._fehler = [`${tr("Anlegen fehlgeschlagen")}: ${fehlertext(err)}`];
    }
    this._zeichne();
  }

  _asGeaendert(el) {
    const art = el.getAttribute("data-as");
    const id = el.getAttribute("data-id");
    if (art === "zuordnung") {
      if (el.value) this._as.zuordnung[id] = el.value.trim();
      else delete this._as.zuordnung[id];
    }
    this._zeichne();
  }

  _asJaNein(frage, hinweis, ja) {
    const nein = this._as.nein[this._as.schritt];
    return `<h3 class="as-frage">${esc(frage)}</h3>${hinweis ? `<p class="hinweis">${esc(hinweis)}</p>` : ""}
      <div class="as-janein"><button class="${ja ? "primaer" : ""}" data-aktion="as-ja" aria-pressed="${!!ja}">${tr("Ja")}</button>
        <button class="${!ja && nein ? "primaer" : ""}" data-aktion="as-nein" aria-pressed="${!ja && !!nein}">${tr("Nein")}</button></div>`;
  }

  /** Hinweis, wenn zentrale Angaben fehlen, die ein Schritt braucht (blockiert nicht). */
  _asZentraleFehlt(felder) {
    const z = this._asZentrale;
    if (!z) return "";
    const fehlt = felder.filter(([k]) => !z[k] || (Array.isArray(z[k]) && !z[k].length)).map(([, name]) => name);
    return fehlt.length ? `<div class="meldung warn">${tr("In den <b>Einstellungen für alle Rollläden</b> fehlt noch: {felder}. Du kannst trotzdem weitermachen und es später nachtragen.", { felder: esc(fehlt.join(", ")) })}</div>` : "";
  }

  /** Zentrale Sensoren, die die eingeschalteten Auslöser brauchen (eigene Sensoren des Modus zählen). */
  _asWetterSensoren() {
    const e = this._entwurf.modi.find((m) => m.typ === "wetterschutz")?.einstellungen;
    if (!e) return [];
    const an = (art) => e.ausloeser.some((a) => a.art === art && a.aktiv);
    const felder = [];
    // Hört der Auslöser auf Warnungen und gibt es Warnsensoren, braucht er keinen Messsensor
    const warnsensoren = e.warn_entities?.length || this._asZentrale?.wetter_warn_entities?.length;
    const messen = (art) => an(art) && !(warnsensoren && e.ausloeser.some((a) => a.art === art && a.bei_warnung));
    if (messen("sturm") && !e.boeen_entity) felder.push(["wetter_boeen_entity", tr("Windböen")]);
    if (messen("regen") && !e.regen_entity) felder.push(["wetter_regen_entity", tr("Niederschlagsrate")]);
    if (messen("gewitter") && !e.blitz_entity) felder.push(["wetter_blitz_entity", tr("Blitzentfernung")]);
    const hagel = (x) => x?.wetter_hagel_entity || x?.wetter_warn_entities?.length;
    if (an("hagel") && !e.hagel_entity && !e.warn_entities?.length && !hagel(this._asZentrale)) felder.push(["wetter_hagel_entity", tr("Hagelwarnung")]);
    return felder;
  }

  /** Die Karten eines Modus, wie im Editor; was selten gebraucht wird, steckt in „Weitere Einstellungen“. */
  _asModusKarten(i, m, weitere = []) {
    const alles = {
      zeit: () => this._htmlZeit(i, m), manuell: () => this._htmlManuell(i, m), schlummer: () => this._htmlSchlummer(i, m),
      hitzeschutz: () => this._htmlHitzeschutz(i, m), wetterschutz: () => this._htmlWetterschutz(i, m),
      begrenzer: () => this._htmlBegrenzer(i, m), sonderzeitraum: () => this._htmlSonderzeitraum(i, m),
    }[m.typ]();
    const teil = alles.assistent ? { ...alles, ...alles.assistent } : alles;
    const offen = this._offen[`as-${m.id}`];
    const mehr = weitere.filter((k) => teil.panels[k]);
    return this._asOhneReiter(`<div class="stapel">${teil.allgemein || ""}${Object.keys(teil.panels).filter((k) => !mehr.includes(k)).map((k) => teil.panels[k]).join("")}
      ${mehr.length ? `<details class="fein-details" data-abschnitt="as-${esc(m.id)}" ${offen ? "open" : ""}><summary>${tr("Weitere Einstellungen")}: ${esc(mehr.map((k) => teil.reiter.find(([r]) => r === k)?.[1] || k).join(", "))} <span class="klein">${tr("(optional)")}</span></summary><div class="stapel">${mehr.map((k) => teil.panels[k]).join("")}</div></details>` : ""}</div>`);
  }

  _asOhneReiter(html) {
    if (SPRACHE !== "de") {
      return html.replace(/(?:“Wall switches” tab|[Tt]ab “Wall switches”)/g, "“Wall switches” section below")
        .replace(/(?:“Stays closed” tab|[Tt]ab “Stays closed”)/g, "“More settings” section")
        .replace(/“General” tab/g, "“General” tab of the editor later")
        .replace(/“Window” tab/g, "“Window” step");
    }
    return html.replace(/Reiter „Wandschalter“/g, "weiter unten unter „Wandschalter“")
      .replace(/Reiter „Bleibt zu“/g, "unter „Weitere Einstellungen“")
      .replace(/Reiter „Allgemein“/g, "später im Editor unter „Allgemein“")
      .replace(/aus dem Reiter „Fenster“/g, "aus dem Schritt „Fenster“");
  }

  _asModusSchritt(typ, frage, hinweis, weitere, vorab = "") {
    const treffer = this._entwurf.modi.map((m, i) => [m, i]).filter(([m]) => m.typ === typ);
    const karten = treffer.map(([m, i]) => `${treffer.length > 1 ? `<h4>${esc(m.name)}</h4>` : ""}${this._asModusKarten(i, m, weitere)}`).join("");
    return `${this._asJaNein(frage, hinweis, treffer.length > 0)}${treffer.length ? vorab + karten : ""}`;
  }

  /** Zeit-Schritt: gilt der Modus auch im Sommer? (Der Sommer-Plan ist zunächst aus.) */
  _asSommerFrage() {
    const zeiten = this._entwurf.modi.map((m, i) => [m, i]).filter(([m]) => m.typ === "zeit");
    return zeiten.map(([m, i]) => {
      const e = m.einstellungen;
      const wie = !!e.sommer_wie_winter;
      const aus = !wie && !e.plaene.sommer.aktiv;
      return `<div class="as-block">${this._haken(tr("Im Sommer genauso fahren (Sommer-Plan wie Winter-Plan)"), `modi.${i}.einstellungen.sommer_wie_winter`, wie, tr("Sonst gilt im Sommer der eigene Sommer-Plan (siehe Reiter unten)."))}
        ${aus ? `<p class="meldung warn">${tr("Der Sommer-Plan ist ausgeschaltet: Im Sommer fährt dieser Modus nicht. Schalte ihn unten im Reiter „Sommer-Plan“ ein oder setze den Haken oben.")}</p>` : ""}</div>`;
    }).join("");
  }

  _bestaetigenWahl(basis, m) {
    const wie = (m.karte_bestaetigen || "nein") === "nein" ? "" : this._auswahl(tr("Wie bestätigen"), `${basis}.karte_bestaetigen_art`, m.karte_bestaetigen_art || "tippen",
      [["tippen", tr("Zweimal tippen (innerhalb von 2 Sekunden)")], ["dialog", tr("Nachfragen (Dialog)")], ["beides", tr("Zweimal tippen und dann nachfragen")]]);
    return this._auswahl(tr("Beim Schalten in der Karte bestätigen"), `${basis}.karte_bestaetigen`, m.karte_bestaetigen || "nein",
      [["nein", tr("Nein")], ["aus", tr("Beim Ausschalten")], ["ein", tr("Beim Einschalten")], ["immer", tr("Immer")]],
      { hinweis: tr("Gegen versehentliches Antippen in der Rollladen- und Gruppenkarte. Geräteseite und Automationen schalten weiter direkt.") }) + wie;
  }

  /** Soll der Schalter der Grenze/Sperre nach dem Anlegen ein- oder ausgeschaltet sein? */
  _asStartAn(m, i) {
    const an = m.start_an !== false;
    const knopf = (wert, text) => `<button class="klein-knopf ${an === wert ? "primaer" : ""}" data-aktion="as-start-an" data-i="${i}" data-wert="${wert ? "an" : "aus"}" aria-pressed="${an === wert}">${text}</button>`;
    return `<div class="as-schalter"><b>${esc(tr("Soll „{name}“ nach dem Anlegen ein- oder ausgeschaltet sein?", { name: m.name }))}</b>
      <div class="as-janein">${knopf(true, tr("Ein"))}${knopf(false, tr("Aus"))}</div>
      <span class="hinweis">${an ? tr("Er wirkt sofort (mit Bedingung: sobald sie erfüllt ist).") : tr("Er wirkt erst, wenn du seinen Schalter einschaltest (Karte, Gerät oder Automation).")}</span>
      ${this._haken(tr("In der Karte immer sichtbar"), `modi.${i}.karte_immer`, m.karte_immer, tr("Sonst liegt der Schalter hinter dem Zahnrad."))}
      <div class="raster">${this._bestaetigenWahl(`modi.${i}`, m)}</div></div>`;
  }

  _asMehrfach(typ, knoepfe, weitere = []) {
    const e = this._entwurf;
    const liste = e.modi
      .map((m, i) => [m, i])
      .filter(([m]) => m.typ === typ)
      .map(([m, i]) => `<div class="as-block"><div class="raster">${this._feld(tr("Name"), `modi.${i}.name`, m.name)}</div>
        ${this._asModusKarten(i, m, weitere)}
        ${typ === "begrenzer" ? this._asStartAn(m, i) : ""}
        <button class="gefahr klein-knopf" data-aktion="as-modus-weg" data-i="${i}">${esc(tr("„{name}“ entfernen", { name: m.name }))}</button></div>`)
      .join("");
    return `${liste}<div class="as-janein">${knoepfe}</div>`;
  }

  /** Beim Kopieren: je Entität der Vorlage wählen, übernehmen oder weglassen. */
  _asZeilenVorlage(schritt) {
    const a = this._as;
    const reihen = this._asSchrittEntitaeten(schritt).map((x) => {
      const wert = a.zuordnung[x.entity_id];
      const id = esc(x.entity_id);
      return `<div class="zeile-karte"><b>${esc(x.verwendungen.join(", "))}</b>
        <span class="klein">${tr("In der Vorlage:")} ${this._anzeigeName(x.entity_id) && this._anzeigeName(x.entity_id) !== x.entity_id ? `${esc(this._anzeigeName(x.entity_id))} (${id})` : id}</span>
        <input type="text" list="dl-alle" data-as="zuordnung" data-id="${id}" aria-label="${esc(x.verwendungen.join(", "))}" placeholder="${wert === null ? tr("wird weggelassen") : tr("Entität für diesen Raum")}" value="${esc(wert || "")}">
        <div class="as-janein"><button class="klein-knopf ${wert === x.entity_id ? "primaer" : ""}" data-aktion="as-vorlage" data-id="${id}">${tr("wie Vorlage")}</button>
          <button class="klein-knopf ${wert === null ? "primaer" : ""}" data-aktion="as-weglassen" data-id="${id}">${tr("weglassen")}</button></div></div>`;
    }).join("");
    return reihen && `<div class="as-raum"><h4>${tr("Was gehört zu diesem Raum?")}</h4>
      <p class="hinweis">${tr("Nichts wird stillschweigend übernommen. „Weglassen“ entfernt Kontakt, Taste oder Bedingung.")}</p>${reihen}</div>`;
  }

  _asInhalt(schritt) {
    const inhalt = this._asSchrittInhalt(schritt);
    if (!this._as.vorlage || !this._as.weg) return inhalt;
    return `${this._asZeilenVorlage(schritt)}${inhalt}`;
  }

  /** Nach dem Zeichnen: Felder der Karten zeigen die oben gewählte Entität statt der aus der Vorlage. */
  _asZeigeZuordnung() {
    const z = this._as?.zuordnung;
    if (this._ansicht !== "assistent" || !this._as.vorlage || !z) return;
    const offen = this._asSchrittEntitaeten().map((x) => x.entity_id);
    this._root.querySelectorAll("input[data-pfad]").forEach((el) => {
      const alt = el.value;
      const entschieden = Object.prototype.hasOwnProperty.call(z, alt);
      if (entschieden ? z[alt] === alt : !offen.includes(alt)) return;
      el.value = (entschieden && z[alt]) || ""; // ohne Entscheidung oben bleibt das Feld leer
      if (entschieden && z[alt] === null) el.placeholder = tr("wird weggelassen");
      else if (!entschieden) el.placeholder = tr("oben wählen");
      el.closest(".feld")?.querySelectorAll(".gefunden, .fehlt").forEach((x) => x.remove());
    });
  }

  _asSchrittInhalt(schritt) {
    const e = this._entwurf;
    const a = this._as;
    if (schritt === "start") {
      // als Vorlage taugt nur derselbe Behang
      const vorlagen = this._liste.filter((r) => behangVon(r.daten) === behangVon(e)).map((r) => `<button data-aktion="as-start" data-wert="${esc(r.id)}">📋 ${esc(tr("Wie „{name}“", { name: r.daten.name }))}</button>`).join("");
      return `<h3 class="as-frage">${tr("Womit möchtest du anfangen?")}</h3>
        <p class="hinweis">${tr("Der Assistent stellt kurze Fragen, in der Regel etwa 5 Minuten. Angelegt wird erst ganz am Ende mit „Anlegen“; bis dahin kannst du jederzeit zurück. Eine Regel, die dem Rollladen sagt, was er tun soll (z. B. Zeit, Hitzeschutz, Wetterschutz), heißt hier „Modus“; der Assistent fragt sie der Reihe nach ab.")}</p>
        ${vorlagen ? `<p class="hinweis">${tr("Eine Vorlage wird einmalig kopiert; spätere Änderungen dort wirken nicht auf den neuen Rollladen. Du gehst dieselben Schritte durch wie bei den geführten Fragen, nur schon ausgefüllt.")}</p><div class="as-janein">${vorlagen}</div>` : ""}
        <div class="as-janein"><button class="primaer" data-aktion="as-start" data-wert="">${tr("✨ Geführte Fragen")}</button>
          <button data-aktion="neu">${tr("Ohne Assistent (leeres Formular)")}</button></div>`;
    }
    if (schritt === "antrieb") {
      const benutzt = this._liste.find((r) => e.cover.entity_id && r.daten.cover?.entity_id === e.cover.entity_id);
      return `<h3 class="as-frage">${tr("Welcher Rollladen?")}</h3>
        <div class="raster">
          ${this._entitaet(tr("Rollladen (Cover)"), "cover.entity_id", e.cover.entity_id, "dl-cover")}
          ${benutzt ? `<div class="meldung warn" style="grid-column: 1 / -1">${esc(tr("Dieses Cover wird schon von „{name}“ gesteuert. Zwei Behänge auf einem Antrieb arbeiten gegeneinander.", { name: benutzt.daten.name }))}</div>` : ""}
          ${this._feld(tr("Name"), "name", e.name, { hinweis: tr("So heißt der Rollladen in Shuttermind, z. B. „Wohnzimmer links“.") })}
          ${this._feld(tr("Anzeigename in den Karten"), "anzeigename", e.anzeigename, { placeholder: e.name || "", hinweis: tr("Leer = wie „Name“. Gilt nur in den Karten; Gerät, Entitäten und Panel behalten den Namen.") })}
          ${this._feld(tr("Standardposition (Pflicht)"), "standardposition", e.standardposition, { typ: "prozent", min: 0, max: 100, hinweis: tr("Pflicht. Die Position, auf der der Rollladen steht, wenn kein Modus etwas anderes will, z. B. tagsüber nach dem Auffahren. 100 % = ganz auf, so wird niemand ausgesperrt.") })}
        </div>
        ${this._htmlBehang(e)}
        <div class="raster thema">${this._htmlHandbedienung(e)}</div>
        <details class="fein-details" data-abschnitt="as-fahren" ${this._offen["as-fahren"] ? "open" : ""}><summary>${tr("Weitere Einstellungen zum Fahren")} <span class="klein">${tr("(optional)")}</span></summary>
          <div class="stapel"><section class="karte"><div class="karte-inhalt">${this._htmlFahrFelder(e)}</div></section></div></details>`;
    }
    if (schritt === "fenster") {
      const k = e.kontakte[0];
      let felder = "";
      if (k) {
        if (!a.vorlage?.kontakte) asFensterZustaende(e);
        const mehrere = e.kontakte.length > 1;
        felder = `${e.kontakte.map((x, i) => `<div class="raster as-kontakt">
          ${mehrere ? this._feld(tr("Name"), `kontakte.${i}.name`, x.name, { hinweis: tr("z. B. Tür oder Fenster links") }) : ""}
          ${this._entitaet(mehrere ? tr("Sensor „{name}“", { name: x.name }) : tr("Sensor"), `kontakte.${i}.entity_id`, x.entity_id, "dl-kontakt")}
          ${this._auswahl(tr("Art des Sensors"), `kontakte.${i}.typ`, x.typ, [["kontakt", tr("Kontakt (zu / offen)")], ["griff", tr("Griff (zu / gekippt / offen)")]])}
          ${mehrere ? `<p><button class="klein-knopf gefahr" data-aktion="as-kontakt-weg" data-i="${i}">${tr("Sensor entfernen")}</button></p>` : ""}</div>`).join("")}
          <p><button class="klein-knopf" data-aktion="as-kontakt-neu">${tr("+ Weiterer Sensor")}</button>${mehrere ? ` <span class="klein">${tr("Das Fenster gilt als offen, sobald einer der Sensoren offen ist (gekippt, sobald ein Griff gekippt und keiner offen ist).")}</span>` : ""}</p>
          ${e.fensterzustaende.map((z, i) => `<p class="as-zustand"><b>${esc(tr("Bei „{zustand}“", { zustand: z.name }))}:</b></p>${this._aktionsFelder(`fensterzustaende.${i}.verhalten`, z.verhalten, FENSTER_AKTIONEN, tr("Rollladen"), false)}`).join("")}
          ${e.fensterzustaende.some((z) => z.verhalten?.aktion === "ignorieren") ? `<div class="fv-block">${fensterNichtsWarnung()}</div>` : ""}`;
      }
      return `${this._asJaNein(tr("Gibt es einen Fenster- oder Türkontakt?"), tr("Damit der Rollladen z. B. bei offener Terrassentür nicht zufährt. Hat das Fenster mehrere Sensoren (z. B. Tür und Fenster), trage alle ein."), !!k)}${felder}`;
    }
    if (schritt === "zeit") return this._asModusSchritt("zeit", tr("Soll der Rollladen abends zu- und morgens auffahren?"), tr("Winter- und Sommer-Plan werden getrennt eingeschaltet. Morgens endet das Zufahren, dann übernimmt die Standardposition ({position} %); „Selbst auffahren (statt Standardposition)“ braucht es nur für eine andere Position.", { position: proz(e.standardposition) }), ["bedingung"], this._asSommerFrage());
    if (schritt === "manuell") return this._asModusSchritt("manuell", tr("Soll Bedienung von Hand die Automatik pausieren?"), tr("Sonst überschreibt die Automatik, was du von Hand eingestellt hast."), ["spielschutz"]);
    if (schritt === "schlummer") return this._asModusSchritt("schlummer", tr("Soll der Rollladen z. B. in der Früh zubleiben, bis ihn jemand von Hand öffnet?"), tr("Anders als der Zeitplan geht er morgens nicht von selbst auf: Der Schlummermodus fährt zur Zeit zu, die du gleich einstellst, und bleibt zu, bis jemand ihn aufhebt (z. B. durch Öffnen von Hand) – auch wenn andere Modi auffahren würden."), ["latch"]);
    if (schritt === "hitze") {
      const geometrie = e.modi.filter((m) => m.typ === "hitzeschutz" && a.vorlage?.geometrie[m.id])
        .map((m) => `<div class="info-hinweis">🖼 ${tr("<b>Ausrichtung und Verschattungen sind leer</b>, weil jedes Fenster anders liegt. Vorlage: Ausrichtung {wert}. Bitte unten in der Karte „Das Fenster“ prüfen, auch die Fensterbreite.", { wert: a.vorlage.geometrie[m.id].ausrichtung == null ? tr("nicht angegeben") : `${esc(a.vorlage.geometrie[m.id].ausrichtung)}°` })}</div>`).join("");
      return `<div data-hitze>${this._asModusSchritt("hitzeschutz", tr("Soll bei Hitze und Sonne beschattet werden?"), tr("Dafür braucht Shuttermind einen Helligkeitssensor (Lux) und die Außentemperatur; beide gelten für alle Rollläden und werden nur einmal eingetragen (Einstellungen → Reiter „Wetter“). Ohne sie fährt dieser Modus nie."), ["helligkeit", "zeiten", "wetter"],
        `${this._asZentraleFehlt([["lux_entity", tr("Lux-Sensor")], ["aussentemperatur_entity", tr("Außentemperatur")]])}${geometrie}`)}</div>`;
    }
    if (schritt === "wetter") {
      return this._asModusSchritt("wetterschutz", tr("Soll bei Sturm, Regen, Gewitter oder Hagel geschützt werden?"), tr("Dafür braucht es mindestens einen Wettersensor (z. B. Wind, Regen oder eine Warnung); sie gelten für alle Rollläden und werden nur einmal eingetragen (Einstellungen → Reiter „Wetter“). Ohne Sensor löst der Schutz nie aus."), ["sensoren"],
        this._asZentraleFehlt(this._asWetterSensoren()));
    }
    if (schritt === "begrenzer") {
      return `<h3 class="as-frage">${tr("Gibt es etwas, das den Rollladen begrenzen soll?")}</h3>
        <p class="hinweis">${tr("Mehrere sind möglich. Wenn nichts davon passt, einfach „Weiter“.")}</p>
        <ul class="hinweis"><li>${tr("Mittagsschlaf: hält zu bestimmten Zeiten eine feste Position (z. B. 30 %).")}</li><li>${tr("Haustier / Lüften: begrenzt den Rollladen auf einen Bereich, z. B. nie ganz zu.")}</li><li>${tr("Frost: sperrt automatische Fahrten, solange es friert.")}</li></ul>
        <p class="hinweis">${tr("Jede Grenze/Sperre kann zusätzlich an eine Bedingung geknüpft werden: eine Entität wie ein Licht, ein Türschloss oder die Anwesenheit. Dann wirkt sie nur, solange die Bedingung erfüllt ist. Du stellst das nach dem Hinzufügen unter „Wann wirkt die Grenze/Sperre?“ ein.")}</p>
        ${this._asMehrfach("begrenzer", `<button data-aktion="as-begrenzer" data-wert="fest">${tr("+ Mittagsschlaf (feste Position)")}</button>
          <button data-aktion="as-begrenzer" data-wert="grenzen">${tr("+ Haustier / Lüften (Grenze)")}</button>
          <button data-aktion="as-begrenzer" data-wert="sperre">${tr("+ Frost (Sperre)")}</button>`)}`;
    }
    if (schritt === "sonder") {
      return `<h3 class="as-frage">${tr("Gibt es Sonderzeiträume?")}</h3>
        <p class="hinweis">${tr("Zum Beispiel Weihnachten: abends länger offen. Wenn nicht, einfach „Weiter“.")}</p>
        ${this._asMehrfach("sonderzeitraum", `<button data-aktion="as-sonder">${tr("+ Sonderzeitraum")}</button>`)}`;
    }
    if (schritt === "reihenfolge") {
      const modi = e.modi;
      return `<h3 class="as-frage">${tr("In welcher Reihenfolge gelten die Modi?")}</h3>
        <p class="hinweis">${tr("Ein <b>Modus</b> ist eine Regel, die dem Rollladen sagt, was er tun soll (z. B. Zeit, Hitzeschutz, Wetterschutz). Wollen mehrere gleichzeitig etwas, gewinnt der oberste. Die Vorbelegung passt für die meisten Räume; zum Ändern am Griff ⠿ ziehen oder mit ▲▼ verschieben.")}</p>
        ${hitzeVerdeckt(modi) ? hitzeVerdecktWarnung() : ""}
        ${modi.length ? `<ol class="reihenfolge" data-reihenfolge>${modi.map((m, n) => {
          const i = e.modi.indexOf(m);
          return `<li class="rf-zeile" data-rf="${n}"><span class="rf-griff" data-rf-griff="${n}" data-rf-art="modi" title="${tr("Ziehen zum Verschieben")}" aria-hidden="true">⠿</span>
            <span class="rf-nr">${n + 1}.</span><span class="rf-name">${esc(m.name)}</span>
            <button class="klein-knopf" data-aktion="as-tausch" data-i="${i}" data-j="${n > 0 ? e.modi.indexOf(modi[n - 1]) : i}" title="${tr("Nach oben")}" aria-label="${esc(m.name)} ${tr("nach oben")}" ${n === 0 ? "disabled" : ""}>▲</button>
            <button class="klein-knopf" data-aktion="as-tausch" data-i="${i}" data-j="${n < modi.length - 1 ? e.modi.indexOf(modi[n + 1]) : i}" title="${tr("Nach unten")}" aria-label="${esc(m.name)} ${tr("nach unten")}" ${n === modi.length - 1 ? "disabled" : ""}>▼</button></li>`;
        }).join("")}</ol>` : `<p class="hinweis">${tr("Noch keine Modi – der Rollladen bleibt auf der Standardposition.")}</p>`}`;
    }
    if (schritt === "pruefen") {
      const d = this._asEndstand();
      const weniger = a.weg === "kopie" ? abgeschwaecht(e, [], a.zuordnung) : [];
      const fenster = d.kontakte.map((k) => `${k.name}: ${this._anzeigeName(k.entity_id) || k.entity_id}`).join(", ") || tr("kein Fenstersensor eingerichtet");
      return `<h3 class="as-frage">${tr("Passt alles?")}</h3>
        <dl class="as-liste"><dt>${tr("Name")}</dt><dd>${esc(d.name)}</dd>${d.anzeigename ? `<dt>${tr("Anzeigename")}</dt><dd>${esc(d.anzeigename)}</dd>` : ""}<dt>${tr("Cover")}</dt><dd>${esc(this._anzeigeName(d.cover.entity_id) || d.cover.entity_id)} <span class="klein">${esc(d.cover.entity_id)}</span></dd>
          <dt>${tr("Standardposition")}</dt><dd>${esc(proz(d.standardposition))} %</dd>${d.behangtyp === "jalousie" ? `<dt>${tr("Außen oder innen")}</dt><dd>${tr({ aussen: tr("außen (Raffstore)"), innen: tr("innen") }[d.montage] || tr("noch offen"))}</dd><dt>${tr("Lamellen")}</dt><dd>${d.lamellen_leer === "belassen" ? tr("so lassen") : `${tr("Standardwert")} ${esc(d.lamellen_standard)} %`}</dd>` : ""}<dt>${tr("Bedienung")}</dt><dd>${tr({ befehle: tr("nur über Home Assistant"), rueckmeldung: tr("auch am Antrieb selbst") }[d.cover.handbedienung] || tr("noch offen (Messfahrt)"))}</dd><dt>${tr("Fenster")}</dt><dd>${esc(fenster)}</dd></dl>
        <p class="label">${tr("Modi – der oberste gewinnt")}</p>
        <ol class="schritte">${d.modi.map((m) => `<li><b>${esc(m.name)}</b>${m.start_an === false ? ` ${tr("(Schalter aus)")}` : ""}: ${esc(this._modusKurzText(m))}</li>`).join("")}</ol>
        ${weniger.length ? `<div class="meldung warn">${esc(tr("Durch „weglassen“ greift jetzt öfter: {was}. Wenn das nicht passt, ordne die Entität zu oder prüfe die Bedingung später im Editor.", { was: weniger.join(", ") }))}</div>` : ""}
        <div class="info-hinweis">${tr("Der Rollladen startet im <b>Probebetrieb</b>: Es wird gerechnet und angezeigt, aber noch nicht gefahren.")}</div>`;
    }
    return `<h3 class="as-frage">${esc(tr("„{name}“ ist angelegt", { name: e.name }))}</h3>
      <p>${tr("Der Rollladen läuft im Probebetrieb. Als Nächstes kannst du mit der Messfahrt prüfen lassen, wie der Antrieb meldet (Fahrzeiten, Verzögerung, Handbedienung), oder die Einstellungen durchsehen. Achtung: Die Messfahrt bewegt den Rollladen wirklich und dauert einige Minuten.")}</p>
      <p class="hinweis">${tr("💡 Weitere Rollläden gehen schneller: „+ Nächster Rollladen“ und dort „Wie …“ mit diesem Rollladen als Vorlage wählen. Du gehst dieselben Schritte schon ausgefüllt durch und änderst nur Name und Cover.")}</p>
      <div class="as-janein"><button class="primaer" data-aktion="as-fahrzeit">${tr("🔧 Zur Messfahrt")}</button>
        <button data-aktion="as-weiterer">${tr("+ Nächster Rollladen")}</button><button data-aktion="as-ende">${tr("Zur Übersicht")}</button></div>`;
  }

  _htmlAssistent(fehler) {
    const a = this._as;
    const schritte = a.weg ? this._asSchritte() : [];
    const n = schritte.indexOf(a.schritt);
    const unterwegs = n >= 0;
    return `${this._datalisten()}
      <div class="editor-kopf">
        <div class="ek-titel"><button class="zurueck" data-aktion="${a.schritt === "fertig" ? "as-ende" : "abbrechen"}" title="${tr("Zurück zur Liste")}">←</button>
          <div><div class="klein">${tr("Einrichtungsassistent")}${unterwegs ? ` · ${tr("Schritt {n} von {gesamt}", { n: n + 1, gesamt: schritte.length })}` : ""}</div><h2>${esc(this._entwurf.name || tr("Neuer Rollladen"))}</h2></div></div>
      </div>
      ${unterwegs ? `<div class="tp-balken as-balken"><div style="width:${Math.round(((n + 1) / schritte.length) * 100)}%"></div></div>` : ""}
      <section class="karte"><div class="karte-inhalt">${this._asInhalt(a.schritt)}</div></section>
      ${fehler}
      ${unterwegs ? `<div class="as-fuss"><button data-aktion="as-zurueck">${tr("‹ Zurück")}</button>
        ${a.schritt === "pruefen" ? `${gesetzt(this._entwurf.standardposition) ? "" : `<span class="warn-text">⚠ ${tr("Die Standardposition fehlt – bitte im Schritt „Antrieb“ eintragen.")}</span>`}<button class="primaer" data-aktion="as-anlegen" ${gesetzt(this._entwurf.standardposition) ? "" : "disabled"}>${tr("Anlegen")}</button>` : `<button class="primaer" data-aktion="as-weiter">${tr("Weiter ›")}</button>`}</div>` : ""}`;
  }

  // ----- Editor ------------------------------------------------------------------------------------------------------

  // ----- Plausibilitätshinweise ----------------------------------------------------------------------------------

  /** Nach einer Änderung am Entwurf kurz warten, dann die Hinweise neu holen (nur wenn sich etwas geändert hat). */
  _plPlanen() {
    const pl = this._pl;
    if (!pl || !this._entwurf) return;
    const sig = JSON.stringify([this._entwurfId, this._entwurf]);
    if (sig === pl.sig) return;
    pl.sig = sig;
    clearTimeout(pl.timer);
    pl.timer = setTimeout(() => this._plLaden(), pl.hinweise.length || pl.lauf ? 600 : 0);
  }

  async _plLaden() {
    const pl = this._pl;
    if (!pl || this._ansicht !== "bearbeiten") return;
    const lauf = (pl.lauf += 1);
    try {
      const felder = { daten: this._bereinigt(this._entwurf) };
      if (this._entwurfId) felder.rollladen_id = this._entwurfId;
      const antwort = await this._ws("plausibel", felder);
      if (this._pl !== pl || lauf !== pl.lauf || !Array.isArray(antwort?.hinweise)) return;
      const vorher = JSON.stringify(pl.hinweise);
      pl.hinweise = antwort.hinweise;
      if (JSON.stringify(pl.hinweise) !== vorher) this._zeichne();
    } catch (_err) {
      // Hinweise sind eine Hilfe; ohne Antwort bleibt die bisherige Anzeige stehen
    }
  }

  async _plAusblenden(schluessel, zeigen) {
    const h = this._pl?.hinweise.find((x) => x.schluessel === schluessel);
    if (!h || !this._entwurfId) return;
    try {
      const felder = { rollladen_id: this._entwurfId, schluessel };
      if (!zeigen) felder.text = h.text;
      await this._ws("hinweis_ausblenden", felder);
      h.ausgeblendet = !zeigen;
      const eintrag = this._liste.find((r) => r.id === this._entwurfId);
      if (eintrag) eintrag.hinweise = Math.max(0, (eintrag.hinweise || 0) + (zeigen ? 1 : -1));
    } catch (err) {
      this._fehler = [`${tr(zeigen ? "Hinweis konnte nicht eingeblendet werden" : "Hinweis konnte nicht ausgeblendet werden")}: ${fehlertext(err)}`];
    }
    this._zeichne();
  }

  _htmlPlausibel() {
    const pl = this._pl;
    if (!pl || !pl.hinweise.length) return "";
    const modi = this._entwurf.modi || [];
    const zeile = (h) => {
      const i = h.modus_id ? modi.findIndex((m) => m.id === h.modus_id) : -1;
      const sprung = i >= 0 ? `<button class="klein-knopf" data-aktion="modus-tab" data-i="${i}">${tr("Zum Modus")}</button>` : "";
      const knopf = !this._entwurfId ? ""
        : h.ausgeblendet
          ? `<button class="klein-knopf" data-aktion="pl-zeigen" data-schluessel="${esc(h.schluessel)}">${tr("Wieder anzeigen")}</button>`
          : `<button class="klein-knopf" data-aktion="pl-ausblenden" data-schluessel="${esc(h.schluessel)}" title="${tr("Die Einstellung ist so gewollt. Der Hinweis erscheint wieder, wenn sich etwas daran ändert.")}">${tr("Ausblenden")}</button>`;
      return `<li><span>${esc(h.text)}</span><span class="pl-knoepfe">${sprung}${knopf}</span></li>`;
    };
    const sichtbar = pl.hinweise.filter((h) => !h.ausgeblendet);
    const weg = pl.hinweise.filter((h) => h.ausgeblendet);
    const wegTeil = weg.length
      ? `<details class="pl-weg" data-abschnitt="pl-weg" ${this._offen["pl-weg"] ? "open" : ""}><summary>${tr(weg.length === 1 ? "{n} ausgeblendeter Hinweis" : "{n} ausgeblendete Hinweise", { n: weg.length })}</summary><ul>${weg.map(zeile).join("")}</ul></details>`
      : "";
    if (!sichtbar.length) return `<div class="plausibel still">${wegTeil}</div>`;
    return `<div class="meldung warn plausibel"><b>⚠ ${tr("Bitte prüfen")}</b> <span class="klein">${tr("(gespeichert werden kann trotzdem)")}</span>
      <ul>${sichtbar.map(zeile).join("")}</ul>${wegTeil}</div>`;
  }

  _htmlEditor(fehler) {
    const e = this._entwurf;
    const titel = this._entwurfId ? e.name || tr("Rollladen") : tr("Neuer Rollladen");
    const tabs = [
      ["allgemein", tr("⚙️ Allgemein")],
      ["fenster", tr("🪟 Fenster")],
      ["wandschalter", tr("🔘 Wandschalter")],
      ["modi", tr("🧩 Modi ({n})", { n: e.modi.length })],
      ...(this._entwurfId ? [["testen", tr("🔧 Testen")], ["diagnose", tr("🩺 Diagnose")]] : []),
    ]
      .map(([k, t]) => `<button class="tab ${this._tab === k ? "aktiv" : ""}" data-aktion="tab" data-tab="${k}" title="${esc(t)}">${reiterInhalt(t)}</button>`)
      .join("");
    const panel = (k, inhalt) => `<div class="tab-inhalt" data-tab-panel="${k}" ${this._tab === k ? "" : "hidden"}>${inhalt}</div>`;
    return `${this._datalisten()}
      <div class="editor-kopf">
        <div class="ek-titel"><button class="zurueck" data-aktion="abbrechen" title="${tr("Zurück zur Liste")}">←</button>
          <div><div class="klein">${tr("Rollladen bearbeiten")}</div><h2>${esc(titel)}</h2></div>
          ${this._ungespeichert ? `<span class="etikett warn">${tr("ungespeichert")}</span>` : ""}</div>
        <div class="ek-knoepfe"><button data-aktion="abbrechen">${tr("Abbrechen")}</button><button class="primaer" data-aktion="speichern">${tr("Speichern")}</button></div>
      </div>
      <nav class="tabs tabs-symbole">${tabs}</nav>
      ${fehler}
      ${this._htmlPlausibel()}
      ${this._htmlFahrverhaltenOffen(e)}
      ${panel("allgemein", this._htmlAllgemein())}
      ${panel("fenster", this._htmlFenster())}
      ${panel("wandschalter", this._htmlWandschalter())}
      ${panel("modi", this._htmlModi())}
      ${this._entwurfId ? panel("testen", this._htmlTesten()) : ""}
      ${this._entwurfId ? panel("diagnose", this._htmlDiagnose()) : ""}`;
  }

  /** Vorgaben für die Rolle jeder Meldung eines Ereignis-Tasters: was angelernt wurde, der Rest „ignorieren“. */
  _rollenStandard(g, typen) {
    const rollen = {};
    for (const t of typen) {
      rollen[t] = g && t === g.lang && g.lang !== g.kurz ? "lang" : g && t === g.kurz ? "kurz" : "ignorieren";
    }
    return rollen;
  }

  _rollenFestlegen(wPfad, richtung) {
    const w = wPfad.split(".").reduce((o, t) => (o == null ? o : o[t]), this._entwurf);
    if (!w || (w.rollen?.[richtung] && Object.keys(w.rollen[richtung]).length)) return;
    const typen = this._hass?.states?.[w[`${richtung}_entity`]]?.attributes?.event_types;
    if (!Array.isArray(typen)) return;
    w.rollen = { ...(w.rollen || {}), [richtung]: this._rollenStandard(w.angelernt?.[richtung], typen) };
  }

  /** Eine Taste des Wandschalters: Entität, Angelerntes und die Einstellungen für kurzen und langen Druck. */
  _htmlWandTaste(basis, j, w, richtung, titel, entitaetHtml) {
    const g = w.angelernt?.[richtung] && w.angelernt[richtung].quell_entity === w[`${richtung}_entity`] ? w.angelernt[richtung] : null;
    const eigeneLang = w[`${richtung}_lang_entity`] || "";
    const frei = Boolean(g || eigeneLang);
    const pfad = (teil) => `${basis}.wandschalter.${j}.${teil}`;
    const typ = g?.typ || "";
    const teile = [`<h4>${titel}</h4>`, entitaetHtml];
    if (g) teile.push(`<p class="wand-gelernt">🎓 ${tr("Angelernt:")} ${esc(anlernText(g))}</p>`);

    const typen = this._hass?.states?.[w[`${richtung}_entity`]]?.attributes?.event_types;
    const rollen = frei && Array.isArray(typen) && typen.length && typ === "ereignis"
      ? (w.rollen?.[richtung] && Object.keys(w.rollen[richtung]).length ? w.rollen[richtung] : this._rollenStandard(g, typen))
      : null;
    const zweiArten = Boolean(eigeneLang || g?.lang_entity)
      || ["dauer", "ereignis_zeit"].includes(typ)
      || (["ereignis", "text"].includes(typ) && g?.lang && g.lang !== g.kurz)
      || Boolean(rollen && Object.values(rollen).includes("lang"));

    if (rollen) {
      const zeilen = Object.keys(rollen).map((t) => this._auswahl(t, pfad(`rollen.${richtung}.${t}`), rollen[t],
        [["kurz", tr("Kurzer Druck")], ["lang", tr("Langer Druck")], ["ignorieren", tr("Ignorieren")]], { klasse: "wand-rolle" })).join("");
      const mehrfach = Object.values(rollen).filter((r) => r === "lang").length > 1;
      teile.push(`<details class="wand-rollen"><summary>${tr("Welche Meldungen zählen?")} (${Object.keys(rollen).length})</summary>
        <p class="hinweis">${tr("Ein langer Druck sendet oft mehrere Meldungen (Start, Halten, Loslassen). Nur eine davon sollte „Langer Druck“ sein, sonst löst er mehrfach aus.")}</p>
        ${mehrfach ? `<p class="info-hinweis">${tr("⚠ Mehrere Meldungen stehen auf „Langer Druck“.")}</p>` : ""}
        <div class="wand-rollenliste">${zeilen}</div></details>`);
    }

    // Eigene Modi und die, die hier aus Gruppen gelten (abgeschaltete Gruppenregeln nicht).
    const wirksam = this._reihe().filter((x) => !x.aus).map((x) => (x.art === "modus"
      ? { id: x.modus.id, typ: x.modus.typ, name: x.modus.name || x.modus.id }
      : { id: x.mid, typ: x.regel.typ, name: `${x.regel.name || tr("Regel")} (${tr("Gruppe")} ${x.gruppe.name || x.gruppe.id})` }));
    const modi = wirksam.map((m) => [`modus:${m.id}`, tr("Modus „{name}“ ein/aus", { name: m.name })]);
    // Aufheben nur anbieten, was es bei diesem Rollladen gibt (eine gespeicherte Wahl bleibt sichtbar).
    const hat = (typ) => wirksam.some((m) => m.typ === typ);
    const gewaehlt = Object.values(w.aktionen?.[richtung] || {});
    const aufheben = [["schlummer_aufheben", tr("Schlummermodus aufheben"), hat("schlummer")],
      ["hitze_aussetzen", tr("Hitzeschutz heute aussetzen / wieder ein"), hat("hitzeschutz")],
      ["alles_aufheben", tr("Alles aufheben"), hat("schlummer") || hat("hitzeschutz")]]
      .filter(([wert, , da]) => da || gewaehlt.includes(wert)).map(([wert, text]) => [wert, text]);
    const optionen = [["auf", tr("Rollladen auf")], ["zu", tr("Rollladen zu")], ["stopp", tr("Stopp")], ["position", tr("Position anfahren …")],
      ...modi, ["pause", tr("Automatik pausieren")], ...aufheben, ["weiter", tr("Manuelle Pause aufheben")], ["nichts", tr("Nichts tun")]];
    const aktion = (art, label) => {
      const wert = (frei && w.aktionen?.[richtung]?.[art]) || richtung;
      const position = String(wert).startsWith("position:");
      const ziel = pfad(`aktionen.${richtung}.${art}`);
      return this._auswahl(label, ziel, position ? "position" : wert, optionen, { gesperrt: !frei })
        + (position ? this._feld(tr("Position"), ziel, String(wert).slice(9), { typ: "prozent", min: 0, max: 100 }) : "");
    };
    // Fährt Shuttermind nicht selbst auf Tastendruck, sind die Aktionen je Taste ohne Wirkung (die Taste pausiert nur die Automatik).
    const einst = basis.split(".").reduce((o, t) => o?.[t], this._entwurf);
    const faehrt = einst?.wandschalter_fahren !== false;
    teile.push(`<fieldset class="abhaengig${faehrt ? "" : " ausgegraut"}" ${faehrt ? "" : "disabled"}>`);
    if (!faehrt) teile.push(`<p class="hinweis">${tr("Ohne „Shuttermind fährt den Rollladen auf Tastendruck“ pausiert die Taste nur die Automatik; diese Aktionen gelten dann nicht.")}</p>`);
    teile.push(aktion("kurz", zweiArten || !frei ? tr("Kurzer Druck") : tr("Druck")));
    if (zweiArten || !frei) teile.push(aktion("lang", tr("Langer Druck")));
    if (["rast", "wechsel"].includes(typ)) {
      teile.push(this._auswahl(tr("Betrieb"), pfad(`betrieb.${richtung}`), w.betrieb?.[richtung] || (typ === "wechsel" ? "aenderung" : "ein"),
        [["ein", tr("Nur „an“ zählt als Druck")], ["aenderung", tr("Jede Änderung zählt als Druck")], ["fahren", tr("Fährt, solange „an“ (Stopp bei „aus“)")]],
        { hinweis: w.betrieb?.[richtung] === "fahren" ? tr("Der Rollladen hält an, sobald der Schalter wieder „aus“ ist.") : "" }));
    }
    teile.push("</fieldset>");
    if (!frei) teile.push(`<p class="hinweis">${tr("Erst nach dem Anlernen wählbar. Bis dahin zählt jede Meldung als „Auf“ bzw. „Zu“.")}</p>`);
    const langFeld = this._entitaet(tr("Eigene Entität für langen Druck"), pfad(`${richtung}_lang_entity`), eigeneLang, "dl-wand",
      { leerNull: true, hinweis: tr("Nur für Geräte, die den langen Druck als eigene Entität melden.") });
    teile.push(`<details class="wand-rollen"${eigeneLang ? " open" : ""}><summary>${tr("Langer Druck als eigene Entität (optional)")}</summary>${langFeld}</details>`);
    return `<div class="wand-taste">${teile.join("")}</div>`;
  }

  /** Eigener Reiter: die Wandschalter gehören zum Modus „Manuell“, stehen aber nicht bei den Modi. */
  _htmlWandschalter() {
    const i = this._entwurf.modi.findIndex((m) => m.typ === "manuell");
    if (i < 0) {
      return `<div class="stapel">${this._karte(tr("Wandschalter"), "", `<p class="hinweis">${tr("Wandschalter gehören zum Modus „Manuell“. Füge ihn im Reiter „Modi“ hinzu, dann kannst du hier Schalter eintragen und anlernen.")}</p>`, { icon: "🔘" })}</div>`;
    }
    return `<div class="stapel">${this._htmlManuell(i, this._entwurf.modi[i]).panels.wandschalter}</div>`;
  }

  // ----- Langes Protokoll (alle Rollläden) ----------------------------------------------------------------------

  _pbZeitraum() {
    const tag = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const vor = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return tag(d); };
    const p = this._pb;
    switch (p.zeitraum) {
      case "gestern": return [vor(1), vor(1)];
      case "7": return [vor(6), vor(0)];
      case "30": return [vor(29), vor(0)];
      case "eigen": return [p.von || vor(0), p.bis || p.von || vor(0)];
      default: return [vor(0), vor(0)];
    }
  }

  _pbOeffnen() {
    this._pb = this._pb || { zeitraum: "heute", von: "", bis: "", rollladen: "", suche: "", eintraege: null, fehler: null };
    this._pbLaden();
  }

  _pbGeaendert(el) {
    this._pb[el.getAttribute("data-pb")] = el.value;
    if (el.getAttribute("data-pb") === "zeitraum" && el.value === "eigen" && !this._pb.von) {
      [this._pb.von, this._pb.bis] = this._pbZeitraum();
    }
    this._pbLaden();
  }

  async _pbLaden() {
    const p = this._pb;
    const [von, bis] = this._pbZeitraum();
    p.laedt = true;
    p.fehler = null;
    this._zeichne();
    try {
      const r = await this._ws("protokoll", {
        von, bis, rollladen: p.rollladen ? [p.rollladen] : undefined, suche: p.suche.trim() || undefined,
      });
      Object.assign(p, { eintraege: r.eintraege, abgeschnitten: r.abgeschnitten, aufbewahrung: r.aufbewahrung, geladen: [von, bis] });
    } catch (err) {
      p.fehler = err?.message || String(err);
    }
    p.laedt = false;
    if (this._ansicht === "zentrale") this._zeichne();
  }

  _pbCsv() {
    const p = this._pb;
    if (!p?.eintraege?.length) return;
    const feld = (t) => `"${String(t ?? "").replace(/"/g, '""')}"`;
    const stufe = { warning: tr("Warnung"), error: tr("Fehler") };
    const zeilen = p.eintraege.map((e) => {
      const d = new Date(e.zeit);
      return [d.toLocaleDateString(ORTSFORMAT), d.toLocaleTimeString(ORTSFORMAT), e.name, stufe[e.stufe] || "", e.text].map(feld).join(";");
    });
    const text = "\uFEFF" + [tr("Datum;Uhrzeit;Rollladen;Stufe;Text"), ...zeilen].join("\r\n");
    this._herunterladen(`shuttermind-protokoll_${p.geladen[0]}_${p.geladen[1]}.csv`, text);
  }

  /** Text als Datei herunterladen (Tests ersetzen diese Methode). */
  _herunterladen(name, text, typ = "text/csv;charset=utf-8") {
    if (typeof URL === "undefined" || !URL.createObjectURL) return;
    const url = URL.createObjectURL(new Blob([text], { type: typ }));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    this._root.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  _htmlProtokollbuch() {
    const p = this._pb;
    const ANZEIGE = 1000;
    const auswahl = (wert, liste) => liste.map(([w, t]) => `<option value="${esc(w)}" ${w === wert ? "selected" : ""}>${esc(t)}</option>`).join("");
    const zeitraeume = [["heute", tr("Heute")], ["gestern", tr("Gestern")], ["7", tr("Letzte 7 Tage")], ["30", tr("Letzte 30 Tage")], ["eigen", tr("Von – bis")]];
    const rolllaeden = [["", tr("Alle Rollläden")], ...this._liste.map((r) => [r.id, r.daten.name])];
    const eigen = p.zeitraum === "eigen"
      ? `<label class="feld"><span class="label">${tr("Von")}</span><input type="date" data-pb="von" value="${esc(p.von)}"></label>
         <label class="feld"><span class="label">${tr("Bis")}</span><input type="date" data-pb="bis" value="${esc(p.bis)}"></label>`
      : "";
    const filter = `<div class="raster">
      <label class="feld"><span class="label">${tr("Zeitraum")}</span><select data-pb="zeitraum">${auswahl(p.zeitraum, zeitraeume)}</select></label>
      ${eigen}
      <label class="feld"><span class="label">${tr("Rollladen")}</span><select data-pb="rollladen">${auswahl(p.rollladen, rolllaeden)}</select></label>
      <label class="feld"><span class="label">${tr("Suche")}</span><input type="search" data-pb="suche" value="${esc(p.suche)}" placeholder="${tr("z. B. Handbedienung")}"></label></div>
      <p><button data-aktion="pb-laden">${tr("Neu laden")}</button> <button data-aktion="pb-csv" ${p.eintraege?.length ? "" : "disabled"}>${tr("CSV herunterladen")}</button></p>`;
    let inhalt;
    if (p.fehler) inhalt = `<div class="meldung fehler">${tr("Protokoll konnte nicht geladen werden:")} ${esc(p.fehler)}</div>`;
    else if (!p.eintraege) inhalt = `<p class="hinweis">${tr("Lade …")}</p>`;
    else if (!p.eintraege.length) inhalt = `<p class="hinweis">${tr("Keine Einträge in diesem Zeitraum.")}</p>`;
    else {
      const zeile = (e) => {
        const d = new Date(e.zeit);
        const zeit = d.toLocaleString(ORTSFORMAT, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
        const klasse = e.stufe === "error" ? "fehler" : e.stufe === "warning" ? "warn-text" : "";
        return `<div class="protokoll-zeile ${klasse}"><span class="klein">${esc(zeit)}</span> <b>${esc(e.name || "")}</b> ${esc(e.text)}</div>`;
      };
      const mehr = p.eintraege.length > ANZEIGE ? `<p class="hinweis">${tr("Angezeigt: die neuesten {n} von {gesamt} Einträgen. Die CSV-Datei enthält alle.", { n: ANZEIGE, gesamt: p.eintraege.length })}</p>` : "";
      const grenze = p.abgeschnitten ? `<p class="hinweis warn-text">${tr("Es gibt noch ältere Einträge in diesem Zeitraum. Zeitraum verkleinern oder filtern.")}</p>` : "";
      inhalt = `${grenze}${mehr}<div class="protokoll protokoll-lang">${p.eintraege.slice(0, ANZEIGE).map(zeile).join("")}</div>`;
    }
    const frist = p.aufbewahrung ? ` ${tr("Aufbewahrt werden {n} Tage (einstellbar unten).", { n: p.aufbewahrung })}` : "";
    const laedt = p.laedt && p.eintraege ? `<p class="hinweis">${tr("Lädt …")}</p>` : "";
    return this._karte(tr("Protokoll aller Rollläden"), `${tr("Neueste zuerst: Fahrten, Cover-Wechsel, erkannte Handbedienung, Meldungen.")}${frist}`, `${filter}${laedt}${inhalt}`, { icon: "📜" });
  }

  // ----- Tab Testen ----------------------------------------------------------------------------------------------------

  _protokollSensor() {
    return this._entwurf ? this._rollladenEntitaet(this._entwurfId, this._entwurf.name, "sensor", "protokoll") : null;
  }

  /** Karte „Protokoll“: die letzten Ereignisse des Rollladens (Cover-Wechsel, Fahrten, Eingriffe, Meldungen). */
  _htmlProtokoll() {
    const a = this._protokollSensor()?.attributes;
    const liste = a?.eintraege || [];
    const zeile = (x) => {
      const zeit = new Date(x.zeit).toLocaleString(ORTSFORMAT, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const klasse = x.stufe === "error" ? "fehler" : x.stufe === "warning" ? "warn-text" : "";
      return `<div class="protokoll-zeile ${klasse}"><span class="klein">${esc(zeit)}</span> ${esc(x.text)}</div>`;
    };
    const inhalt = a
      ? (liste.length ? liste.map(zeile).join("") : `<p class="hinweis">${tr("Noch keine Einträge.")}</p>`)
      : `<p class="hinweis">${tr("Der Rollladen ist noch nicht gespeichert oder geladen.")}</p>`;
    return this._karte(
      tr("Protokoll"),
      tr("Die letzten 20 Ereignisse dieses Rollladens, neueste zuerst: Cover-Wechsel (Zustand und Position), eigene Fahrten, erkannte Handbedienung mit Begründung und Meldungen. Alles Weitere steht im Protokoll (⚙ Einstellungen → Reiter „📜 Protokoll“)."),
      `<div class="protokoll">${inhalt}</div>`,
      { icon: "📜" },
    );
  }

  /** Läuft für diesen Rollladen gerade eine Messfahrt („test“)? */
  _testLaeuft(r) {
    const name = r?.daten?.name;
    return this._rollladenEntitaet(r?.id, name, "sensor", "antriebstest")?.attributes?.status === "laeuft" ? "test" : "";
  }

  /**
   * Fortschritt (Variante D): Schrittleiste, laufender Schritt mit Kreisel und „seit m:ss“, Countdown-Balken
   * nur für Phasen fester Dauer, darunter die letzte Meldung des Covers. Die Zeiten zählt ``_tick`` jede Sekunde weiter.
   */
  _htmlFortschritt(schritte, text, seit, dauer = null, letzte = true) {
    const leiste = schritte.map((x) => `<li class="${x.zustand}"><span class="punkt">${x.zustand === "fertig" ? "✓" : ""}</span><span class="name">${esc(x.label)}</span></li>`).join("");
    const vergangen = seit ? seitIso(seit) : 0;
    const countdown = seit && Number(dauer) > 0
      ? `<div class="balken"><div data-balken data-start="${esc(seit)}" data-dauer="${Number(dauer)}" style="width:${Math.min(100, (vergangen / dauer) * 100).toFixed(1)}%"></div></div>
         <div class="klein">${tr("noch {zeit}", { zeit: `<span data-rest data-start="${esc(seit)}" data-dauer="${Number(dauer)}">${mmss(dauer - vergangen)}</span>` })}</div>`
      : "";
    return `<div class="fortschritt" data-fortschritt>
        <ol class="stepper">${leiste}</ol>
        <div class="fs-jetzt"><span class="kreisel"></span><b>${esc(text)}</b>${seit ? ` <span class="klein">(${tr("seit {zeit}", { zeit: `<span data-seit="${esc(seit)}">${mmss(vergangen)}</span>` })})</span>` : ""}</div>
        ${countdown}
        ${letzte ? `<div class="klein" data-letzte>${this._letzteMeldung()}</div>` : ""}
      </div>`;
  }

  /** „Letzte Meldung: Zustand, Position (vor m:ss)“ des Covers im Entwurf. */
  _letzteMeldung() {
    const z = this._hass?.states?.[this._entwurf?.cover?.entity_id];
    if (!z) return "";
    const pos = z.attributes?.current_position;
    const zeit = z.last_updated || z.last_changed;
    return `${tr("Letzte Meldung")}: ${esc(zustandDeutsch(z.state))}${typeof pos === "number" ? `, ${esc(pos)} %` : ""}${zeit ? ` (${tr("vor {zeit}", { zeit: `<span data-seit="${esc(zeit)}">${mmss(seitIso(zeit))}</span>` })})` : ""}`;
  }

  /** Sekundentakt nur, solange ein Fortschritt zu sehen ist. */
  _fortschrittUhr() {
    const da = !!this._root?.querySelector?.("[data-fortschritt]");
    if (da && !this._uhr) {
      this._uhr = setInterval(() => this._tick(), 1000);
      this._uhr?.unref?.(); // nur unter Node (Tests): der Takt hält den Prozess nicht am Leben
    }
    else if (!da && this._uhr) {
      clearInterval(this._uhr);
      this._uhr = null;
    }
  }

  _tick() {
    const root = this._root;
    if (!root?.querySelectorAll) return;
    if (!root.querySelector("[data-fortschritt]")) {
      this._fortschrittUhr();
      return;
    }
    for (const el of root.querySelectorAll("[data-seit]")) el.textContent = mmss(seitIso(el.dataset.seit));
    for (const el of root.querySelectorAll("[data-dauer]")) {
      const vergangen = seitIso(el.dataset.start);
      const dauer = Number(el.dataset.dauer) || 1;
      if (el.hasAttribute("data-balken")) el.style.width = `${Math.min(100, (vergangen / dauer) * 100).toFixed(1)}%`;
      else el.textContent = mmss(dauer - vergangen);
    }
  }

  _htmlTesten() {
    const vorschau = this._karte(tr("Vorschau"), "", this._htmlVorschau(), { icon: "🔮" });
    const einleitung = `<div class="info-hinweis">${tr("Auf dieser Seite: <b>Messfahrt</b> – misst, wie der Antrieb meldet und wie lange er fährt; der Rollladen fährt dabei wirklich. <b>Vorschau</b> – rechnet nur und fährt nicht. Der <b>Probebetrieb</b> (der Rollladen fährt nicht von selbst) ist etwas anderes: ein Schalter am Gerät, in der Karte oder in der Verwaltungs-Karte.")}</div>`;
    return einleitung + (this._entwurfId ? this._htmlProbebetriebZeile(this._entwurfId) : "") + this._htmlAntriebstest() + this._nurExperte(this._htmlTestenKarte(), !!this._testMeldung) + vorschau;
  }

  /** Reiter „Diagnose“: Auffälligkeiten, warum der Rollladen so steht, Stand, Entitäten und Protokoll. */
  _htmlDiagnose() {
    const dg = this._dg && this._dg.sid === this._entwurfId ? this._dg : null;
    const b = dg?.bericht;
    const blockaden = b?.blockaden?.length
      ? `<h4 class="zwischen">${tr("Nicht angekommen")}</h4>${b.blockaden.map((x) => `<div class="protokoll-zeile"><span class="klein">${esc(x.zeit || "")}</span> ${esc(x.text)}</div>`).join("")}`
      : "";
    return this._htmlDgUebersicht(dg, tr("Was gerade auffällt, wichtigstes zuerst. Mit „Als Text kopieren“ lässt sich alles in eine Nachricht einfügen, z. B. für eine Fehlermeldung."))
      + this._htmlDiagnoseKarte()
      + (b ? this._karte(tr("Rollladen jetzt"), "", this._htmlDgWerte(b.jetzt), { icon: "📍" })
        + this._karte(tr("Antriebswerte"), tr("Aus den Einstellungen im Reiter „Allgemein“; Motorschutz und Sprünge aus dem laufenden Betrieb."), this._htmlDgWerte(b.fahrverhalten) + blockaden, { icon: "⚙️" })
        + this._karte(tr("Beteiligte Entitäten"), tr("Alle Entitäten, die dieser Rollladen benutzt, mit Zustand und wann sie sich zuletzt gemeldet haben."), this._htmlDgEntitaeten(b.entitaeten), { icon: "🔗" }) : "")
      + this._htmlProtokoll();
  }

  // ----- Lesbare Diagnose (Rollladen und gesamt) -----------------------------------------------------------

  /** Bericht laden; ``sid`` = Rollladen, ``null`` = ganze Integration. */
  async _dgLaden(sid = null) {
    const alt = this._dg && this._dg.sid === sid ? this._dg.bericht : null;
    this._dg = { sid, laedt: true, bericht: alt, fehler: null, meldung: "" };
    this._zeichne();
    try {
      const r = await this._ws("diagnose", sid ? { rollladen_id: sid } : {});
      if (this._dg?.sid !== sid) return;
      this._dg.bericht = r.bericht;
    } catch (err) {
      if (this._dg?.sid !== sid) return;
      this._dg.fehler = fehlertext(err);
    }
    this._dg.laedt = false;
    this._zeichne();
  }

  async _dgKopieren() {
    const dg = this._dg;
    const text = dg?.bericht?.text;
    if (!text) return;
    let ok = false;
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        ok = true;
      }
    } catch (err) {
      ok = false; // ohne HTTPS gibt es die Zwischenablage oft nicht
    }
    if (!ok) {
      const feld = this._root?.querySelector?.("[data-dg-text]");
      if (feld) {
        feld.select?.();
        try { ok = !!document.execCommand?.("copy"); } catch (err) { ok = false; }
      }
    }
    dg.textOffen = !ok;
    dg.meldung = ok ? tr("Kopiert – du kannst den Text jetzt einfügen.") : tr("Automatisch kopieren ging nicht. Den Text unten markieren und kopieren.");
    this._zeichne();
  }

  async _dgDatei() {
    const dg = this._dg;
    if (!dg) return;
    try {
      const r = await this._ws("diagnose", { ...(dg.sid ? { rollladen_id: dg.sid } : {}), voll: true });
      const name = dg.sid
        ? `shuttermind-diagnose_${String(r.bericht?.name || dg.sid).toLowerCase().replace(/[^a-z0-9äöüß]+/g, "_")}.json`
        : "shuttermind-diagnose.json";
      this._herunterladen(name, JSON.stringify(r.datei, null, 2), "application/json");
    } catch (err) {
      dg.meldung = tr("Herunterladen fehlgeschlagen: {fehler}", { fehler: fehlertext(err) });
      this._zeichne();
    }
  }

  /** Karte „Auffälligkeiten“ mit Knöpfen (Neu laden, Kopieren, Herunterladen) und dem Text zum Kopieren. */
  _htmlDgUebersicht(dg, intro) {
    const b = dg?.bericht;
    let inhalt;
    if (dg?.fehler) inhalt = `<div class="meldung fehler">${tr("Diagnose konnte nicht geladen werden:")} ${esc(dg.fehler)}</div>`;
    else if (!b) inhalt = `<p class="hinweis">${tr("Lade …")}</p>`;
    else inhalt = this._htmlDgListe(b.auffaelligkeiten);
    const knoepfe = `<p class="dg-knoepfe"><button data-aktion="dg-laden" ${dg?.laedt ? "disabled" : ""}>↻ ${tr("Neu laden")}</button>
      <button data-aktion="dg-kopieren" ${b ? "" : "disabled"}>📋 ${tr("Als Text kopieren")}</button>
      <button data-aktion="dg-datei" ${b ? "" : "disabled"}>⬇ ${tr("Vollständig herunterladen")}</button>
      ${b ? `<span class="klein">${tr("Stand")} ${esc(b.zeit || "")}</span>` : ""}</p>`;
    const meldung = dg?.meldung ? `<div class="meldung ${dg.textOffen ? "warn" : "ok"}">${esc(dg.meldung)}</div>` : "";
    const text = b ? `<details class="dg-text" ${dg.textOffen ? "open" : ""}><summary>${tr("Text ansehen")}</summary>
      <textarea readonly rows="12" data-dg-text>${esc(b.text || "")}</textarea></details>` : "";
    return this._karte(tr("Auffälligkeiten"), intro, `${knoepfe}${meldung}${inhalt}${text}`, { icon: "🩺" });
  }

  _htmlDgListe(liste) {
    if (!liste?.length) return `<p class="dg-zeile dg-gut">✓ ${tr("Nichts Auffälliges.")}</p>`;
    const symbol = { fehler: "❌", warnung: "⚠️", info: "ℹ️" };
    return liste.map((a) => `<div class="dg-zeile dg-${esc(a.stufe)}">${symbol[a.stufe] || "•"} ${esc(a.text)}</div>`).join("");
  }

  _htmlDgWerte(werte) {
    const wert = (v) => (v === true ? tr("ja") : v === false ? tr("nein") : v === null || v === undefined || v === "" ? "–" : String(v));
    const zeilen = Object.entries(werte || {}).map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(wert(v))}</td></tr>`).join("");
    return `<table class="verlauf-tabelle dg-werte">${zeilen}</table>`;
  }

  _htmlDgEntitaeten(liste) {
    if (!liste?.length) return `<p class="hinweis">${tr("Keine Entitäten eingetragen.")}</p>`;
    const seit = (s) => {
      if (typeof s !== "number") return "–";
      const m = Math.floor(s / 60);
      if (m < 1) return tr("gerade eben");
      if (m < 60) return tr("vor {n} Min.", { n: m });
      const h = Math.floor(m / 60);
      return h < 48 ? tr("vor {n} Std.", { n: h }) : tr("vor {n} Tagen", { n: Math.floor(h / 24) });
    };
    const zeilen = liste.map((e) => {
      const fehlt = e.zustand === null || e.zustand === undefined || e.deaktiviert;
      const schlecht = fehlt || e.zustand === "unavailable" || e.zustand === "unknown";
      const zustand = e.deaktiviert ? tr("deaktiviert") : fehlt ? tr("fehlt") : zustandDeutsch(e.zustand);
      return `<tr class="${schlecht ? "dg-schlecht" : ""}"><td><b>${esc(e.name || e.entity_id)}</b><div class="klein">${esc(e.entity_id)}</div></td>
        <td>${esc((e.verwendung || []).join(", "))}</td><td>${esc(zustand)}</td><td>${esc(seit(e.alter_s))}</td></tr>`;
    }).join("");
    return `<table class="verlauf-tabelle dg-entitaeten"><thead><tr><th>${tr("Entität")}</th><th>${tr("Verwendung")}</th><th>${tr("Zustand")}</th><th>${tr("Gemeldet")}</th></tr></thead><tbody>${zeilen}</tbody></table>`;
  }

  /** Reiter „Diagnose“ der Einstellungen für alle Rollläden. */
  _htmlDiagnoseGesamt(z) {
    const dg = this._dg && this._dg.sid === null ? this._dg : null;
    const b = dg?.bericht;
    const rolllaeden = b ? `<table class="verlauf-tabelle dg-rolllaeden"><thead><tr><th>${tr("Rollladen")}</th><th>${tr("Status")}</th><th>${tr("Ziel")}</th><th>${tr("Jetzt")}</th><th>${tr("Auffällig")}</th></tr></thead><tbody>${
      b.rolllaeden.map((r) => {
        const zahl = [r.fehler ? `❌ ${r.fehler}` : "", r.warnungen ? `⚠️ ${r.warnungen}` : ""].filter(Boolean).join(" ") || "✓";
        return `<tr${this._behangMarke([r.id])}><td><button class="link-knopf" data-aktion="dg-rollladen" data-id="${esc(r.id)}" title="${tr("Diagnose dieses Rollladens öffnen")}">${esc(r.name)}</button></td>
          <td>${esc(r.status || "–")}</td><td>${r.ziel === null || r.ziel === undefined ? "–" : `${esc(r.ziel)} %`}</td>
          <td>${r.position === null || r.position === undefined ? "–" : `${esc(r.position)} %`}</td><td>${zahl}</td></tr>`;
      }).join("")}</tbody></table>` : "";
    const gruppen = b?.gruppen?.length
      ? b.gruppen.map((g) => `<div class="protokoll-zeile"><b>${esc(g.name)}</b>: ${esc((g.mitglieder || []).join(", ") || "–")}</div>`).join("")
      : `<p class="hinweis">${tr("Keine Gruppen.")}</p>`;
    const allgemein = b ? { Version: b.version, "Home Assistant": b.home_assistant, ...b.allgemein } : null;
    return `${this._htmlDgUebersicht(dg, tr("Was bei den Einstellungen für alle Rollläden auffällt, darunter alle Rollläden in Kürze. Ein Klick auf den Namen öffnet dessen Diagnose."))}
      ${b ? this._karte(tr("Allgemein"), "", this._htmlDgWerte(allgemein), { icon: "ℹ️" })
        + this._karte(tr("Rollläden"), "", rolllaeden, { icon: "🏠" })
        + this._karte(tr("Gruppen"), "", gruppen, { icon: "👥" })
        + this._karte(tr("Entitäten der Einstellungen für alle Rollläden"), tr("Wetterstation, Warnsensoren, Alarme und Benachrichtigungen."), this._htmlDgEntitaeten(b.entitaeten), { icon: "🔗" }) : ""}
      ${this._nurExperte(this._karte(tr("Einstellung der Diagnose"), "", `<div class="raster">${this._feld(tr("Messwert gilt als veraltet nach"), "diagnose_veraltet_h", z.diagnose_veraltet_h, { typ: "zahl", min: 0, max: 720, einheit: tr("Std."), hinweis: tr("Meldet sich ein Sensor (z. B. Lux, Temperatur) so lange nicht, nennt die Diagnose ihn als auffällig. Schalter, Kontakte und Cover zählen nicht. 0 = nie. Vorgabe: 24.") })}</div>`, { icon: "⚙" }), abweichend(z.diagnose_veraltet_h, 24))}`;
  }

  _atSensor() {
    return this._entwurf && this._entwurfId ? this._rollladenEntitaet(this._entwurfId, this._entwurf.name, "sensor", "antriebstest") : null;
  }

  /** Andere Cover derselben Plattform (für den Sprungtest), ohne das eigene. */
  _atAndereCover() {
    const eigenes = this._entwurf?.cover?.entity_id;
    return andereCoverDerPlattform(this._hass, eigenes).map((eid) => [eid, this._anzeigeName(eid) || eid]);
  }

  /** Gemessene Zeiten je Durchlauf („zu 26 s, 25 s · auf 24 s“). */
  _atMesswerte(m) {
    const werte = (liste) => (liste || []).map((x) => `${dezimal(Number(x).toFixed(1))} s`).join(", ") || "–";
    return tr("zu {zu} · auf {auf}", { zu: werte(m?.zu), auf: werte(m?.auf) });
  }

  /** Karte „Messfahrt“: Testfahrten, aus denen Shuttermind die Antriebswerte vorschlägt (auch nur Teile davon). */
  _htmlAntriebstest() {
    const s = this._atSensor();
    const a = s?.attributes || {};
    const e = this._entwurf;
    const laeuft = a.status === "laeuft";
    const fehler = this._atFehler ? `<div class="meldung warn">${esc(this._atFehler)}</div>` : "";
    let inhalt = "";
    if (laeuft) {
      const mehrere = Number(a.durchlaeufe) > 1 && (a.umfang === "fahrzeit" || a.umfang === "komplett");
      const schritte = fortschrittSchritte(a.erledigt, a.phase, (a.schritte || []).slice(1), (x) => atSchrittName(x, mehrere));
      const gemessen = (a.umfang === "fahrzeit" || Number(a.durchlaeufe) > 1) && ((a.messwerte?.zu || []).length || (a.messwerte?.auf || []).length)
        ? `<div class="klein" data-at-gemessen>${tr("Gemessen")}: ${esc(this._atMesswerte(a.messwerte))}</div>` : "";
      inhalt = `<div data-at-laeuft>${this._htmlFortschritt(schritte, a.text || tr("Läuft …"), a.phase_seit, a.phase_dauer_s, !a.stoppuhr)}${gemessen}</div>
        <p>${a.wartet_auf_hand ? `<span class="klein" data-at-hand-hinweis>${tr("Erst „Fertig“ drücken, wenn der Rollladen nach der Handbedienung steht.")}</span><br><button class="primaer" data-aktion="at-fertig">✅ ${tr("Fertig")}</button> <button data-aktion="at-ueberspringen">${tr("Überspringen")}</button> ` : ""}${a.wartet_auf_ankunft ? `<button class="primaer" data-aktion="at-angekommen">✅ ${tr("Angekommen")}</button> ` : ""}<button data-aktion="at-abbrechen">${tr("Test abbrechen")}</button></p>`;
    } else {
      if (a.status === "fertig" && a.ergebnis) inhalt += this._htmlAtErgebnis(a);
      else if (a.status === "fehler" || a.status === "abgebrochen") inhalt += `<div class="meldung warn">${esc(a.text || "")}</div>`;
      inhalt += this._htmlBlockaden(a.blockaden);
      const umfang = AT_UMFAENGE[this._atUmfang] ? this._atUmfang : "komplett";
      inhalt += `<label class="feld"><span class="label">${tr("Was soll gemessen werden?")}</span><select data-at="umfang">${Object.entries(AT_UMFAENGE).map(([w, [t]]) => `<option value="${w}" ${w === umfang ? "selected" : ""}>${esc(tr(t))}</option>`).join("")}</select><span class="hinweis">${esc(tr(AT_UMFAENGE[umfang][1]))}</span></label>`;
      const andere = this._atAndereCover();
      const fremdAn = this._atFremdAn && andere.length > 0 && (umfang === "komplett" || umfang === "spruenge");
      const stoppuhr = umfang === "fahrzeit" && (this._atStoppuhr ?? e?.cover?.fahrstatus === "nein");
      const durchlaeufe = this._atDurchlaeufe ?? (umfang === "fahrzeit" ? 3 : 1);
      const pause = this._atPause ?? 120;
      const teile = [];
      if (umfang === "fahrzeit") {
        teile.push(`<label class="feld"><span class="label">${tr("Ankunft")}</span><select data-at="ankunft">
            <option value="meldung" ${stoppuhr ? "" : "selected"}>${tr("Meldet der Antrieb")}</option>
            <option value="stoppuhr" ${stoppuhr ? "selected" : ""}>${tr("Ich bestätige (Stoppuhr)")}</option>
          </select><span class="hinweis">${stoppuhr
    ? tr("Shuttermind startet die Fahrt, du drückst „Angekommen“, sobald der Rollladen steht. Für Antriebe, die die Ankunft spät oder gar nicht melden (z. B. FRITZ!Box).")
    : tr("Die Ankunft kommt aus den Meldungen des Antriebs. Meldet er nur selten (z. B. alle 30 Sekunden), ist die Stoppuhr genauer.")}</span></label>`);
      }
      if (umfang === "komplett" || umfang === "fahrzeit") {
        teile.push(`<div class="raster"><label class="feld"><span class="label">${tr("Durchläufe")}</span>
            <input type="number" min="1" max="5" data-at="durchlaeufe" value="${esc(durchlaeufe)}">
            <span class="hinweis">${tr("Je Durchlauf einmal ganz zu und ganz auf. Mehr Durchläufe = genauere Fahrzeit.")}</span></label>
          ${durchlaeufe > 1 ? `<label class="feld"><span class="label">${tr("Pause zwischen den Durchläufen")}</span>
            <span class="mit-einheit"><input type="number" min="30" max="900" data-at="pause" value="${esc(pause)}"><span class="einheit">${tr("Sek.")}</span></span>
            <span class="hinweis">${tr("Damit der Motor nicht überhitzt. Standard 2 Minuten.")}</span></label>` : ""}</div>`);
      }
      if (umfang === "komplett" || umfang === "hand") {
        const hand = umfang === "hand" && this._atHand === "aus" ? "hand" : this._atHand || "hand";
        const handOpt = [["hand", "Von Hand fahren"], ["keine", "Keine Bedienung am Rollladen"], ...(umfang === "komplett" ? [["aus", "Nicht testen"]] : [])]
          .map(([w, t]) => `<option value="${w}" ${w === hand ? "selected" : ""}>${esc(tr(t))}</option>`).join("");
        teile.push(`<label class="feld"><span class="label">${tr("Handbedienung")}</span><select data-at="hand">${handOpt}</select><span class="hinweis">${{
          hand: tr("Der Test bittet dich, den Rollladen einmal direkt zu fahren (Wandschalter, Fernbedienung oder App des Herstellers). Daran sieht er, ob Handbedienung gemeldet wird. „Fertig“ erst drücken, wenn er wieder steht."),
          keine: tr("Nur über Home Assistant bedienbar. Ohne eigene Bedienung kann eine Bewegung ohne Befehl aus Home Assistant nur eine falsche Meldung sein: Vorschlag „Nur über Home Assistant“. Wandschalter und Karten in Home Assistant zählen weiter."),
          aus: tr("„Wie wird dieser Rollladen bedient?“ bleibt offen; dann bitte selbst einstellen."),
        }[hand]}</span></label>`);
      }
      if (umfang === "komplett" || umfang === "spruenge") {
        const gewaehlt = andere.some(([eid]) => eid === this._atFremd) ? this._atFremd : andere[0]?.[0] || "";
        teile.push(`<label class="haken"><input type="checkbox" data-aktion="at-fremd-an" ${fremdAn ? "checked" : ""} ${andere.length ? "" : "disabled"}><span><b>${tr("Ein anderes Cover derselben Plattform fahren lassen")}</b><span class="hinweis">${andere.length
    ? tr("Manche Antriebe (z. B. Velux an der KLF200) melden falsche Sprünge, wenn ein anderes Cover am selben Gateway fährt. Das gewählte Cover fährt dazu kurz in die Gegenrichtung und danach zurück an seinen Platz.")
    : tr("Kein anderes Cover derselben Plattform gefunden.")}</span></span></label>
          ${fremdAn ? `<label class="feld"><span class="label">${tr("Welches Cover darf fahren?")}</span><select data-at="fremd">${andere.map(([eid, name]) => `<option value="${esc(eid)}" ${eid === gewaehlt ? "selected" : ""}>${esc(name)}</option>`).join("")}</select></label>` : ""}`);
      }
      const fahrzeit = Math.max(Number(e?.cover?.fahrzeit_zu_s) || 0, Number(e?.cover?.fahrzeit_auf_s) || 0) || null;
      const dauer = atDauerMin({ umfang, durchlaeufe, pause_s: pause, fremd: fremdAn, fahrzeit_s: fahrzeit });
      inhalt += `${teile.join("")}
        <p><button class="primaer" data-aktion="at-start">${tr("Messfahrt starten")}</button> <span class="klein">${dauer === 1 ? tr("Dauer etwa 1 Minute.") : tr("Dauer etwa {n} Minuten.", { n: dauer })}</span></p>`;
      const gespeichert = gesetzt(e?.cover?.fahrzeit_auf_s) || gesetzt(e?.cover?.fahrzeit_zu_s);
      if (gespeichert) {
        inhalt += `<p style="margin-top:16px"><button class="gefahr klein-knopf" data-aktion="at-fahrzeiten-leeren">${tr("Fahrzeiten zurücksetzen")}</button>
          <span class="klein">${tr("Gespeichert: auf {auf} s, zu {zu} s. Löscht beide Fahrzeiten.", { auf: esc(e.cover.fahrzeit_auf_s ?? "–"), zu: esc(e.cover.fahrzeit_zu_s ?? "–") })}</span></p>`;
      }
    }
    return this._karte(
      tr("Messfahrt"),
      tr("Testfahrten, bei denen Shuttermind jede Meldung des Antriebs aufzeichnet. Daraus schlägt es die Antriebswerte vor: Meldet „öffnet/schließt“, Verzögerung der Rückmeldung, Fahrzeiten, Position anfahrbar, Stopp möglich und woran Handbedienung erkannt wird. Du kannst alles auf einmal oder nur einen Teil messen; übernommen wird nur, was du auswählst."),
      `<p class="warn-text">⚠ <b>${tr("Der Rollladen fährt wirklich")}</b> ${tr("– auch im Probebetrieb. Die Automatik pausiert währenddessen. Der Rollladen muss vorher gespeichert sein.")}</p>${fehler}${inhalt}`,
      { icon: "🔧" },
    );
  }

  /** Zuletzt nicht angekommene Fahrten mit Außentemperatur (zeigt, ob es am Frost liegt). */
  _htmlBlockaden(liste) {
    if (!Array.isArray(liste) || !liste.length) return "";
    const zeilen = liste.map((b) => {
      const zeit = new Date(b.zeit).toLocaleString(ORTSFORMAT, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
      const temp = b.temp == null ? "" : ` ${tr("bei {t} °C", { t: dezimal(b.temp) })}`;
      return `<li>${esc(zeit)}: ${tr("sollte auf {ziel} %, stand auf {ist} %", { ziel: esc(b.ziel), ist: esc(b.position) })}${esc(temp)}${b.frost ? ` – ${tr("vermutlich festgefroren")}` : ""}</li>`;
    }).join("");
    return `<details class="blockaden"><summary>${tr("Nicht angekommen")} (${liste.length}) <span class="klein">${tr("– Fahrten, die ihr Ziel nicht erreicht haben")}</span></summary><ul class="klein">${zeilen}</ul></details>`;
  }

  _htmlAtErgebnis(a) {
    const e = a.ergebnis;
    const zahl = (x, einheit) => (x == null ? "–" : `${dezimal(x)} ${einheit}`);
    const janein = (x) => (x == null ? tr("nicht getestet") : x ? tr("ja") : tr("nein"));
    const umfang = e.umfang || "komplett";
    const mehrere = (e.messwerte?.zu || []).length > 1 || (e.messwerte?.auf || []).length > 1;
    const alle = {
      fahrstatus: [tr("Meldet „öffnet/schließt“"), e.fahrstatus ? tr("ja") : tr("nein")],
      abstand: [tr("Abstand der Meldungen"), e.meldeabstand_s == null ? "–" : tr("bis {wert}", { wert: zahl(e.meldeabstand_s, "s") })],
      fahrzeit: [tr("Fahrzeit zu / auf"), `${zahl(e.fahrzeit_zu_s, "s")} / ${zahl(e.fahrzeit_auf_s, "s")}${mehrere ? ` ${tr("(längste)")}` : ""}`],
      gemessen: [tr("Gemessen"), this._atMesswerte(e.messwerte)],
      endlagen: [tr("Endlagen (zu / auf)"), `${zahl(e.endlage_zu, "%")} / ${zahl(e.endlage_auf, "%")}`],
      position: [tr("Position angefahren"), e.position == null ? tr("nicht getestet") : tr("steht auf {wert}", { wert: zahl(e.position, "%") })],
      stopp: [tr("Stopp hält an"), janein(e.stopp)],
      hand: [tr("Handbedienung gemeldet"), janein(e.hand_gemeldet)],
      spruenge: [tr("Sprünge ohne Befehl"), String(e.spruenge ?? 0)],
    };
    const auswahl = {
      komplett: ["fahrstatus", "abstand", "fahrzeit", ...(mehrere ? ["gemessen"] : []), "endlagen", "position", "stopp", "hand", "spruenge"],
      fahrzeit: ["fahrzeit", "gemessen", ...(e.stoppuhr ? [] : ["endlagen"])],
      faehigkeiten: ["endlagen", "position", "stopp"],
      hand: ["hand", "spruenge"],
      spruenge: ["spruenge"],
    }[umfang] || Object.keys(alle);
    const zeilen = auswahl.map((k) => alle[k]);
    // Verglichen wird mit dem jetzigen Stand: „aktuell“ im gespeicherten Ergebnis ist der Stand zur Zeit der Messung.
    const cover = this._entwurf?.cover || {};
    const liste = e.vorschlaege || [];
    const offen = liste.filter((v) => cover[v.feld] !== v.wert).length;
    const vorschlaege = liste.map((v, i) => {
      const name = esc(AT_FELDER[v.feld] ? tr(AT_FELDER[v.feld]) : v.feld);
      return cover[v.feld] === v.wert
        ? `<p class="haken" data-at-erledigt>✓ <span><b>${name}: ${esc(atWert(v.feld, v.wert))}</b><span class="hinweis">${tr("schon so eingestellt")}</span></span></p>`
        : `<label class="haken"><input type="checkbox" data-at-vorschlag="${i}" checked><span><b>${name}: ${esc(atWert(v.feld, cover[v.feld]))} → ${esc(atWert(v.feld, v.wert))}</b><span class="hinweis">${esc(v.grund)}</span></span></label>`;
    }).join("");
    const gemerkt = this._atUebernommen === a.zeit && this._ungespeichert
      ? `<p class="klein">✓ ${tr("Übernommen – bitte oben „Speichern“.")}</p>` : "";
    const knopf = offen ? `<p><button class="primaer" data-aktion="at-uebernehmen">${tr("Ausgewählte übernehmen")}</button> <span class="klein">${tr("Danach speichern.")}</span></p>` : "";
    // Aufgeklappt nur, solange etwas zu tun ist; je Messung gemerkt, damit ein neues Ergebnis wieder auffällt.
    const klapp = `at-erg-${this._entwurfId}-${a.zeit || ""}`;
    const aufgeklappt = this._offen[klapp] ?? Boolean(offen || gemerkt);
    return `<details class="at-ergebnis" data-abschnitt="${esc(klapp)}" ${aufgeklappt ? "open" : ""}><summary class="meldung ok"><b>${esc(a.text || tr("Fertig"))}</b>${a.zeit ? ` <span class="klein">(${esc(new Date(a.zeit).toLocaleString(ORTSFORMAT))})</span>` : ""}${liste.length && !offen ? ` <span class="klein">${tr("– alles übernommen")}</span>` : ""}</summary>
      <dl class="as-liste">${zeilen.map(([n, w]) => `<dt>${esc(n)}</dt><dd>${esc(w)}</dd>`).join("")}</dl>
      ${(e.hinweise || []).length ? `<ul class="klein">${e.hinweise.map((h) => `<li>${esc(h)}</li>`).join("")}</ul>` : ""}
      ${vorschlaege ? `<div class="label" data-at-vorschlaege-titel>${offen ? tr("Vorschläge zum Übernehmen") : tr("Vorschläge – alles übernommen")}</div><div data-at-vorschlaege>${vorschlaege}</div>
        ${gemerkt}${knopf}` : ""}</details>`;
  }

  async _antriebstest(aktion) {
    if (aktion === "fahrzeiten_leeren" && window.confirm &&
        !this._bestaetige(tr("Fahrzeit auf und Fahrzeit zu löschen?"))) return;
    const felder = { rollladen_id: this._entwurfId, aktion };
    if (aktion === "start") {
      const umfang = AT_UMFAENGE[this._atUmfang] ? this._atUmfang : "komplett";
      felder.umfang = umfang;
      const hand = umfang === "hand" && this._atHand === "aus" ? "hand" : this._atHand || "hand";
      felder.hand = hand === "hand";
      felder.keine_bedienung = hand === "keine";
      if (umfang === "komplett" || umfang === "fahrzeit") {
        felder.durchlaeufe = this._atDurchlaeufe ?? (umfang === "fahrzeit" ? 3 : 1);
        felder.pause_s = this._atPause ?? 120;
      }
      felder.stoppuhr = umfang === "fahrzeit" && !!(this._atStoppuhr ?? this._entwurf?.cover?.fahrstatus === "nein");
      if (this._atFremdAn && (umfang === "komplett" || umfang === "spruenge")) {
        const auswahl = this.shadowRoot.querySelector('[data-at="fremd"]')?.value || "";
        if (auswahl) {
          felder.fremd = auswahl;
          this._atFremd = auswahl;
        }
      }
    }
    try {
      const antwort = await this._ws("antriebstest", felder);
      this._atFehler = antwort.ok ? "" : antwort.fehler || tr("Fehlgeschlagen.");
      if (aktion === "fahrzeiten_leeren" && antwort.ok && this._entwurf) {
        // auch im offenen Formular, sonst schreibt „Speichern“ die alten Zeiten zurück
        this._entwurf.cover.fahrzeit_auf_s = null;
        this._entwurf.cover.fahrzeit_zu_s = null;
        if (this._entwurf.cover.fahrstatus === "nein") this._entwurf.cover.fahrstatus = null; // sonst Pflichtfeld leer
      }
    } catch (err) {
      this._atFehler = tr("Fehlgeschlagen: {fehler}", { fehler: fehlertext(err) });
    }
    this._zeichne();
  }

  /** Eingaben der Karte „Messfahrt“ vor dem Start. */
  _atGeaendert(el) {
    const feld = el.getAttribute("data-at");
    if (feld === "fremd") {
      this._atFremd = el.value;
      return;
    }
    if (feld === "hand") this._atHand = el.value;
    else if (feld === "umfang") {
      this._atUmfang = el.value;
      this._atDurchlaeufe = null; // je Umfang eigene Vorgabe (Komplett 1, Fahrzeiten 3)
    } else if (feld === "ankunft") this._atStoppuhr = el.value === "stoppuhr";
    else if (feld === "durchlaeufe") this._atDurchlaeufe = Math.min(5, Math.max(1, Math.round(Number(el.value)) || 1));
    else if (feld === "pause") this._atPause = Math.min(900, Math.max(30, Number(el.value) || 120));
    this._zeichne();
  }

  /** Gewählte Vorschläge der letzten Messfahrt in den Entwurf übernehmen (gespeichert wird mit „Speichern“). */
  _atUebernehmen() {
    const a = this._atSensor()?.attributes;
    const vorschlaege = a?.ergebnis?.vorschlaege || [];
    if (!this._entwurf || !vorschlaege.length) return;
    const gewaehlt = [...this.shadowRoot.querySelectorAll("[data-at-vorschlag]")].filter((el) => el.checked).map((el) => Number(el.getAttribute("data-at-vorschlag")));
    for (const i of gewaehlt) {
      const v = vorschlaege[i];
      if (v) this._entwurf.cover[v.feld] = v.wert;
    }
    if (gewaehlt.length) {
      this._ungespeichert = true;
      this._atUebernommen = a.zeit;
      this._meldung = tr("Vorschläge der Messfahrt übernommen – bitte speichern.");
    }
    this._zeichne();
  }

  /** Status-Sensor des bearbeiteten Rollladens (Quelle der Diagnose). */
  _diagnoseSensor() {
    return this._entwurf && this._entwurfId ? this._rollladenEntitaet(this._entwurfId, this._entwurf.name, "sensor", "status") : null;
  }

  /** Inhalt der Diagnose: Ergebnis, Randbedingungen und eine Zeile je Modus in Prioritätsreihenfolge. */
  _diagnoseInhalt() {
    const s = this._diagnoseSensor();
    const a = s?.attributes;
    if (!a || a.ziel_position === undefined) return `<p class="hinweis">${tr("Noch keine Entscheidung bekannt – der Rollladen muss gespeichert und geladen sein.")}</p>`;
    const uhr = (iso) => (iso ? new Date(iso).toLocaleTimeString(ORTSFORMAT, { hour: "2-digit", minute: "2-digit" }) : null);
    const ziel = a.ziel_position === null ? tr("keine Fahrt") : `${a.ziel_position} %`;
    const cover = this._entwurf?.cover?.entity_id ? this._hass?.states?.[this._entwurf.cover.entity_id] : null;
    const ist = cover?.attributes?.current_position;
    const fensterSensor = this._rollladenEntitaet(this._entwurfId, this._entwurf.name, "sensor", "fensterzustand");
    const fenster = fensterSensor?.state;
    const flaggen = [
      a.automatik === false ? `<span class="chip chip-warn">${tr("Automatik aus")}</span>` : `<span class="chip">${tr("Automatik an")}</span>`,
      a.testbetrieb ? `<span class="chip chip-warn">${tr("Probebetrieb (fährt nicht)")}</span>` : "",
      a.manuell_bis ? `<span class="chip chip-warn">${tr("Handbedienung bis {zeit}", { zeit: esc(uhr(a.manuell_bis)) })}</span>` : "",
      a.gesperrt_bis ? `<span class="chip chip-warn">${tr("Fahrbefehle gesperrt bis {zeit}", { zeit: esc(uhr(a.gesperrt_bis)) })}</span>` : "",
      a.sperre_blockiert ? `<span class="chip chip-warn">${esc(a.sperre_blockiert)}</span>` : "",
      ...(a.warnungen || []).map((w) => `<span class="chip chip-warn">⚠️ ${esc(w)}</span>`),
      fenster && fenster !== "geschlossen" && fenster !== "unknown" ? `<span class="chip chip-warn">${tr("Fenster")}: ${esc(fenster)}</span>` : "",
      a.schlummer_latch === "gesetzt" ? `<span class="chip chip-warn">${tr("Schlummermodus hält")}</span>` : "",
      a.min_position !== null && a.min_position !== undefined ? `<span class="chip">${tr("nicht unter {p} %", { p: esc(a.min_position) })}</span>` : "",
      a.max_position !== null && a.max_position !== undefined ? `<span class="chip">${tr("nicht über {p} %", { p: esc(a.max_position) })}</span>` : "",
    ].filter(Boolean).join(" ");
    const STATUS = { gewinner: ["🏆", tr("gewinnt")], ueberstimmt: ["⬇", tr("überstimmt")], inaktiv: ["○", tr("inaktiv")], stumm: ["🔇", tr("stumm")], fenster: ["🖼", tr("Fenster")], grenzen: ["↕", tr("Grenzen")], sperre: ["🔒", tr("Sperre")], wartet: ["…", tr("wartet")] };
    const zeilen = (a.diagnose || []).map((z, k) => {
      const [symbol, name] = STATUS[z.status] || ["•", z.status];
      const detail = z.grund && z.grund !== z.text ? `<div class="klein">${esc(z.grund)}</div>` : "";
      return `<tr class="diag-${esc(z.status)}"><td>${k + 1}</td><td><b>${esc(z.name)}</b></td>
        <td><span class="diag-status">${symbol} ${esc(name)}</span></td><td>${z.position === null || z.position === undefined ? "–" : `${esc(z.position)} %`}</td>
        <td>${esc(z.text)}${detail}</td></tr>`;
    }).join("");
    const tabelle = zeilen
      ? `<table class="tabelle diag-tabelle"><tr><th>#</th><th>${tr("Modus")}</th><th>${tr("Status")}</th><th>${tr("Position")}</th><th>${tr("Was los ist")}</th></tr>${zeilen}</table>`
      : `<p class="hinweis">${tr("Keine aktiven Modi.")}</p>`;
    return `<p><b>${tr("Ziel")}: ${esc(ziel)}</b>${ist !== undefined ? ` · ${tr("jetzt {p} %", { p: esc(ist) })}` : ""} – ${esc(a.grund || "")}</p>
      <div class="diag-flaggen">${flaggen}</div>${tabelle}
      <p class="klein">${tr("Der oberste Modus mit einer Position gewinnt (Reihenfolge wie im Reiter „Modi“). Fenster-Verhalten, Grenzen und Handbedienung wirken zusätzlich.")}${a.fahrplan ? ` ${tr("Fahrplan")}: ${esc(a.fahrplan)}.` : ""}</p>`;
  }

  _htmlDiagnoseKarte() {
    return this._karte(
      tr("Diagnose – warum steht der Rollladen so?"),
      tr("Live aus der laufenden Steuerung: welcher Modus gerade entscheidet, wer überstimmt wurde und warum die anderen nichts melden."),
      `<div data-diag>${this._diagnoseInhalt()}</div>`,
      { icon: "🔍" },
    );
  }

  _htmlTestenKarte() {
    const e = this._entwurf;
    const aktiv = e.modi.filter((m) => m.aktiv);
    const hatSchlummer = aktiv.some((m) => m.typ === "schlummer");
    const optionen = aktiv.map((m) => `<option value="${esc(m.id)}" ${m.id === this._testModus ? "selected" : ""}>${esc(m.name)}</option>`).join("");
    const meldung = this._testMeldung ? `<div class="meldung ${this._testFehler ? "warn" : "ok"}">${esc(this._testMeldung)}</div>` : "";
    const festhalten = this._karte(
      tr("Modus festhalten"),
      tr("Einen Modus von Hand festhalten, um Positionen und Verhalten auszuprobieren, ohne auf Zeiten zu warten."),
      `<p class="warn-text">⚠ <b>${tr("Der Rollladen fährt wirklich")}</b> ${tr("(außer im Probebetrieb). Ein festgehaltener Modus endet <b>automatisch nach 30 Minuten</b>, beim Zurücksetzen oder mit „Test beenden“.")}</p>
       <p class="hinweis">${tr("Es gilt der zuletzt <b>gespeicherte</b> Stand des Rollladens")}${this._ungespeichert ? ` ${tr("– du hast ungespeicherte Änderungen")}` : ""}.</p>
       ${meldung}
       <div class="feld"><label>${tr("Modus festhalten")}</label>
         <select data-test="modus">${optionen}</select>
         <div class="hinweis">${tr("Der Modus gilt unabhängig von Zeiten und Bedingungen als aktiv und liefert seine Position. Fenster-Verhalten, Grenze/Sperre und Sperren wirken weiter.")}</div></div>
       <div class="feld"><label>${tr("Position überschreiben (optional)")}</label>
         <span class="mit-einheit"><input type="number" min="0" max="100" data-test="position" placeholder="${tr("leer = Position des Modus")}" value="${this._testPosition ?? ""}"><span class="einheit">%</span></span></div>
       <p><button class="primaer" data-aktion="test-modus">${tr("Modus festhalten (30 Min.)")}</button>
          <button data-aktion="test-ende">${tr("Test beenden")}</button></p>
       <p class="hinweis">${tr("Dasselbe geht auch über die Entitäten „Test: Modus festhalten“ und „Test: Schlummermodus auslösen“ sowie die Aktionen")} <code>shuttermind.test_mode</code> ${tr("und")} <code>shuttermind.test_set_latch</code>.</p>`,
      { icon: "📌" },
    );
    const latch = hatSchlummer ? this._karte(
      tr("Schlummermodus testen"),
      tr("Der Schlummermodus wird sofort ausgelöst, danach lässt sich das Aufheben ausprobieren (Öffnen von Hand, Knopf „Schlummermodus aufheben“ oder Reset)."),
      "",
      { icon: "🧸", knopf: `<button data-aktion="test-latch">${tr("Jetzt auslösen")}</button>` },
    ) : "";
    return festhalten + latch;
  }

  _htmlVorschau() {
    const e = this._entwurf;
    const v = this._vorschau;
    const heute = new Date();
    const datum = this._vorschauDatum || `${heute.getFullYear()}-${String(heute.getMonth() + 1).padStart(2, "0")}-${String(heute.getDate()).padStart(2, "0")}`;
    const zeit = this._vorschauZeit || "12:00";
    const zustaende = [["geschlossen", tr("Geschlossen")], ...(e.fensterzustaende.length
      ? e.fensterzustaende.map((z) => [z.id, z.name || z.id])
      : [["geoeffnet", tr("Geöffnet (ein Sensor ist offen oder gekippt)")]])];
    const opt = zustaende.map(([k, t]) => `<option value="${esc(k)}" ${k === (this._vorschauFenster || "geschlossen") ? "selected" : ""}>${esc(t)}</option>`).join("");
    let ergebnis = "";
    if (this._vorschauFehler) ergebnis = `<div class="meldung warn">${esc(this._vorschauFehler)}</div>`;
    else if (v) {
      const r = v.ergebnis;
      const pos = r.position === null ? tr("keine Fahrt") : `${r.position} %`;
      const grenzen = [r.min_position !== null ? tr("nicht unter {p} %", { p: r.min_position }) : "", r.max_position !== null ? tr("nicht über {p} %", { p: r.max_position }) : ""].filter(Boolean).join(", ");
      const spur = r.spur.map((s) => `<li><b>${esc(s.modus)}</b>: ${esc(s.status)}</li>`).join("");
      const verlauf = v.verlauf.map((x) => `<tr><td>${esc(x.zeit)}</td><td>${x.position === null ? "–" : `${x.position} %`}</td><td>${esc(x.modus || tr("Standardposition"))}</td><td>${esc(x.grund)}</td></tr>`).join("");
      ergebnis = `<div class="meldung ok"><b>${esc(v.zeitpunkt)}</b> (${esc(v.tagesart)}): ${esc(pos)}${grenzen ? ` (${esc(grenzen)})` : ""} – ${esc(r.grund)}</div>
        <details open><summary>${tr("Wie es dazu kommt")}</summary><ul>${spur}</ul></details>
        <details open><summary>${tr("Verlauf an diesem Tag")}</summary>
          <table class="verlauf-tabelle"><thead><tr><th>${tr("ab")}</th><th>${tr("Position")}</th><th>${tr("Modus")}</th><th>${tr("Grund")}</th></tr></thead><tbody>${verlauf}</tbody></table></details>`;
    }
    return `<h4 class="zwischen">${tr("Was gilt zu einer anderen Uhrzeit?")}</h4>
      <p class="hinweis">${tr("Nur Rechnen – es wird nichts gefahren und nichts gespeichert. Gerechnet wird mit den gespeicherten Einstellungen und dem aktuellen Stand (Schalter, Schlummermodus, Pausen). Hitzeschutz und künftige Zeitpunkte „Nach der Helligkeit“ hängen von Sensorwerten ab und werden nicht vorhergesagt; Bedingungen (Alternative Position, Grenze/Sperre) gelten so wie zuletzt ausgewertet.")}</p>
      <div class="raster">
        <label class="feld"><span class="label">${tr("Datum")}</span><input type="date" data-test="datum" value="${esc(datum)}"></label>
        <label class="feld"><span class="label">${tr("Uhrzeit")}</span><input type="time" data-test="uhrzeit" value="${esc(zeit)}"></label>
        <label class="feld"><span class="label">${tr("Fensterzustand")}</span><select data-test="fenster">${opt}</select></label>
      </div>
      <p><button class="primaer" data-aktion="vorschau">${tr("Vorschau berechnen")}</button></p>
      ${ergebnis}`;
  }

  async _vorschauRechnen() {
    const datum = this.shadowRoot.querySelector('[data-test="datum"]')?.value;
    const zeit = this.shadowRoot.querySelector('[data-test="uhrzeit"]')?.value;
    const fenster = this.shadowRoot.querySelector('[data-test="fenster"]')?.value || "geschlossen";
    this._vorschauDatum = datum;
    this._vorschauZeit = zeit;
    this._vorschauFenster = fenster;
    this._vorschauFehler = "";
    try {
      const antwort = await this._ws("vorschau", { rollladen_id: this._entwurfId, datum, zeit, fenster_zustand: fenster });
      if (!antwort.ok) { this._vorschauFehler = antwort.fehler || tr("Fehlgeschlagen."); this._vorschau = null; }
      else this._vorschau = antwort;
    } catch (err) {
      this._vorschauFehler = tr("Fehlgeschlagen: {fehler}", { fehler: fehlertext(err) });
      this._vorschau = null;
    }
    this._zeichne();
  }

  async _testen(aktion) {
    const modus = this.shadowRoot.querySelector('[data-test="modus"]')?.value || undefined;
    const roh = this.shadowRoot.querySelector('[data-test="position"]')?.value;
    const position = roh === undefined || roh === "" ? null : Number(roh);
    this._testModus = modus;
    this._testPosition = position;
    try {
      const felder = { rollladen_id: this._entwurfId, aktion };
      if (aktion === "modus") { felder.modus_id = modus; felder.position = position; }
      if (aktion === "latch") felder.position = position;
      const antwort = await this._ws("test", felder);
      this._testFehler = !antwort.ok;
      if (!antwort.ok) this._testMeldung = antwort.fehler || tr("Fehlgeschlagen.");
      else if (aktion === "modus") {
        const bis = antwort.test_bis ? new Date(antwort.test_bis).toLocaleTimeString(ORTSFORMAT, { hour: "2-digit", minute: "2-digit" }) : "";
        this._testMeldung = tr("Modus „{modus}“ ist festgehalten bis {bis} Uhr.", { modus: antwort.modus, bis });
      } else if (aktion === "ende") this._testMeldung = tr("Test beendet – die normale Automatik gilt wieder.");
      else this._testMeldung = tr("Schlummermodus ausgelöst.");
    } catch (err) {
      this._testFehler = true;
      this._testMeldung = tr("Fehlgeschlagen: {fehler}", { fehler: fehlertext(err) });
    }
    this._zeichne();
  }

  // ----- Tab Allgemein -------------------------------------------------------------------------------------------------

  _htmlHandbedienung(e) {
    return this._auswahl(tr("Wie wird dieser Rollladen bedient?"), "cover.handbedienung", e.cover.handbedienung, [["", tr("– noch offen (Messfahrt) –")], ["rueckmeldung", tr("Auch am Antrieb selbst")], ["befehle", tr("Nur über Home Assistant")]], { hinweis: tr("Im Zweifel die Auswahl so lassen: Die Messfahrt findet es später heraus. „Nur über Home Assistant“: Der Rollladen wird nur über Karten, Gruppen, Wandschalter, Automationen und Home Assistant gesteuert. „Auch am Antrieb selbst“: Der Rollladen hat eigene Bedienmöglichkeiten (Funkfernbedienung, Taster am Motor, Hersteller-App); jede Bewegung ohne Befehl von Shuttermind zählt als Handbedienung und kann bei Festfrieren oder Hindernis fälschlich anschlagen. Die Messfahrt kann das später ermitteln.") });
  }

  /** Fein-Einstellungen zum Fahren (Editor und Assistent). ``handbedienung``: die Auswahl, falls sie mit hinein soll. */
  _htmlFahrFelder(e, handbedienung = "") {
    const f = Object.entries(FAEHIGKEIT_TEXT).map(([k, v]) => [k, tr(v)]);
    const ohneStatus = e.cover.fahrstatus === "nein";
    const pflicht = (label) => (ohneStatus ? `${label} ${tr("(Pflicht)")}` : label);
    const pflichtText = ohneStatus ? ` ${tr("Pflicht, weil der Antrieb nicht „öffnet/schließt“ meldet.")}` : "";
    const neustart = `${this._nurExperte(this._feld(tr("Wartezeit nach HA-Start"), "start_wartezeit_s", e.start_wartezeit_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Nach einem Neustart von Home Assistant fahren Automatik und Wandschalter erst nach dieser Zeit, damit alle Sensoren verfügbar sind. Nach dem Speichern oder Neuladen gilt sie nicht.") }), abweichend(e.start_wartezeit_s, 60))}
        ${this._nurExperte(this._feld(tr("Positionskorrektur nach Neustart ab"), "neustart_korrektur_prozent", e.neustart_korrektur_prozent, { typ: "prozent", min: 0, max: 100, hinweis: tr("Steht der Rollladen nach dem Neustart um mehr als so viele Prozent anders als zuletzt gefahren (Stromausfall, falscher Zustand des Antriebs, von Hand verstellt), fährt die Automatik ihn neu auf das berechnete Ziel. 100 = aus. Ohne Positionsmeldung des Antriebs wird nichts korrigiert.") }), abweichend(e.neustart_korrektur_prozent, 8))}`.trim();
    const antrieb = `<div class="raster">
        ${this._auswahl(tr("Position anfahrbar"), "cover.position", e.cover.position, f, { hinweis: tr("Kann der Antrieb beliebige Prozentwerte anfahren? Bei „nein“ sind Zwischenwerte (z. B. 30 %) nicht erlaubt. Wird mit der Messfahrt ermittelt.") })}
        ${this._auswahl(tr("Stopp möglich"), "cover.stopp", e.cover.stopp, f, { hinweis: tr("Hält der Antrieb auf „Stopp“ wirklich an? Die Messfahrt hält ihn dazu beim Zufahren an.") })}
        ${this._auswahl(tr("Meldet „öffnet/schließt“"), "cover.fahrstatus", e.cover.fahrstatus, f, { hinweis: tr("Meldet der Antrieb „öffnet/schließt“? Wenn nicht, nimmt Shuttermind nach einem Fahrbefehl für die Fahrzeit unten eine Fahrt an (Anzeige, Stopp, Positionskontrolle); dann sind Fahrzeiten und Verzögerung Pflicht.") })}
        ${handbedienung}
        ${this._feld(pflicht(tr("Verzögerung der Rückmeldung")), "cover.meldeverzoegerung_s", e.cover.meldeverzoegerung_s, { typ: "zahl", min: 0, max: 300, einheit: tr("Sek."), klasse: ohneStatus ? "pflicht" : "", hinweis: `${tr("Für Antriebe, deren Position nur in Abständen abgefragt wird (z. B. FRITZ!Box alle 30 Sekunden): So lange kommt die Rückmeldung später. Shuttermind rechnet Meldungen dann so lange länger zur eigenen Fahrt (statt Handbedienung) und prüft das Ziel entsprechend später. 0 = Rückmeldung sofort.")}${pflichtText}` })}
        <div class="feld-haken">${this._haken(tr(e.behangtyp === "markise" ? "Richtung invertiert (0 % = ausgefahren)" : "Richtung invertiert (0 % = offen)"), "cover.invertiert", e.cover.invertiert, tr(e.behangtyp === "markise" ? "Nur für Antriebe, bei denen 0 % „ausgefahren“ bedeutet. Shuttermind rechnet dann um." : "Nur für Antriebe, bei denen 0 % „offen“ bedeutet. Shuttermind rechnet dann um."))}</div>
      </div>`;
    // ohne Expertenmodus eingeklappt, sobald die Antriebswerte bekannt sind (die Messfahrt ermittelt es)
    const antriebOffen = fahrverhaltenOffen(e.cover).length > 0 || ohneStatus;
    const antriebBlock = this._experte()
      ? `<h4 class="zwischen">📡 ${tr("Antrieb und Rückmeldung")}</h4>${antrieb}`
      : `<details class="fein-details" data-abschnitt="fv-antrieb" ${(this._offen["fv-antrieb"] ?? antriebOffen) ? "open" : ""}><summary>📡 ${tr("Antrieb und Rückmeldung")} <span class="klein">${tr("(normalerweise ermittelt die Messfahrt das)")}</span></summary>${antrieb}</details>`;
    return `${this._fahigkeitenInfo(e)}
      ${antriebBlock}
      <h4 class="zwischen">⏱️ ${tr("Fahrzeiten")}</h4>
      <div class="raster">
        ${this._feld(pflicht(tr("Fahrzeit auf")), "cover.fahrzeit_auf_s", e.cover.fahrzeit_auf_s, { typ: "zahl", min: 1, max: 600, einheit: tr("Sek."), klasse: ohneStatus ? "pflicht" : "", hinweis: `${tr("So lange braucht der Rollladen von ganz zu bis ganz auf. Bei Teilfahrten wird anteilig gerechnet.")}${pflichtText}` })}
        ${this._feld(pflicht(tr("Fahrzeit zu")), "cover.fahrzeit_zu_s", e.cover.fahrzeit_zu_s, { typ: "zahl", min: 1, max: 600, einheit: tr("Sek."), klasse: ohneStatus ? "pflicht" : "" })}
      </div>
      <h4 class="zwischen">🛡️ ${tr("Pausen und Schutz")}</h4>
      <div class="raster">
        ${this._nurExperte(this._feld(tr("Mindeständerung"), "mindest_aenderung_prozent", e.mindest_aenderung_prozent, { typ: "prozent", min: 0, max: 100, hinweis: tr("Kleinere Positionsänderungen werden nicht gefahren (schont den Motor). Ganz auf/zu wird immer gefahren.") }), abweichend(e.mindest_aenderung_prozent, 2))}
        ${this._nurExperte(this._feld(tr("Pause zwischen Fahrten (Standard)"), "mindest_abstand_s", e.mindest_abstand_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Standard für automatische Fahrbefehle dieses Rollladens. Jeder Modus kann einen eigenen Wert festlegen; sonst gilt dieser.") }), abweichend(e.mindest_abstand_s, 5))}
        ${this._feld(tr("Motorschutz: Fahrzeit je Stunde"), "motorschutz_min", e.motorschutz_min, { typ: "zahl", min: 0, max: 60, einheit: tr("Min."), hinweis: tr("Höchstens so lange fährt die Automatik pro Stunde, danach wartet sie. Nie gebremst: Bedienung von Hand, Wetterschutz, Alarm und Öffnen bei offenem Fenster. Ohne gemessene Fahrzeit zählen 45 Sekunden für den ganzen Weg. 0 = aus.") })}
      </div>
      ${neustart ? `<h4 class="zwischen">🔄 ${tr("Nach einem Neustart")}</h4><div class="raster">${neustart}</div>` : ""}
      ${this._expertenTipp()}`;
  }

  /** Ohne Wetterschutz reagiert Shuttermind nicht auf Unwetter; ob nötig, entscheidet der Mensch (Antriebe mit eigenem Schutz). */
  _htmlWetterHinweis(e) {
    if (e.modi.some((m) => m.typ === "wetterschutz" && m.aktiv !== false)) return "";
    return `<p class="info-hinweis" data-wetterhinweis>⛈ ${tr("Kein Wetterschutz eingerichtet: Shuttermind reagiert bei diesem Behang nicht auf Sturm, Hagel oder Regen. Ist das nötig, füge im Reiter „Modi“ den Modus „Wetterschutz“ hinzu. Manche Antriebe haben bereits selbst einen Windschutz.")}</p>`;
  }

  /** Behang wählen; neue Typen erscheinen nur mit „Experimentelle Funktionen“. */
  /** Der Behang wird beim Anlegen festgelegt („+ Markise“) und lässt sich danach nicht ändern. */
  /** Gehören Lamellen-Felder auf diese Seite? (Jalousie oder eine Gruppe nur aus Jalousien) */
  _mitLamellen() {
    // Alarme gelten für alle: das Feld erscheint, sobald es eine Jalousie gibt
    if (this._ansicht === "zentrale") return (this._liste || []).some((r) => behangVon(r.daten) === "jalousie");
    const e = this._entwurf;
    if (this._ansicht !== "gruppe") return e?.behangtyp === "jalousie";
    const mitglieder = (this._liste || []).filter((r) => (e?.rollladen || []).includes(r.id));
    return !!mitglieder.length && mitglieder.every((r) => behangVon(r.daten) === "jalousie");
  }

  _lamellenFeld(label, pfad, wert, hinweis = tr("0 % = geschlossen, 100 % = offen. Leer = wie unter „Allgemein“ der Jalousie eingestellt.")) {
    if (!this._mitLamellen()) return "";
    return this._feld(label, pfad, wert, { typ: "prozent", min: 0, max: 100, hinweis });
  }

  _htmlBehang(e) {
    if (e.behangtyp === "jalousie") {
      return `<p class="info-hinweis" data-behang-wahl>${tr("<b>Behang: Jalousie / Raffstore (experimentell)</b>, nachträglich nicht änderbar. Die Höhe zählt wie beim Rollladen (<b>100 % = ganz oben</b>), die Lamellen wie in Home Assistant (<b>0 % = geschlossen, 100 % = offen</b>).<br> Außen (Raffstore) geht der Wetterschutz allem vor und fährt ganz hoch.")}</p>
        <div class="raster">
          ${this._auswahl(tr("Außen oder innen?"), "montage", e.montage || "", [["", tr("– bitte wählen –")], ["aussen", tr("Außen (Raffstore)")], ["innen", tr("Innen (Jalousie)")]], { hinweis: tr("Ein Raffstore (außen) ist Sturm und Hagel ausgesetzt.") })}
          ${this._feld(tr("Lamellen: Standardwert"), "lamellen_standard", e.lamellen_standard, { typ: "prozent", min: 0, max: 100, hinweis: tr("0 % = geschlossen, 100 % = offen.") })}
          ${this._auswahl(tr("Wenn bei einem Modus kein Lamellenwert steht"), "lamellen_leer", e.lamellen_leer || "standard", [["standard", tr("Standardwert nehmen")], ["belassen", tr("Lamellen so lassen")]], { hinweis: tr("Gilt auch für die Standardposition und alle Stellen, die noch kein eigenes Lamellen-Feld haben.") })}
        </div>`;
    }
    if (e.behangtyp === "markise") {
      return `<p class="info-hinweis" data-markise data-behang-wahl>${tr("<b>Behang: Markise (experimentell)</b>, nachträglich nicht änderbar. Die Zahlen gelten wie in Home Assistant: <b>0 % = eingefahren, 100 % = ganz ausgefahren</b>.")}</p>`;
    }
    const meldetMarkise = this._hass?.states?.[e.cover?.entity_id]?.attributes?.device_class === "awning";
    if (this._entwurfId || !this._experimentell() || !meldetMarkise) return "";
    return `<p class="info-hinweis" data-behang-wahl>${tr("Dieses Cover meldet sich als Markise. Lege es dann über „+ Markise“ an.")}</p>`;
  }

  _htmlAllgemein() {
    const e = this._entwurf;
    // Der Haken „im Probebetrieb starten“ ist nur der Startwert: bei einem vorhandenen Rollladen gilt der Schalter
    const testHinweis = this._entwurfId ? this._htmlProbebetriebZeile(this._entwurfId) : "";
    const rolladen = this._karte(
      tr("Rollladen"), tr("Wie heißt der Rollladen, und welche Entität in Home Assistant soll Shuttermind steuern?"),
      `<div class="raster">
        ${this._feld(tr("Name"), "name", e.name, { hinweis: tr("Erscheint als Gerätename und in den Entitäten (z. B. „Büro OG“).") })}
        ${this._feld(tr("Anzeigename in den Karten"), "anzeigename", e.anzeigename, { placeholder: e.name || "", hinweis: tr("Leer = wie „Name“. Gilt nur in den Karten; Gerät, Entitäten und Panel behalten den Namen.") })}
        ${this._entitaet(tr("Rollladen (Cover)"), "cover.entity_id", e.cover.entity_id, "dl-cover", { hinweis: tr("Der Rollladen, wie Home Assistant ihn kennt (eine „Entität“ mit dem Namen cover.…). Shuttermind fährt ihn auf, zu und auf Position.") })}
        ${this._feld(tr("Standardposition"), "standardposition", e.standardposition, { typ: "prozent", min: 0, max: 100, hinweis: tr("Hierhin fährt der Rollladen, wenn kein Modus etwas will (z. B. morgens nach dem Zufahren). 100 % = ganz offen. Gilt nur, wenn der Automatik-Schalter an ist.") })}
      </div>
      ${this._htmlBehang(e)}
      ${this._htmlCoverWechsel(e)}
      ${this._htmlWetterHinweis(e)}
      <h4 class="zwischen">🔒 ${tr("Sperre")} <span class="klein">${tr("(optional)")}</span></h4>
      <p class="hinweis">${tr("Ein Schalter oder Sensor aus Home Assistant (eine „Entität“), der das automatische Fahren stoppt.")}</p>
      <div class="raster">${this._entitaet(tr("Sperr-Entität"), "sperr_entity", e.sperr_entity, "dl-kontakt", { leerNull: true, hinweis: tr("Solange sie „on“ ist, fährt Shuttermind diesen Rollladen nicht automatisch (z. B. Schalter „Fenster putzen“). Danach wird nachgeholt. Nur eine Richtung sperren oder mit Bedingung: Modus „Grenze/Sperre“, Art „Sperre“.") })}</div>
      ${testHinweis}`,
      { icon: "🏠" },
    );
    const test = `<section class="karte info-box">
      <header><h3><span class="icon">🔧</span>${tr("Probebetrieb")}</h3></header><div class="karte-inhalt">
      ${this._haken(tr("Neuen Rollladen im Probebetrieb starten"), "testbetrieb", e.testbetrieb, tr("Solange der Probebetrieb an ist, berechnet Shuttermind alles und zeigt es im Status an, schickt aber KEINE Fahrbefehle. Ideal zum Prüfen, bevor es ernst wird. Das ist nur der Startwert für einen neuen Rollladen: Bei einem schon laufenden Rollladen wirkt eine Änderung hier nicht (auch nicht nach einem Neustart). Dafür gilt der Schalter „Probebetrieb“ am Gerät, in der Karte oder in der Verwaltungs-Karte."))}
      </div></section>`;
    const fahren = this._karte(
      tr("Antriebswerte"), tr("Fein-Einstellungen dafür, wie und wann Befehle an den Rollladen gehen. Die Vorgaben passen für die meisten Antriebe."),
      this._htmlFahrFelder(e, this._htmlHandbedienung(e)),
      { icon: "⚙️" },
    );
    return `<div class="stapel">${rolladen}${this._entwurfId ? "" : test}${fahren}</div>`;
  }

  // ----- Tab Fenster ---------------------------------------------------------------------------------------------------------

  _htmlFenster() {
    const e = this._entwurf;
    const kontakte = e.kontakte
      .map(
        (k, i) => `<div class="zeile-karte">
          <div class="zk-kopf"><b>${esc(k.name || `${tr("Sensor")} ${i + 1}`)}</b><button class="gefahr klein-knopf" data-aktion="kontakt-weg" data-i="${i}">${tr("Entfernen")}</button></div>
          <div class="raster">
            ${this._feld(tr("Name"), `kontakte.${i}.name`, k.name, { hinweis: tr("Nur zur Anzeige, z. B. „Fenster“, „Türgriff“, „Flügel links“.") })}
            ${this._entitaet(tr("Sensor"), `kontakte.${i}.entity_id`, k.entity_id, "dl-kontakt", { hinweis: tr("Der Sensor am Fenster oder an der Tür.") })}
            ${this._auswahl(tr("Art des Sensors"), `kontakte.${i}.typ`, k.typ, [["kontakt", tr("Kontakt (zu / offen)")], ["griff", tr("Griff (zu / gekippt / offen)")]], { hinweis: tr("Ein Türgriff-Sensor kann zusätzlich „gekippt“ melden.") })}
          </div></div>`,
      )
      .join("");
    const kontakteKarte = this._karte(
      tr("Fensterkontakte"),
      tr("Hier legst du fest, welche Sensoren zu diesem Rollladen gehören. Ein Fenster kann mehrere haben, z. B. Türgriff plus Kontakt je Flügel einer Balkontür."),
      `${kontakte || `<p class="hinweis">${tr("Noch kein Sensor. Ohne Sensor kennt Shuttermind nur den Zustand „geschlossen“.")}</p>`}`,
      { icon: "🧲", knopf: `<button class="primaer" data-aktion="kontakt-neu">${tr("+ Sensor")}</button>` },
    );

    const kontaktOpt = e.kontakte.map((k) => [k.id, k.name || k.id]);
    const waehle = (pfad, wert, optionen, titel) =>
      `<select data-feld="${esc(pfad)}" data-pfad="${esc(pfad)}" data-typ="auswahl" title="${esc(titel)}" aria-label="${esc(titel)}">${optionen
        .map(([v, t]) => `<option value="${esc(v)}" ${v === wert ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    const zustaende = e.fensterzustaende
      .map((z, i) => {
        const bedingungen = z.bedingungen
          .map((b, j) => {
            const kontakt = e.kontakte.find((k) => k.id === b.kontakt_id);
            const opt = (kontakt?.typ === "griff" ? ["zu", "offen", "gekippt"] : ["zu", "offen"]).map((v) => [v, tr(v)]);
            return `<div class="bed-zeile"><span class="bed-wort">${tr(j === 0 ? "Wenn" : z.verknuepfung === "oder" ? "oder" : "und")}</span>
              ${waehle(`fensterzustaende.${i}.bedingungen.${j}.kontakt_id`, b.kontakt_id, kontaktOpt, tr("Sensor"))}
              <span class="bed-wort">${tr("ist")}</span>
              ${waehle(`fensterzustaende.${i}.bedingungen.${j}.ist`, b.ist, opt, tr("Zustand des Sensors"))}
              <button class="klein-knopf" data-aktion="bedingung-weg" data-i="${i}" data-j="${j}" title="${tr("Bedingung entfernen")}">×</button></div>`;
          })
          .join("");
        return `<div class="zeile-karte fz">
          <div class="fz-kopf"><span class="rang">${i + 1}</span>
            ${this._feld(tr("Name des Zustands"), `fensterzustaende.${i}.name`, z.name, { klasse: "fz-name" })}
            ${this._auswahl(tr("Bedingungen"), `fensterzustaende.${i}.verknuepfung`, z.verknuepfung, [["und", tr("UND (alle müssen stimmen)")], ["oder", tr("ODER (eine genügt)")]], { klasse: "fz-verkn" })}
            <span class="knoepfe">
              <button class="klein-knopf" data-aktion="zustand-hoch" data-i="${i}" title="${tr("Früher prüfen")}">▲</button>
              <button class="klein-knopf" data-aktion="zustand-runter" data-i="${i}" title="${tr("Später prüfen")}">▼</button>
              <button class="gefahr klein-knopf" data-aktion="zustand-weg" data-i="${i}">${tr("Entfernen")}</button></span></div>
          <div class="fz-bedingungen">${bedingungen || `<p class="hinweis">${tr("Noch keine Bedingung – dieser Zustand trifft nie zu.")}</p>`}
            <button class="klein-knopf" data-aktion="bedingung-neu" data-i="${i}" ${e.kontakte.length ? "" : "disabled"}>${tr("+ Bedingung")}</button></div>
          <div class="fz-verhalten"><span class="bed-wort">${tr("Dann")}</span>
            ${this._aktionsFelder(`fensterzustaende.${i}.verhalten`, z.verhalten || { aktion: "position", wert: 100 }, FENSTER_AKTIONEN, tr("Rollladen"))}</div>
        </div>`;
      })
      .join("");
    const zustaendeKarte = this._karte(
      tr("Fensterzustände"),
      tr("Aus den Sensoren werden benannte Zustände, z. B. „Offen“ und „Gekippt“. Die Liste wird von oben nach unten geprüft, der erste Treffer gilt (so legst du fest, welcher Sensor „führt“). Trifft keiner zu, gilt „geschlossen“. Was bei einem Zustand passieren soll, stellst du direkt hier ein; in jedem Modus kannst du es mit „Standard“ übernehmen oder etwas Eigenes festlegen.") + (e.fensterzustaende.length ? "" : ` ${tr("Ohne eigene Zustände gilt die Einstellung oben für jedes offene oder gekippte Fenster.")}`),
      `${zustaende}
       <div class="zeile-karte schwach"><span class="rang">∞</span><b>${tr("geschlossen")}</b><span class="satz">– ${tr(e.fensterzustaende.length ? "gilt immer, wenn keiner der Zustände oben zutrifft. Dann ändert sich nichts." : "gilt, wenn kein Sensor offen oder gekippt meldet. Dann ändert sich nichts.")}</span></div>
       <button data-aktion="zustand-neu">${tr("+ Fensterzustand hinzufügen")}</button>`,
      { icon: "🚪" },
    );
    const standardKarte = e.fensterzustaende.length
      ? ""
      : !e.kontakte.length
        ? this._karte(tr("Bei offenem Fenster"), tr("Was bei offenem Fenster passieren soll, stellst du ein, sobald ein Sensor da ist."), `<p class="hinweis">${tr("Füge zuerst einen Sensor hinzu.")}</p>`, { icon: "🖼" })
        : this._karte(
        tr("Bei offenem Fenster"),
        tr("Gilt für jedes offene oder gekippte Fenster, solange du keine eigenen Fensterzustände anlegst. Jeder Modus, der bei „Standard“ steht, übernimmt das; mit eigenen Zuständen (unten) kannst du zwischen „Offen“ und „Gekippt“ unterscheiden."),
        this._aktionsFelder("fenster_standard", e.fenster_standard, FENSTER_AKTIONEN, tr("Rollladen")),
        { icon: "🖼" },
      );
    const sicherheit = !e.kontakte.length && !e.fensterzustaende.length ? "" : `<h4 class="zwischen">🛡️ ${tr("Auch bei ausgeschalteter Automatik")}</h4>
      <p class="hinweis">${tr("Ist der Automatik-Schalter aus, sind die Modi stumm. Mit diesem Haken wirkt die Fenster-Einstellung trotzdem (z. B. eine offene Balkontür fährt immer auf 100 %).")}</p>
      ${this._haken(tr("Fenster-Einstellung gilt auch bei ausgeschalteter Automatik"), "fenster_bei_automatik_aus", e.fenster_bei_automatik_aus, tr("An: Die Fenster-Einstellung wirkt auch bei ausgeschalteter Automatik (feste Position wird gefahren, Mindestposition eingehalten). Aus: bei ausgeschalteter Automatik bewegt sich nichts."))}`;
    const verhalten = this._karte(
      tr("Verhalten"), tr("Wann ein Fenster als offen oder geschlossen gilt und ob es auch ohne Automatik wirkt."),
      `<h4 class="zwischen">⏱️ ${tr("Wartezeit gegen Doppelmeldungen")}</h4>
      <p class="hinweis">${tr("Verhindert, dass kurzes Kippen oder Wackeln sofort den Rollladen bewegt.")}</p>
      <div class="raster">
        ${this._feld(tr("Fenster gilt als offen nach"), "fenster_entprellung_offen_s", e.fenster_entprellung_offen_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Der Sensor muss so lange „offen“ melden, bevor der Zustand wechselt (0 = sofort).") })}
        ${this._feld(tr("Fenster gilt als geschlossen nach"), "fenster_entprellung_zu_s", e.fenster_entprellung_zu_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Wartet nach dem Schließen, bevor der Rollladen wieder zufährt – hilfreich, wenn der Griff beim Wechsel von „gekippt“ zu „offen“ kurz „zu“ meldet.") })}
      </div>
      ${sicherheit}`,
      { icon: "⚙️" },
    );

    // Einfacher Modus ohne eigene Zustände: die Zustände sind eingeklappt, der Hinweis bleibt sichtbar
    const einklappen = !this._experte() && !e.fensterzustaende.length && e.kontakte.length;
    const zustaende2 = einklappen
      ? `<div class="info-hinweis">${tr("Ohne eigene Fensterzustände gilt das Fenster als offen, sobald irgendein Sensor „offen“ oder „gekippt“ meldet. Mit eigenen Zuständen gilt es als geschlossen, wenn keiner davon zutrifft; ein Zustand ohne Bedingung trifft nie zu.")}</div>
        <details class="fein-details" data-abschnitt="fz-eigene" ${this._offen["fz-eigene"] ? "open" : ""}><summary>🚪 ${tr("Eigene Fensterzustände festlegen")} <span class="klein">${tr("(optional, z. B. „Gekippt“ anders behandeln)")}</span></summary>${zustaendeKarte}</details>`
      : zustaendeKarte;
    return `<div class="stapel">${kontakteKarte}${standardKarte}${zustaende2}${verhalten}</div>`;
  }

  // ----- Tab Modi --------------------------------------------------------------------------------------------------------------

  _htmlModi() {
    const e = this._entwurf;
    const rang = new Map(this._reihe().map((x, p) => [x.modus || x.mid, p + 1]));
    const leiste = [
      `<button class="modus-tab ${this._modusTab === "uebersicht" ? "aktiv" : ""}" data-aktion="modus-tab" data-i="uebersicht">☰ ${tr("Übersicht")}</button>`,
      ...e.modi.map(
        (m, i) =>
          `<button class="modus-tab ${this._modusTab === i ? "aktiv" : ""} ${m.aktiv ? "" : "aus"}" data-aktion="modus-tab" data-i="${i}"><span class="rang">${rang.get(m) || i + 1}</span> ${MODUS_INFO[m.typ]?.icon || "•"} ${esc(m.name)}</button>`,
      ),
    ].join("");
    const panels = [
      `<div class="modus-panel" data-modus-panel="uebersicht" ${this._modusTab === "uebersicht" ? "" : "hidden"}>${this._htmlModiUebersicht()}</div>`,
      ...e.modi.map(
        (m, i) =>
          `<div class="modus-panel" data-modus-panel="${i}" ${this._modusTab === i ? "" : "hidden"}>${this._htmlModus(i, m)}</div>`,
      ),
    ].join("");
    return `<nav class="modus-tabs">${leiste}</nav>${panels}`;
  }

  _htmlModiUebersicht() {
    const e = this._entwurf;
    const reihe = this._reihe();
    const pfeile = (p) => `<button class="klein-knopf" data-aktion="reihe-hoch" data-i="${p}" title="${tr("Priorität erhöhen")}" ${p === 0 ? "disabled" : ""}>▲</button>
            <button class="klein-knopf" data-aktion="reihe-runter" data-i="${p}" title="${tr("Priorität senken")}" ${p === reihe.length - 1 ? "disabled" : ""}>▼</button>`;
    const zeilen = reihe
      .map((x, p) => {
        if (x.art === "regel") {
          const sperre = x.regel.typ === "begrenzer" && x.regel.einstellungen?.art === "sperre";
          const vorlage = x.regel.typ !== "begrenzer";
          const a = (e.gruppen_regeln || {})[x.mid] || {};
          const angepasst = anpassungText(x.regel, a);
          const doppelt = vorlage && e.modi.some((m) => m.typ === x.regel.typ)
            ? `<div class="klein doppelt">⚠ ${esc(tr("Dieser Rollladen hat schon einen eigenen Modus „{modus}“ – beide gelten, die Reihenfolge entscheidet.", { modus: tr(MODUS_INFO[x.regel.typ]?.label || x.regel.typ) }))}</div>` : "";
          const offen = vorlage && this._anpassenOffen?.has(x.mid);
          const felder = offen ? `<div class="raster anpassen">
              ${this._anpassFeld(x.mid, "position_zu", tr("Position zu"), a, "%", tr("Zufahr-Position (Sommer und Winter). Leer = wie in der Gruppe."))}
              ${x.regel.typ === "zeit" ? this._anpassFeld(x.mid, "position_auf", tr("Position auf"), a, "%", tr("Auffahr-Position. Leer = wie in der Gruppe.")) : ""}
              ${this._anpassFeld(x.mid, "versatz_min", tr("Zeitpunkte verschieben"), a, tr("Min."), tr("Verschiebt Zeitpunkte nach Sonne oder Uhrzeit, z. B. −15 = eine Viertelstunde früher (zusammen höchstens ±720). Nicht: Zeitpunkte nach Helligkeit und das Ende des Schlummermodus."))}</div>
              <div class="uebernehmen"><button class="klein-knopf" data-aktion="gr-uebernehmen" data-mid="${esc(x.mid)}">${tr("Als eigenen Modus übernehmen")}</button>
              <p class="hinweis">${tr("Kopiert ihn mit den Anpassungen als eigenen Modus „… (eigen)“ an diese Stelle; der Gruppenmodus gilt hier dann nicht mehr, Änderungen an der Gruppe wirken auf die Kopie nicht.")}</p></div>` : "";
          return `<div class="zeile-karte modus-zeile gruppen-regel ${x.aus ? "aus" : ""}">
          <span class="rang">${p + 1}</span>
          <div class="mz-text"><span class="gr-etikett">${tr("Gruppe")} ${esc(x.gruppe.name || x.gruppe.id)}</span> <b>${this._regelIcon(x.regel)} ${esc(x.regel.name || tr("Regel"))}</b>
            <div class="klein">${esc(this._regelKurz(regelAngepasst(x.regel, a)))}${sperre ? ` · ${tr("wirkt unabhängig vom Platz")}` : ""}${angepasst ? ` · <b>${tr("angepasst")}: ${esc(angepasst)}</b>` : ""}</div>${doppelt}
            <label class="haken schalter-klein"><input type="checkbox" data-gr="aus" data-mid="${esc(x.mid)}" ${x.aus ? "" : "checked"}><span class="label">${tr("gilt hier")}</span></label>${felder}</div>
          <span class="knoepfe">${pfeile(p)}
            ${vorlage ? `<button class="klein-knopf" data-aktion="gr-anpassen" data-mid="${esc(x.mid)}" aria-expanded="${Boolean(offen)}" ${x.aus ? "disabled" : ""}>${offen ? tr("Fertig") : tr("Anpassen")}</button>` : ""}
            <button class="klein-knopf" data-aktion="gruppe-aus-rollladen" data-id="${esc(x.gruppe.id)}" data-regel="${esc(x.regel.id)}" title="${tr("In der Gruppe bearbeiten")}">${tr("Gruppe öffnen")}</button></span></div>`;
        }
        const m = x.modus;
        const info = MODUS_INFO[m.typ] || { icon: "•", label: m.typ, kurz: "" };
        return `<div class="zeile-karte modus-zeile ${m.aktiv ? "" : "aus"}">
          <span class="rang">${p + 1}</span>
          <div class="mz-text"><b>${info.icon} ${esc(m.name)}</b>${m.name === tr(info.label) || m.name === info.label ? "" : ` <span class="klein">(${esc(tr(info.label))})</span>`}
            <div class="klein">${esc(this._modusKurzText(m))}</div></div>
          <span class="knoepfe">${pfeile(p)}
            <button class="klein-knopf" data-aktion="modus-tab" data-i="${x.i}">${tr("Bearbeiten")}</button></span></div>`;
      })
      .join("");
    const liste = this._karte(
      tr("Reihenfolge der Modi"),
      `${tr("Die Reihenfolge ist die Priorität: Wollen mehrere Modi gleichzeitig etwas, gewinnt der oberste. Wollen alle Modi nichts (oder pausieren sie bei offenem Fenster), gilt die Standardposition. Grenzen/Sperren wirken zusätzlich als Mindest-/Höchstgrenze.")}${reihe.some((x) => x.art === "regel") ? ` ${tr("Violett: Regeln aus Gruppen – sie sind Teil dieser Liste, also zählt auch hier die Reihenfolge. Frei verschiebbar, über „gilt hier“ nur für diesen Rollladen abschaltbar; geändert wird die Regel selbst in der Gruppe und wirkt dann für alle Mitglieder. Über „Manuell“ gilt eine Regel auch gegen deine Hand.")}` : ""}`,
      `${hitzeVerdeckt(e.modi) ? hitzeVerdecktWarnung() : ""}${zeilen || `<p class="hinweis">${tr("Noch keine Modi. Ohne Modus gilt nur die Standardposition.")}</p>`}
       <div class="zeile-karte schwach"><span class="rang">⇣</span><div class="mz-text"><b>🏠 ${tr("Standardposition")} ${esc(proz(this._entwurf.standardposition))} %</b><div class="klein">${tr("Gilt, wenn kein Modus etwas will oder alle pausieren (nur bei Automatik an).")}</div></div></div>`,
      { icon: "☰" },
    );
    const typen = Object.entries(MODUS_INFO)
      .filter(([, info]) => !info.veraltet)
      .map(
        ([typ, info]) => `<button class="modus-angebot ${info.verfuegbar ? "" : "bald"}" data-aktion="modus-neu" data-typ="${typ}" title="${esc(tr(info.verfuegbar ? info.kurz : tr("Noch ohne Funktion – wird in einer der nächsten Stufen ergänzt")))}">
          <span class="ma-kopf"><span class="icon">${info.icon}</span><b>${esc(tr(info.label))}</b><span class="ma-plus">+</span></span>
          <span class="ma-satz">${esc(tr(info.satz || info.kurz))}</span></button>`,
      )
      .join("");
    const neu = this._karte(tr("Modus hinzufügen"), tr("Kachel anklicken, um den Modus anzulegen. Mehrere Modi lassen sich kombinieren; mit der Maus auf einer Kachel steht mehr dazu."), `<div class="angebote">${typen}</div>`, { icon: "➕" });
    return `<div class="stapel">${liste}${neu}</div>`;
  }

  /** Symbol und Farbe: frei wählbar nur bei Grenze/Sperre und Sonderzeitraum, sonst fest. */
  _htmlSymbolWahl(basis, m) {
    const info = this._info || {};
    const standard = info.modus_symbole?.[m.typ];
    const waehlbar = (info.symbol_waehlbar || []).includes(m.typ);
    if (!standard) return "";
    const symbole = info.symbole || [];
    const farben = info.farben || [];
    const aktuellesSymbol = symbole.find((s) => s.schluessel === m.symbol);
    const aktuelleFarbe = farben.find((f) => f.schluessel === m.farbe);
    const icon = aktuellesSymbol?.icon || standard.icon;
    const hex = aktuelleFarbe?.hex || standard.farbe;
    const vorschau = `<span class="symbol-vorschau" style="color:${esc(hex)}"><ha-icon icon="${esc(icon)}"></ha-icon></span>`;
    if (!waehlbar) {
      return `<div class="symbol-zeile">${vorschau}<span class="hinweis">${tr("Symbol und Farbe dieses Modus sind fest, damit alle Karten gleich aussehen.")}</span></div>`;
    }
    const symbolOpt = [["", tr("Standard")], ...symbole.map((s) => [s.schluessel, s.name])];
    const farbOpt = [["", tr("Standard")], ...farben.map((f) => [f.schluessel, f.name])];
    return `<div class="symbol-zeile">${vorschau}
      <div class="raster">${this._auswahl(tr("Symbol"), `${basis}.symbol`, m.symbol || "", symbolOpt, { hinweis: tr("Wird im Schalter und auf den Karten angezeigt, z. B. Katze, Klimaanlage, Weihnachten, Ostern.") })}
      ${this._auswahl(tr("Farbe"), `${basis}.farbe`, m.farbe || "", farbOpt)}</div></div>
      <div class="symbol-raster" title="${tr("Zur Auswahl anklicken")}">${symbole.map((s) => `<button type="button" class="symbol-knopf ${s.schluessel === m.symbol ? "aktiv" : ""}" data-aktion="symbol-waehlen" data-i="${esc(basis.split(".")[1])}" data-wert="${esc(s.schluessel)}" title="${esc(s.name)}" style="${s.schluessel === m.symbol ? `color:${esc(hex)}` : ""}"><ha-icon icon="${esc(s.icon)}"></ha-icon></button>`).join("")}</div>`;
  }

  _modusKurzText(m) {
    const info = this._info;
    try {
      if (m.typ === "zeit") {
        const standard = proz(this._entwurf?.standardposition);
        const wannText = (zp) => { const h = zeitpunktHeute(info, zp); return h ? tr("{zeit} Uhr", { zeit: h }) : zeitpunktText(info, zp); };
        const parts = ["winter", "sommer"].filter((k) => planVon(m.einstellungen, k).aktiv).map((k) => {
          const pl = planVon(m.einstellungen, k);
          const zu = tr("{plan}: zufahren ab {zeit} Uhr auf {position} %", { plan: tr(k === "winter" ? tr("Winter") : tr("Sommer")), zeit: zeitpunktHeute(info, pl.zufahren.zeitpunkt) || "–", position: proz(pl.zufahren.position) });
          const auf = pl.auffahren.aktiv
            ? tr(", ab {wann} wieder auf {position} %", { wann: wannText(pl.auffahren.zeitpunkt), position: proz(pl.auffahren.position) })
            : tr(", ab {wann} Standardposition ({standard} %)", { wann: wannText(pl.auffahren.zeitpunkt), standard });
          return zu + auf;
        });
        return parts.join(" · ") || tr("Beide Pläne ausgeschaltet");
      }
      if (m.typ === "sonderzeitraum") return sonderText(info, m.einstellungen, info?.termine);
      if (m.typ === "manuell") return manuellText(info, m.einstellungen);
      if (m.typ === "schlummer") return schlummerText(info, m.einstellungen);
      if (m.typ === "begrenzer") return grossAnfang(begrenzerText(m.einstellungen));
      if (m.typ === "wetterschutz") return wetterschutzText(m.einstellungen, this._info?.zentrale_werte, wetterVorrang(this._entwurf));
      if (m.typ === "hitzeschutz") return hitzeschutzText(info, m.einstellungen);
    } catch (_err) { /* Zusammenfassung ist nur Anzeige */ }
    return tr(MODUS_INFO[m.typ]?.kurz || "");
  }

  _htmlModus(i, m) {
    const info = MODUS_INFO[m.typ] || { icon: "•", label: m.typ, kurz: "", verfuegbar: false };
    const basis = `modi.${i}`;
    let unter = { reiter: [], panels: {} };
    let zusammenfassung = "";
    if (m.typ === "zeit") {
      unter = this._htmlZeit(i, m);
      zusammenfassung = ["winter", "sommer"].map((k) => `<div><b>${k === "winter" ? tr("Winter") : tr("Sommer")}:</b> ${esc(planText(this._info, k, planVon(m.einstellungen, k)))}</div>`).join("");
    } else if (m.typ === "hitzeschutz") {
      unter = this._htmlHitzeschutz(i, m);
      zusammenfassung = esc(hitzeschutzText(this._info, m.einstellungen));
    } else if (m.typ === "wetterschutz") {
      unter = this._htmlWetterschutz(i, m);
      zusammenfassung = esc(wetterschutzText(m.einstellungen, this._info?.zentrale_werte, wetterVorrang(this._entwurf)));
    } else if (m.typ === "begrenzer") {
      unter = this._htmlBegrenzer(i, m);
      zusammenfassung = esc(grossAnfang(begrenzerText(m.einstellungen)));
    } else if (m.typ === "schlummer") {
      unter = this._htmlSchlummer(i, m);
      zusammenfassung = esc(schlummerText(this._info, m.einstellungen));
    } else if (m.typ === "manuell") {
      unter = this._htmlManuell(i, m);
      if (this._ansicht === "bearbeiten") { // beim Rollladen haben die Wandschalter einen eigenen Reiter
        const { wandschalter, ...panels } = unter.panels;
        unter = { ...unter, panels, reiter: unter.reiter.filter(([k]) => k !== "wandschalter") };
      }
      zusammenfassung = esc(manuellText(this._info, m.einstellungen));
    } else if (m.typ === "sonderzeitraum") {
      unter = this._htmlSonderzeitraum(i, m);
      zusammenfassung = esc(sonderText(this._info, m.einstellungen, this._info?.termine));
    } else {
      unter.hinweis = `<p class="hinweis">${tr("Dieser Modus ist noch in Entwicklung und hat noch keine eigenen Einstellungen. Du kannst ihn schon anlegen und einordnen; er meldet vorerst nichts.")}</p>`;
      zusammenfassung = esc(tr(info.kurz));
    }
    let jahreszeitKarte = "";
    if (m.typ === "zeit" || m.typ === "schlummer") {
      const ez = m.einstellungen;
      jahreszeitKarte = this._karte(
        tr("Welche Jahreszeit gilt?"),
        tr("Entscheidet, ob der Winter- oder der Sommer-Plan benutzt wird."),
        `<div class="raster">${this._auswahl(tr("Jahreszeit bestimmen"), `${basis}.einstellungen.jahreszeit_modus`, ez.jahreszeit_modus, [
          ["automatisch", tr("Automatisch")], ["sommer", tr("Immer Sommer")], ["winter", tr("Immer Winter")], ["entitaet", tr("Über eine Entität")],
        ], { hinweis: tr("Automatisch: lange Tage = Sommer, kurze Tage = Winter; dazwischen entscheidet die 7-Tage-Durchschnittstemperatur. Die Schwellen stellst du unter „Einstellungen für alle Rollläden“ ein.") })}</div>
         ${ez.jahreszeit_modus === "entitaet" ? this._entitaet(tr("Entität"), `${basis}.einstellungen.jahreszeit_entitaet`, ez.jahreszeit_entitaet, "dl-alle", { leerNull: true, hinweis: tr("„on“ oder „sommer“ = Sommer, „off“ oder „winter“ = Winter.") }) : ""}`,
        { icon: "🗓" },
      );
    }
    const kopf = `<section class="modus-kopf">
        <div class="mk-titel"><span class="icon gross">${info.icon}</span><div><div class="klein">${esc(tr(info.label))}</div><h3>${esc(m.name)}</h3></div>
          <span class="knoepfe">
            <button class="klein-knopf" data-aktion="modus-hoch" data-i="${i}" title="${tr("Priorität erhöhen")}">${tr("▲ höher")}</button>
            <button class="klein-knopf" data-aktion="modus-runter" data-i="${i}" title="${tr("Priorität senken")}">${tr("▼ niedriger")}</button></span></div>
        <p class="intro">${esc(tr(info.kurz))}</p>
        ${m.aktiv === false ? `<div class="meldung warn">${tr("Dieser Modus ist ausgeschaltet („Modus aktiv“ im Reiter „Allgemein“): Er hat keinen Schalter und wird nicht ausgewertet. Seine Einstellungen sind ausgegraut.")}</div>` : ""}
        <div class="zusammenfassung"><div class="z-titel">${tr("So arbeitet dieser Modus jetzt")}</div>${this._lueckenZeigen(zusammenfassung)}
          <div class="klein">${this._lueckenZeigen(esc(istSperre(m) ? tr("Offenes Fenster: Was gesperrt ist, bleibt auch dann aus.") : fensterVerhaltenText(m, this._entwurf.fensterzustaende)))}</div></div>
      </section>`;

    // Block „Einstellungen“: der Reiter „Allgemein“ steht zuerst, geöffnet wird aber der erste fachliche (Zeiten, Auslöser …)
    const reiter = [["allgemein", tr("⚙ Allgemein")], ...unter.reiter];
    const aktiv = reiter.some(([k]) => k === this._unterTab[m.id]) ? this._unterTab[m.id] : (unter.reiter[0]?.[0] ?? "allgemein");
    const nav = reiter
      .map(([k, t]) => `<button class="unter-tab ${aktiv === k ? "aktiv" : ""}" data-aktion="unter-tab" data-modus="${esc(m.id)}" data-wert="${k}">${t}</button>`)
      .join("");
    const allgemein = `${this._karte(
      tr("Grundeinstellungen"), tr("Gelten für den ganzen Modus."),
      `<div class="raster">${this._feld(tr("Name"), `${basis}.name`, m.name, { hinweis: tr("Name des Modus; auch Name des Schalters am Gerät.") })}</div>
       ${this._haken(tr("Modus aktiv"), `${basis}.aktiv`, m.aktiv, tr("Ist der Modus nicht aktiv, ist er ausgeblendet: er hat keinen Schalter und wird nicht ausgewertet."))}
       ${this._haken(tr("In der Karte immer sichtbar"), `${basis}.karte_immer`, m.karte_immer, tr("An: Der Schalter dieses Modus steht in der Rollladenkarte direkt da (die Gruppenkarte bleibt unberührt). Aus: Er liegt hinter dem Zahnrad. Was du im Karten-Editor ausblendest, bleibt ausgeblendet."))}
       ${m.typ === "sonderzeitraum" ? this._haken(tr("In den Karten nur im Zeitraum anzeigen"), `${basis}.einstellungen.karte_nur_im_zeitraum`, m.einstellungen.karte_nur_im_zeitraum, tr("An: Die Kachel erscheint nur an den Tagen des Zeitraums (nicht erst im Zeitfenster) – auch wenn „immer sichtbar“ gesetzt ist. Aus: Sie ist immer da, z. B. um den Modus außerhalb des Zeitraums zu schalten.")) : ""}
       ${this._nurExperte(`<div class="raster">${this._bestaetigenWahl(basis, m)}</div>`, (m.karte_bestaetigen || "nein") !== "nein")}
       ${this._nurExperte(this._htmlSymbolWahl(basis, m), !!(m.symbol || m.farbe))}
       ${this._nurExperte(`<div class="raster">${m.typ === "manuell"
         ? this._feld(tr("Pause zwischen Bedienbefehlen"), `${basis}.mindest_abstand_s`, m.mindest_abstand_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), placeholder: tr("kein Abstand"), hinweis: tr("Gilt für Befehle über das Raum-Cover: Kommt ein Befehl zu früh nach dem letzten, wartet er und wird erst nach dem Abstand ausgeführt (bei mehreren gewinnt der letzte). Stopp wird nie verzögert. Leer = kein Abstand.") })
         : this._feld(tr("Pause zwischen Fahrten (dieser Modus)"), `${basis}.mindest_abstand_s`, m.mindest_abstand_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), placeholder: this._ansicht === "gruppe" ? tr("Standard des Rollladens") : tr("Standard ({s} Sek.)", { s: this._entwurf.mindest_abstand_s }), hinweis: tr("So lange wartet der Rollladen nach einem Fahrbefehl, bevor dieser Modus wieder fahren darf – z. B. größer beim Hitzeschutz, damit er nicht ständig hin- und herfährt. Leer = Standard des Rollladens (Reiter „Allgemein“ des Rollladens). Handbedienung ist davon nicht betroffen.") })}</div>`, abweichend(m.mindest_abstand_s, null))}
       ${this._nurExperte(this._haken(tr("Wird vom Automatik-Schalter gesteuert"), `${basis}.automatik_gesteuert`, m.automatik_gesteuert, tr("An: Bei ausgeschaltetem Automatik-Schalter ist dieser Modus stumm. Aus: Er wirkt immer (sinnvoll z. B. für Handbedienung oder Sicherheitsfunktionen).")), m.automatik_gesteuert !== (m.typ !== "manuell" && m.typ !== "wetterschutz"))}
       ${this._expertenTipp()}
       ${unter.hinweis || ""}
       <p><button class="gefahr klein-knopf" data-aktion="modus-weg" data-i="${i}">${tr("Diesen Modus entfernen")}</button></p>`,
      { icon: "🏷" },
    )}${this._modusAbhaengig(m, `${jahreszeitKarte}${unter.allgemein || ""}${istSperre(m) ? "" : this._kartenFensterVerhalten(i, m)}`)}`;
    const panels = [["allgemein", allgemein], ...Object.entries(unter.panels).map(([k, html]) => [k, this._modusAbhaengig(m, html)])]
      .map(([k, html]) => `<div class="unter-panel" data-unter-panel="${k}" ${aktiv === k ? "" : "hidden"}>${html}</div>`)
      .join("");
    const einstellungen = `<section class="karte"><header><h3><span class="icon">${info.icon}</span>${tr("Einstellungen")}</h3></header>
      <div class="karte-inhalt"><nav class="unter-tabs">${nav}</nav>${panels}</div></section>`;
    return `<div class="stapel"${m.typ === "hitzeschutz" ? " data-hitze" : ""}>${kopf}${einstellungen}</div>`;
  }

  /** Ist „Modus aktiv“ aus, werden die übrigen Einstellungen des Modus ausgegraut und gesperrt (Name, Schalter und Entfernen bleiben). */
  _modusAbhaengig(m, html) {
    const an = m.aktiv !== false;
    return `<fieldset class="abhaengig${an ? "" : " ausgegraut"}" ${an ? "" : "disabled"}>${html}</fieldset>`;
  }

  /** Auswahl der Aktion samt Positionsfeld (Position nur bei „Feste Position“ und „Mindestposition“). */
  _aktionsFelder(pfad, a, optionen, titel, mitWarnung = true) {
    const nichts = optionen === FENSTER_AKTIONEN && a.aktion === "ignorieren";
    const nichtsText = tr(pfad === "fenster_standard" ? FENSTER_NICHTS_ERKLAERUNG.replace("bei diesem Zustand", "bei offenem Fenster") : FENSTER_NICHTS_ERKLAERUNG);
    const felder = `<div class="fv-zeile">
        ${this._auswahl(titel, `${pfad}.aktion`, a.aktion, optionen === FENSTER_AKTIONEN ? optionen.map(([k, v]) => [k, tr(v)]) : optionen, { hinweis: nichts ? nichtsText : tr(AKTION_ERKLAERUNG[a.aktion] || "") })}
        ${a.aktion === "position" || a.aktion === "min_position" ? this._feld(tr("Position"), `${pfad}.wert`, a.wert, { typ: "prozent", min: 0, max: 100 }) : ""}${a.aktion === "position" ? this._lamellenFeld(tr("Lamellen"), `${pfad}.lamellen`, a.lamellen) : ""}</div>`;
    // Die Warnung gehört unter die Felder, nie daneben (die Zeile im Fensterzustand ist ein Nebeneinander)
    return nichts && mitWarnung ? `<div class="fv-block">${felder}${fensterNichtsWarnung()}</div>` : felder;
  }

  /** Alle Fensterzustände stehen automatisch da; ohne eigene Zustände gibt es eine Zeile für „offen“. */
  _htmlFensterVerhalten(i, m, plan = null) {
    const e = this._entwurf;
    const aktionOpt = Object.entries(AKTION_TEXT).map(([k, v]) => [k, tr(v)]);
    const [pName, pAlt] = (plan || "").split("_");
    const basis = plan
      ? `modi.${i}.einstellungen.plaene.${pName}.${pAlt ? "fenster_verhalten_alternativ" : "fenster_verhalten"}`
      : `modi.${i}.fenster_verhalten`;
    const fv = this._fvBei(i, plan);
    if (!e.fensterzustaende.length) {
      return this._aktionsFelder(`${basis}.standard`, fv.standard, aktionOpt, tr("Bei offenem oder gekipptem Fenster"));
    }
    return e.fensterzustaende
      .map((z) => {
        if (!fv.pro_zustand[z.id]) fv.pro_zustand[z.id] = { ...fv.standard }; // bisher galt der Standard des Modus
        return `<div class="fv-zustand">${this._aktionsFelder(`${basis}.pro_zustand.${z.id}`, fv.pro_zustand[z.id], aktionOpt, tr("Bei „{zustand}“", { zustand: z.name || z.id }))}</div>`;
      })
      .join("");
  }

  _kartenFensterVerhalten(i, m) {
    if (m.typ === "wetterschutz" && wetterVorrang(this._entwurf)) return ""; // er geht dem Fenster immer vor
    const ohne = !this._entwurf.fensterzustaende?.length;
    return this._karte(
      tr("Verhalten bei offenem Fenster"),
      this._ansicht === "gruppe"
        ? `${tr("Gilt bei jedem Rollladen der Gruppe für jedes offene oder gekippte Fenster – die Gruppe kennt die Fensterzustände der einzelnen Rollläden nicht. „Standard“ übernimmt, was der jeweilige Rollladen im Reiter „Fenster“ eingestellt hat.")}${m.typ === "zeit" ? ` ${tr("Winter- und Sommer-Plan können es in ihrem Reiter überschreiben.")}` : ""}`
        : ohne
        ? `${tr("Was soll dieser Modus tun, wenn ein Fenster offen oder gekippt ist?")} ${m.typ === "zeit" ? `${tr("Das gilt für alle Pläne, die kein eigenes Verhalten haben.")} ` : ""}${tr("„Standard“ übernimmt, was im Reiter „Fenster“ eingestellt ist. Legst du dort eigene Fensterzustände an, kannst du hier jeden einzeln einstellen.")}`
        : m.typ === "zeit"
        ? tr("Was soll dieser Modus tun, wenn ein Fenster offen ist? Das gilt für alle Pläne, die kein eigenes Verhalten haben – Winter- und Sommer-Plan können es in ihrem Reiter überschreiben (auch getrennt für die Alternative Position). Jeder Fensterzustand aus dem Reiter „Fenster“ steht hier einzeln. „Standard“ übernimmt, was dort für den Zustand eingestellt ist.")
        : tr("Was soll dieser Modus tun, wenn ein Fenster offen ist? Jeder Fensterzustand aus dem Reiter „Fenster“ steht hier einzeln. „Standard“ übernimmt, was dort für den Zustand eingestellt ist (Feste Position oder Mindestposition); mit den anderen Möglichkeiten legst du für diesen Modus etwas Eigenes fest."),
      this._htmlFensterVerhalten(i, m),
      { icon: "🚪" },
    );
  }

  /** Eigenes Fenster-Verhalten für einen Plan (Zeit-Modus); ``alt`` = nur bei der Alternativen Position. */
  _planFensterVerhalten(i, m, jahreszeit, alt = false) {
    const plan = m.einstellungen.plaene[jahreszeit];
    const eigen = Boolean(alt ? plan.fenster_verhalten_alternativ : plan.fenster_verhalten);
    const name = tr(jahreszeit === "winter" ? tr("Winter") : tr("Sommer"));
    const schluessel = alt ? `${jahreszeit}_alt` : jahreszeit;
    let intro;
    if (alt) {
      intro = eigen
        ? tr("Gilt nur, solange im {name}-Plan die Alternative Position gefahren wird (Bedingung erfüllt). Sonst gilt das Verhalten des Plans.", { name })
        : tr("Solange im {name}-Plan die Alternative Position gefahren wird, gilt dasselbe Verhalten wie sonst im Plan. Du kannst hier ein eigenes festlegen, z. B. bei der Alternative trotz offenem Fenster weiterfahren.", { name });
    } else {
      intro = eigen
        ? tr("Gilt nur, solange der {name}-Plan aktiv ist; das allgemeine Verhalten des Modus (Reiter „Allgemein“) wird in dieser Zeit nicht beachtet.", { name })
        : tr("Im {name}-Plan gilt das allgemeine Verhalten des Modus (Reiter „Allgemein“). Du kannst hier ein eigenes festlegen, z. B. im Sommer bei offenem Fenster weiter zufahren, im Winter aber pausieren.", { name });
    }
    return this._karte(
      tr(alt ? "Verhalten bei offenem Fenster – Alternative Position ({name})" : "Verhalten bei offenem Fenster – {name}-Plan", { name }),
      intro,
      `<button class="klein-knopf" data-aktion="plan-fv-an" data-i="${i}" data-plan="${schluessel}">${eigen ? tr("Eigenes Verhalten entfernen") : tr("Eigenes Verhalten festlegen")}</button>
       ${eigen ? this._htmlFensterVerhalten(i, m, schluessel) : ""}`,
      { icon: alt ? "⚖️" : "🚪" },
    );
  }

  // ----- Zeitpunkt-Editor ---------------------------------------------------------------------------------------------------------

  /** Zeitpunkt „Helligkeit“: Schwelle plus optionale Grenzen; Versatz und Zufall gibt es hier nicht. */
  _zeitpunktHelligkeit(prefix, zp, titel, erklaerung, art, zu) {
    const wert = this._feld(tr(zu ? "Dunkler als" : "Heller als"), `${prefix}.wert`, zp.wert, { typ: "zahl", min: zu ? 1 : 0, max: 200000, einheit: tr("Lux"), hinweis: tr(zu ? "Zählt nur nach dem Sonnenhöchststand. Passende Werte hängen davon ab, wo der Sensor sitzt." : "Zählt nur vor dem Sonnenhöchststand. Passende Werte hängen davon ab, wo der Sensor sitzt.") });
    const grenzen = `<div class="raster">
        ${this._feld(tr("Frühestens um"), `${prefix}.fruehestens`, zp.fruehestens, { typ: "zeit", leerNull: true, hinweis: tr("Optional: nicht vor dieser Uhrzeit.") })}
        ${this._feld(tr("Spätestens um"), `${prefix}.spaetestens`, zp.spaetestens, { typ: "zeit", leerNull: true, hinweis: tr("Optional: dann wird in jedem Fall gefahren.") })}</div>`;
    const warnung = !zu && !zp.spaetestens
      ? `<p class="warn-text">⚠ ${tr("Ohne „Spätestens um“ bleibt der Rollladen an sehr trüben Tagen zu.")}</p>`
      : "";
    return `<div class="zeitpunkt"><div class="zp-titel"><b>${esc(titel)}</b>${erklaerung ? `<span class="hinweis">${esc(erklaerung)}</span>` : ""}</div>
      <div class="raster">${art}${wert}</div>${grenzen}${warnung}
      <div class="hinweis">${tr(zu ? "Fällt der Lux-Sensor aus und ist kein „Spätestens um“ angegeben, gilt der Sonnenuntergang." : "Fällt der Lux-Sensor aus und ist kein „Spätestens um“ angegeben, gilt der Sonnenaufgang.")}</div></div>`;
  }

  /** richtung: "zu" | "auf" erlaubt zusätzlich „Nach der Helligkeit“ (nur Zeit-Modus). */
  _zeitpunkt(prefix, zp, titel, erklaerung, richtung = null) {
    const ereignisse = this._info?.sonnenereignisse || [];
    const arten = [["sonne", tr("Nach dem Sonnenstand")], ["uhrzeit", tr("Feste Uhrzeit")]];
    if (richtung) arten.push(["helligkeit", tr("Nach der Helligkeit")]);
    const art = this._auswahl(tr("Wie wird der Zeitpunkt bestimmt?"), `${prefix}.art`, zp.art, arten);
    if (zp.art === "helligkeit") return this._zeitpunktHelligkeit(prefix, zp, titel, erklaerung, art, richtung === "zu");
    let wert;
    if (zp.art === "sonne") {
      const opt = ereignisse.map((e) => [e.schluessel, `${e.name} – ${tr("heute {zeit}", { zeit: e.zeit || tr("nicht vorhanden") })}`]);
      if (!ereignisse.some((e) => e.schluessel === zp.wert)) opt.unshift([zp.wert, zp.wert]);
      const voll = opt.find(([schluessel]) => schluessel === zp.wert)?.[1] || "";
      wert = this._auswahl(tr("Sonnenereignis"), `${prefix}.wert`, zp.wert, opt, { hinweis: tr("Die Uhrzeit hinter jedem Ereignis ist die heutige – sie ändert sich mit den Jahreszeiten. Blaue und Goldene Stunde sind Dämmerungszeiten rund um Sonnenauf- und -untergang (Sonnenstand knapp unter bzw. über dem Horizont)."), klasse: "breit", voll });
    } else {
      wert = this._feld(tr("Uhrzeit"), `${prefix}.wert`, zp.wert, { typ: "zeit" });
    }
    const heute = zeitpunktHeute(this._info, zp);
    const vorschau = `<div class="vorschau">⏰ ${tr("Heute:")} <b>${heute ? tr("{zeit} Uhr", { zeit: heute }) : tr("nicht bestimmbar")}</b> <span class="klein">${tr("(ohne Zufallsversatz)")}</span></div>`;
    const abweichend = Number(zp.versatz_min) || zp.fruehestens || zp.spaetestens || Number(zp.zufall_min);
    const offen = this._offen[prefix] ?? Boolean(abweichend);
    const feinInhalt = `<div class="raster fein">
        ${this._feld(tr("Versatz"), `${prefix}.versatz_min`, zp.versatz_min, { typ: "zahl", min: -720, max: 720, einheit: tr("Min."), hinweis: tr("Verschiebt den Zeitpunkt: + später, − früher (z. B. 30 = eine halbe Stunde danach).") })}
        ${this._feld(tr("Frühestens um"), `${prefix}.fruehestens`, zp.fruehestens, { typ: "zeit", leerNull: true, hinweis: tr("Nicht vor dieser Uhrzeit (leer = keine Grenze).") })}
        ${this._feld(tr("Spätestens um"), `${prefix}.spaetestens`, zp.spaetestens, { typ: "zeit", leerNull: true, hinweis: tr("Nicht nach dieser Uhrzeit (leer = keine Grenze).") })}
        ${this._feld(tr("Zufall ±"), `${prefix}.zufall_min`, zp.zufall_min, { typ: "zahl", min: 0, max: 120, einheit: tr("Min."), hinweis: tr("Zufälliger Versatz pro Tag – wirkt, als wäre jemand zu Hause (Anwesenheitssimulation). 0 = aus.") })}</div>`;
    const fein = `<details class="fein-details" data-abschnitt="${esc(prefix)}" ${offen ? "open" : ""}>
        <summary>${tr("Feinjustierung: Versatz, Grenzen, Zufall")} ${abweichend ? `<span class="etikett warn">${tr("angepasst")}</span>` : `<span class="klein">${tr("(optional)")}</span>`}</summary>${feinInhalt}</details>`;
    return `<div class="zeitpunkt"><div class="zp-titel"><b>${esc(titel)}</b>${erklaerung ? `<span class="hinweis">${esc(erklaerung)}</span>` : ""}</div>
      <div class="raster">${art}${wert}</div>${vorschau}${fein}</div>`;
  }

  // ----- Zeit-Modus -----------------------------------------------------------------------------------------------------------------

  _htmlZeit(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const imAssistent = this._ansicht === "assistent";
    const altFeld = (jahreszeit, titel) => this._feld(titel, `${basis}.plaene.${jahreszeit}.zufahren.alternative_position`, e.plaene[jahreszeit].zufahren.alternative_position, { typ: "prozent", min: 0, max: 100, hinweis: tr("Gilt statt der normalen Position, solange die Bedingung unter „Alternative Position“ erfüllt ist (z. B. nur auf 50 % zufahren, wenn niemand auf dem Balkon ist). Leer = nicht benutzt.") })
      + this._lamellenFeld(`${titel}: ${tr("Lamellen")}`, `${basis}.plaene.${jahreszeit}.zufahren.alternative_lamellen`, e.plaene[jahreszeit].zufahren.alternative_lamellen, tr("Leer = wie „Lamellen beim Zufahren“."));
    const planPanel = (jahreszeit) => {
      const wieWinter = jahreszeit === "sommer" && !!e.sommer_wie_winter;
      const p = planVon(e, jahreszeit);
      const pf = `${basis}.plaene.${jahreszeit}`;
      const frei = p.auffahren.frei;
      return `${this._karte(tr(jahreszeit === "winter" ? "Winter-Plan" : "Sommer-Plan"), tr("Wann der Rollladen in dieser Jahreszeit zufährt und wann er wieder aufhört, zugefahren zu bleiben."),
        `${jahreszeit === "sommer" ? this._haken(tr("Wie im Winter-Plan"), `${basis}.sommer_wie_winter`, wieWinter, tr("An: Der Sommer-Plan übernimmt alle Einstellungen des Winter-Plans (auch spätere Änderungen). Aus: Du stellst ihn getrennt ein.")) : ""}
         <fieldset class="abhaengig${wieWinter ? " ausgegraut" : ""}" ${wieWinter ? "disabled" : ""}>
         ${this._haken(tr("Plan einschalten"), `${pf}.aktiv`, p.aktiv, tr("Aus: In dieser Jahreszeit meldet der Modus nichts (z. B. im Sommer bleibt abends offen, damit Wärme entweichen kann)."))}
         <fieldset class="abhaengig${p.aktiv ? "" : " ausgegraut"}" ${p.aktiv ? "" : "disabled"}>
         <div class="schritt"><span class="schritt-nr">1</span><div class="schritt-inhalt">
           ${this._zeitpunkt(`${pf}.zufahren.zeitpunkt`, p.zufahren.zeitpunkt, tr("Zufahren ab"), tr("Ab diesem Zeitpunkt wird zugefahren und bleibt zu, bis der Auffahr-Zeitpunkt erreicht ist (auch über Mitternacht)."), "zu")}
           <div class="raster">
             ${this._feld(tr("Position beim Zufahren"), `${pf}.zufahren.position`, p.zufahren.position, { typ: "prozent", min: 0, max: 100, hinweis: tr("0 % = ganz zu.") })}
             ${this._lamellenFeld(tr("Lamellen beim Zufahren"), `${pf}.zufahren.lamellen`, p.zufahren.lamellen)}
             ${imAssistent ? "" : altFeld(jahreszeit, tr("Alternative Position"))}
           </div></div></div>
         <div class="schritt"><span class="schritt-nr">2</span><div class="schritt-inhalt">
           ${this._zeitpunkt(`${pf}.auffahren.zeitpunkt`, p.auffahren.zeitpunkt, tr("Zufahren endet / Auffahren ab"), tr("Ab diesem Zeitpunkt ist der Zufahr-Zustand vorbei."), "auf")}
           ${this._haken(tr("Selbst auffahren (statt Standardposition)"), `${pf}.auffahren.aktiv`, p.auffahren.aktiv, tr("Aus (Standard): Der Modus meldet danach nichts mehr, die Standardposition übernimmt. An: Der Modus fährt selbst auf die Position unten und hält sie bis zum Abend."))}
           <fieldset class="abhaengig${p.auffahren.aktiv ? "" : " ausgegraut"}" ${p.auffahren.aktiv ? "" : "disabled"}><div class="raster">${this._feld(tr("Position beim Auffahren"), `${pf}.auffahren.position`, p.auffahren.position, { typ: "prozent", min: 0, max: 100 })}${this._lamellenFeld(tr("Lamellen beim Auffahren"), `${pf}.auffahren.lamellen`, p.auffahren.lamellen)}</div></fieldset>
         </div></div>
         <div class="schritt"><span class="schritt-nr">3</span><div class="schritt-inhalt">
           <div class="zp-titel"><b>${tr("Wochenenden und Feiertage")}</b></div>
           <div class="raster">${this._auswahl(tr("An Wochenenden und Feiertagen"), `${pf}.auffahren.frei.art`, frei.art, [["gleich", tr("Wie an Werktagen")], ["spaeter", tr("Später auffahren")], ["nicht", tr("Gar nicht auffahren")]], { hinweis: tr("Feiertage richten sich nach dem Bundesland unter „Einstellungen für alle Rollläden“. „Gar nicht“ lässt den Rollladen das ganze freie Wochenende zu, bis wieder ein Werktag beginnt.") })}</div>
           ${frei.art === "spaeter" ? this._zeitpunkt(`${pf}.auffahren.frei.zeitpunkt`, frei.zeitpunkt, tr("Auffahren an freien Tagen ab"), tr("Gilt nur an Wochenenden und Feiertagen."), "auf") : ""}
         </div></div>
         </fieldset>
         </fieldset>
         <div class="zusammenfassung klein"><div class="z-titel">${tr("In einem Satz")}</div>${esc(planText(this._info, jahreszeit, p))}</div>`, { icon: jahreszeit === "winter" ? "❄️" : "☀️" })}
        ${imAssistent || wieWinter ? "" : this._planFensterVerhalten(i, m, jahreszeit)}
        ${!imAssistent && !wieWinter && p.zufahren.alternative_position !== null && p.zufahren.alternative_position !== "" ? this._planFensterVerhalten(i, m, jahreszeit, true) : ""}`;
    };
    const bedingungPanel = `${imAssistent ? `<div class="raster">${altFeld("winter", tr("Alternative Position (Winter)"))}${e.sommer_wie_winter ? "" : altFeld("sommer", tr("Alternative Position (Sommer)"))}</div>` : ""}${this._karte(tr("Wann gilt die alternative Zufahr-Position?"), tr("Nur wenn eine Bedingung erfüllt ist, wird die „Alternative Position“ aus dem Plan benutzt, sonst die normale. Beispiel: Bewegungsmelder auf dem Balkon muss 10 Minuten „aus“ sein."),
      this._htmlKonditionen(`${basis}.alternative_bedingung`, e.alternative_bedingung, tr("Bedingung")), { icon: "⚖️" })}`;
    const nutztHelligkeit = ["winter", "sommer"].some((j) => {
      const p = planVon(e, j);
      return [p.zufahren.zeitpunkt, p.auffahren.zeitpunkt, p.auffahren.frei.zeitpunkt].some((zp) => zp?.art === "helligkeit");
    });
    const sensor = nutztHelligkeit
      ? this._nurExperte(this._karte(tr("Eigener Lux-Sensor für diesen Modus"), tr("Normalerweise gilt der Lux-Sensor aus „Einstellungen für alle Rollläden“ (Karte „Wetterstation“). Nur wenn dieser Rollladen einen anderen braucht, trägst du ihn hier ein."),
        `<div class="raster">${this._entitaet(tr("Lux-Sensor"), `${basis}.lux_entity`, e.lux_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("lux_entity") })}</div>`, { icon: "💡" }), !!e.lux_entity)
      : "";
    return {
      reiter: [["winter", tr("❄ Winter-Plan")], ["sommer", tr("☀ Sommer-Plan")], ["bedingung", tr("⚖ Alternative Position")]],
      panels: { winter: planPanel("winter"), sommer: planPanel("sommer"), bedingung: bedingungPanel },
      allgemein: sensor,
    };
  }

  // ----- Sonderzeitraum -----------------------------------------------------------------------------------------------------------------

  _tag(prefix, tag, titel, erklaerung) {
    const termine = (this._info?.termine || []).map((t) => [t.schluessel, t.name]);
    const feiertage = (this._info?.feiertage || []).map((n) => [n, n]);
    const art = this._auswahl(titel, `${prefix}.art`, tag.art, [
      ["termin", tr("Benannter Termin")], ["datum", tr("Bestimmtes Datum")], ["feiertag", tr("Gesetzlicher Feiertag")],
    ], { hinweis: erklaerung });
    let wert;
    if (tag.art === "termin") wert = this._auswahl(tr("Termin"), `${prefix}.wert`, tag.wert, termine, { hinweis: tr("Wird jedes Jahr neu berechnet (z. B. der 1. Advent).") });
    else if (tag.art === "feiertag") {
      const opt = feiertage.some(([n]) => n === tag.wert) ? feiertage : [[tag.wert, tag.wert || tr("– bitte wählen –")], ...feiertage];
      wert = this._auswahl(tr("Feiertag"), `${prefix}.wert`, tag.wert, opt, { hinweis: tr("Die Liste richtet sich nach dem Bundesland unter „Einstellungen für alle Rollläden“.") });
    } else wert = this._feld(tr("Datum"), `${prefix}.wert`, tag.wert, { placeholder: "12-24", hinweis: tr("Monat-Tag (z. B. 12-24 = jedes Jahr am 24.12.) oder Jahr-Monat-Tag (z. B. 2026-07-01 = nur dieses Jahr).") });
    return `<div class="raster">${art}${wert}
      ${this._feld(tr("Tage verschieben"), `${prefix}.versatz_tage`, tag.versatz_tage, { typ: "zahl", min: -366, max: 366, einheit: tr("Tage"), hinweis: tr("−1 = ein Tag davor, +1 = ein Tag danach.") })}</div>`;
  }

  _htmlHitzeschutz(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const posKarte = this._karte(
      tr("Wohin fährt der Hitzeschutz?"),
      "",
      `<div class="raster">
        ${this._feld(tr("Position beim Zufahren"), `${basis}.position`, e.position, { typ: "prozent", min: 0, max: 100, hinweis: tr("Auf diese Position fährt der Hitzeschutz, meist fast ganz zu (z.\u00a0B.\u00a05\u00a0%).") })}
        ${this._lamellenFeld(tr("Lamellen beim Beschatten"), `${basis}.lamellen`, e.lamellen)}
        <div class="breit"${this._entwurf?.behangtyp === "markise" ? " hidden" : ""}>${this._haken(tr("Nie weiter auffahren (nur beschatten, was offen ist)"), `${basis}.nie_auffahren`, e.nie_auffahren, tr("An: Steht der Rollladen schon tiefer als die Position beim Zufahren, bleibt er dort, statt dafür aufzufahren. Nach dem Entspannen entscheidet wie immer der nächste Modus bzw. die Standardposition."))}</div>
      </div>`,
      { icon: "↕" },
    );
    const tempKarte = this._karte(
      tr("Wie warm muss es sein?"),
      tr("Zugefahren wird nur, wenn es hell genug ist und innen und außen gleichzeitig über den Schwellen liegen. Die Sonne muss außerdem über dem Horizont stehen."),
      `<div class="raster thema">
        ${this._entitaet(tr("Innentemperatur dieses Raums"), `${basis}.innen_temp_entity`, e.innen_temp_entity, "dl-sensor", { leerNull: true, hinweis: tr("Temperatursensor im Raum.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Innen über"), `${basis}.schwelle_innen`, e.schwelle_innen, { typ: "zahl", min: -50, max: 80, einheit: "°C", hinweis: tr("Nur zufahren, wenn es im Raum wärmer ist.") })}
        ${this._feld(tr("Bleibt zu, solange Innen über"), `${basis}.halten_innen`, e.halten_innen, { typ: "zahl", min: -50, max: 80, einheit: "°C", leerNull: true, hinweis: tr("Optional (Hysterese): Zugefahren bleibt der Hitzeschutz, bis die Innentemperatur unter diesen Wert fällt – dann entspannt er nach der Verzögerung. Muss unter „Innen über“ liegen. Leer = Temperatur zählt nur zum Zufahren.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Außen über"), `${basis}.schwelle_aussen`, e.schwelle_aussen, { typ: "zahl", min: -50, max: 80, einheit: "°C", hinweis: tr("Und gleichzeitig draußen wärmer ist (Außentemperatur aus der Wetterstation). Beide Bedingungen müssen stimmen.") })}
        ${this._feld(tr("Bleibt zu, solange Außen über"), `${basis}.halten_aussen`, e.halten_aussen, { typ: "zahl", min: -50, max: 80, einheit: "°C", leerNull: true, hinweis: tr("Optional (Hysterese): dasselbe für die Außentemperatur. Muss unter „Außen über“ liegen. Leer = Temperatur zählt nur zum Zufahren.") })}
      </div>`,
      { icon: "🌡" },
    );
    const neustart = this._karte(
      tr("Nach einem Neustart"),
      tr("Direkt nach dem Start von Home Assistant soll der Hitzeschutz nicht die volle Verzögerung abwarten müssen."),
      `<div class="raster">
        ${this._feld(tr("Startphase dauert"), `${basis}.startup_fenster_min`, e.startup_fenster_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: this._zentral("startup_fenster_min"), hinweis: tr("So lange nach dem Start gilt die verkürzte Verzögerung. 0 = keine Sonderbehandlung. Leer = zentral.") })}
        ${this._feld(tr("Verzögerung in der Startphase"), `${basis}.startup_verzoegerung_min`, e.startup_verzoegerung_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: this._zentral("startup_verzoegerung_min"), hinweis: tr("Gilt in der Startphase für Zufahren und Entspannen. 0 = sofort. Leer = zentral.") })}
      </div>`,
      { icon: "🔄" },
    );
    const zeitFeld = (feld, titel, erklaerung, knopf) => (e[feld]
      ? `${this._zeitpunkt(`${basis}.${feld}`, e[feld], titel, erklaerung)}
         <p><button class="gefahr klein-knopf" data-aktion="hz-zeit" data-i="${i}" data-wert="${feld}">${tr("{was} entfernen", { was: knopf })}</button></p>`
      : `<p><button class="klein-knopf" data-aktion="hz-zeit" data-i="${i}" data-wert="${feld}">+ ${tr("{was} festlegen", { was: knopf })}</button></p>`);
    const regelKarte = this._karte(
      tr("Wie hell muss es sein?"),
      tr("Gemessen wird die Helligkeit im Verhältnis zu dem, was bei klarem Himmel bei der aktuellen Sonnenhöhe zu erwarten wäre (Klarheit in Prozent). Die Schwellen wandern so stetig mit der Sonne mit – es gibt keine Stufen, an denen der Rollladen am Abend hin- und herfährt."),
      `<div class="info-hinweis" data-hz-live>${this._hitzeLive()}</div>
       <div class="raster thema">
        ${this._feld(tr("Zufahren ab"), `${basis}.zu_klarheit`, e.zu_klarheit, { typ: "zahl", min: 1, max: 300, einheit: "%", hinweis: tr("Ab dieser Klarheit (ununterbrochen, siehe Verzögerung) wird zugefahren. 100 % = so hell wie bei klarem Himmel.") })}
        ${this._feld(tr("Verzögerung beim Zufahren"), `${basis}.verzoegerung_zu_min`, e.verzoegerung_zu_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), hinweis: tr("So lange muss die Helligkeit ununterbrochen über „Zufahren ab“ liegen. Jede Unterbrechung startet neu – ein kurzer Wolkenschatten löst nichts aus.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Entspannen unter"), `${basis}.auf_klarheit`, e.auf_klarheit, { typ: "zahl", min: 1, max: 300, einheit: "%", hinweis: tr("Unter dieser Klarheit (ununterbrochen) wird entspannt. Muss kleiner sein als „Zufahren ab“ (Hysterese).") })}
        ${this._feld(tr("Verzögerung beim Entspannen"), `${basis}.verzoegerung_auf_min`, e.verzoegerung_auf_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), hinweis: tr("So lange muss die Helligkeit ununterbrochen unter „Entspannen unter“ liegen. Danach meldet der Hitzeschutz nichts mehr; der nächste Modus bzw. die Standardposition öffnet.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Sensor-Faktor"), `${basis}.sensor_faktor`, e.sensor_faktor, { typ: "zahl", min: 10, max: 1000, einheit: "%", hinweis: tr("Gleicht deinen Lux-Sensor an das Modell an. Misst der Sensor an einem klaren Tag nur 70 % des erwarteten Werts (Klarheit ca. 70 %), trage 70 ein. Leer = zentraler Wert (bei eigenem Lux-Sensor: 100 %)."), placeholder: e.lux_entity ? "100" : this._zentral("sensor_faktor") })}
      </div>`,
      { icon: "☀" },
    );
    const aktivKarte = this._karte(
      tr("Wann ist der Hitzeschutz aktiv?"),
      tr("Außerhalb dieser Bedingungen tut der Hitzeschutz nichts; ein schon zugefahrener entspannt erst nach der Verzögerung (kein Flattern)."),
      `<div class="raster">
        ${this._feld(tr("Mindest-Sonnenhöhe morgens"), `${basis}.min_hoehe_morgens`, e.min_hoehe_morgens, { typ: "zahl", min: 0, max: 89, einheit: "°", hinweis: tr("Vormittags (Sonne östlich der Südrichtung) erst ab dieser Höhe. Darunter ist die Klarheit zu ungenau.") })}
        ${this._feld(tr("Mindest-Sonnenhöhe abends"), `${basis}.min_hoehe_abends`, e.min_hoehe_abends, { typ: "zahl", min: 0, max: 89, einheit: "°", hinweis: tr("Nachmittags und abends (Sonne westlich der Südrichtung) ist der Hitzeschutz nur aktiv, solange die Sonne mindestens so hoch steht.") })}
      </div>
      ${zeitFeld("aktiv_von", tr("Aktiv ab"), tr("Optional: Vor diesem Zeitpunkt wird nicht zugefahren (z. B. morgens erst ab 9:30 Uhr)."), tr("Startzeit"))}
      ${zeitFeld("aktiv_bis", tr("Aktiv bis"), tr("Optional: Nach diesem Zeitpunkt wird nicht mehr zugefahren."), tr("Endzeit"))}`,
      { icon: "🕘" },
    );
    const wetter = this._karte(
      tr("Wetterstation dieses Rollladens"),
      tr("Normalerweise gilt die Wetterstation, die du einmal unter „Einstellungen für alle Rollläden“ festlegst. Nur wenn dieser Rollladen andere Sensoren braucht (z. B. ein Lux-Sensor auf der Südseite), trägst du sie hier ein."),
      `<div class="raster">
        ${this._entitaet(tr("Lux-Sensor"), `${basis}.lux_entity`, e.lux_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("lux_entity") })}
        ${this._entitaet(tr("Außentemperatur"), `${basis}.aussentemp_entity`, e.aussentemp_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("aussentemperatur_entity") })}
      </div>
      <div class="info-hinweis">💡 ${tr("Der aktuelle Zustand und die Werte, auf denen die Entscheidung beruht, stehen im Sensor „Hitzeschutz“ am Gerät (mit Protokoll der letzten Änderungen).")}</div>`,
      { icon: "🌤" },
    );
    const verlauf = this._htmlHelligkeitsverlauf(i);
    const fenster = this._htmlGeometrie(i, m);
    return {
      reiter: [["ausloesen", tr("☀ Auslösen")], ["zufahren", tr("↕ Position & Zeiten")], ["fenster", tr("🖼 Ausrichtung & Schatten")], ["wetter", tr("🌤 Wetterstation")]],
      panels: { ausloesen: `${regelKarte}${tempKarte}${verlauf}`, zufahren: `${posKarte}${aktivKarte}${neustart}`, fenster, wetter },
      // im Assistenten stehen nur die nötigen Angaben offen
      assistent: {
        reiter: [["helligkeit", tr("☀ Helligkeit")], ["zeiten", tr("🕘 Zeiten und Neustart")], ["wetter", tr("🌤 Wetterstation")]],
        panels: { zufahren: posKarte, temperatur: tempKarte, fenster, helligkeit: `${regelKarte}${verlauf}`, zeiten: `${aktivKarte}${neustart}`, wetter },
      },
    };
  }

  /** Live-Zeile „Helligkeit jetzt …“ aus dem Hitzeschutz-Sensor (gespeicherter Stand, nicht der Entwurf). */
  _hitzeLive() {
    const s = this._entwurf ? this._rollladenEntitaet(this._entwurfId, this._entwurf.name, "sensor", "hitzeschutz") : null;
    const a = s?.attributes;
    if (!a || a.lux === undefined) return tr("🌤 Helligkeit jetzt: noch nicht bekannt (der Rollladen muss gespeichert sein, die Wetterstation eingerichtet).");
    const zahl = (v) => (v === null || v === undefined ? "–" : Number(v).toLocaleString(ORTSFORMAT));
    const kl = a.klarheit === null || a.klarheit === undefined ? "" : ` = <b>${tr("{wert} % Klarheit", { wert: Math.round(a.klarheit) })}</b>`;
    const klar = a.lux_klar ? ` ${tr("(klarer Himmel wäre {klar} lx; zufahren ab {zu} lx, entspannen unter {auf} lx)", { klar: zahl(a.lux_klar), zu: zahl(a.schwelle_zu_lux), auf: zahl(a.schwelle_auf_lux) })}` : "";
    return `🌤 ${tr("Helligkeit jetzt:")} ${zahl(a.lux)} lx${kl}${klar}.<br><span class="klein">${tr("Status:")} ${esc(s.state)} – ${esc(a.grund || "")}</span>`;
  }

  /** Zeile „Sonne jetzt …“ aus dem Hitzeschutz-Sensor (zeigt den gespeicherten Stand, nicht den Entwurf). */
  _sonneJetzt() {
    const s = this._entwurf ? this._rollladenEntitaet(this._entwurfId, this._entwurf.name, "sensor", "hitzeschutz") : null;
    const a = s?.attributes;
    if (!a || a.sonnenhoehe === undefined || a.sonnenhoehe === null) {
      return tr("Sonne jetzt: noch nicht bekannt (der Rollladen muss gespeichert sein und einen Hitzeschutz-Modus haben).");
    }
    const lage = `${tr("Höhe {hoehe}°, Richtung {richtung}°", { hoehe: a.sonnenhoehe, richtung: a.sonnenrichtung })} (${himmelsrichtung(a.sonnenrichtung)})`;
    let urteil;
    if (a.sonnenhoehe <= 0) urteil = tr("unter dem Horizont");
    else if (a.einstrahlung === false) urteil = tr("scheint nicht aufs Fenster (Kosinus {wert})", { wert: a.einstrahlung_kosinus });
    else if (a.verschattet) urteil = tr("scheint aufs Fenster, ist aber verschattet durch „{name}“", { name: a.verschatter });
    else if (a.einstrahlung === true) urteil = tr("scheint aufs Fenster (Kosinus {wert}), nicht verschattet", { wert: a.einstrahlung_kosinus });
    else urteil = tr("Fenster nicht angegeben, es wird nur der Horizont geprüft");
    return `${tr("Sonne jetzt:")} ${lage} – ${urteil}.`;
  }

  /** Holt die Daten der Sonnenverlauf-Grafik zum aktuellen Entwurf (entprellt; zeigt bis dahin den alten Stand). */
  _sonnenverlaufHolen(g) {
    const schluessel = JSON.stringify(g);
    if (this._svKey === schluessel) return;
    this._svKey = schluessel;
    clearTimeout(this._svTimer);
    this._svTimer = setTimeout(async () => {
      try {
        const daten = await this._ws("sonnenverlauf", { geometrie: g });
        if (this._svKey !== schluessel) return;
        this._sv = daten;
        this._svFehler = "";
      } catch (err) {
        this._svFehler = `${tr("Der Sonnenverlauf konnte nicht berechnet werden")}: ${fehlertext(err)}`;
      }
      const feld = this._root?.querySelector("[data-sv]");
      if (feld) {
        feld.innerHTML = this._svInhalt(g);
        this._behangWorte();
      } else this._zeichne();
    }, 300);
  }

  _svInhalt(g) {
    const d = this._sv;
    const mitFenster = gesetzt(g.ausrichtung);
    let inhalt;
    if (this._svFehler) inhalt = `<div class="meldung warn">${esc(this._svFehler)}</div>`;
    else if (!d) inhalt = `<p class="hinweis">${tr("Wird berechnet …")}</p>`;
    else {
      const datum = (b) => new Date(`${b.datum}T12:00:00`).toLocaleDateString(ORTSFORMAT, { day: "numeric", month: "numeric" });
      const zeilen = d.bahnen
        .map((b, i) => `<tr><td><span class="sv-punkt" style="background:${BAHN_FARBEN[i % 4]}"></span>${esc(b.name)} <span class="klein">${esc(datum(b))}</span></td>
            <td>${esc(spannenText(b.scheint))}</td><td>${esc(spannenText(b.frei))}</td></tr>`)
        .join("");
      inhalt = `<div class="hv-schieben"><div>${sonnenverlaufSvg(d)}</div></div>
        <div class="sv-legende klein">
          ${mitFenster ? `<span><i class="sv-kaestchen sv-frei"></i> ${tr("Sonne scheint aufs Fenster")}</span>` : ""}
          <span><i class="sv-kaestchen sv-schatten"></i> ${tr("verschattet")}</span>
          ${mitFenster ? `<span>${tr("│ Ausrichtung des Fensters")}</span>` : ""}
          <span><i class="sv-kaestchen" style="background:#ffd600"></i> ${tr("Sonne jetzt")}</span>
        </div>
        <table class="tabelle sv-tabelle"><tr><th>${tr("Bahn der Sonne")}</th><th>${mitFenster ? tr("Sonne aufs Fenster") : tr("Sonne über dem Horizont")}</th><th>${tr("davon unverschattet")}</th></tr>${zeilen}</table>`;
    }
    return inhalt;
  }

  _htmlSonnenverlauf(g) {
    this._sonnenverlaufHolen(g);
    const mitFenster = gesetzt(g.ausrichtung);
    return this._karte(
      tr("Sonnenverlauf"),
      `${tr("Wo die Sonne im Jahresverlauf steht (heute, Sonnenwenden, Tag-und-Nachtgleiche) – mit dem, was dem Fenster die Sonne nimmt. Die Grafik folgt deinen Eingaben sofort, auch ohne zu speichern.")}${mitFenster ? "" : ` ${tr("Ohne Ausrichtung des Fensters siehst du nur das Horizontprofil.")}`}`,
      `<div data-sv>${this._svInhalt(g)}</div>`,
      { icon: "☀" },
    );
  }

  /** Holt den Helligkeitsverlauf zum Entwurf des Hitzeschutz-Modus i (entprellt). Die Schwellen zeichnet das Panel selbst. */
  _hvHolen(i) {
    const e = this._entwurf?.modi?.[i]?.einstellungen;
    if (!e) return;
    const { zu_klarheit, auf_klarheit, ...rest } = e; // die Schwellen ändern nur die Linien, nicht die Rechnung
    const tage = this._hvTag || 0;
    const cover = this._entwurf?.cover?.entity_id || null;
    const modusId = this._entwurf.modi[i].id;
    const schluessel = JSON.stringify([rest, tage, cover, this._entwurfId, modusId]);
    if (this._hvKey === schluessel && Date.now() - (this._hvZeit || 0) < 300000) return; // nach 5 Minuten neu holen (Messwerte, „jetzt“, neuer Tag)
    this._hvKey = schluessel;
    this._hvZeit = Date.now();
    clearTimeout(this._hvTimer);
    this._hvTimer = setTimeout(async () => {
      try {
        const daten = await this._ws("helligkeitsverlauf", { einstellungen: rest, tage_zurueck: tage, cover_entity: cover, rollladen_id: this._entwurfId || null, modus_id: modusId });
        if (this._hvKey !== schluessel) return;
        this._hv = daten;
        this._hvFehler = "";
      } catch (err) {
        if (this._hvKey !== schluessel) return;
        this._hvKey = null; // beim nächsten Zeichnen erneut versuchen
        this._hvFehler = `${tr("Der Helligkeitsverlauf konnte nicht berechnet werden")}: ${fehlertext(err)}`;
      }
      this._hvZeichnen(i);
    }, 300);
  }

  _hvZeichnen(i) {
    const feld = this._root?.querySelector("[data-hv]");
    if (!feld) return;
    feld.innerHTML = this._hvInhalt(i);
    this._behangWorte();
    feld.querySelectorAll("[data-aktion]").forEach((el) => el.addEventListener("click", () => this._klick(el))); // neue Knöpfe (Tageswechsel)
    this._hvSchieben();
  }

  /** Schmale Anzeige: die Grafik so schieben, dass „jetzt“ in der Mitte steht – bis der Nutzer selbst schiebt. */
  _hvSchieben() {
    const kasten = this._root?.querySelector("[data-hv] .hv-schieben");
    if (!kasten || !kasten.clientWidth) return; // noch nicht sichtbar
    const tag = this._hvTag || 0;
    const linie = kasten.querySelector(".hv-jetzt");
    const svg = linie?.closest("svg");
    if (this._hvStelle?.tag === tag) kasten.scrollLeft = this._hvStelle.links;
    else if (svg) {
      const stelle = (Number(linie.getAttribute("x1")) / svg.viewBox?.baseVal?.width || 0) * svg.getBoundingClientRect().width;
      kasten.scrollLeft = Math.max(0, stelle - kasten.clientWidth / 2);
    }
    const gesetztAuf = kasten.scrollLeft;
    kasten.addEventListener("scroll", () => {
      if (Math.abs(kasten.scrollLeft - gesetztAuf) > 2 || this._hvStelle?.tag === tag) this._hvStelle = { tag, links: kasten.scrollLeft };
    });
  }

  /** Tagesauswahl „◀ früher / später ▶ / Heute“ über der Grafik (auch während des Ladens sichtbar). */
  _hvAuswahl(d) {
    const tage = this._hvTag || 0;
    const datum = d?.datum ? new Date(`${d.datum}T12:00:00`) : null;
    const tagName = tage === 0 ? tr("Heute") : tage === 1 ? tr("Gestern") : datum ? datum.toLocaleDateString(ORTSFORMAT, { weekday: "short", day: "numeric", month: "numeric" }) : tr("vor {n} Tagen", { n: tage });
    return `<div class="hv-tage">
        <button class="klein-knopf" data-aktion="hv-tag" data-wert="1" ${tage >= 9 ? "disabled" : ""}>${tr("◀ früher")}</button>
        <b>${esc(tagName)}</b> <span class="klein">${esc(datum ? datum.toLocaleDateString(ORTSFORMAT) : "")}</span>
        <button class="klein-knopf" data-aktion="hv-tag" data-wert="-1" ${tage <= 0 ? "disabled" : ""}>${tr("später ▶")}</button>
        ${tage > 0 ? `<button class="klein-knopf" data-aktion="hv-tag" data-wert="heute">${tr("Heute")}</button>` : ""}
      </div>`;
  }

  _hvInhalt(i) {
    const e = this._entwurf?.modi?.[i]?.einstellungen;
    const d = this._hv;
    if (this._hvFehler) return `${this._hvAuswahl(null)}<div class="meldung warn">${esc(this._hvFehler)}</div>`;
    if (!d || !e) return `${this._hvAuswahl(null)}<p class="hinweis">${tr("Wird berechnet …")}</p>`;
    if (d.hinweis) return `<p class="hinweis">${esc(d.hinweis)}</p>`;
    const aktiv = d.aktiv?.length ? d.aktiv.map((a) => `${a[0]}–${a[1]}`).join(" · ") : tr((this._hvTag || 0) === 0 ? "heute nie" : "nie");
    let messung;
    if (!d.lux_entity) messung = tr("Kein Lux-Sensor eingerichtet – dann zeigt die Grafik nur die Kurven.");
    else if (d.gemessen === null) messung = esc(tr("Der Verlauf von {entity} ist nicht lesbar (Verlauf/Recorder von Home Assistant nötig).", { entity: d.lux_entity }));
    else if (!d.gemessen.length) messung = esc(tr((this._hvTag || 0) === 0 ? "Für {entity} gibt es heute noch keine Messwerte." : "Für {entity} gibt es an diesem Tag keine Messwerte.", { entity: d.lux_entity }));
    else messung = esc(tr("Gemessen: {entity} (Mittel je 10 Minuten).", { entity: d.lux_entity }));
    const tage = this._hvTag || 0;
    const auswahl = this._hvAuswahl(d);
    const sim = d.sim ? (d.sim.length ? d.sim.map((a) => `${a[0]}–${a[1]}`).join(" · ") : tr("nie")) : null;
    const simText = sim === null ? "" : ` ${tr("Nach den Messwerten wäre der Hitzeschutz zugefahren gewesen:")} <b>${esc(sim)}</b>${d.sim_ohne_temperatur ? ` – ${tr("für Innen- und/oder Außentemperatur gibt es keine aufgezeichneten Werte; ohne Temperaturen fährt der Hitzeschutz nie zu (wie im echten Betrieb)")}` : ""}.`;
    const verlaufHinweis = d.hinweis_verlauf ? ` ${esc(d.hinweis_verlauf)}` : "";
    const fahrtText = d.fahrten === null || d.fahrten === undefined ? "" : ` ${tr(d.fahrten.length ? "Die Leiste „Ist“ zeigt die tatsächliche Position des Rollladens (0–100 %)." : "Für den Rollladen gibt es an diesem Tag keine Positionen im Verlauf.")}`;
    return `${auswahl}<div class="hv-schieben"><div>${helligkeitsverlaufSvg(d, e.zu_klarheit, e.auf_klarheit)}${helligkeitsLeisteSvg(d)}</div></div>
      <div class="sv-legende klein">
        <span><i class="hv-leg" style="background:#ff9800"></i> ${tr("gemessene Helligkeit")}</span>
        <span><i class="hv-leg" style="background:#777"></i> ${tr("klarer Himmel (100 %, inkl. Sensor-Faktor)")}</span>
        <span><i class="hv-leg" style="background:#e53935"></i> ${tr("zufahren ab")} ${esc(e.zu_klarheit ?? "–")} %</span>
        <span><i class="hv-leg" style="background:#42a5f5"></i> ${tr("entspannen unter")} ${esc(e.auf_klarheit ?? "–")} %</span>
        <span><i class="sv-kaestchen" style="background:rgba(76,175,80,.4)"></i> ${tr("Zeit, in der die Sonne passt (Fenster, Höhe, Zeitfenster)")}</span>
        ${d.sim ? `<span><i class="sv-kaestchen" style="background:rgba(229,57,53,.7)"></i> ${tr("berechnet: zugefahren")}</span>` : ""}
      </div>
      <p class="klein">${tr(tage === 0 ? "Sonne passt heute (scheint aufs Fenster, nicht verschattet, hoch genug, im Zeitfenster):" : "Sonne passt an diesem Tag (scheint aufs Fenster, nicht verschattet, hoch genug, im Zeitfenster):")} ${esc(aktiv)} – ${tr("Helligkeit und Temperaturen sind dabei noch nicht berücksichtigt, ob zugefahren worden wäre, zeigt „berechnet“.")} ${messung} ${tr("Die Schwellen sind außerhalb der aktiven Zeiten blass gezeichnet.")}${simText}${verlaufHinweis}${fahrtText} ${tr("Die Berechnung nutzt die aktuellen Einstellungen, nicht die damals gültigen.")}</p>`;
  }

  _htmlHelligkeitsverlauf(i) {
    this._hvHolen(i);
    return this._karte(
      tr("Verlauf"),
      tr("So sehen die Schwellen im Tagesverlauf aus – heute und an den letzten Tagen – gemessen an deiner echten Helligkeit. Liegt die orange Linie lange über der roten, fährt der Rollladen zu; liegt sie an einem klaren Tag deutlich unter der grauen Kurve, hilft der Sensor-Faktor. Die Grafik folgt deinen Eingaben sofort, auch ohne zu speichern."),
      `<div data-hv>${this._hvInhalt(i)}</div>`,
      { icon: "📈" },
    );
  }

  /** Markise: Eine NINA-Warnung mit deaktivierter Überschrift lässt sie nicht einfahren – das muss man sehen. */
  _htmlWarnOhneUeberschrift(e) {
    if (!e.ausloeser.some((a) => a.aktiv && (a.art === "hagel" || a.bei_warnung))) return "";
    const eigene = Array.isArray(e.warn_entities) && e.warn_entities.length;
    const ids = eigene ? e.warn_entities : this._info?.zentrale_warnsensoren || [];
    const aus = ids.map((id) => this._info?.nina_ueberschriften?.[id]).filter((paar) => paar?.deaktiviert);
    if (!aus.length) return "";
    return `<div class="info-hinweis">⚠ <b>${tr(wetterVorrang(this._entwurf) === "raffstore" ? "Eine Warnung allein fährt den Raffstore hier nicht hoch:" : "Eine Warnung allein fährt die Markise hier nicht ein:")}</b> ${tr("Der Überschrift-Sensor ist deaktiviert, Shuttermind erkennt nicht, wovor gewarnt wird. Bitte in Home Assistant aktivieren:")} ${aus.map((paar) => esc(paar.ueberschrift)).join(", ")}</div>`;
  }

  _htmlWetterschutz(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const info = {
      hagel: { icon: "🧊", text: tr("Eine aktive Warnung, die das Stichwort nennt (z. B. NINA), oder ein eigener Hagelsensor.") },
      sturm: { icon: "💨", text: tr("Windböen der Wetterstation. Auslösen über der oberen, freigeben unter der unteren Schwelle.") },
      gewitter: { icon: "⚡", text: tr("Entfernung des letzten Blitzes. Auslösen, wenn er näher kommt, freigeben, wenn er weiter weg ist oder alt geworden ist.") },
      regen: { icon: "🌧", text: tr("Niederschlagsrate der Wetterstation (Regen jetzt, nicht die Tagesmenge).") },
    };
    const einheit = { sturm: "km/h", regen: "mm/h", gewitter: "km" };
    const imAssistent = this._ansicht === "assistent";
    const art = wetterVorrang(this._entwurf);
    const markise = art === "markise";
    const raffstore = art === "raffstore";
    const vorrangRaffstore = raffstore ? `<div class="info-hinweis">${tr("🛡 Sicherheit geht vor: Solange ein Auslöser wirkt, fährt der Raffstore ganz hoch – egal, an welcher Stelle der Modus steht, und trotz Handbedienung, Grenzen/Sperren, Sperren, Fenster-Einstellung und Alarm. Darüber stehen nur: der Hauptschalter, die Sperr-Entität, der Probebetrieb, „Wetterschutz aufheben“ in der Karte, das Ausschalten dieses Modus und der Haken „Wird vom Automatik-Schalter gesteuert“.")}</div>` : "";
    const vorrang = markise ? `<div class="info-hinweis">${tr("🛡 Sicherheit geht vor: Solange ein Auslöser wirkt, fährt die Markise ein – egal, an welcher Stelle der Modus steht, und trotz Handbedienung, Grenzen/Sperren, Sperren und Fenster-Einstellung. Darüber stehen nur: ein Alarm, der Hauptschalter, die Sperr-Entität, der Probebetrieb, „Wetterschutz aufheben“ in der Karte, das Ausschalten dieses Modus und der Haken „Wird vom Automatik-Schalter gesteuert“.")}</div>` : "";
    const reihenfolge = vorrang + vorrangRaffstore + (art ? this._htmlWarnOhneUeberschrift(e) : "") + `<p class="hinweis">${tr("Liegen mehrere gleichzeitig an, gilt der oberste Auslöser; mit ▲▼ änderst du die Reihenfolge.")}</p>`;
    const karten = reihenfolge + e.ausloeser.map((a, j) => {
      const p = `${basis}.ausloeser.${j}`;
      const schwellen = a.art === "hagel" ? "" : `
        ${this._feld(tr(SCHWELLEN_NAMEN[a.art][0]), `${p}.ausloesen`, a.ausloesen, { typ: "zahl", min: 0, step: "any", einheit: einheit[a.art], placeholder: this._zentralPaar("ausloesen", a), hinweis: tr("Leer = zentral.") })}
        ${this._feld(tr(SCHWELLEN_NAMEN[a.art][1]), `${p}.freigeben`, a.freigeben, { typ: "zahl", min: 0, step: "any", einheit: einheit[a.art], placeholder: this._zentralPaar("freigeben", a), hinweis: tr("Die Lücke zur Auslöse-Schwelle verhindert Hin- und Herfahren. Leer = zentral.") })}`;
      const besonderes = a.art === "hagel"
        ? `<div class="raster thema">${this._feld(tr("Stichwort für Hagel"), `${basis}.stichwort`, e.stichwort, { leerNull: true, placeholder: this._zentral("stichwort"), hinweis: tr("Steht dieses Wort in der Überschrift einer aktiven Warnung, gilt sie als Hagelwarnung. Mehrere mit Komma trennen. Leer = zentral.") })}</div>`
        : this._haken(tr("Auch bei einer Wetterwarnung"), `${p}.bei_warnung`, a.bei_warnung, tr("Auch solange eine passende Warnung anliegt (oft Stunden vorher). Ende erst, wenn Sensor und Warnung Ruhe geben. Stichwörter: „Einstellungen für alle Rollläden“, Karte „Wetterstation“."));
      const blitz = a.art !== "gewitter" ? "" : this._feld(tr("Blitz zählt höchstens"), `${basis}.blitz_max_alter_min`, e.blitz_max_alter_min, { typ: "zahl", min: 1, max: 1440, einheit: tr("Min."), placeholder: this._zentral("blitz_max_alter_min"), hinweis: tr("Ein älterer Blitz zählt nicht mehr als Gewitter. Leer = zentral.") });
      const fein = `${besonderes}${schwellen ? `<div class="raster thema">${schwellen}${blitz}</div>` : ""}<div class="raster thema">
          ${this._feld(tr("Auslösen erst nach"), `${p}.ausloesen_nach_min`, a.ausloesen_nach_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: this._zentral("ausloesen_nach_min", a.art), hinweis: tr("So lange muss die Bedingung ununterbrochen anliegen (0 = sofort). Leer = zentral.") })}
          ${this._feld(tr("Freigeben erst nach"), `${p}.freigeben_nach_min`, a.freigeben_nach_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: this._zentral("freigeben_nach_min", a.art), hinweis: tr("So lange muss Ruhe sein, bevor der Schutz endet. Leer = zentral.") })}
         </div>`;
      return this._karte(
        tr(WETTER_NAMEN[a.art]), tr(info[a.art].text),
        `${this._haken(tr("Auslöser einschalten"), `${p}.aktiv`, a.aktiv)}
         <fieldset class="abhaengig${a.aktiv ? "" : " ausgegraut"}" ${a.aktiv ? "" : "disabled"}>
         <div class="raster thema">
          ${markise && a.position !== null && a.position !== "" && Number(a.position) === 0 ? `<p class="hinweis">${tr("Die Markise fährt ein (0 %).")}</p>` : raffstore && Number(a.position) === 100 ? `<p class="hinweis">${tr("Der Raffstore fährt ganz hoch (100 %).")}</p>` : this._feld(tr("Position bei Auslösung"), `${p}.position`, a.position, { typ: "prozent", min: 0, max: 100, hinweis: tr("0 % = ganz zu, 100 % = ganz auf.") })}
         </div>
         ${imAssistent ? `<details class="fein-details" data-abschnitt="as-ws-${a.art}" ${this._offen[`as-ws-${a.art}`] ? "open" : ""}><summary>${tr("Weitere Einstellungen")} <span class="klein">(optional)</span></summary>${fein}</details>` : fein}
         </fieldset>
         <p><button class="klein-knopf" data-aktion="ws-hoch" data-i="${i}" data-j="${j}" ${j === 0 ? "disabled" : ""}>${tr("▲ höher")}</button>
            <button class="klein-knopf" data-aktion="ws-runter" data-i="${i}" data-j="${j}" ${j === e.ausloeser.length - 1 ? "disabled" : ""}>${tr("▼ niedriger")}</button></p>`,
        { icon: info[a.art].icon },
      );
    }).join("");
    const sensoren = this._karte(
      tr("Sensoren dieses Rollladens"),
      tr("Normalerweise gelten die Sensoren aus „Einstellungen für alle Rollläden“ (Wetterstation). Nur wenn dieser Rollladen andere braucht, trägst du sie hier ein."),
      `<div class="raster thema">
        ${this._entitaet(tr("Windböen"), `${basis}.boeen_entity`, e.boeen_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("wetter_boeen_entity") })}
        ${this._entitaet(tr("Niederschlagsrate"), `${basis}.regen_entity`, e.regen_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("wetter_regen_entity") })}
      </div><div class="raster thema">
        ${this._entitaet(tr("Blitzentfernung"), `${basis}.blitz_entity`, e.blitz_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("wetter_blitz_entity") })}
        ${this._entitaet(tr("Zeit des letzten Blitzes"), `${basis}.blitz_zeit_entity`, e.blitz_zeit_entity, "dl-sensor", { leerNull: true, hinweis: tr("Leer = zentral."), placeholder: this._zentralSensor("wetter_blitz_zeit_entity") })}
      </div><div class="raster thema">
        ${this._entitaet(tr("Hagelsensor"), `${basis}.hagel_entity`, e.hagel_entity, "dl-alle", { leerNull: true, hinweis: tr("Optional: an = Hagel. Leer = zentral."), placeholder: this._zentralSensor("wetter_hagel_entity") })}
      </div>
      <h4 class="zwischen">${tr("Eigene Warnsensoren")}</h4>
      ${this._warnListe(`${basis}.warn_entities`, this._entwurf, tr("Keine eigenen: Es gelten die zentralen Warnsensoren."))}
      ${art ? `<h4 class="zwischen">${tr("Sensorausfall")}</h4>
      <div class="raster thema">${this._feld(tr(raffstore ? "Sensorausfall: hochfahren nach" : "Sensorausfall: einfahren nach"), `${basis}.ausfall_nach_min`, e.ausfall_nach_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: "5", hinweis: tr(raffstore ? "So lange darf ein Sensor oder eine Warnquelle eines eingeschalteten Auslösers fehlen, dann fährt der Raffstore sicher hoch. Leer = 5 Minuten." : "So lange darf ein Sensor oder eine Warnquelle eines eingeschalteten Auslösers fehlen, dann fährt die Markise sicher ein. Leer = 5 Minuten.") })}</div>
      <div class="info-hinweis">💡 ${tr(raffstore ? "Der Raffstore bleibt oben, bis wieder Werte kommen und Ruhe ist." : "Die Markise bleibt eingefahren, bis wieder Werte kommen und Ruhe ist.")} ${tr("Die Blitzentfernung darf „unbekannt“ sein (kein Blitz in der Nähe), nur „nicht verfügbar“ zählt als Ausfall.")}</div>`
    : `<div class="info-hinweis">💡 ${tr("Fällt ein Sensor oder die Warnquelle während eines laufenden Schutzes aus, bleibt der Schutz bestehen, bis wieder Werte kommen. Ein ausgefallener Sensor löst nie neu aus. Von Hand beendest du ihn dann in der Karte mit „Zurücksetzen“ oder indem du den Modus ausschaltest.")}</div>`}`,
      { icon: "📡" },
    );
    return {
      reiter: [["ausloeser", tr("🌪 Auslöser")], ["sensoren", tr("📡 Sensoren")]],
      panels: { ausloeser: karten, sensoren },
    };
  }

  /** Platzhalter eines Sensorfelds: welcher zentrale Sensor gilt, wenn es leer bleibt. */
  _zentralSensor(schluessel) {
    const id = this._info?.zentrale_sensoren?.[schluessel];
    return id ? tr("zentral: {id}", { id }) : tr("zentral: keiner");
  }

  _htmlGeometrie(i, m) {
    const e = m.einstellungen;
    const g = e.geometrie;
    const basis = `modi.${i}.einstellungen.geometrie`;
    const richtung = gesetzt(g.ausrichtung) ? ` = ${himmelsrichtung(g.ausrichtung)}` : "";
    const fenster = this._karte(
      tr("Das Fenster"),
      tr("Woher die Sonne aufs Fenster fällt. Ohne Ausrichtung wird die Sonne nicht geprüft: der Hitzeschutz arbeitet dann nur mit Helligkeit, Sonnenhöhe und Temperaturen."),
      `<div class="raster thema">
        ${this._feld(`${tr("Ausrichtung")}${richtung}`, `${basis}.ausrichtung`, g.ausrichtung, { typ: "zahl", min: 0, max: 360, einheit: "°", leerNull: true, hinweis: tr("Richtung, in die das Fenster zeigt: 0 = Nord, 90 = Ost, 180 = Süd, 270 = West. Leer = nicht prüfen.") })}
        ${this._feld(tr("Neigung"), `${basis}.neigung`, g.neigung, { typ: "zahl", min: 0, max: 90, einheit: "°", hinweis: tr("90 = senkrechte Wand, kleine Werte = flach liegendes Dachfenster.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Fensterbreite"), `${basis}.fensterbreite`, g.fensterbreite, { typ: "zahl", min: 0, max: 20, step: 0.1, einheit: "m", hinweis: tr("Nur für die Dach-Verschattung: das ganze Fenster muss im Schatten liegen.") })}
        ${this._feld(tr("Mindest-Einstrahlung"), `${basis}.min_einstrahlung`, g.min_einstrahlung, { typ: "zahl", min: 0, max: 1, step: 0.05, hinweis: tr("Kosinus des Einfallswinkels (1 = Sonne genau von vorne). Streiflicht darunter zählt nicht. Standard 0,1.") })}
      </div>
      <div class="info-hinweis">🧭 ${esc(this._sonneJetzt())}</div>`,
      { icon: "🖼" },
    );
    const verschattungen = g.verschattungen
      .map((v, j) => {
        const pf = `${basis}.verschattungen.${j}`;
        let felder;
        if (v.typ === "einfach") {
          felder = `${this._feld(tr("Höhe der Dachkante"), `${pf}.hoehe`, v.hoehe, { typ: "zahl", min: 0, max: 100, step: 0.1, einheit: "m", hinweis: tr("Über der Fenster-Unterkante.") })}
            ${this._feld(tr("Tiefe"), `${pf}.tiefe`, v.tiefe, { typ: "zahl", min: 0, max: 100, step: 0.1, einheit: "m", hinweis: tr("Wie weit die Kante vor der Wand steht.") })}`;
        } else if (v.typ === "dach") {
          felder = `${this._feld(tr("Höhe des Firsts"), `${pf}.first_hoehe`, v.first_hoehe, { typ: "zahl", min: 0, max: 100, step: 0.1, einheit: "m", hinweis: tr("Über der Fenster-Unterkante. Der First läuft waagerecht von der Wand nach außen.") })}
            ${this._feld(tr("Überstand"), `${pf}.ueberstand`, v.ueberstand, { typ: "zahl", min: 0, max: 100, step: 0.1, einheit: "m", hinweis: tr("Wie weit das Dach vor der Wand steht.") })}
            ${this._feld(tr("Dachneigung"), `${pf}.dach_neigung`, v.dach_neigung, { typ: "zahl", min: 0, max: 89.9, einheit: "°" })}
            ${this._feld(tr("Dachbreite"), `${pf}.dach_breite`, v.dach_breite, { typ: "zahl", min: 0, max: 100, step: 0.1, einheit: "m", hinweis: tr("Seitliche Breite der Dachfläche.") })}
            ${this._feld(tr("Abstand des Firsts"), `${pf}.first_abstand`, v.first_abstand, { typ: "zahl", min: -100, max: 100, step: 0.1, einheit: "m", hinweis: tr("Seitlicher Versatz des Firsts von der Fenstermitte (0 = mittig, rechts positiv, vom Fenster nach draußen gesehen).") })}`;
        } else {
          const bereiche = (v.bereiche || [])
            .map((b, k) => `<div class="zeile-karte"><div class="raster">
                ${this._feld(tr("Von"), `${pf}.bereiche.${k}.von`, b.von, { typ: "zahl", min: 0, max: 360, einheit: "°", hinweis: `${himmelsrichtung(b.von)}` })}
                ${this._feld(tr("Bis"), `${pf}.bereiche.${k}.bis`, b.bis, { typ: "zahl", min: 0, max: 360, einheit: "°", hinweis: `${himmelsrichtung(b.bis)}${Number(b.von) > Number(b.bis) ? ` ${tr("(über Nord)")}` : ""}` })}
                ${this._feld(tr("Verdeckt bis Höhe"), `${pf}.bereiche.${k}.hoehe`, b.hoehe, { typ: "zahl", min: 0, max: 90, einheit: "°", hinweis: tr("Die Sonne ist verdeckt, solange sie in diesem Richtungsbereich unter dieser Höhe steht.") })}
                <div class="feld"><span class="label">&nbsp;</span><button class="gefahr klein-knopf" data-aktion="bereich-weg" data-i="${i}" data-j="${j}" data-k="${k}">${tr("Bereich entfernen")}</button></div>
              </div></div>`)
            .join("");
          felder = `<div class="breit">${bereiche || `<p class="hinweis">${tr("Kein Bereich – dann wird nichts verdeckt.")}</p>`}
            <p><button class="klein-knopf" data-aktion="bereich-neu" data-i="${i}" data-j="${j}">${tr("+ Bereich hinzufügen")}</button></p></div>`;
        }
        return `<div class="zeile-karte">
          <div class="zeile-kopf"><span class="rang">${j + 1}</span>
            <div class="mz-text"><b>${esc(v.name || tr(VERSCHATTUNG_ARTEN.find((a) => a[0] === v.typ)?.[1] || v.typ))}</b></div>
            <span class="knoepfe"><button class="gefahr klein-knopf" data-aktion="verschattung-weg" data-i="${i}" data-j="${j}">${tr("Entfernen")}</button></span></div>
          <div class="raster">
            ${this._auswahl(tr("Art"), `${pf}.typ`, v.typ, VERSCHATTUNG_ARTEN.map(([k, t]) => [k, tr(t)]), { klasse: "breit" })}
            ${this._feld(tr("Name"), `${pf}.name`, v.name, { placeholder: tr("z. B. Nachbarhaus"), hinweis: tr("Erscheint im Status („verschattet durch …“).") })}
          </div>
          <div class="raster">${felder}</div></div>`;
      })
      .join("");
    const schatten = this._karte(
      tr("Verschattung"),
      tr("Was dem Fenster die Sonne nimmt. Du kannst mehrere kombinieren (z. B. Dach und Nachbarhaus): verschattet ist das Fenster, sobald eine davon es verschattet. Ein verschatteter Hitzeschutz verhält sich wie „zu dunkel“: er fährt nicht zu, und ein zugefahrener entspannt erst nach der Entspann-Verzögerung."),
      `${verschattungen || `<p class="hinweis">${tr("Keine Verschattung.")}</p>`}
       <p>${VERSCHATTUNG_ARTEN.map(([art, text]) => `<button class="klein-knopf" data-aktion="verschattung-neu" data-i="${i}" data-wert="${art}">+ ${esc(tr(text).split(" (")[0])}</button>`).join(" ")}</p>`,
      { icon: "🏠" },
    );
    return `${fenster}${schatten}${this._htmlSonnenverlauf(g)}`;
  }

  _htmlBegrenzer(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const sperrFelder = `<div class="raster">${this._auswahl(tr("Gesperrt ist"), `${basis}.sperr_richtung`, e.sperr_richtung || "alle", [["alle", tr("Jede Fahrt")], ["auf", tr("Nur Auffahren")], ["zu", tr("Nur Zufahren")]], { klasse: "breit", hinweis: tr("Ein Ziel in der gesperrten Richtung wird gar nicht angefahren, auch nicht teilweise. Ist die Position unbekannt, wird nicht gefahren.") })}</div>
       ${this._haken(tr("Wetterschutz darf trotzdem fahren"), `${basis}.sperr_wetter`, e.sperr_wetter, tr("Aus: Auch Sturm, Regen oder Hagel fahren nicht (ein festgefrorener Rollladen soll nicht am Motor reißen). Ein Alarm fährt immer. Von Hand kannst du immer fahren."))}
       <div class="info-hinweis">💡 ${tr("<b>Beispiel Frost:</b> „Jede Fahrt“ mit der Bedingung „Außentemperatur unter 0 °C“ und Freigabe erst ab 2 °C. Auch die Fenster-Einstellung fährt dann nicht. Ist die Sperre vorbei, fährt der Rollladen auf das, was dann gilt.")}</div>`;
    const felder = e.art === "sperre" ? sperrFelder : e.art === "fest"
      ? `<div class="raster">${this._feld(tr("Feste Position"), `${basis}.fest_position`, e.fest_position, { typ: "prozent", min: 0, max: 100, hinweis: tr("Der Rollladen fährt auf diese Position und hält sie, solange die Grenze/Sperre wirkt – z. B. 10 % beim Mittagsschlaf. Zählt wie ein normaler Modus nach seiner Stelle in der Modus-Liste: steht er weiter oben, gewinnt er.") })}${this._lamellenFeld(tr("Lamellen"), `${basis}.fest_lamellen`, e.fest_lamellen)}</div>
         <div class="info-hinweis">✋ ${tr("<b>Reihenfolge entscheidet:</b> Steht er über „Manuell“, haben die Wandtaster keine Wirkung, solange er wirkt, auch nicht nachträglich. Steht sie darunter, geht deine Hand vor.")}</div>
         <div class="info-hinweis">💡 ${tr("<b>Beispiel Mittagsschlaf:</b> Feste Position 10 %. Stelle die Grenze/Sperre in der Modus-Liste über den Schlummermodus und den Zeit-Modus, dann hält sie ihre Position, bis du den Schalter ausschaltest.")}</div>`
      : `<div class="raster">
          ${this._feld(tr("Darf nicht unter … zufahren"), `${basis}.min_position`, e.min_position, { typ: "prozent", min: 0, max: 100, hinweis: tr("Der Rollladen schließt nie weiter als bis hierher – z. B. 15 % beim Katzenschutz (die Katze kommt noch durch). Gilt für die Automatik immer, egal wo die Grenze/Sperre in der Modus-Liste steht.") })}
          ${this._feld(tr("Darf nicht über … auffahren"), `${basis}.max_position`, e.max_position, { typ: "prozent", min: 0, max: 100, hinweis: tr("Der Rollladen öffnet nie weiter als bis hierher – z. B. 60 %, damit er nicht ganz hochfährt. Bei Widerspruch gewinnt „nicht über … auffahren“, außer eine Mindestposition „geht vor“. Ein Alarm überstimmt diese Grenzen nur, wenn du es beim Alarm-Eingang einstellst.") })}
        </div>
        ${this._haken(tr("Mindestposition geht vor"), `${basis}.min_vorrang`, e.min_vorrang, tr("Für Grenzen, die den Rollladen schützen (z. B. Lüftungskanal einer Klimaanlage im Rollladen): Dann gilt sie auch, wenn eine andere Grenze/Sperre (z. B. Katzenschutz) weiter zu will, und auch beim Alarm, bei Wandtastern und in den Karten."))}
        <div class="info-hinweis">✋ ${tr("<b>Reihenfolge entscheidet:</b> Steht die Grenze/Sperre über „Manuell“, gelten die Grenzen auch gegen deine Hand (Wandtaster fahren nur bis dahin). Steht sie darunter, darfst du darüber hinaus fahren, und der Stand bleibt während der manuellen Pause stehen.")}</div>
        <div class="info-hinweis">💡 ${tr("<b>Beispiele:</b> Katzenschutz = „darf nicht unter 15 % zufahren“, nur wenn eine Bedingung erfüllt ist (z. B. Katze draußen). Lüften = „darf nicht unter 30 % zufahren“; Klimaanlage mit Luftauslass am Boden = „darf nicht unter 10 % zufahren“. Beide Grenzen können einzeln oder zusammen gesetzt werden, leer = nicht benutzt. Grenzen fahren den Rollladen nie von selbst, sie begrenzen nur, was andere Modi wollen.")}</div>`;
    const positionen = this._karte(
      tr("Was soll die Grenze/Sperre tun?"),
      tr("Er hält eine feste Position, begrenzt den Rollladen auf einen Bereich oder sperrt automatische Fahrten. 0 % = ganz zu, 100 % = ganz auf."),
      `<div class="raster">${this._auswahl(tr("Art der Grenze/Sperre"), `${basis}.art`, e.art, [["fest", tr("Feste Position (z. B. Mittagsschlaf)")], ["grenzen", tr("Grenzen (z. B. Katzenschutz)")], ["sperre", tr("Sperre (z. B. Frost)")]], { klasse: "breit" })}</div>
       ${felder}`,
      { icon: "📏" },
    );
    const bedingung = this._karte(
      tr("Wann wirkt die Grenze/Sperre?"),
      tr("Ohne Bedingung wirkt die Grenze/Sperre, solange ihr Schalter an ist. Mit Bedingung zusätzlich nur, solange sie erfüllt ist. Fällt eine Entität aus, gilt die Bedingung als nicht erfüllt (Standard) – dann wird niemand ausgesperrt."),
      this._htmlKonditionen(`${basis}.bedingung`, e.bedingung, tr("Bedingung"), tr("Keine Bedingung – die Grenze/Sperre wirkt, solange ihr Schalter an ist.")) +
        (e.bedingung ? `<div class="raster">${this._feld(tr("Sensor nach eigener Fahrt ignorieren"), `${basis}.ignorieren_s`, e.ignorieren_s || 0, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Während der Fahrt und so lange danach bleibt die Bedingung auf dem Stand von vorher – gegen Sensoren, die der fahrende Rollladen selbst auslöst. 0 = aus.") })}</div>` : ""),
      { icon: "⚖️" },
    ).replace(/<\/section>$/, `<div class="info-hinweis">💡 ${tr("<b>Beispiel Einbruchschutz:</b> Art „Feste Position“ mit 0 %, Bedingung auf eine beliebige Entität, z. B. ein abgeschlossenes Türschloss (weitere Bedingungen mit UND, z. B. Licht aus oder niemand zu Hause). Mit „Erst nach“ (z. B. 2 Min.) löst ein versehentliches Abschließen nichts aus. Steht die Grenze/Sperre in der Modus-Liste über dem Zeit-Modus, fährt sie schon vor der regulären Schließzeit zu; endet die Bedingung, entscheiden die anderen Modi wieder neu, und Verpasstes wird so nachgeholt. Mit der Art „Grenze“ lässt sich ebenso begrenzen, z. B. nie ganz zu, solange eine Entität an ist.")}</div></section>`);
    return { reiter: [["positionen", e.art === "sperre" ? tr("🔒 Wirkung") : tr("📏 Positionen")], ["bedingung", tr("⚖ Bedingung")]], panels: { positionen, bedingung } };
  }

  _htmlSchlummer(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const ereignisse = this._info?.sonnenereignisse || [];
    const planPanel = (key, titel, icon) => {
      const wieWinter = key === "sommer" && !!e.sommer_wie_winter;
      const p = planVon(e, key);
      const pf = `${basis}.plaene.${key}`;
      const zeitpunkte = p.zeitpunkte
        .map((z, j) => `<div class="schritt"><span class="schritt-nr">${j + 1}</span><div class="schritt-inhalt">
            ${this._zeitpunkt(`${pf}.zeitpunkte.${j}`, z, tr("Zufahren ab"), j === 0 ? tr("Ab diesem Zeitpunkt fährt der Rollladen zu und bleibt zu.") : tr("Weiterer Zeitpunkt – es gilt der erste, der eintritt."))}
            <button class="gefahr klein-knopf" data-aktion="kz-weg" data-i="${i}" data-j="${j}" data-plan="${key}">${tr("Zeitpunkt entfernen")}</button></div></div>`)
        .join("");
      return this._karte(
        tr(key === "winter" ? "Winter-Plan" : "Sommer-Plan"),
        tr("Wann der Rollladen in dieser Jahreszeit zufährt. Ein Zeitpunkt gilt von seinem Eintritt bis zum Ereignis „Auslöser gilt bis“ (Reiter „Bleibt zu“) – so fährt er nach einem Neustart mitten am Tag nicht rückwirkend zu."),
        `${key === "sommer" ? this._haken(tr("Wie im Winter-Plan"), `${basis}.sommer_wie_winter`, wieWinter, tr("An: Der Sommer-Plan übernimmt alle Einstellungen des Winter-Plans (auch spätere Änderungen). Aus: Du stellst ihn getrennt ein.")) : ""}
         <fieldset class="abhaengig${wieWinter ? " ausgegraut" : ""}" ${wieWinter ? "disabled" : ""}>
         ${this._haken(tr("Plan einschalten"), `${pf}.aktiv`, p.aktiv, tr("Aus: In dieser Jahreszeit löst der Schlummermodus nichts aus."))}
         <fieldset class="abhaengig${p.aktiv ? "" : " ausgegraut"}" ${p.aktiv ? "" : "disabled"}>
         ${zeitpunkte || `<p class="hinweis">${tr("Noch kein Zeitpunkt – der Plan löst nie aus.")}</p>`}
         <button class="klein-knopf" data-aktion="kz-neu" data-i="${i}" data-plan="${key}">${tr("+ Zufahr-Zeitpunkt hinzufügen")}</button>
         <div class="raster">${this._feld(tr("Position beim Zufahren"), `${pf}.position`, p.position, { typ: "prozent", min: 0, max: 100, hinweis: tr("0 % = ganz zu. Auf diese Position fährt der Schlummermodus und hält sie.") })}${this._lamellenFeld(tr("Lamellen"), `${pf}.lamellen`, p.lamellen)}</div>
         </fieldset>
         </fieldset>
         <div class="zusammenfassung klein"><div class="z-titel">${tr("In einem Satz")}</div>${esc(p.aktiv ? tr("Zufahren ab {zeiten} auf {position} %.", { zeiten: p.zeitpunkte.map((z) => zeitpunktText(this._info, z)).join(` ${tr("oder")} `) || tr("(kein Zeitpunkt)"), position: proz(p.position) }) : tr("Ausgeschaltet."))}</div>`,
        { icon },
      );
    };
    const opt = ereignisse.map((x) => [x.schluessel, `${x.name} – ${tr("heute {zeit}", { zeit: x.zeit || tr("nicht vorhanden") })}`]);
    if (!ereignisse.some((x) => x.schluessel === e.gueltig_bis)) opt.unshift([e.gueltig_bis, e.gueltig_bis]);
    const ende = e.ende
      ? this._zeitpunkt(`${basis}.ende`, e.ende, tr("Endet automatisch ab"), tr("Ab diesem Zeitpunkt hebt sich der Schlummermodus auf; der Rollladen wird dann neu entschieden (z. B. Zeit-Modus oder Standardposition). Der Auslöser, der ihn gesetzt hatte, gilt dann als verbraucht."))
      : "";
    const latch = this._karte(
      tr("Wie lange bleibt der Rollladen zu?"),
      tr("Der Schlummermodus fährt nie von selbst auf. Sobald er zufährt, hält er den Rollladen. Das gilt dann unabhängig von Tageszeit und Jahreszeit – bis er aufgehoben wird."),
      `<ul class="liste-text">
         <li><b>${tr("Von Hand:")}</b> ${tr("Nur ein Öffnen (Raum-Cover, Gruppentaste, Wandschalter, App) hebt ihn auf – ohne manuelle Pause; der nächste Modus entscheidet sofort. „Zu“ und „Stopp“ lassen ihn bestehen. Derselbe Auslöser löst ihn nicht gleich wieder aus.")}</li>
         <li><b>${tr("Schalter:")}</b> ${tr("Schaltest du den Schlummermodus aus, endet das Halten. Wieder eingeschaltet gilt ein noch gültiger Auslöser sofort wieder.")}</li>
         <li><b>${tr("Reset:")}</b> ${tr("Der Reset hebt ihn auf.")}</li>
         <li><b>${tr("Neustart:")}</b> ${tr("Er bleibt auch nach einem Neustart bestehen.")}</li>
         <li><b>${tr("Höherer Modus:")}</b> ${tr("Überdeckt ein höherer Modus den Schlummermodus, hält er erst, wenn er wirklich fährt. Wird er wieder Gewinner oder endet eine Grenze/Sperre, hält er nur weiter, wenn sein Auslöser noch gilt.")}</li>
       </ul>
       <p class="hinweis">${tr("Hat etwas anderes den Rollladen übernommen (manuelle Pause, höherer Modus, Grenze/Sperre), fährt er danach wieder auf die Schlummermodus-Position, <b>sofern der Auslöser dann noch gilt</b> („Auslöser gilt bis“). Sonst endet das Halten.")}</p>
       <div class="raster">${this._auswahl(tr("Auslöser gilt bis"), `${basis}.gueltig_bis`, e.gueltig_bis, opt, { klasse: "breit", hinweis: tr("Bis zu diesem Ereignis (nach dem Auslöser) darf er noch auslösen. Standard: Goldene Stunde Ende (Morgen) – so wird tagsüber nicht rückwirkend zugefahren.") })}</div>
       <p><button class="klein-knopf" data-aktion="latch-ende" data-i="${i}">${e.ende ? tr("Automatisches Ende entfernen") : tr("+ Automatisches Ende festlegen")}</button></p>
       ${ende}
       <p class="hinweis">${tr("Jede Änderung steht mit Zeit und Grund im Protokoll: Sensor „Schlummermodus-Zustand“ (Attribut <code>log</code>), im Logbuch und als Ereignis <code>shuttermind_slumber_latch</code>. Der Knopf „Schlummermodus aufheben“ hebt ihn von Hand auf.")}</p>`,
      { icon: "🔒" },
    );
    return {
      reiter: [["winter", tr("❄ Winter-Plan")], ["sommer", tr("☀ Sommer-Plan")], ["latch", tr("🔒 Bleibt zu")]],
      panels: { winter: planPanel("winter", "Winter", "❄️"), sommer: planPanel("sommer", "Sommer", "☀️"), latch: latch + this._htmlNachLatch(i, m) },
    };
  }

  /** Alles, was nach dem Aufheben des Latch passiert, auch wenn es beim Zeit- oder Manuell-Modus gespeichert wird. */
  _htmlNachLatch(i, m) {
    const modi = this._entwurf.modi;
    const zeit = modi.map((x, k) => [x, k]).filter(([x]) => x.typ === "zeit");
    const k = modi.findIndex((x) => x.typ === "manuell");
    const hand = k >= 0 ? modi[k].einstellungen : null;
    return this._karte(
      tr("Nach dem Aufheben"), tr("Wie sich der Schlummermodus aufheben lässt und was danach passiert."),
      `${this._haken(tr("Öffnen von Hand hebt ihn auf"), `modi.${i}.einstellungen.aufheben_bei_manuell`, m.einstellungen.aufheben_bei_manuell, tr("An: Öffnen hebt ihn auf, es gilt sofort der nächste Modus. „Zu“ und „Stopp“ lassen ihn bestehen. Aus: Bedienen startet nur die manuelle Pause, er hält weiter."))}
       ${zeit.map(([x, n]) => this._haken(`${tr("Nach Aufheben des Schlummermodus pausieren")}${zeit.length > 1 ? ` (${tr("„{name}“", { name: x.name })})` : ""}`, `modi.${n}.einstellungen.pause_nach_schlummer_latch`, x.einstellungen.pause_nach_schlummer_latch, tr("An: Der Zeit-Modus meldet nach dem Aufheben bis zu seinem nächsten Zeitpunkt nichts – sonst würde er direkt wieder zufahren. Aus: Er entscheidet sofort."))).join("")}
       ${hand && hand.wandschalter_fahren !== false ? `<div class="raster">${this._feld(tr("Keine Pause nach Aufheben des Schlummermodus"), `modi.${k}.einstellungen.nach_latch_s`, hand.nach_latch_s ?? 60, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Wandschalter: So lange danach fährt eine Taste, ohne die Automatik zu pausieren (gegen versehentliches Doppeldrücken).") })}</div>` : ""}`,
      { icon: "🔓" },
    );
  }

  _htmlManuell(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const ereignisse = this._info?.sonnenereignisse || [];
    const zeilen = e.ende_ereignisse
      .map((k, j) => {
        const opt = ereignisse.map((x) => [x.schluessel, `${x.name} – ${tr("heute {zeit}", { zeit: x.zeit || tr("nicht vorhanden") })}`]);
        if (!ereignisse.some((x) => x.schluessel === k)) opt.unshift([k, k]);
        return `<div class="bedingung">${this._auswahl(tr("Ereignis {n}", { n: j + 1 }), `${basis}.ende_ereignisse.${j}`, k, opt, { klasse: "breit", voll: opt.find(([s]) => s === k)?.[1] })}
          <button class="klein-knopf" data-aktion="ende-weg" data-i="${i}" data-j="${j}" title="${tr("Ereignis entfernen")}">×</button></div>`;
      })
      .join("");
    const pause = this._karte(
      tr("Wie lange pausiert die Automatik?"),
      tr("Sobald jemand den Rollladen von Hand bedient, hält die Automatik an. Wann sie wieder übernimmt, wählst du hier; spätestens nach der Höchstdauer endet die Pause immer. Dieselbe Wahl gibt es als Entität „Manuelle Pause endet“ am Gerät und in der Karte."),
      `<div class="raster">${this._auswahl(tr("Die Pause endet"), `${basis}.ende_art`, e.ende_art || "sonne", [["sonne", tr("beim Sonnenereignis")], ["naechste_fahrt", tr("bei der nächsten Fahrt der Automatik")]], { hinweis: e.ende_art === "naechste_fahrt" ? tr("Nächste Fahrt: Ein Modus wird neu aktiv oder ändert seine Position und gewinnt damit. Was beim Handeingriff schon aktiv war, fährt nicht zurück; das bloße Zurückfallen auf die Standardposition zählt nicht.") : tr("Die Automatik übernimmt beim nächsten der Sonnenereignisse unten.") })}</div>
       ${e.ende_art === "naechste_fahrt" ? "" : `${zeilen || `<p class="hinweis">${tr("Keine Ereignisse – die Pause endet nur nach der Höchstdauer.")}</p>`}
       <button class="klein-knopf" data-aktion="ende-neu" data-i="${i}">${tr("+ Ereignis hinzufügen")}</button>`}
       <div class="raster">${this._feld(tr("Spätestens nach"), `${basis}.max_stunden`, e.max_stunden, { typ: "zahl", min: 0.1, max: 168, einheit: tr("Std."), hinweis: tr("Auch ohne Ereignis endet die Pause nach dieser Zeit (Standard 12 Stunden).") })}</div>
       ${this._haken(tr("Pause endet beim Aus- und Einschalten des Automatik-Schalters"), `${basis}.ende_bei_automatik`, e.ende_bei_automatik, tr("An: Wer die Automatik aus- und wieder einschaltet, beendet damit die Pause sofort."))}`,
      { icon: "⏱" },
    );
    const wandschalter = e.wandschalter
      .map((w, j) => {
        const feld = (richtung, pfad, wert, titel) => {
          const art = wandschalterArt(wert) || (w.angelernt?.[richtung]?.quell_entity === wert ? tr("angelernt") : null);
          const hinweis = wert ? (art ? tr("Erkannt: {art}.", { art }) : tr("⚠ Dieser Entitätstyp wird nicht unterstützt.")) : tr("Optional – leer lassen, wenn es diese Richtung nicht gibt.");
          return this._entitaet(titel, pfad, wert, "dl-wand", { leerNull: true, hinweis });
        };
        const taste = (richtung, titel) => this._htmlWandTaste(
          basis, j, w, richtung, titel, feld(richtung, `${basis}.wandschalter.${j}.${richtung}_entity`, w[`${richtung}_entity`], tr("Entität")),
        );
        return `<div class="zeile-karte wand-karte">
          <div class="zeile-kopf wand-kopf"><span class="rang">${j + 1}</span>
            <div class="wand-name">${this._feld(tr("Name"), `${basis}.wandschalter.${j}.name`, w.name, { hinweis: tr("Nur zur Anzeige, z. B. „Schalter Flur“.") })}</div>
            <span class="knoepfe"><button class="gefahr klein-knopf" data-aktion="wand-weg" data-i="${i}" data-j="${j}">${tr("Entfernen")}</button></span></div>
          <div class="wand-tasten">${taste("auf", tr("Taste „Auf“"))}${taste("zu", tr("Taste „Zu“"))}</div>
          ${this._htmlAnlernen(i, w)}</div>`;
      })
      .join("");
    const wand = this._karte(
      tr("Wandschalter"),
      tr("Taster an der Wand (z. B. Homematic) steuern den Rollladen über Shuttermind. Pro Wandschalter gibst du die Entität der Auf- und der Zu-Taste an. Nach dem Anlernen wählst du je Taste, was ein kurzer und ein langer Druck tut; bis dahin zählt jede Meldung als „Auf“ bzw. „Zu“. Mit „Anlernen“ erkennt Shuttermind den Schaltertyp selbst; dafür braucht er keine eingetragenen Entitäten."),
      `${this._haken(tr("Shuttermind fährt den Rollladen auf Tastendruck"), `${basis}.wandschalter_fahren`, e.wandschalter_fahren !== false, tr("Aus, wenn der Schalter direkt am Antrieb hängt: Dann pausiert die Taste nur die Automatik."))}
       ${e.wandschalter_fahren !== false ? `<details class="wand-regeln"><summary>${tr("Wie wirken die Tasten?")}</summary><ul class="liste-text">
         <li><b>${tr("Andere Aktionen:")}</b> ${tr("je Taste und Druckart einstellbar (Stopp, Position, Modus ein/aus, Automatik pausieren oder fortsetzen); die folgenden Regeln gelten für „Rollladen auf/zu“.")}</li>
         <li><b>${tr("Auf / Zu:")}</b> ${tr("fährt ganz auf bzw. zu, die Automatik pausiert. Bei offener Tür oder offenem Fenster gilt für „Zu“ die Einstellung aus dem Reiter „Fenster“ (eine Mindestposition bzw. feste Position wird nicht unterschritten; bei „Nichts ändern“ fährt er ganz zu).")}</li>
         <li><b>${tr("Grenze/Sperre über „Manuell“:")}</b> ${tr("Die Taster fahren nur bis zu dessen Grenzen.")}</li>
         <li><b>${tr("Während der Fahrt:")}</b> ${tr("Jede Taste stoppt. Kann der Antrieb nicht stoppen, fährt er in die gedrückte Richtung (die Gegentaste dreht um).")}</li>
         <li><b>${tr("Schlummermodus hält:")}</b> ${tr("„Auf“ hebt ihn auf, „Zu“ tut nichts.")}</li>
         <li><b>${tr("Ohne Wirkung:")}</b> ${tr("bei Alarm, bei Spielschutz-Sperre (Stopp geht) und solange eine Grenze/Sperre mit fester Position (z. B. Schlafen) wirkt, der über „Manuell“ steht.")}</li>
         <li><b>${tr("Probebetrieb:")}</b> ${tr("Es wird nichts gesendet, im Protokoll steht, was gefahren würde.")}</li>
       </ul></details>
` : ""}
       ${wandschalter || `<p class="hinweis">${tr("Noch kein Wandschalter. Ohne Wandschalter erkennt Shuttermind nur Bewegungen des Covers selbst.")}</p>`}
       <button class="klein-knopf" data-aktion="wand-neu" data-i="${i}">${tr("+ Wandschalter hinzufügen")}</button>`,
      { icon: "🔘" },
    );
    const sp = e.spielschutz;
    const spiel = this._karte(
      tr("Spielschutz"),
      tr("Wird zu oft in kurzer Zeit bedient, sperrt Shuttermind das Raum-Cover für eine Zeit – gegen Dauerspielen der Kinder. Gezählt werden Bedienungen über das Raum-Cover und Wandschalter-Tasten. Gesperrt wird das Raum-Cover; ein Wandschalter am Antrieb lässt sich von Shuttermind nicht sperren. Stopp bleibt immer möglich."),
      `${this._haken(tr("Spielschutz einschalten"), `${basis}.spielschutz.aktiv`, sp.aktiv, tr("Aus: Die Bedienung wird nie gesperrt."))}
       <fieldset class="abhaengig${sp.aktiv ? "" : " ausgegraut"}" ${sp.aktiv ? "" : "disabled"}><div class="raster">
         ${this._feld(tr("Betätigungen"), `${basis}.spielschutz.anzahl`, sp.anzahl, { typ: "zahl", min: 2, max: 50, hinweis: tr("So viele Bedienungen lösen die Sperre aus.") })}
         ${this._feld(tr("innerhalb von"), `${basis}.spielschutz.zeitraum_s`, sp.zeitraum_s, { typ: "zahl", min: 5, max: 3600, einheit: tr("Sek.") })}
         ${this._feld(tr("Sperre dauert"), `${basis}.spielschutz.sperre_min`, sp.sperre_min, { typ: "zahl", min: 1, max: 1440, einheit: tr("Min."), hinweis: tr("Danach ist die Bedienung wieder frei. Mit dem Knopf „Bedienungssperre aufheben“ geht es sofort.") })}
       </div>
       <p class="hinweis">${tr("Die Sperre bleibt auch nach einem Neustart bestehen. Sie ist sichtbar im Sensor „Bedienung gesperrt bis“ und im Ereignis <code>shuttermind_play_protection</code>.")}</p></fieldset>`,
      { icon: "🛡" },
    );
    const erkennung = this._karte(
      tr("Woran erkennt Shuttermind eine Handbedienung?"),
      "",
      `<ul class="liste-text">
        <li><b>${tr("Raum-Cover:")}</b> ${tr("Der Rollladen bekommt von Shuttermind ein eigenes Cover (heißt wie der Rollladen). Alles, was du darüber bedienst, zählt sicher als manuell – nutze es in deinen Oberflächen statt des Original-Covers.")}</li>
        <li><b>${tr("Wandschalter:")}</b> ${tr("Reiter „Wandschalter“ – Taster, über die Shuttermind fährt, oder Schalter am Antrieb, die das Cover nicht meldet.")}</li>
        <li><b>${tr("Am echten Cover:")}</b> ${tr("Fährt der Rollladen, ohne dass Shuttermind ihn losgeschickt hat (Wandschalter, Hersteller-App, Fernbedienung), zählt das ebenfalls. Fahrten nach einem Neustart und kurz nach eigenen Fahrbefehlen werden nicht mitgezählt.")}</li>
        <li><b>${tr("Beenden:")}</b> ${tr("Mit dem Knopf „Manuelle Pause beenden“ am Gerät; der Sensor „Manuell bis“ zeigt, wann die Pause endet.")}</li>
      </ul>`,
      { icon: "🔎" },
    );
    return { reiter: [["pause", tr("⏱ Pause")], ["wandschalter", tr("🔘 Wandschalter")], ["spielschutz", tr("🛡 Spielschutz")]], panels: { pause: `${pause}${erkennung}`, wandschalter: wand, spielschutz: spiel } };
  }

  _htmlSonderzeitraum(i, m) {
    const e = m.einstellungen;
    const basis = `modi.${i}.einstellungen`;
    const zeitraum = this._karte(tr("Zeitraum"), tr("An welchen Tagen soll der Sonderzeitraum gelten?"),
      `<div class="schritt"><span class="schritt-nr">A</span><div class="schritt-inhalt">${this._tag(`${basis}.start`, e.start, tr("Beginnt am"), tr("Erster Tag des Zeitraums."))}</div></div>
       <div class="schritt"><span class="schritt-nr">B</span><div class="schritt-inhalt">${this._tag(`${basis}.ende`, e.ende, tr("Endet am (einschließlich)"), tr("Letzter Tag. Liegt er vor dem Beginn, endet der Zeitraum im Folgejahr (z. B. 1. Advent bis 6. Januar)."))}</div></div>
       ${this._haken(tr("Jedes Jahr wiederholen"), `${basis}.jaehrlich`, e.jaehrlich, tr("An: gilt jedes Jahr. Aus: einmalig – nach dem Endtag schaltet sich dieser Modus selbst aus."))}`,
      { icon: "📆" });
    const tageszeit = this._karte(tr("Tageszeit und Position"), tr("Zu welcher Uhrzeit an diesen Tagen und auf welche Position?"),
      `${this._zeitpunkt(`${basis}.von`, e.von, tr("Zeitfenster von"), tr("Beginn des täglichen Fensters."))}
       ${this._zeitpunkt(`${basis}.bis`, e.bis, tr("Zeitfenster bis"), tr("Ende des Fensters. Liegt es vor dem Beginn (z. B. 00:00), endet das Fenster am Folgetag."))}
       <div class="raster">${this._feld(tr("Position im Zeitfenster"), `${basis}.position`, e.position, { typ: "prozent", min: 0, max: 100, hinweis: tr("Außerhalb des Zeitfensters meldet der Modus nichts – dann entscheiden die anderen Modi.") })}${this._lamellenFeld(tr("Lamellen im Zeitfenster"), `${basis}.lamellen`, e.lamellen)}</div>
       <div class="info-hinweis">💡 ${tr("<b>Beispiel Weihnachten:</b> 1. Advent bis Heilige Drei Könige, 16:00 bis 00:00, Position 100 %. Der Rollladen bleibt abends offen; um Mitternacht übernehmen Zeit- bzw. Schlummermodus.")}</div>`,
      { icon: "🕓" });
    return {
      reiter: [["zeitraum", tr("📆 Zeitraum")], ["tageszeit", tr("🕓 Tageszeit und Position")]],
      panels: { zeitraum, tageszeit },
    };
  }

  // ----- Bedingungsbaustein ---------------------------------------------------------------------------------------------------------------

  _htmlKonditionen(pfad, gruppe, titel, leerText = tr("Keine Bedingung eingestellt – die alternative Position wird dann nie benutzt.")) {
    if (!gruppe) {
      return `<p class="hinweis">${esc(leerText)}</p>
        <button data-aktion="kond-neu" data-gruppe="${esc(pfad)}">${tr("+ Bedingung hinzufügen")}</button>`;
    }
    const zeilen = gruppe.konditionen
      .map((k, i) => {
        const p = `${pfad}.konditionen.${i}`;
        const artFelder = {
          binaer: this._auswahl(tr("Die Entität muss sein"), `${p}.erwartet`, k.erwartet, [["on", tr("an (on)")], ["off", tr("aus (off)")]], { hinweis: tr("Bewegungsmelder in Ruhe = „aus“.") }),
          zahl: `${this._auswahl(tr("Der Wert muss"), `${p}.richtung`, k.richtung, [["ueber", tr("über der Schwelle liegen")], ["unter", tr("unter der Schwelle liegen")]])}
            ${this._feld(tr("Schwelle"), `${p}.schwelle`, k.schwelle, { typ: "zahl" })}
            ${this._feld(tr("Freigabe-Schwelle"), `${p}.freigabe`, k.freigabe, { typ: "zahl", hinweis: tr("Hysterese: erst bei Unterschreiten (bei „über“) bzw. Überschreiten (bei „unter“) endet die Bedingung. Leer = gleiche Schwelle.") })}`,
          text: this._feld(tr("Erlaubte Zustände"), `${p}.zustaende`, k.zustaende, { typ: "liste", placeholder: "sunny, partlycloudy", hinweis: tr("Mehrere mit Komma trennen, z. B. Wetterlagen.") }),
          ereignis: this._feld(tr("Letztes Ereignis mindestens"), `${p}.mindestalter_min`, k.mindestalter_min, { typ: "zahl", min: 0, einheit: tr("Min."), hinweis: tr("So lange muss das letzte Ereignis her sein.") }),
        }[k.art];
        return `<div class="zeile-karte">
          <div class="raster">
            ${this._entitaet(tr("Entität"), `${p}.entity_id`, k.entity_id, "dl-alle")}
            ${this._auswahl(tr("Art der Bedingung"), `${p}.art`, k.art, [["binaer", tr("Schalter / Binärsensor")], ["zahl", tr("Zahlenwert")], ["text", tr("Textzustand")], ["ereignis", tr("Ereignis (Alter)")]])}
            ${artFelder}</div>
          <div class="raster fein">
            ${this._feld(tr("Erst nach"), `${p}.mindestdauer_min`, k.mindestdauer_min, { typ: "zahl", min: 0, einheit: tr("Min."), hinweis: tr("Die Bedingung muss so lange ununterbrochen erfüllt sein (z. B. Ruhezeit am Balkon).") })}
            ${this._feld(tr("Nachlauf"), `${p}.verzoegerung_aus_min`, k.verzoegerung_aus_min, { typ: "zahl", min: 0, einheit: tr("Min."), hinweis: tr("So lange wirkt sie nach dem Ende noch. 0 = sofort aufheben.") })}
            ${this._auswahl(tr("Fällt die Entität aus"), `${p}.bei_ausfall`, k.bei_ausfall, [["nicht_erfuellt", tr("Bedingung gilt nicht")], ["erfuellt", tr("Bedingung gilt")]], { hinweis: tr("Empfohlen: „gilt nicht“ – dann wird niemand ausgesperrt.") })}
          </div>
          <button class="gefahr klein-knopf" data-aktion="kond-weg" data-gruppe="${esc(pfad)}" data-i="${i}">${tr("Entfernen")}</button></div>`;
      })
      .join("");
    return `<div class="raster">${this._auswahl(tr("Mehrere Bedingungen"), `${pfad}.verknuepfung`, gruppe.verknuepfung, [["und", tr("UND (alle müssen gelten)")], ["oder", tr("ODER (eine genügt)")]])}</div>
      ${zeilen}
      <button data-aktion="kond-neu" data-gruppe="${esc(pfad)}">${tr("+ Weitere Bedingung")}</button>`;
  }

  // ----- Zentrale ---------------------------------------------------------------------------------------------------------------------------

  async _zentraleOeffnen() {
    this._fehler = [];
    try {
      const antwort = await this._ws("zentrale");
      this._zentraleEntwurf = JSON.parse(JSON.stringify(antwort.einstellungen || {}));
    } catch (err) {
      this._fehler = [`${tr("Laden fehlgeschlagen")}: ${fehlertext(err)}`];
      this._zentraleEntwurf = {};
    }
    const z = this._zentraleEntwurf;
    z.jahreszeit = { sommer_ab_h: 14.5, winter_bis_h: 9.5, temperatur_schwelle: 15, ...(z.jahreszeit || {}) };
    z.land = z.land || this._info?.land_vorgabe || "DE";
    if (z.mindestabstand_global_s == null) z.mindestabstand_global_s = 1;
    if (z.protokoll_tage == null) z.protokoll_tage = 30;
    if (z.diagnose_veraltet_h == null) z.diagnose_veraltet_h = 24;
    // bis 0.66: „Entwicklerfunktionen“; wer sie an hatte, bekommt Expertenmodus und Experimentelles
    if (z.expertenmodus === undefined) z.expertenmodus = !!this._info?.ansicht?.experte;
    if (z.experimentell === undefined) z.experimentell = !!this._info?.ansicht?.experimentell_gewaehlt;
    delete z.entwicklerfunktionen;
    if (!Array.isArray(z.benachrichtigung_dienste)) z.benachrichtigung_dienste = [];
    if (!Array.isArray(z.benachrichtigung_anlaesse)) z.benachrichtigung_anlaesse = [...(this._info?.benachrichtigung_standard || ["fahrt", "wetter", "alarm", "ausfall", "plausibel"])];
    if (z.benachrichtigung_ruhe_von === undefined) z.benachrichtigung_ruhe_von = "22:00";
    if (z.benachrichtigung_ruhe_bis === undefined) z.benachrichtigung_ruhe_bis = "07:00";
    if (z.benachrichtigung_abstand_min == null) z.benachrichtigung_abstand_min = 60;
    if (z.benachrichtigung_ausfall_min == null) z.benachrichtigung_ausfall_min = 15;
    this._bnTest = null;
    if (z.karten_zuklappen_s === undefined) z.karten_zuklappen_s = 60;
    if (z.helligkeit_halten_min === undefined) z.helligkeit_halten_min = 5;
    if (z.verifikation_s == null) z.verifikation_s = 90;
    if (z.verifikation_versuche == null) z.verifikation_versuche = 2;
    if (z.frost_grenze == null) z.frost_grenze = 3;
    if (z.frost_pause_min == null) z.frost_pause_min = 30;
    if (z.frost_versuche == null) z.frost_versuche = 4;
    if (z.frost_schnell == null) z.frost_schnell = 0;
    if (z.stopp_probe_prozent == null) z.stopp_probe_prozent = 5;
    if (z.nachlauf_meldung_s == null) z.nachlauf_meldung_s = 10;
    if (z.spaete_meldung_min == null) z.spaete_meldung_min = 30;
    for (const [k, v] of Object.entries(ZENTRALE_SPRUNG_VORGABEN)) if (z[k] == null) z[k] = v;
    z.alarme = Array.isArray(z.alarme) ? z.alarme : [];
    await this._whStandLaden();
    z.wetter_schwellen = z.wetter_schwellen || {};
    for (const art of WETTER_ARTEN) z.wetter_schwellen[art] = { ...(z.wetter_schwellen[art] || {}) };
    z.wetter_stichwoerter = { ...(z.wetter_stichwoerter || {}) };
    this._ansicht = "zentrale";
    this._zTab = "allgemein";
    this._zeichne();
  }

  async _zentraleSpeichern() {
    this._fehler = [];
    try {
      const z = JSON.parse(JSON.stringify(this._zentraleEntwurf));
      z.bundesland = z.bundesland || null;
      z.aussentemperatur_entity = z.aussentemperatur_entity || null;
      z.lux_entity = z.lux_entity || null;
      for (const k of ["wetter_boeen_entity", "wetter_regen_entity", "wetter_blitz_entity", "wetter_blitz_zeit_entity", "wetter_hagel_entity"]) z[k] = z[k] || null;
      z.wetter_warn_entities = (Array.isArray(z.wetter_warn_entities) ? z.wetter_warn_entities : String(z.wetter_warn_entities || "").split(",")).map((x) => String(x).trim()).filter(Boolean);
      z.alarme = (z.alarme || []).map((a) => ({
        id: a.id, name: String(a.name || "").trim(), entity_id: a.entity_id || "",
        zustand: String(a.zustand ?? "").trim() || "on", position: Number(a.position ?? 100),
        rollladen: [...(a.rollladen || [])], ueberstimmt_min: !!a.ueberstimmt_min, ueberstimmt_max: !!a.ueberstimmt_max,
        ueberstimmt_fenster: a.ueberstimmt_fenster !== false,
        ...(a.markise_bestaetigt === Number(a.position ?? 100) ? { markise_bestaetigt: a.markise_bestaetigt } : {}),
        ...(zahlOderNull(a.lamellen) !== null ? { lamellen: Number(a.lamellen) } : {}),
      }));
      zentralOderZahl(z, ["hitze_sensor_faktor", "hitze_startup_fenster_min", "hitze_startup_verzoegerung_min", "wetter_blitz_max_alter_min"]);
      z.wetter_stichwort = String(z.wetter_stichwort ?? "").trim();
      z.wetter_stichwoerter = Object.fromEntries(Object.entries(z.wetter_stichwoerter || {}).map(([k, v]) => [k, String(v ?? "").trim()]).filter(([, v]) => v));
      if (!Object.keys(z.wetter_stichwoerter).length) delete z.wetter_stichwoerter;
      if (!z.wetter_stichwort) delete z.wetter_stichwort;
      for (const [art, werte] of Object.entries(z.wetter_schwellen || {})) {
        zentralOderZahl(werte, Object.keys(werte));
        if (!Object.keys(werte).length) delete z.wetter_schwellen[art];
      }
      if (!Object.keys(z.wetter_schwellen || {}).length) delete z.wetter_schwellen;
      delete z.bewoelkung_entity; // nicht mehr gebraucht (Klarheit statt Bewölkungs-Regeln)
      delete z.bewoelkung_max_alter_min;
      const antwort = await this._ws("zentrale_speichern", { einstellungen: z });
      if (!antwort.ok) {
        this._fehler = antwort.fehler;
        this._zeichne();
        return;
      }
      this._ansicht = "liste";
      this._meldung = tr("Einstellungen gespeichert.");
      this._hvKey = null;
      this._hv = null;
      try {
        this._info = await this._ws("info");
      } catch (err) {
        /* die Anzeige darf nie am Speichern scheitern */
      }
    } catch (err) {
      this._fehler = [`${tr("Speichern fehlgeschlagen")}: ${fehlertext(err)}`];
    }
    this._zeichne();
  }

  /** Karte „Alarm-Eingänge“ in den Einstellungen für alle Rollläden. */
  /** Markisen fahren beim Alarm ein; eine andere Position muss für sie bestätigt werden. */
  _htmlAlarmMarkise(a, i) {
    const position = Number(a.position ?? 100);
    if (position === 0) return "";
    const namen = (this._liste || [])
      .filter((r) => r.daten?.behangtyp === "markise" && (!a.rollladen?.length || a.rollladen.includes(r.id)))
      .map((r) => r.daten.name || r.id);
    if (!namen.length) return "";
    const bestaetigt = a.markise_bestaetigt === position;
    const folge = bestaetigt
      ? esc(tr("{namen} fährt bei diesem Alarm auf {position} %. Ein wirkender Wetterschutz geht trotzdem vor.", { namen: namen.join(", "), position }))
      : `⚠ <b>${tr("Nicht bestätigt:")}</b> ${esc(tr("{namen} fährt bei diesem Alarm ein (0 %), nicht auf {position} %.", { namen: namen.join(", "), position }))}`;
    return `<div class="info-hinweis" data-behang-wahl>${folge}
      <label class="haken"><input type="checkbox" data-aktion="alarm-markise" data-i="${i}" ${bestaetigt ? "checked" : ""}><span><span class="label">${tr("Ja, die Markise soll bei diesem Alarm auf {position} % fahren", { position })}</span></span></label></div>`;
  }

  _htmlAlarme(z) {
    const rollaeden = (this._liste || []).map((x) => [x.id, x.daten?.name || x.id]);
    const zeilen = (z.alarme || []).map((a, i) => {
      const p = `alarme.${i}`;
      const wahl = rollaeden.length
        ? rollaeden.map(([id, name]) => `<label class="haken"><input type="checkbox" data-aktion="alarm-rollladen" data-i="${i}" data-wert="${esc(id)}" ${(a.rollladen || []).includes(id) ? "checked" : ""}><span><span class="label">${esc(name)}</span></span></label>`).join("")
        : `<span class="klein">${tr("Noch keine Rollläden angelegt.")}</span>`;
      return `<div class="zeile-karte">
        <div class="raster">
          ${this._feld(tr("Name"), `${p}.name`, a.name, { placeholder: tr("z. B. Rauchmelder, Sturm"), hinweis: tr("Erscheint im Protokoll und in der Diagnose.") })}
          ${this._entitaet(tr("Eingang (Entität)"), `${p}.entity_id`, a.entity_id, "dl-alle", { hinweis: tr("Zum Beispiel ein Binärsensor eines Rauchmelders oder Windwächters.") })}
          ${this._feld(tr("Alarm bei Zustand"), `${p}.zustand`, a.zustand, { placeholder: "on", hinweis: tr("Der Alarm gilt, solange die Entität diesen Zustand hat (Binärsensor: on). Nicht verfügbare Entitäten lösen keinen Alarm aus.") })}
          ${this._feld(tr("Position bei Auslösung"), `${p}.position`, a.position, { typ: "prozent", min: 0, max: 100, hinweis: tr("0 % = ganz zu, 100 % = ganz auf.") })}${this._lamellenFeld(tr("Lamellen (Jalousien)"), `${p}.lamellen`, a.lamellen, tr("0 % = geschlossen, 100 % = offen. Leer = wie bei der jeweiligen Jalousie eingestellt."))}</div>
        <div class="feld"><label>${tr("Betrifft diese Rollläden")}</label><div class="haken-gruppe">${wahl}</div>
          <div class="hinweis" data-behang-wahl>${tr("Keiner angehakt = alle. Sobald etwas angehakt ist, gilt der Alarm nur dafür.")} ${(this._liste || []).some((r) => r.daten?.behangtyp === "markise") ? tr("Markisen fahren bei jedem Alarm ein; eine andere Position gilt für sie nur, wenn du sie bestätigst.") : ""}</div>${this._htmlAlarmMarkise(a, i)}</div>
        ${this._haken(tr("Überstimmt die Fenster-Einstellung"), `${p}.ueberstimmt_fenster`, a.ueberstimmt_fenster !== false, tr("An: Ein offenes Fenster ändert den Alarm nicht – z. B. bei Einbruch bleibt alles zu, auch wenn ein Fenster geöffnet wird. Aus: Die Einstellung aus dem Reiter „Fenster“ gilt auch beim Alarm (feste Position oder Mindestposition bei offenem Fenster, z. B. damit nichts im offenen Fenster einklemmt)."))}
        ${this._haken(tr("Überstimmt „darf nicht unter … zufahren“ einer Grenze/Sperre"), `${p}.ueberstimmt_min`, a.ueberstimmt_min, tr("Aus: Die Untergrenze einer aktiven Grenze/Sperre gilt auch beim Alarm (z. B. Brett am Boden für die Luftauslässe der Klimaanlage)."))}
        ${this._haken(tr("Überstimmt „darf nicht über … auffahren“ einer Grenze/Sperre"), `${p}.ueberstimmt_max`, a.ueberstimmt_max, tr("Aus: Die Obergrenze einer aktiven Grenze/Sperre gilt auch beim Alarm."))}
        <p><button class="klein-knopf" data-aktion="alarm-hoch" data-i="${i}" ${i === 0 ? "disabled" : ""}>${tr("▲ höher")}</button>
           <button class="klein-knopf" data-aktion="alarm-runter" data-i="${i}" ${i === z.alarme.length - 1 ? "disabled" : ""}>${tr("▼ niedriger")}</button>
           <button class="gefahr klein-knopf" data-aktion="alarm-weg" data-i="${i}">${tr("Entfernen")}</button></p></div>`;
    }).join("");
    return this._karte(
      tr("Alarm-Eingänge"),
      tr("Ein Alarm fährt Rollläden auf eine feste Position und überstimmt alle Modi und die Handbedienung; Grenze/Sperre-Grenzen und Fenster-Einstellung überstimmt er nur, wenn du es beim Eingang so einstellst. Gelten mehrere Alarme gleichzeitig, bestimmt der oberste in der Liste die Position. Ist der Alarm vorbei, rechnet die Automatik neu."),
      `${zeilen || `<p class="hinweis">${tr("Noch kein Alarm-Eingang.")}</p>`}
       <button data-aktion="alarm-neu">${tr("+ Alarm-Eingang hinzufügen")}</button>`,
      { icon: "🚨" },
    );
  }

  _alarmAktion(aktion, daten) {
    const z = this._zentraleEntwurf;
    z.alarme = z.alarme || [];
    const i = Number(daten.i);
    if (aktion === "alarm-neu") {
      z.alarme.push({ id: eindeutigeId("alarm", z.alarme.map((a) => a.id)), name: "", entity_id: "", zustand: "on", position: 100, rollladen: [], ueberstimmt_min: false, ueberstimmt_max: false, ueberstimmt_fenster: true });
    } else if (aktion === "alarm-weg") z.alarme.splice(i, 1);
    else if (aktion === "alarm-hoch") this._tausche(z.alarme, i, i - 1);
    else if (aktion === "alarm-runter") this._tausche(z.alarme, i, i + 1);
    else if (aktion === "alarm-markise") {
      const position = Number(z.alarme[i].position ?? 100);
      z.alarme[i].markise_bestaetigt = z.alarme[i].markise_bestaetigt === position ? null : position;
    } else if (aktion === "alarm-rollladen") {
      const liste = z.alarme[i].rollladen || (z.alarme[i].rollladen = []);
      const k = liste.indexOf(daten.wert);
      if (k >= 0) liste.splice(k, 1);
      else liste.push(daten.wert);
    }
    this._zeichne();
  }

  /** Karte „Wetterschutz-Schwellen“ in den Einstellungen für alle Rollläden. */
  _htmlWetterSchwellen(z) {
    const einheit = { sturm: "km/h", regen: "mm/h", gewitter: "km" };
    const felder = { ausloesen: tr("Auslösen"), freigeben: tr("Freigeben"), ausloesen_nach_min: tr("Auslösen erst nach"), freigeben_nach_min: tr("Freigeben erst nach") };
    const bloecke = WETTER_ARTEN.map((art) => {
      const eingaben = Object.entries(felder)
        .filter(([k]) => !(art === "hagel" && (k === "ausloesen" || k === "freigeben")))
        .map(([k, label]) => {
          const paar = k === "ausloesen" || k === "freigeben";
          const titel = tr(paar ? SCHWELLEN_NAMEN[art][k === "ausloesen" ? 0 : 1] : label);
          const platz = paar ? this._wetterPlatz(art, k, z.wetter_schwellen?.[art], WETTER_VORGABEN[art]) : WETTER_VORGABEN[art][k];
          return this._feld(titel, `wetter_schwellen.${art}.${k}`, z.wetter_schwellen?.[art]?.[k], {
            typ: "zahl", min: 0, step: "any", einheit: k.endsWith("_min") ? tr("Min.") : einheit[art], placeholder: String(platz),
          });
        });
      if (art === "gewitter") eingaben.push(this._feld(tr("Blitz zählt höchstens"), "wetter_blitz_max_alter_min", z.wetter_blitz_max_alter_min, { typ: "zahl", min: 1, max: 1440, einheit: tr("Min."), placeholder: "30", hinweis: tr("Ein älterer Blitz zählt nicht mehr als Gewitter.") }));
      const icon = { hagel: "🧊", sturm: "💨", gewitter: "⚡", regen: "🌧️" }[art] || "";
      return `<div class="zeile-karte"><h4 class="zwischen">${icon} ${esc(tr(WETTER_NAMEN[art]))}</h4><div class="raster paar">${eingaben.join("")}</div></div>`;
    }).join("");
    return this._karte(tr("Wetterschutz-Schwellen"), tr("Ab wann Sturm, Gewitter und Regen gelten und wie lange gewartet wird (Hagel kennt nur die Wartezeiten) – für alle Rollläden. Leere Felder = Vorgabe (grau). Ein Rollladen kann im Modus „Wetterschutz“ eigene Werte eintragen; Position und „Auslöser einschalten“ legst du dort fest."), `<div class="schwellen-raster">${bloecke}</div>`, { icon: "🌪" });
  }

  /** Karte „Benachrichtigungen“: Dienste und Anlässe als Haken, Ruhezeit, Abstand, Probenachricht. */
  _htmlBenachrichtigung(z) {
    const gewaehlt = Array.isArray(z.benachrichtigung_dienste) ? z.benachrichtigung_dienste : [];
    const vorhanden = this._info?.notify_dienste || [];
    const dienste = [...vorhanden, ...gewaehlt.filter((d) => !vorhanden.includes(d))];
    const haken = (liste, wert, text, zusatz = "") =>
      `<label class="haken"><input type="checkbox" data-aktion="bn-liste" data-liste="${liste}" data-wert="${esc(wert)}" ${(z[liste] || []).includes(wert) ? "checked" : ""}><span><span class="label">${esc(text)}</span>${zusatz}</span></label>`;
    const dienstListe = dienste.length
      ? dienste.map((d) => haken("benachrichtigung_dienste", d, `notify.${d}`,
        vorhanden.includes(d) ? "" : `<span class="hinweis fehlt">⚠ ${tr("gibt es in Home Assistant gerade nicht")}</span>`)).join("")
      : `<p class="hinweis">${tr("Home Assistant hat keinen Benachrichtigungsdienst. Richte z. B. die Companion-App oder Pushover ein.")}</p>`;
    const anlaesse = (this._info?.benachrichtigung_anlaesse || [])
      .map((a) => haken("benachrichtigung_anlaesse", a.schluessel, tr(a.name), a.schluessel === "alarm" ? `<span class="hinweis">${tr("Kommt auch in der Ruhezeit sofort.")}</span>` : ""))
      .join("");
    const probe = this._bnTest;
    const test = probe ? `<span class="${probe.ok ? "gefunden" : "fehlt"}">${esc(probe.text)}</span>` : "";
    return this._karte(tr("Benachrichtigungen"), tr("Nachrichten aufs Handy über die Benachrichtigungsdienste von Home Assistant. Ohne gewählten Dienst wird nichts geschickt."),
      `<h4 class="zwischen">📨 ${tr("An wen")}</h4>
      <div class="stapel bn-liste">${dienstListe}</div>
      <p><button class="klein-knopf" data-aktion="bn-test" ${gewaehlt.length ? "" : "disabled"}>${tr("Probenachricht schicken")}</button> ${gewaehlt.length ? test : `<span class="klein">${tr("erst einen Dienst wählen")}</span>`}</p>
      <fieldset class="abhaengig${gewaehlt.length ? "" : " ausgegraut"}" ${gewaehlt.length ? "" : "disabled"}>
      ${anlaesse ? `<h4 class="zwischen">📋 ${tr("Wann")}</h4>
      <div class="stapel bn-liste">${anlaesse}</div>` : ""}
      <h4 class="zwischen">🌙 ${tr("Ruhezeit und Häufigkeit")}</h4>
      <div class="raster paar oben">
        ${this._feld(tr("Ruhezeit von"), "benachrichtigung_ruhe_von", z.benachrichtigung_ruhe_von, { typ: "zeit", leerNull: true, hinweis: tr("In der Ruhezeit wird gesammelt und an ihrem Ende als eine Nachricht geschickt. Beide Felder leer = keine Ruhezeit.") })}
        ${this._feld(tr("Ruhezeit bis"), "benachrichtigung_ruhe_bis", z.benachrichtigung_ruhe_bis, { typ: "zeit", leerNull: true })}
        ${this._feld(tr("Dieselbe Meldung höchstens alle"), "benachrichtigung_abstand_min", z.benachrichtigung_abstand_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), hinweis: tr("Gleiche Meldungen desselben Rollladens kommen nicht öfter. Meldungen mehrerer Rollläden zur selben Zeit kommen als eine Nachricht.") })}
        ${this._feld(tr("Ausfall melden nach"), "benachrichtigung_ausfall_min", z.benachrichtigung_ausfall_min, { typ: "zahl", min: 1, max: 1440, einheit: tr("Min."), hinweis: tr("So lange muss eine eingetragene Entität fehlen oder nicht verfügbar sein. Gemeldet wird einmal je Ausfall.") })}
      </div></fieldset>`, { icon: "🔔" });
  }

  _bnListe(el) {
    const z = this._zentraleEntwurf;
    const liste = el.getAttribute("data-liste");
    const wert = el.getAttribute("data-wert");
    const neu = (z[liste] || []).filter((x) => x !== wert);
    if (el.checked) neu.push(wert);
    z[liste] = neu;
    if (liste === "benachrichtigung_dienste") this._zeichne(); // Test-Knopf an/aus
  }

  async _bnTesten() {
    this._bnTest = { ok: true, text: tr("wird geschickt …") };
    this._zeichne();
    try {
      const antwort = await this._ws("benachrichtigung_test", { dienste: this._zentraleEntwurf.benachrichtigung_dienste });
      this._bnTest = antwort.ok ? { ok: true, text: tr("✓ Geschickt – kommt sie auf dem Handy an?") } : { ok: false, text: `⚠ ${(antwort.fehler || []).join("; ")}` };
    } catch (err) {
      this._bnTest = { ok: false, text: `⚠ ${fehlertext(err)}` };
    }
    this._zeichne();
  }

  _htmlZentrale(fehler) {
    const z = this._zentraleEntwurf;
    const laender = [["", tr("– nicht festgelegt –")], ...(this._info?.bundeslaender || []).map((b) => [b.code, b.name])];
    return `${this._datalisten()}
      <div class="editor-kopf"><div class="ek-titel"><button class="zurueck" data-aktion="abbrechen" title="${tr("Zurück")}">←</button>
        <div><div class="klein">Shuttermind</div><h2>${tr("Einstellungen für alle Rollläden")}</h2></div></div>
        <div class="ek-knoepfe"><button data-aktion="abbrechen">${tr("Abbrechen")}</button><button class="primaer" data-aktion="zentrale-speichern">${tr("Speichern")}</button></div></div>
      ${fehler}
      <div>${this._zReiter([
        ["allgemein", tr("⚙️ Allgemein"), `${this._karte(tr("Standort und Feiertage"), tr("Für Wochenenden/Feiertage im Zeit-Modus und für benannte Feiertage im Sonderzeitraum."),
      `<div class="raster">
        ${this._auswahl(tr("Land"), "land", String(z.land || "").toUpperCase(), landOptionen(z.land, this._info?.land_vorgabe), { hinweis: tr("Bestimmt die gesetzlichen Feiertage. Ein anderes Land steht nicht in der Liste? Dann wähle das nächstgelegene; die Feiertage lassen sich im Sonderzeitraum auch als Datum angeben.") })}
        ${this._auswahl(tr("Bundesland"), "bundesland", z.bundesland || "", laender, { hinweis: tr("Bestimmt regionale Feiertage (z. B. Fronleichnam).") })}</div>`, { icon: "📍" })}${this._karte(tr("Jahreszeit"), tr("So wird zwischen Sommer- und Winter-Plan unterschieden, wenn „Automatisch“ gewählt ist. Die Außentemperatur dafür steht im Reiter „Wetter“, Karte „Wetterstation“."),
      `<div class="raster">
        ${this._feld(tr("Sommer ab Tageslänge"), "jahreszeit.sommer_ab_h", z.jahreszeit.sommer_ab_h, { typ: "zahl", min: 0, max: 24, einheit: tr("Std."), hinweis: tr("Ab dieser Tageslänge (Sonnenaufgang bis ‑untergang) ist Sommer.") })}
        ${this._feld(tr("Winter bis Tageslänge"), "jahreszeit.winter_bis_h", z.jahreszeit.winter_bis_h, { typ: "zahl", min: 0, max: 24, einheit: tr("Std."), hinweis: tr("Bis zu dieser Tageslänge ist Winter.") })}
        ${this._feld(tr("Temperatur-Schwelle"), "jahreszeit.temperatur_schwelle", z.jahreszeit.temperatur_schwelle, { typ: "zahl", min: -30, max: 50, einheit: "°C", hinweis: tr("Liegt die Tageslänge zwischen den beiden Werten, entscheidet die 7-Tage-Durchschnittstemperatur: ab dieser Schwelle ist Sommer.") })}</div>`, { icon: "🌡" })}${this._htmlAnsicht(z)}`],
        ["wetter", tr("🌤️ Wetter"), `${this._karte(tr("Wetterstation"), tr("Alle Wettersensoren an einer Stelle. Einmal hier festgelegt gelten sie für alle Rollläden; einzelne Rollläden können im jeweiligen Modus eigene Sensoren eintragen. Nur eintragen, was du nutzt."),
      `<h4 class="zwischen">${tr("Temperatur und Helligkeit")}</h4>
      <div class="raster thema">
        ${this._entitaet(tr("Außentemperatur"), "aussentemperatur_entity", z.aussentemperatur_entity, "dl-sensor", { leerNull: true, hinweis: tr("Für Hitzeschutz, Jahreszeit (Durchschnitt der letzten 7 Tage) und Frost bei den Fahrbefehlen.") })}
        ${this._entitaet(tr("Lux-Sensor"), "lux_entity", z.lux_entity, "dl-sensor", { leerNull: true, hinweis: tr("Helligkeit in Lux, für den Hitzeschutz und Zeitpunkte „Nach der Helligkeit“.") })}
        ${this._nurExperte(this._feld(tr("Sensor-Faktor (Lux)"), "hitze_sensor_faktor", z.hitze_sensor_faktor, { typ: "zahl", min: 10, max: 1000, einheit: "%", placeholder: "100", hinweis: tr("Gleicht den Lux-Sensor an das Modell des Hitzeschutzes an. Misst er an einem klaren Tag nur 70 % des erwarteten Werts, trage 70 ein. Leer = 100.") }), abweichend(z.hitze_sensor_faktor, 100))}
        ${this._nurExperte(this._feld(tr("Helligkeit muss anhalten"), "helligkeit_halten_min", z.helligkeit_halten_min, { typ: "zahl", min: 0, max: 60, einheit: tr("Min."), hinweis: tr("Für Zeitpunkte „Nach der Helligkeit“: So lange muss es durchgehend heller bzw. dunkler sein, damit Wolken und Scheinwerfer nichts auslösen.") }), abweichend(z.helligkeit_halten_min, 5))}
      </div>
      <h4 class="zwischen">${tr("Hagel")}</h4>
      <div class="raster thema">
        ${this._entitaet(tr("Hagelsensor"), "wetter_hagel_entity", z.wetter_hagel_entity, "dl-alle", { leerNull: true, hinweis: tr("Optional: an = Hagel. Hagelwarnungen erkennt Shuttermind zusätzlich über die Warnsensoren unten.") })}
      </div>
      <h4 class="zwischen">${tr("Sturm und Regen")}</h4>
      <div class="raster thema">
        ${this._entitaet(tr("Windböen"), "wetter_boeen_entity", z.wetter_boeen_entity, "dl-sensor", { leerNull: true, hinweis: tr("In km/h, für den Wetterschutz (Sturm).") })}
        ${this._entitaet(tr("Niederschlagsrate"), "wetter_regen_entity", z.wetter_regen_entity, "dl-sensor", { leerNull: true, hinweis: tr("Regen jetzt in mm/h (nicht die Tagesmenge), für den Wetterschutz (Regen).") })}
      </div>
      <h4 class="zwischen">${tr("Gewitter")}</h4>
      <div class="raster thema">
        ${this._entitaet(tr("Blitzentfernung"), "wetter_blitz_entity", z.wetter_blitz_entity, "dl-sensor", { leerNull: true, hinweis: tr("In km, für den Wetterschutz (Gewitter).") })}
        ${this._entitaet(tr("Zeit des letzten Blitzes"), "wetter_blitz_zeit_entity", z.wetter_blitz_zeit_entity, "dl-sensor", { leerNull: true, hinweis: tr("Damit alte Blitze nicht als Gewitter zählen.") })}
      </div>
      <h4 class="zwischen">${tr("Wetterwarnungen")}</h4>
      ${this._warnListe("wetter_warn_entities", z, tr("Noch kein Warnsensor. Z. B. die NINA-Warnungen (binary_sensor.warning_…); Shuttermind liest die zugehörige Überschrift selbst."))}
      ${this._nurExperte(`<h4 class="zwischen">${tr("Stichwörter je Warnart")}</h4>
      <p class="hinweis">${tr("Mit mindestens einem Warnsensor legt Shuttermind am Gerät „Shuttermind“ je Art einen Sensor an („Warnung Sturm“, „Warnung Frost“ …), nutzbar als Bedingung einer Grenze/Sperre und in Automationen. Sturm, Gewitter und Starkregen gelten auch für den Haken „Auch bei einer Wetterwarnung“ im Wetterschutz. Hagel zählt beim Wetterschutz-Auslöser „Hagel“ immer. Mehrere Stichwörter mit Komma trennen, leer = Vorgabe (grau).")}</p>
      <div class="raster">
        ${this._feld(tr("Hagel"), "wetter_stichwort", z.wetter_stichwort, { placeholder: tr("Hagel") })}
        ${WARN_ARTEN.map(([art, name, vorgabe]) => this._feld(tr(name), `wetter_stichwoerter.${art}`, z.wetter_stichwoerter?.[art], { placeholder: vorgabe })).join("")}
      </div>`, !!String(z.wetter_stichwort || "").trim() || Object.values(z.wetter_stichwoerter || {}).some((v) => String(v || "").trim()))}`, { icon: "🌤" })}${this._htmlWetterSchwellen(z)}${this._nurExperte(this._karte(tr("Hitzeschutz nach einem Neustart"), tr("Direkt nach dem Start soll der Hitzeschutz nicht die volle Verzögerung abwarten. Leere Felder = Vorgabe."),
      `<div class="raster">
        ${this._feld(tr("Startphase dauert"), "hitze_startup_fenster_min", z.hitze_startup_fenster_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: "10", hinweis: tr("0 = keine Sonderbehandlung.") })}
        ${this._feld(tr("Verzögerung in der Startphase"), "hitze_startup_verzoegerung_min", z.hitze_startup_verzoegerung_min, { typ: "zahl", min: 0, max: 1440, einheit: tr("Min."), placeholder: "0", hinweis: tr("Gilt für Zufahren und Entspannen. 0 = sofort.") })}</div>`, { icon: "🔄" }), abweichend(z.hitze_startup_fenster_min, 10) || abweichend(z.hitze_startup_verzoegerung_min, 0))}`],
        ["fahrbefehle", tr("📡 Fahrbefehle"), `${this._karte(tr("Fahrbefehle"), tr("Gilt für alle Rollläden gemeinsam."),
      `<div class="raster thema">
        ${this._feld(tr("Abstand zwischen Rollläden"), "mindestabstand_global_s", z.mindestabstand_global_s, { typ: "zahl", min: 0, max: 10, einheit: tr("Sek."), hinweis: tr("Über alle Rollläden hinweg. Schützt Funkempfänger, die gleichzeitige Befehle verschlucken. Nichts geht verloren.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Position prüfen nach"), "verifikation_s", z.verifikation_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), hinweis: tr("Nach einer Fahrt wird geprüft, ob die Position erreicht wurde. 0 = nicht prüfen.") })}
        ${this._nurExperte(this._feld(tr("Stopp-Probe: Schritt"), "stopp_probe_prozent", z.stopp_probe_prozent, { typ: "zahl", min: 0, max: 20, einheit: "%", hinweis: tr("Bleibt ein Rollladen mit Bedienung am Antrieb vor seinem Ziel stehen, fährt Shuttermind so viel weiter, um Handstopp und Hindernis zu unterscheiden: Folgt er, war er nur angehalten, und Shuttermind fährt zurück und wertet es als Handbedienung. Kommt er nicht weiter, ist es ein Hindernis. 0 = aus. Die Probe fährt auch bei Frost; erst wenn sie nicht weiterkommt, gilt der Frostfall.") }), z.stopp_probe_prozent !== 5)}
        ${this._feld(tr("Wiederholungen"), "verifikation_versuche", z.verifikation_versuche, { typ: "zahl", min: 0, max: 5, hinweis: tr("So oft wird der Befehl wiederholt, wenn die Position verfehlt wurde – auch wenn sich der Rollladen ein Stück bewegt hat. Danach wird nicht weiter versucht, es kommt das Ereignis „shuttermind_cover_failed“.") })}
      </div><div class="raster thema">
        ${this._feld(tr("Frost bis"), "frost_grenze", z.frost_grenze, { typ: "zahl", min: -30, max: 20, einheit: "°C", hinweis: tr("Bei dieser Außentemperatur (Karte „Wetterstation“) oder darunter kann ein Rollladen festfrieren. Erreicht er sein Ziel nicht, fährt Shuttermind nicht gleich nach, sondern meldet „vermutlich festgefroren“ (Benachrichtigung „Fahrt fehlgeschlagen“) und versucht es erst nach den Pausen wieder. Ohne Außentemperatur gilt nie Frost.") })}
        ${this._nurExperte(this._feld(tr("Frost: erste Pause"), "frost_pause_min", z.frost_pause_min, { typ: "zahl", min: 1, max: 1440, einheit: tr("Min."), hinweis: tr("So lange wird nach dem Fehlschlag gewartet. Bei jedem weiteren Fehlschlag verdoppelt sich die Pause (30, 60, 120, 240 Minuten …).") }), abweichend(z.frost_pause_min, 30))}
        ${this._nurExperte(this._feld(tr("Frost: schnelle Wiederholungen"), "frost_schnell", z.frost_schnell, { typ: "zahl", min: 0, max: 5, hinweis: tr("Wiederholungen gleich nach der Prüfzeit, bevor die Pausen beginnen. Standard 0: gegen einen festgefrorenen Rollladen nicht anfahren (schont Motor und Behang).") }), abweichend(z.frost_schnell, 0))}
        ${this._nurExperte(this._feld(tr("Frost: verzögerte Versuche"), "frost_versuche", z.frost_versuche, { typ: "zahl", min: 0, max: 10, hinweis: tr("Wie oft nach den Pausen noch versucht wird (zum Antauen). 0 = gleich aufgeben.") }), abweichend(z.frost_versuche, 4))}</div>${this._nurExperte(`<h4 class="zwischen">${tr("Erkennung der Handbedienung")}</h4><p class="hinweis">${tr("Nur für Rollläden, die auch am Antrieb selbst bedient werden.")}</p><div class="raster thema">
        ${this._feld(tr("Nachmeldungen nach Fahrtende"), "nachlauf_meldung_s", z.nachlauf_meldung_s, { typ: "zahl", min: 0, max: 120, einheit: tr("Sek."), hinweis: tr("So lange nach dem Ende einer Fahrt zählen weitere Positionsmeldungen nicht als Handbedienung.") })}
        ${this._feld(tr("Späte Positionsmeldungen bis"), "spaete_meldung_min", z.spaete_meldung_min, { typ: "zahl", min: 0, max: 120, einheit: tr("Min."), hinweis: tr("Meldet der Antrieb noch „fährt“ und korrigiert nur die Position, gehört das bis zu dieser Zeit nach dem Befehl zur eigenen Fahrt.") })}</div>
      <h4 class="zwischen">${tr("Positionssprünge ohne Befehl")}</h4><p class="hinweis">${tr("Manche Antriebe melden kurz eine falsche Position und springen zurück (z. B. Velux an der KLF200). Shuttermind zählt solche Sprünge und empfiehlt dann „Nur über Home Assistant“ bei „Wie wird dieser Rollladen bedient?“.")}</p><div class="raster thema">
        ${this._feld(tr("Sprung ab"), "sprung_schwelle_prozent", z.sprung_schwelle_prozent, { typ: "zahl", min: 5, max: 100, einheit: "%", hinweis: tr("So weit muss die gemeldete Position ohne Befehl springen.") })}
        ${this._feld(tr("Zurück binnen"), "sprung_rueckkehr_s", z.sprung_rueckkehr_s, { typ: "zahl", min: 5, max: 600, einheit: tr("Sek."), hinweis: tr("Kommt die alte Position in dieser Zeit wieder, war es ein Sprung; sonst eine echte Fahrt.") })}
        ${this._feld(tr("Hinweis ab"), "sprung_hinweis_anzahl", z.sprung_hinweis_anzahl, { typ: "zahl", min: 0, max: 100, einheit: tr("Sprüngen"), hinweis: tr("So viele Sprünge im Zeitraum lösen den Plausibilitätshinweis aus. 0 = kein Hinweis.") })}
        ${this._feld(tr("Zeitraum"), "sprung_hinweis_tage", z.sprung_hinweis_tage, { typ: "zahl", min: 1, max: 30, einheit: tr("Tage") })}</div>
      <h4 class="zwischen">${tr("Messfahrt")}</h4><div class="raster thema">
        ${this._feld(tr("Beobachten"), "antriebstest_beobachten_s", z.antriebstest_beobachten_s, { typ: "zahl", min: 30, max: 900, einheit: tr("Sek."), hinweis: tr("So lange beobachtet die Messfahrt den stehenden Rollladen auf Meldungen ohne Befehl.") })}
        ${this._feld(tr("Anderes Cover beobachten"), "antriebstest_fremd_s", z.antriebstest_fremd_s, { typ: "zahl", min: 30, max: 600, einheit: tr("Sek."), hinweis: tr("So lange je Fahrt des anderen Covers (hin und zurück).") })}</div>`, ['nachlauf_meldung_s', 'spaete_meldung_min', ...Object.keys(ZENTRALE_SPRUNG_VORGABEN)].some((k) => abweichend(z[k], { nachlauf_meldung_s: 10, spaete_meldung_min: 30, ...ZENTRALE_SPRUNG_VORGABEN }[k])))}`, { icon: "📡" })}`],
        ["meldungen", tr("🔔 Alarme & Meldungen"), `${this._htmlAlarme(z)}${this._htmlBenachrichtigung(z)}`],
        ["protokoll", tr("📜 Protokoll"), `${this._pb && this._zTab === "protokoll" ? this._htmlProtokollbuch() : ""}${this._karte(tr("Aufbewahrung"), tr("Alles, was die Rollläden tun und erkennen, steht im Protokoll oben, eine Datei je Tag im Ordner shuttermind_protokoll der Home-Assistant-Konfiguration."),
      `<div class="raster">
        ${this._feld(tr("Protokoll aufbewahren"), "protokoll_tage", z.protokoll_tage, { typ: "zahl", min: 1, max: 365, einheit: tr("Tage"), hinweis: tr("Ältere Tage werden gelöscht. Vorgabe: 30.") })}</div>`, { icon: "📜" })}`],
        ["diagnose", tr("🩺 Diagnose"), `${this._htmlDiagnoseGesamt(z)}`],
        ["sichern", tr("💾 Sichern"), `${this._htmlSicherung()}`],
      ])}
      </div>`;
  }

  /** Karte „Ansicht“: Expertenmodus und (nur in Beta-Versionen, nur mit Expertenmodus) experimentelle Funktionen. */
  _htmlAnsicht(z) {
    const beta = !!this._info?.ansicht?.beta;
    const experimentell = beta && z.expertenmodus
      ? this._haken(tr("Experimentelle Funktionen"), "experimentell", z.experimentell, tr("Zeigt Funktionen, die noch erprobt werden (zurzeit: Markise und Jalousie). Gibt es nur in Beta-Versionen; in einer stabilen Version sind sie aus."))
      : "";
    const karten = this._feld(tr("Zahnrad-Einstellungen schließen nach"), "karten_zuklappen_s", z.karten_zuklappen_s, { typ: "zahl", min: 0, max: 3600, einheit: tr("Sek."), placeholder: "60",
      hinweis: tr("So lange bleiben die Einstellungen hinter dem Zahnrad ⚙ in den Dashboard-Karten nach der letzten Bedienung offen. Leer = 60 Sek., 0 = offen lassen.") });
    return this._karte(tr("Darstellung"), tr("Wie viel das Panel zeigt und wie sich die Dashboard-Karten verhalten. Gilt für alle Benutzer und Geräte."),
      `<h4 class="zwischen">🎓 Panel</h4>${this._haken(tr("Expertenmodus"), "expertenmodus", z.expertenmodus, tr("Zeigt alle Feineinstellungen (z. B. Pausen zwischen Fahrten, Frost-Wiederholungen, Erkennung der Handbedienung, Symbole, „Modus festhalten“). Aus: nur das, was man zum Einrichten braucht; ausgeblendete Werte gelten weiter und erscheinen markiert, wenn sie vom Standard abweichen."))}${experimentell}
      <h4 class="zwischen">📱 ${tr("Dashboard-Karten")}</h4><div class="raster">${karten}</div>`,
      { icon: "👁️" });
  }

  /** Reiter der Einstellungen: alle Inhalte stehen im Dokument, sichtbar ist nur der gewählte. */
  _zReiter(reiter) {
    const aktiv = reiter.some(([k]) => k === this._zTab) ? this._zTab : reiter[0][0];
    const nav = reiter.map(([k, t]) => `<button class="tab ${aktiv === k ? "aktiv" : ""}" data-aktion="z-tab" data-tab="${k}" title="${esc(t)}">${reiterInhalt(t)}</button>`).join("");
    const panels = reiter.map(([k, , html]) => `<div class="tab-inhalt stapel" data-z-panel="${k}" ${aktiv === k ? "" : "hidden"}>${html}</div>`).join("");
    return `<nav class="tabs tabs-symbole">${nav}</nav>${panels}`;
  }

  // ----- Sichern und Wiederherstellen ---------------------------------------------------------------------------

  _htmlSicherung() {
    const w = this._wh;
    const p = w?.plan;
    let ablauf = "";
    if (w?.meldung) ablauf += `<div class="meldung ${w.meldungArt || "ok"}">${esc(w.meldung)}</div>`;
    if (w?.datei && p) ablauf += this._htmlWiederherstellen(w, p);
    return this._karte(
      tr("Sichern und Wiederherstellen"),
      tr("Die Sicherung enthält die Einstellungen für alle Rollläden und alle Rollläden mit ihren Modi. Nicht enthalten ist der laufende Zustand (Pausen, Schlummermodus, Protokolle). Nicht gespeicherte Änderungen auf dieser Seite sind nicht dabei."),
      `<p><button class="primaer" data-aktion="sicherung-laden">${tr("Sicherung herunterladen")}</button></p>
       <label class="feld"><span class="label">${tr("Aus einer Sicherung wiederherstellen")}</span><input type="file" accept=".json,application/json" data-wh="datei" ${w?.laeuft ? "disabled" : ""}>
         <span class="hinweis">${tr("Nach der Auswahl siehst du zuerst eine Vorschau, geändert wird noch nichts.")}</span></label>
       ${ablauf}
       ${this._whStand ? `<p><button class="klein-knopf" data-aktion="wh-rueckgaengig">${tr("Letztes Wiederherstellen rückgängig")}</button> <span class="klein">${esc(tr("vom {datum}. Neu angelegte Rollläden bleiben bestehen.", { datum: new Date(this._whStand).toLocaleString(ORTSFORMAT) }))}</span></p>` : ""}`,
      { icon: "💾" },
    );
  }

  _htmlWiederherstellen(w, p) {
    const liste = (titel, eintraege) => `<div class="meldung fehler"><b>${titel}</b><ul>${eintraege.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>`;
    if (p.lesbar === false) return liste(tr("Die Datei kann nicht verwendet werden"), p.fehler);
    const AKTION = { neu: tr("wird neu angelegt"), ueberschrieben: tr("wird überschrieben"), unveraendert: tr("unverändert") };
    const stand = Object.fromEntries(p.rollladen.map((r) => [r.id, r.aktion]));
    const zeile = (schluessel, name, an, aktion) => `<label class="haken"><input type="checkbox" data-wh="${esc(schluessel)}" ${an ? "checked" : ""} ${w.laeuft ? "disabled" : ""}><span><b>${esc(name)}</b><span class="hinweis">${an ? esc(AKTION[aktion] || "") : tr("nicht ausgewählt")}</span></span></label>`;
    const auswahl = zeile(tr("zentral"), tr("Einstellungen für alle Rollläden"), w.auswahl.zentral, p.zentral)
      + p.alle_rollladen.map((r) => zeile(`r:${r.id}`, r.name, w.auswahl.rollladen.includes(r.id), stand[r.id])).join("");
    const zuordnen = p.entitaeten.length
      ? `<h4 class="zwischen">${tr("Entitäten zuordnen")}</h4>
         <p class="hinweis">${p.anderes_system ? tr("Die Sicherung stammt von einem anderen System. Prüfe jede Zuordnung: Gleicher Name heißt nicht gleiches Gerät.") : tr("Diese Entitäten gibt es hier nicht (mehr). Du kannst sie ersetzen oder so lassen.")}</p>
         <div class="raster">${p.entitaeten.map((e) => this._htmlZuordnung(w, p, e)).join("")}</div>`
      : "";
    return `<p class="klein">${esc(tr("Sicherung vom {datum}, Version {version}", { datum: p.erstellt ? new Date(p.erstellt).toLocaleString(ORTSFORMAT) : tr("unbekannt"), version: p.version }))}${p.anderes_system ? `, ${tr("von einem anderen System")}` : ""}.</p>
      <h4 class="zwischen">${tr("Was soll wiederhergestellt werden?")}</h4>${auswahl}
      <p class="hinweis">${tr("Rollläden, die nicht in der Sicherung stehen, bleiben unangetastet.")} ${p.anderes_system ? tr("Alle wiederhergestellten Rollläden starten im Probebetrieb.") : tr("Vorhandene Rollläden behalten ihren Probebetrieb-Schalter, neu angelegte starten im Probebetrieb.")}</p>
      ${zuordnen}
      ${p.offen?.length ? `<div class="meldung warn">${p.offen.length === 1 ? tr("Noch eine Entität zuordnen oder weglassen.") : tr("Noch {n} Entitäten zuordnen oder weglassen.", { n: p.offen.length })}</div>` : ""}
      ${(p.hinweise || []).map((h) => `<div class="meldung warn">${esc(h)}</div>`).join("")}
      ${p.fehler?.length ? liste(tr("So kann nicht wiederhergestellt werden"), p.fehler) : ""}
      <p><button class="primaer" data-aktion="wh-ausfuehren" ${p.ok && !w.laeuft ? "" : "disabled"}>${tr("Wiederherstellen")}</button> <button class="klein-knopf" data-aktion="wh-abbrechen">${tr("Abbrechen")}</button></p>`;
  }

  _htmlZuordnung(w, p, e) {
    const alt = e.entity_id;
    const gesetztWert = Object.prototype.hasOwnProperty.call(w.zuordnung, alt) ? w.zuordnung[alt] ?? "-" : "";
    const ids = Object.keys(this._hass?.states || {}).filter((id) => e.domains.includes(id.split(".")[0])).sort();
    if (gesetztWert && gesetztWert !== "-" && !ids.includes(gesetztWert)) ids.unshift(gesetztWert);
    const leer = p.anderes_system ? tr("– bitte wählen –") : tr("– so lassen –");
    const option = (wert, text) => `<option value="${esc(wert)}" ${wert === gesetztWert ? "selected" : ""}>${esc(text)}</option>`;
    return `<label class="feld"><span class="label">${esc(alt)}</span>
      <select data-wh="e:${esc(alt)}" ${w.laeuft ? "disabled" : ""}>${option("", leer)}${option("-", tr("weglassen"))}${ids.map((id) => option(id, this._anzeigeName(id) && this._anzeigeName(id) !== id ? `${this._anzeigeName(id)} (${id})` : id)).join("")}</select>
      <span class="hinweis">${e.verwendung.map(esc).join("<br>")}</span></label>`;
  }

  async _sicherungLaden() {
    try {
      const { datei } = await this._ws("sicherung");
      const url = URL.createObjectURL(new Blob([JSON.stringify(datei, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `shuttermind-sicherung_${String(datei.erstellt).slice(0, 16).replace(/[:T]/g, "-")}_v${datei.version}.json`;
      this._root.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      this._wh = { meldung: `${tr("Sichern fehlgeschlagen")}: ${fehlertext(err)}`, meldungArt: "fehler" };
      this._zeichne();
    }
  }

  async _whDatei(file) {
    if (!file) return;
    let datei;
    try {
      datei = JSON.parse(await file.text());
      if (!datei || typeof datei !== "object" || Array.isArray(datei)) throw new Error("kein Objekt");
    } catch (err) {
      this._wh = { meldung: tr("Die Datei ist keine lesbare Sicherung."), meldungArt: "fehler" };
      this._zeichne();
      return;
    }
    this._wh = { datei, auswahl: null, zuordnung: {} };
    await this._whPruefen();
  }

  async _whPruefen(ausfuehren = false) {
    const w = this._wh;
    if (!w?.datei) return;
    const nummer = (w.nummer = (w.nummer || 0) + 1);
    const felder = { datei: w.datei, zuordnung: w.zuordnung, ausfuehren };
    if (w.auswahl) felder.auswahl = w.auswahl;
    try {
      const plan = await this._ws("wiederherstellen", felder);
      if (this._wh !== w || w.nummer !== nummer) return;
      if (plan.ausgefuehrt) {
        this._wh = { meldung: plan.geaendert === false ? tr("Es gab nichts zu ändern, alles ist schon so wie in der Sicherung.") : tr("Wiederhergestellt.") };
        await this._whNeuLaden();
        return;
      }
      w.plan = plan;
      if (!w.auswahl && plan.lesbar !== false) {
        w.auswahl = { zentral: true, rollladen: plan.alle_rollladen.map((r) => r.id) };
      }
      // auf einem anderen System gleichnamige Entitäten vorauswählen (einmal)
      if (plan.anderes_system) {
        w.vorbelegt = w.vorbelegt || new Set();
        const gleiche = plan.entitaeten.filter((e) => !e.fehlt && !w.vorbelegt.has(e.entity_id) && !(e.entity_id in w.zuordnung));
        for (const e of plan.entitaeten) w.vorbelegt.add(e.entity_id);
        if (gleiche.length) {
          for (const e of gleiche) w.zuordnung[e.entity_id] = e.entity_id;
          await this._whPruefen();
          return;
        }
      }
    } catch (err) {
      if (this._wh !== w) return;
      this._wh = { meldung: `${tr("Wiederherstellen fehlgeschlagen")}: ${fehlertext(err)}`, meldungArt: "fehler" };
    }
    if (this._wh) this._wh.laeuft = false;
    this._zeichne();
  }

  _whGeaendert(el) {
    const feld = el.getAttribute("data-wh");
    if (this._wh?.laeuft) return; // während des Schreibens nichts mehr ändern
    if (feld === "datei") { this._whDatei(el.files?.[0]); return; }
    const w = this._wh;
    if (!w?.auswahl || w.laeuft) return;
    if (feld === "zentral") w.auswahl.zentral = el.checked;
    else if (feld.startsWith("r:")) {
      const id = feld.slice(2);
      w.auswahl.rollladen = w.auswahl.rollladen.filter((x) => x !== id).concat(el.checked ? [id] : []);
    } else if (feld.startsWith("e:")) {
      const alt = feld.slice(2);
      if (el.value === "") delete w.zuordnung[alt];
      else w.zuordnung[alt] = el.value === "-" ? null : el.value;
    }
    if (w.plan) w.plan.ok = false; // erst nach der neuen Vorschau wieder ausführbar
    this._whPruefen();
  }

  _whAusfuehren() {
    if (!this._wh?.plan?.ok || this._wh.laeuft) return;
    if (!this._bestaetige(tr("Jetzt wiederherstellen? Die ausgewählten Einstellungen werden überschrieben, nicht gespeicherte Änderungen auf dieser Seite gehen verloren."))) return;
    this._wh.laeuft = true;
    this._zeichne();
    this._whPruefen(true);
  }

  async _whRueckgaengig() {
    if (!this._bestaetige(tr("Den Stand vor dem letzten Wiederherstellen zurückholen? Spätere Änderungen an diesen Einstellungen gehen verloren."))) return;
    this._wh = { laeuft: true, meldung: tr("Der vorherige Stand wird zurückgeholt …"), meldungArt: "warn" };
    this._zeichne();
    try {
      const { ok } = await this._ws("wiederherstellen_rueckgaengig");
      this._wh = ok ? { meldung: tr("Der vorherige Stand ist zurück.") } : { meldung: tr("Es gibt nichts rückgängig zu machen."), meldungArt: "warn" };
      await this._whNeuLaden();
    } catch (err) {
      this._wh = { meldung: `${tr("Rückgängig fehlgeschlagen")}: ${fehlertext(err)}`, meldungArt: "fehler" };
      this._zeichne();
    }
  }

  async _whStandLaden() {
    try {
      this._whStand = (await this._ws("sicherung_stand")).rueckgaengig;
    } catch (err) {
      this._whStand = null;
    }
  }

  /** Nach dem Schreiben alles frisch holen (die Integration lädt gerade neu). */
  async _whNeuLaden() {
    this._hvKey = null;
    this._hv = null;
    try {
      this._info = await this._ws("info");
      this._liste = (await this._ws("liste")).rollladen;
    } catch (err) {
      /* die Anzeige holt es beim nächsten Öffnen nach */
    }
    await this._zentraleOeffnen();
  }

  // --- Ereignisse verdrahten ---------------------------------------------------------------------------------------------------------------------

  /**
   * Auf Touch-Geräten zeigt der Browser die Auswahl eines Felds mit Vorschlägen als Leiste über der Tastatur.
   * Hier steht sie stattdessen als Liste direkt unter dem Feld (gefiltert nach dem, was getippt wird).
   */
  _vorschlaege() {
    if (!window.matchMedia?.("(pointer: coarse)")?.matches) return;
    const wurzel = this._root;
    wurzel.querySelectorAll("input[list]").forEach((eingabe) => {
      const id = eingabe.getAttribute("list");
      const optionen = [...wurzel.querySelectorAll(`datalist[id="${id}"] option`)].map((o) => ({ wert: o.value, name: o.getAttribute("label") || "" }));
      eingabe.removeAttribute("list");
      let box = null;
      const zu = () => { box?.remove(); box = null; };
      const zeige = () => {
        zu();
        const q = eingabe.value.trim().toLowerCase();
        const treffer = optionen.filter((t) => !q || t.wert.toLowerCase().includes(q) || t.name.toLowerCase().includes(q)).slice(0, 40);
        if (!treffer.length || (treffer.length === 1 && treffer[0].wert === eingabe.value)) return;
        box = document.createElement("div");
        box.className = "vorschlaege";
        box.setAttribute("role", "listbox");
        for (const t of treffer) {
          const zeile = document.createElement("div");
          zeile.className = "vorschlag";
          zeile.setAttribute("role", "option");
          zeile.innerHTML = `<b>${esc(t.wert)}</b>${t.name ? `<span>${esc(t.name)}</span>` : ""}`;
          zeile.addEventListener("mousedown", (ev) => ev.preventDefault()); // das Feld behält den Fokus
          zeile.addEventListener("click", () => {
            eingabe.value = t.wert;
            zu();
            eingabe.dispatchEvent(new Event("change", { bubbles: true }));
          });
          box.append(zeile);
        }
        eingabe.insertAdjacentElement("afterend", box);
      };
      eingabe.addEventListener("focus", zeige);
      eingabe.addEventListener("input", zeige);
      eingabe.addEventListener("blur", () => setTimeout(zu, 200));
    });
  }

  _verdrahte() {
    const wurzel = this._root;
    wurzel.querySelectorAll("[data-aktion]").forEach((el) => {
      el.addEventListener("click", () => this._klick(el));
    });
    wurzel.querySelectorAll("[data-pfad]").forEach((el) => {
      el.addEventListener("change", () => this._geaendert(el));
    });
    wurzel.querySelectorAll("[data-at]").forEach((el) => {
      el.addEventListener("change", () => this._atGeaendert(el));
    });
    wurzel.querySelectorAll("[data-as]").forEach((el) => {
      el.addEventListener("change", () => this._asGeaendert(el));
    });
    wurzel.querySelectorAll("[data-ga]").forEach((el) => {
      el.addEventListener("change", () => this._anpassungGeaendert(el));
    });
    wurzel.querySelectorAll("[data-gr]").forEach((el) => {
      el.addEventListener("change", () => this._gruppenRegelGeaendert(el));
    });
    wurzel.querySelectorAll("[data-pb]").forEach((el) => {
      el.addEventListener("change", () => this._pbGeaendert(el));
    });
    wurzel.querySelectorAll("[data-wh]").forEach((el) => {
      el.addEventListener("change", () => this._whGeaendert(el));
    });
    wurzel.querySelectorAll("[data-rb-leiste]").forEach((leiste) => {
      const id = leiste.getAttribute("data-rb-leiste");
      leiste.querySelectorAll(".rb[data-pos]").forEach((el) => {
        el.addEventListener("dragstart", (ev) => {
          ev.dataTransfer?.setData("text/plain", `${id}|${el.getAttribute("data-pos")}`);
          el.classList.add("zieht");
        });
        el.addEventListener("dragend", () => el.classList.remove("zieht"));
        // linke Hälfte = davor, rechte Hälfte = dahinter; der Strich zeigt die Seite
        const dahinter = (ev) => {
          const r = el.getBoundingClientRect();
          return r.width > 0 && ev.clientX > r.left + r.width / 2;
        };
        el.addEventListener("dragover", (ev) => {
          ev.preventDefault();
          const hinten = dahinter(ev);
          el.classList.toggle("rb-ziel", !hinten);
          el.classList.toggle("rb-ziel-hinten", hinten);
        });
        el.addEventListener("dragleave", () => el.classList.remove("rb-ziel", "rb-ziel-hinten"));
        el.addEventListener("drop", (ev) => {
          ev.preventDefault();
          el.classList.remove("rb-ziel", "rb-ziel-hinten");
          const [von, pos] = String(ev.dataTransfer?.getData("text/plain") || "").split("|");
          if (von === id) this._grSchieben(id, Number(pos), ablageZiel(Number(pos), Number(el.getAttribute("data-pos")), dahinter(ev)));
        });
      });
    });
    wurzel.querySelectorAll("[data-rf-griff]").forEach((el) => {
      el.addEventListener("pointerdown", (ev) => this._rfZiehen(ev, Number(el.getAttribute("data-rf-griff")), el.getAttribute("data-rf-art") || ""));
    });
    wurzel.querySelectorAll("details[data-abschnitt]").forEach((el) => {
      el.addEventListener("toggle", () => {
        this._offen[el.getAttribute("data-abschnitt")] = el.open;
      });
    });
  }

  _klick(el) {
    if (el.disabled || this._wh?.laeuft) return; // während des Wiederherstellens keine weiteren Aktionen
    const aktion = el.getAttribute("data-aktion");
    const daten = {
      i: el.getAttribute("data-i"),
      j: el.getAttribute("data-j"),
      k: el.getAttribute("data-k"),
      zid: el.getAttribute("data-zid"),
      gruppe: el.getAttribute("data-gruppe"),
      typ: el.getAttribute("data-typ"),
      plan: el.getAttribute("data-plan"),
      wert: el.getAttribute("data-wert"),
    };
    switch (aktion) {
      case "assistent": this._assistentStart(el.getAttribute("data-wert") || "rollladen"); return;
      case "as-start": this._asWaehle(el.getAttribute("data-wert")); return;
      case "as-weiter": this._asBlaettern(1); return;
      case "as-zurueck": this._asBlaettern(-1); return;
      case "as-ja": this._asAntwort(true); return;
      case "as-nein": this._asAntwort(false); return;
      case "as-begrenzer": this._asBegrenzerNeu(el.getAttribute("data-wert")); return;
      case "as-kontakt-neu": {
        const e = this._entwurf;
        const name = `Sensor ${e.kontakte.length + 1}`;
        const id = eindeutigeId(name, e.kontakte.map((k) => k.id));
        e.kontakte.push({ id, name, entity_id: "", typ: "kontakt" });
        // aus einer Vorlage übernommene Zustände bleiben, wie sie sind; der neue Sensor zählt dort bei „offen“ mit
        const offen = this._as?.vorlage?.kontakte && e.fensterzustaende.find((z) => z.bedingungen.some((x) => x.ist === "offen"));
        if (offen) {
          offen.bedingungen.push({ kontakt_id: id, ist: "offen" });
          offen.verknuepfung = "oder";
        }
        this._ungespeichert = true;
        this._zeichne();
        return;
      }
      case "as-kontakt-weg": {
        const e = this._entwurf;
        const [weg] = e.kontakte.splice(Number(el.getAttribute("data-i")), 1);
        for (const z of e.fensterzustaende) z.bedingungen = z.bedingungen.filter((b) => b.kontakt_id !== weg?.id);
        e.fensterzustaende = e.fensterzustaende.filter((z) => z.bedingungen.length);
        this._ungespeichert = true;
        this._zeichne();
        return;
      }
      case "as-sonder": {
        const modus = leererModus("sonderzeitraum", this._entwurf.modi.map((m) => m.id));
        modusEinreihen(this._entwurf.modi, modus);
        this._zeichne();
        return;
      }
      case "as-start-an": this._entwurf.modi[Number(el.getAttribute("data-i"))].start_an = el.getAttribute("data-wert") === "an"; this._zeichne(); return;
      case "as-modus-weg": this._entwurf.modi.splice(Number(el.getAttribute("data-i")), 1); this._zeichne(); return;
      case "as-vorlage": this._as.zuordnung[el.getAttribute("data-id")] = el.getAttribute("data-id"); this._zeichne(); return;
      case "as-weglassen": this._as.zuordnung[el.getAttribute("data-id")] = null; this._zeichne(); return;
      case "as-anlegen": this._asAnlegen(); return;
      case "as-tausch": this._tausche(this._entwurf.modi, Number(el.getAttribute("data-i")), Number(el.getAttribute("data-j"))); this._zeichne(); return;
      case "as-weiterer": this._assistentStart(); return;
      case "as-ende": this._ansicht = "liste"; this._fehler = []; this._zeichne(); return;
      case "as-fahrzeit": this._bearbeiten(this._as.neueId); this._setzeTab("testen"); return;
      case "zum-antriebstest": this._setzeTab("testen"); return;
      case "testbetrieb-schalten": this._testbetriebSchalten(el.getAttribute("data-id"), el.getAttribute("data-an") === "1"); return;
      case "antriebstest-karte": this._bearbeiten(el.getAttribute("data-id")); this._setzeTab("testen"); return;
      case "neu": this._neu(); return;
      case "neu-laden": this._ladeVersuche = 0; this._laden(); return;
      case "gruppe-bearbeiten": this._gruppeOeffnen(el.getAttribute("data-id")); return;
      case "gruppe-aus-rollladen": this._gruppeAusRollladen(el.getAttribute("data-id"), el.getAttribute("data-regel")); return;
      case "gr-anpassen": {
        this._anpassenOffen = this._anpassenOffen || new Set();
        const mid = el.getAttribute("data-mid");
        if (!this._anpassenOffen.delete(mid)) this._anpassenOffen.add(mid);
        this._zeichne();
        return;
      }
      case "gr-uebernehmen": this._regelUebernehmen(el.getAttribute("data-mid")); return;
      case "gruppe-speichern": this._gruppeSpeichern(); return;
      case "gruppe-loeschen": this._gruppeLoeschen(); return;
      case "gruppe-loeschen-liste": this._gruppeId = el.getAttribute("data-id"); this._gruppeLoeschen(); return;
      case "hilfe": {
        this._hilfeOffen = this._hilfeOffen || new Set();
        const kurz = el.getAttribute("data-kurz");
        if (!this._hilfeOffen.delete(kurz)) this._hilfeOffen.add(kurz);
        this._zeichne();
        return;
      }
      case "rf-hoch": this._rfVerschiebe(Number(el.getAttribute("data-i")), Number(el.getAttribute("data-i")) - 1); return;
      case "rf-runter": this._rfVerschiebe(Number(el.getAttribute("data-i")), Number(el.getAttribute("data-i")) + 1); return;
      case "gruppe-mitglied": {
        const id = el.getAttribute("data-id");
        this._entwurf.rollladen = this._entwurf.rollladen.filter((r) => r !== id);
        if (el.checked) this._entwurf.rollladen.push(id);
        this._ungespeichert = true;
        this._zeichne();
        return;
      }
      case "gr-tab":
        this._grTab = el.getAttribute("data-tab");
        this._grWahl = null;
        this._zeichne();
        return;
      case "gr-gilt": {
        const id = el.getAttribute("data-id");
        const mid = `g_${this._gruppeId}_${el.getAttribute("data-regel")}`;
        this._grSetze(id, regelGilt(this._grDaten(id), mid, el.checked));
        this._zeichne();
        return;
      }
      case "gr-hier": {
        const id = el.getAttribute("data-id");
        const mid = el.getAttribute("data-mid");
        const daten = this._grDaten(id);
        this._grSetze(id, regelGilt(daten, mid, Boolean(daten.gruppen_regeln?.[mid]?.aus)));
        this._zeichne();
        return;
      }
      case "gr-wahl": {
        const id = el.getAttribute("data-rb");
        const pos = Number(el.getAttribute("data-pos"));
        this._grWahl = this._grWahl?.id === id && this._grWahl.pos === pos ? null : { id, pos };
        this._zeichne();
        return;
      }
      case "gr-schieb": {
        const pos = Number(el.getAttribute("data-pos"));
        this._grSchieben(el.getAttribute("data-id"), pos, pos + Number(el.getAttribute("data-wert")));
        return;
      }
      case "gr-rollladen": {
        const id = el.getAttribute("data-id");
        if (this._ungespeichert && typeof window !== "undefined" && window.confirm &&
            !this._bestaetige(tr("Nicht gespeicherte Änderungen an der Gruppe verwerfen?"))) return;
        this._bearbeiten(id);
        this._waehleModus("uebersicht");
        return;
      }
      case "regel-neu": {
        const typ = GRUPPEN_TYPEN.includes(el.getAttribute("data-typ")) ? el.getAttribute("data-typ") : "begrenzer";
        const m = passeModusAnBehang(leererModus(typ, this._entwurf.modi.map((x) => x.id)), this._entwurf.behangtyp, this._entwurf.montage);
        m.id = `r${Date.now().toString(36)}${this._entwurf.modi.length}`; // nie wiederverwendet: Abweichungen am Rollladen hängen daran
        this._entwurf.modi.push(m);
        (this._regelOffen = this._regelOffen || new Set()).add(m.id); // neue Regel gleich offen
        this._ungespeichert = true;
        this._zeichne();
        return;
      }
      case "regel-auf": {
        this._regelOffen = this._regelOffen || new Set();
        const id = el.getAttribute("data-id");
        if (!this._regelOffen.delete(id)) this._regelOffen.add(id);
        this._zeichne();
        return;
      }
      case "regel-weg": {
        const regel = this._entwurf.modi[Number(el.getAttribute("data-i"))];
        const mid = regel ? `g_${this._gruppeId}_${regel.id}` : "";
        // Regeln, die bei einem Rollladen „nach“ dieser stehen, rücken an ihre Stelle (statt nach oben)
        for (const id of mid ? this._grMitglieder() : []) {
          const daten = this._grDaten(id);
          if (!Object.values(daten.gruppen_regeln || {}).some((a) => a && a.nach === mid)) continue;
          const neu = ohneEintrag(daten, this._grReihe(id), (x) => x.art === "regel" && x.mid === mid);
          this._grSetze(id, { ...daten, gruppen_regeln: neu.gruppen_regeln });
        }
        this._entwurf.modi.splice(Number(el.getAttribute("data-i")), 1);
        this._ungespeichert = true;
        this._zeichne();
        return;
      }
      case "bearbeiten": this._bearbeiten(el.getAttribute("data-id")); return;
      case "pl-ausblenden": this._plAusblenden(el.getAttribute("data-schluessel"), false); return;
      case "pl-zeigen": this._plAusblenden(el.getAttribute("data-schluessel"), true); return;
      case "loeschen": this._loeschen(el.getAttribute("data-id")); return;
      case "speichern": this._speichern(); return;
      case "anfahrt-ja": this._anfahrtAntwort(true); return;
      case "warn-neu":
      case "warn-weg": this._warnListeAendern(el.getAttribute("data-aktion"), el.dataset); return;
      case "anfahrt-nein": this._anfahrtAntwort(false); return;
      case "fahrzeiten-leeren":
        for (const feld of ["fahrzeit_auf_s", "fahrzeit_zu_s", "meldeverzoegerung_s", ...Object.keys(FAHRVERHALTEN)]) this._entwurf.cover[feld] = null;
        this._ungespeichert = true;
        this._zeichne();
        return;
      case "test-nach-wechsel": this._testNachWechsel = el.checked; return;
      case "alarm-neu": case "alarm-weg": case "alarm-hoch": case "alarm-runter": case "alarm-rollladen": case "alarm-markise": this._alarmAktion(aktion, daten); return;
      case "zentrale": this._wh = null; this._zentraleOeffnen(); return;
      case "noch-zu-tun": this._wh = null; this._zentraleOeffnen().then(() => { this._zTab = el.getAttribute("data-tab") || "allgemein"; this._zeichne(); }); return;
      case "z-tab":
        this._zTab = el.getAttribute("data-tab");
        if (this._zTab === "protokoll") this._pbOeffnen();
        if (this._zTab === "diagnose") { this._dgLaden(null); return; }
        this._zeichne();
        return;
      case "dg-laden": this._dgLaden(this._dg?.sid ?? null); return;
      case "dg-kopieren": this._dgKopieren(); return;
      case "dg-datei": this._dgDatei(); return;
      case "dg-rollladen": this._bearbeiten(el.getAttribute("data-id")); this._setzeTab("diagnose"); return;
      case "pb-laden": this._pbLaden(); return;
      case "pb-csv": this._pbCsv(); return;
      case "sicherung-laden": this._sicherungLaden(); return;
      case "wh-ausfuehren": this._whAusfuehren(); return;
      case "wh-abbrechen": this._wh = null; this._zeichne(); return;
      case "wh-rueckgaengig": this._whRueckgaengig(); return;
      case "zentrale-speichern": this._zentraleSpeichern(); return;
      case "bn-liste": this._bnListe(el); return;
      case "bn-test": this._bnTesten(); return;
      case "abbrechen": this._abbrechen(); return;
      case "tab": this._setzeTab(el.getAttribute("data-tab")); return;
      case "vorschau": this._vorschauRechnen(); return;
      case "at-start": this._antriebstest("start"); return;
      case "at-fertig": this._antriebstest("fertig"); return;
      case "at-ueberspringen": this._antriebstest("ueberspringen"); return;
      case "at-abbrechen": this._antriebstest("abbrechen"); return;
      case "at-angekommen": this._antriebstest("angekommen"); return;
      case "at-fahrzeiten-leeren": this._antriebstest("fahrzeiten_leeren"); return;
      case "at-uebernehmen": this._atUebernehmen(); return;
      case "at-fremd-an": this._atFremdAn = el.checked; this._zeichne(); return;
      case "test-modus": this._testen("modus"); return;
      case "test-ende": this._testen("ende"); return;
      case "test-latch": this._testen("latch"); return;
      case "modus-tab": this._waehleModus(el.getAttribute("data-i")); return;
      case "anl-start": case "anl-aufnehmen": case "anl-ohne": case "anl-keine-zu": case "anl-frage":
      case "anl-wiederholen": case "anl-uebernehmen": case "anl-abbrechen":
        this._anlernen(aktion, el.dataset);
        return;
      case "unter-tab":
        this._unterTab[el.getAttribute("data-modus")] = el.getAttribute("data-wert");
        this._zeichne();
        return;
      default: break;
    }
    this._aktion(aktion, daten);
  }

  _geaendert(el) {
    const typ = el.getAttribute("data-typ");
    let wert;
    if (typ === "haken") wert = el.checked;
    else if (typ === "zahl" || typ === "prozent") wert = el.value === "" ? null : Number(el.value);
    else if (typ === "liste") wert = el.value.split(",").map((t) => t.trim()).filter(Boolean);
    else wert = el.value;
    if (typ !== "haken" && typ !== "zahl" && typ !== "prozent" && wert === "" && el.hasAttribute("data-leer-null")) wert = null;
    const pfad = el.getAttribute("data-pfad");
    const wurzel = this._ansicht === "zentrale" ? this._zentraleEntwurf : this._entwurf;
    if (this._ansicht !== "zentrale") this._ungespeichert = true;

    // Wandschalter: Aktion „Position“ wird als „position:NN“ gespeichert; die Rollen der Meldungen werden beim
    // ersten Ändern vollständig festgehalten (sonst gälten die nicht genannten als „ignorieren“)
    if (/\.wandschalter\.\d+\.aktionen\.(auf|zu)\.(kurz|lang)$/.test(pfad)) {
      if (typ === "auswahl" && wert === "position") wert = "position:50";
      if (typ === "prozent") wert = `position:${Math.max(0, Math.min(100, Math.round(wert ?? 50)))}`;
    }
    const wechsel = pfad.match(/^(.*\.wandschalter\.\d+)\.(auf|zu)_entity$/);
    if (wechsel) {
      const w = wechsel[1].split(".").reduce((o, t) => (o == null ? o : o[t]), wurzel);
      if (w && w[`${wechsel[2]}_entity`] !== wert) {
        if (w.rollen) delete w.rollen[wechsel[2]];
        if (w.betrieb) delete w.betrieb[wechsel[2]];
      }
    }
    const rolle = pfad.match(/^(.*\.wandschalter\.(\d+))\.rollen\.(auf|zu)\./);
    if (rolle) this._rollenFestlegen(rolle[1], rolle[3]);

    // Art eines Zeitpunkts gewechselt: passenden Standardwert setzen
    if (/\.(zeitpunkt|zeitpunkte\.\d+|von|bis|aktiv_von|aktiv_bis|ende)\.art$/.test(pfad) && ["sonne", "uhrzeit", "helligkeit"].includes(wert)) {
      const bisher = pfad.replace(/\.art$/, "").split(".").reduce((o, t) => (o == null ? o : o[t]), wurzel);
      const morgens = istMorgens(pfad, bisher);
      this._setzePfad(pfad, wert, wurzel);
      const lux = /\.zufahren\./.test(pfad) ? 20 : 40;
      const uhr = /\.einstellungen\.ende\.art$/.test(pfad) ? "08:00" : "09:00";
      const vorgabeWert = wert === "helligkeit" ? lux : wert === "sonne" ? (morgens ? "goldenHourDawnEnd" : "blueHourDuskStart") : (morgens ? uhr : "20:00");
      this._setzePfad(pfad.replace(/\.art$/, ".wert"), vorgabeWert, wurzel);
      this._zeichne();
      return;
    }
    // Art von Start/Ende des Sonderzeitraums gewechselt
    if (/\.(start|ende)\.art$/.test(pfad)) {
      this._setzePfad(pfad, wert, wurzel);
      const vorgabe = { termin: "advent1", datum: "12-24", feiertag: this._info?.feiertage?.[0] || "" }[wert];
      this._setzePfad(pfad.replace(/\.art$/, ".wert"), vorgabe, wurzel);
      this._zeichne();
      return;
    }
    this._setzePfad(pfad, wert, wurzel);
    if (pfad === "montage" && wurzel === this._entwurf) {
      for (const m of wurzel.modi) passeModusAnBehang(m, wurzel.behangtyp, wert);
      this._zeichne();
      return;
    }
    if (pfad === "cover.entity_id" && wurzel === this._entwurf) {
      schlageMeldeverzoegerungVor(this._entwurf, this._hass);
      // der Hinweis „meldet sich als Markise“ soll gleich erscheinen
      if (!this._entwurfId && this._hass?.states?.[wert]?.attributes?.device_class === "awning") {
        this._zeichne();
        return;
      }
    }
    if (/\.aktion$/.test(pfad) && (wert === "position" || wert === "min_position")) {
      const wertPfad = pfad.replace(/\.aktion$/, ".wert");
      const vorhanden = wertPfad.split(".").reduce((o, t) => (o == null ? o : o[t]), wurzel);
      if (vorhanden === null || vorhanden === undefined || vorhanden === "") this._setzePfad(wertPfad, wert === "position" ? 100 : 50, wurzel);
    }
    const strukturell =
      /modi\.\d+\.(symbol|farbe)$/.test(pfad) ||
      /\.(aktion|typ|kontakt_id|jahreszeit_modus|sommer_wie_winter|art|verknuepfung|aktiv|name|wert|versatz_min|versatz_tage|fruehestens|spaetestens|position|zufall_min|jaehrlich)$/.test(pfad) ||
      /\.auffahren\.(aktiv|frei\.art)$|\.zufahren\.alternative_position$|\.ende_ereignisse\.\d+$|\.max_stunden$|\.wandschalter\.\d+\.(auf|zu)(_lang)?_entity$|\.wandschalter\.\d+\.(aktionen|rollen)\.|\.wandschalter_fahren$|\.spielschutz\.aktiv$|\.gueltig_bis$|\.ende_art$|\.karte_bestaetigen$|\.sperr_richtung$|\.sperr_wetter$|\.bei_warnung$|\.(min|max|fest)_position$|\.regeln\.\d+\.[a-z_]+$|\.geometrie\.ausrichtung$|\.lux_entity$|\.(ausloesen|freigeben)$|\.(position|schwelle_innen|schwelle_aussen|halten_innen|halten_aussen|verzoegerung_zu_min|verzoegerung_auf_min)$/.test(pfad) ||
      pfad.startsWith("cover.") || pfad === "name" || pfad === "expertenmodus" || pfad === "experimentell" || pfad === "standardposition" || pfad === "cover.entity_id" || pfad === "sperr_entity" ||
      /(entity_id|jahreszeit_entitaet|warn_entities\.\d+)$/.test(pfad);
    if (strukturell) this._zeichne();
    const geo = pfad.match(/^(modi\.\d+\.einstellungen\.geometrie)(\.|$)/);
    const hz = pfad.match(/^modi\.(\d+)\.einstellungen\./);
    if (hz && !strukturell && this._entwurf?.modi?.[Number(hz[1])]?.typ === "hitzeschutz") {
      this._hvHolen(Number(hz[1]));
      this._hvZeichnen(Number(hz[1]));
    }
    if (geo && !strukturell) this._sonnenverlaufHolen(geo[1].split(".").reduce((o, t) => (o == null ? o : o[t]), wurzel));
    if (this._ansicht === "bearbeiten") this._plPlanen();
  }

  _setzePfad(pfad, wert, wurzel = this._entwurf) {
    const teile = pfad.split(".");
    let ziel = wurzel;
    for (let i = 0; i < teile.length - 1; i += 1) {
      const t = teile[i];
      if (!Array.isArray(ziel) && (ziel[t] === undefined || ziel[t] === null)) ziel[t] = {};
      ziel = Array.isArray(ziel) ? ziel[Number(t)] : ziel[t];
    }
    const letzter = teile[teile.length - 1];
    if (Array.isArray(ziel)) ziel[Number(letzter)] = wert;
    else ziel[letzter] = wert;
  }
}

// --- Stil ----------------------------------------------------------------------------------------------------------------------------------------

// --- Englisch (Schlüssel = deutscher Text) ----------------------------------------------------------------
export const EN = {
  "Neustart nötig (läuft noch: {commit})": "Restart needed (still running: {commit})",
  "Neustart nötig": "Restart needed",
  "Hitze": "Heat",
  "Bestimmt die gesetzlichen Feiertage. Ein anderes Land steht nicht in der Liste? Dann wähle das nächstgelegene; die Feiertage lassen sich im Sonderzeitraum auch als Datum angeben.": "Determines the public holidays. Your country not in the list? Pick the nearest one; in a special period you can also enter holidays as dates.",
  "– Standard von Home Assistant –": "– Home Assistant default –",
  "Ohne „Shuttermind fährt den Rollladen auf Tastendruck“ pausiert die Taste nur die Automatik; diese Aktionen gelten dann nicht.": "Without “Shuttermind moves the shutter on a key press” the key only pauses the automation; these actions do not apply then.",
  "Ein <b>Modus</b> ist eine Regel, die dem Rollladen sagt, was er tun soll (z. B. Zeit, Hitzeschutz, Wetterschutz). Wollen mehrere gleichzeitig etwas, gewinnt der oberste. Die Vorbelegung passt für die meisten Räume; zum Ändern am Griff ⠿ ziehen oder mit ▲▼ verschieben.": "A <b>mode</b> is a rule that tells the shutter what to do (e.g. Time, Heat protection, Weather protection). If several want something at once, the top one wins. The preset suits most rooms; to change it drag the handle ⠿ or use ▲▼.",
  "Modi – der oberste gewinnt": "Modes – the top one wins",
  "Dafür braucht Shuttermind einen Helligkeitssensor (Lux) und die Außentemperatur; beide gelten für alle Rollläden und werden nur einmal eingetragen (Einstellungen → Reiter „Wetter“). Ohne sie fährt dieser Modus nie.": "This needs a brightness sensor (lux) and the outdoor temperature; both apply to all shutters and are entered only once (settings → “Weather” tab). Without them this mode never moves.",
  "Dafür braucht es mindestens einen Wettersensor (z. B. Wind, Regen oder eine Warnung); sie gelten für alle Rollläden und werden nur einmal eingetragen (Einstellungen → Reiter „Wetter“). Ohne Sensor löst der Schutz nie aus.": "This needs at least one weather sensor (e.g. wind, rain or a warning); they apply to all shutters and are entered only once (settings → “Weather” tab). Without a sensor the protection never triggers.",
  "Im Sommer genauso fahren (Sommer-Plan wie Winter-Plan)": "Drive the same way in summer (summer schedule like winter schedule)",
  "Sonst gilt im Sommer der eigene Sommer-Plan (siehe Reiter unten).": "Otherwise the summer schedule of its own applies in summer (see tab below).",
  "Der Sommer-Plan ist ausgeschaltet: Im Sommer fährt dieser Modus nicht. Schalte ihn unten im Reiter „Sommer-Plan“ ein oder setze den Haken oben.": "The summer schedule is switched off: in summer this mode does not move. Switch it on below in the “Summer schedule” tab or tick the box above.",
  "Wie im Winter-Plan": "Same as winter schedule",
  "An: Der Sommer-Plan übernimmt alle Einstellungen des Winter-Plans (auch spätere Änderungen). Aus: Du stellst ihn getrennt ein.": "On: the summer schedule takes over all settings of the winter schedule (later changes too). Off: you set it separately.",
  "Zeit": "Time",
  "Auf und zu nach Uhrzeit oder Sonne.": "Open and close by clock or sun.",
  "Fährt abends zu und morgens wieder auf – nach Sonnenstand oder Uhrzeit, getrennt für Winter und Sommer, am Wochenende auf Wunsch später.": "Closes in the evening and opens again in the morning – by sun position or clock, separately for winter and summer, later at weekends if you like.",
  "Sonderzeitraum": "Special period",
  "Eigene Zeiten in einem Zeitraum.": "Own times within a period.",
  "Gilt nur in einem festen Zeitraum (z. B. ab 1. Advent) mit eigenem Zeitfenster und eigener Position – etwa abends länger offen halten.": "Applies only in a fixed period (e.g. from the 1st of Advent) with its own time window and position – e.g. stay open longer in the evening.",
  "Manuell": "Manual",
  "Merkt Handbedienung und pausiert.": "Notices manual operation and pauses.",
  "Erkennt Bedienung von Hand (Raum-Cover, Wandschalter, App) und pausiert dann die Automatik – bis zu einem Sonnen-Zeitpunkt, spätestens nach einigen Stunden.": "Detects operation by hand (room cover, wall switch, app) and then pauses the automation – until a sun time, at the latest after a few hours.",
  "Schlummermodus": "Slumber mode",
  "Bleibt zu, bis jemand ihn aufhebt.": "Stays closed until someone lifts it.",
  "Fährt zu festen Zeiten zu und bleibt zu, bis jemand ihn aufhebt – durch Öffnen von Hand, per Schalter, Reset oder automatisch zu einer Uhrzeit (z. B. Kinderzimmer).": "Closes at fixed times and stays closed until someone lifts it – by opening by hand, by switch, reset or automatically at a time (e.g. children's room).",
  "Schlafmodus": "Sleep mode",
  "Der Schlafmodus ist jetzt Teil der Grenze/Sperre (Feste Position).": "Sleep mode is now part of the limit/lock (fixed position).",
  "Hitzeschutz": "Heat protection",
  "Schatten bei Sonne und Hitze.": "Shade in sun and heat.",
  "Fährt bei starker Sonne und Hitze auf eine niedrige Position und entspannt, wenn es wieder dunkler wird – nach der Klarheit des Himmels (Helligkeit im Verhältnis zum Klarhimmel-Wert) und der Sonnenhöhe. Fährt nie von selbst auf.": "Moves to a low position in strong sun and heat and relaxes when it gets darker again – based on the clarity of the sky (brightness relative to the clear-sky value) and the height of the sun. Never opens on its own.",
  "Wetterschutz": "Weather protection",
  "Schützt bei Sturm, Regen, Hagel.": "Protects in storm, rain, hail.",
  "Fährt bei Sturm, Regen, Gewitter oder Hagel auf eine je Auslöser eingestellte Position – mit Freigabe-Schwellen und Ruhezeiten, damit nichts hin- und herfährt. Stelle ihn in der Modus-Liste weit nach oben.": "In storm, rain, thunderstorm or hail moves to a position set per trigger – with release thresholds and quiet times so nothing moves back and forth. Place it high up in the mode list.",
  "Grenze/Sperre": "Limit/lock",
  "Feste Position, Grenze oder Sperre.": "Fixed position, limit or block.",
  "Hält eine feste Position (z. B. Mittagsschlaf) oder begrenzt den Rollladen auf einen Bereich mit Mindest- und/oder Höchstposition (z. B. Katzenschutz) oder sperrt automatische Fahrten (z. B. Frost) – per Schalter, optional nur wenn eine Bedingung erfüllt ist.": "Holds a fixed position (e.g. midday nap) or limits the roller shutter to a range with minimum and/or maximum position (e.g. cat protection) or blocks automatic movements (e.g. frost) – by switch, optionally only while a condition is met.",
  "folgt dem Reiter „Fenster“": "follows the “Window” tab",
  "fährt auf {wert} %": "moves to {wert} %",
  "fährt höchstens bis {wert} % zu": "closes at most to {wert} %",
  "pausiert": "pauses",
  "fährt unverändert weiter": "continues unchanged",
  "Im {name}-Plan": "In the {name} schedule",
  "Im {name}-Plan bei der Alternativen Position": "In the {name} schedule with the alternative position",
  "Allgemein": "General",
  "Bei offenem Fenster (allgemein)": "With the window open (general)",
  "Übersicht": "Overview",
  "Auslösen über": "Trigger above",
  "Freigeben unter": "Release below",
  "Auslösen, wenn näher als": "Trigger when closer than",
  "Freigeben, wenn weiter als": "Release when farther than",
  "Starkregen": "Heavy rain",
  "Bitte prüfen:": "Please check:",
  "„{name}“ steht auf {position} %, die Automatik will {ziel} %. Jetzt dorthin fahren?": "“{name}” is at {position} %, the automation wants {ziel} %. Move there now?",
  "Die manuelle Pause wird dafür beendet.": "This ends the manual pause.",
  "Lade …": "Loading …",
  "experimentell": "experimental",
  "Experteneinstellung, vom Standard abweichend": "Expert setting, differs from the default",
  "aktuell „{wert}“": "currently “{wert}”",
  "Entität nicht gefunden": "Entity not found",
  "Warnsensor {n}": "Warning sensor {n}",
  "Warnsensor {n} entfernen": "Remove warning sensor {n}",
  "Warnsensor hinzufügen": "Add warning sensor",
  "Überschrift-Sensor ist deaktiviert, die Art der Warnung wird nicht erkannt. Bitte in Home Assistant aktivieren:": "The headline sensor is disabled, the kind of warning is not detected. Please enable it in Home Assistant:",
  "Überschrift": "Headline",
  "Warnung aktiv, aber ohne Überschrift": "Warning active, but without headline",
  "Überschrift zugeordnet (erscheint mit einer Warnung)": "Headline assigned (appears with a warning)",
  "aus Gruppe „{gruppe}“": "from group “{gruppe}”",
  "Hinweise zu den Einstellungen – beim Bearbeiten oben zu sehen": "Hints about the settings – shown at the top when editing",
  "Test läuft": "Test running",
  "Lamellen {pos} %": "Slats {pos} %",
  "Einstellungen": "Settings",
  "Noch nicht geladen.": "Not loaded yet.",
  "Deine Rollläden sind nicht weg, sie konnten gerade nur nicht abgefragt werden.": "Your roller shutters are not gone, they just could not be queried.",
  "Willkommen bei Shuttermind!": "Welcome to Shuttermind!",
  "Noch kein Rollladen angelegt. So geht es los:": "No roller shutter created yet. How to start:",
  "öffnen: im Reiter „Allgemein“ das Bundesland wählen, im Reiter „Wetter“ den Außentemperatur-Sensor eintragen.": "open: choose the state/region on the “General” tab and enter the outdoor temperature sensor on the “Weather” tab.",
  "Der Assistent fragt der Reihe nach, was der Rollladen können soll.": "The assistant asks step by step what the roller shutter should do.",
  "Neue Rollläden starten im <b>Probebetrieb</b>: Es wird berechnet und angezeigt, aber noch nicht gefahren.": "New roller shutters start in <b>trial mode</b>: everything is calculated and shown, but nothing moves yet.",
  "Versetzt fahren {s} s": "Staggered driving {s} s",
  "nicht versetzt": "no staggered driving",
  "Modi der Gruppe": "Modes of the group",
  "Gruppe": "Group",
  "{namen} fährt bei diesem Alarm auf {position} %. Ein wirkender Wetterschutz geht trotzdem vor.": "{namen} moves to {position} % on this alarm. An active weather protection still takes precedence.",
  "Nicht bestätigt:": "Not confirmed:",
  "{namen} fährt bei diesem Alarm ein (0 %), nicht auf {position} %.": "{namen} retracts (0 %) on this alarm, not to {position} %.",
  "Ja, die Markise soll bei diesem Alarm auf {position} % fahren": "Yes, the awning should move to {position} % on this alarm",
  "Keiner angehakt = alle. Sobald etwas angehakt ist, gilt der Alarm nur dafür.": "None ticked = all. As soon as something is ticked, the alarm applies only to it.",
  "Noch kein Alarm-Eingang.": "No alarm input yet.",
  "gibt es in Home Assistant gerade nicht": "currently does not exist in Home Assistant",
  "Home Assistant hat keinen Benachrichtigungsdienst. Richte z. B. die Companion-App oder Pushover ein.": "Home Assistant has no notification service. Set up e.g. the Companion app or Pushover.",
  "Mit mindestens einem Warnsensor legt Shuttermind am Gerät „Shuttermind“ je Art einen Sensor an („Warnung Sturm“, „Warnung Frost“ …), nutzbar als Bedingung einer Grenze/Sperre und in Automationen. Sturm, Gewitter und Starkregen gelten auch für den Haken „Auch bei einer Wetterwarnung“ im Wetterschutz. Hagel zählt beim Wetterschutz-Auslöser „Hagel“ immer. Mehrere Stichwörter mit Komma trennen, leer = Vorgabe (grau).": "With at least one warning sensor, Shuttermind creates a sensor per kind on the “Shuttermind” device (storm warning, frost warning …), usable as a limit/lock condition and in automations. Storm, thunderstorm and heavy rain also apply to the option “also on a weather warning” in weather protection. Hail always counts for the “Hail” trigger of weather protection. Separate several keywords with commas, empty = default (grey).",
  "Stichwörter je Warnart": "Keywords per warning kind",
  "Sturm": "Storm",
  "Regen": "Rain",
  "Glätte": "Black ice",
  "Schnee": "Snow",
  "Frost": "Frost",
  "vom {datum}. Neu angelegte Rollläden bleiben bestehen.": "from {datum}. Newly created roller shutters remain.",
  "Sicherung vom {datum}, Version {version}": "Backup from {datum}, version {version}",
  "von einem anderen System": "from another system",
  "unbekannt": "unknown",
  "Rollläden, die nicht in der Sicherung stehen, bleiben unangetastet.": "Roller shutters that are not in the backup remain untouched.",
  "Noch eine Entität zuordnen oder weglassen.": "One entity still to assign or omit.",
  "Noch {n} Entitäten zuordnen oder weglassen.": "{n} entities still to assign or omit.",
  "Sichern fehlgeschlagen": "Backup failed",
  "Wiederherstellen fehlgeschlagen": "Restore failed",
  "Rückgängig fehlgeschlagen": "Undo failed",
  "Laden fehlgeschlagen": "Loading failed",
  "Speichern fehlgeschlagen": "Saving failed",
  "offen": "open",
  "geschlossen": "closed",
  "öffnet": "opening",
  "schließt": "closing",
  "an": "on",
  "aus": "off",
  "nicht verfügbar": "unavailable",
  "ausgefahren": "extended",
  "eingefahren": "retracted",
  "fährt aus": "extending",
  "fährt ein": "retracting",
  "Ein Alarm fährt Rollläden auf eine feste Position und überstimmt alle Modi und die Handbedienung; Grenze/Sperre-Grenzen und Fenster-Einstellung überstimmt er nur, wenn du es beim Eingang so einstellst. Gelten mehrere Alarme gleichzeitig, bestimmt der oberste in der Liste die Position. Ist der Alarm vorbei, rechnet die Automatik neu.": "An alarm moves roller shutters to a fixed position and overrides all modes and manual operation; it overrides limit/lock limits and the window setting only if you set that on the input. If several alarms apply at once, the topmost in the list decides the position. When the alarm is over, the automation recalculates.",
  "Bei dieser Außentemperatur (Karte „Wetterstation“) oder darunter kann ein Rollladen festfrieren. Erreicht er sein Ziel nicht, fährt Shuttermind nicht gleich nach, sondern meldet „vermutlich festgefroren“ (Benachrichtigung „Fahrt fehlgeschlagen“) und versucht es erst nach den Pausen wieder. Ohne Außentemperatur gilt nie Frost.": "At this outdoor temperature (“Weather station” card) or below a roller shutter can freeze stuck. If it does not reach its target, Shuttermind does not retry right away but reports “probably frozen” (notification “movement failed”) and tries again only after the pauses. Without an outdoor temperature there is never frost.",
  "An: Ein offenes Fenster ändert den Alarm nicht – z. B. bei Einbruch bleibt alles zu, auch wenn ein Fenster geöffnet wird. Aus: Die Einstellung aus dem Reiter „Fenster“ gilt auch beim Alarm (feste Position oder Mindestposition bei offenem Fenster, z. B. damit nichts im offenen Fenster einklemmt).": "On: an open window does not change the alarm – e.g. on a break-in everything stays closed even if a window is opened. Off: the setting from the “Window” tab also applies during the alarm (fixed or minimum position with the window open, e.g. so that nothing gets trapped in the open window).",
  "Zeigt alle Feineinstellungen (z. B. Pausen zwischen Fahrten, Frost-Wiederholungen, Erkennung der Handbedienung, Symbole, „Modus festhalten“). Aus: nur das, was man zum Einrichten braucht; ausgeblendete Werte gelten weiter und erscheinen markiert, wenn sie vom Standard abweichen.": "Shows all fine settings (e.g. pauses between movements, frost retries, detection of manual operation, symbols, “hold mode”). Off: only what is needed for setup; hidden values still apply and are shown marked if they differ from the default.",
  "Ab wann Sturm, Gewitter und Regen gelten und wie lange gewartet wird (Hagel kennt nur die Wartezeiten) – für alle Rollläden. Leere Felder = Vorgabe (grau). Ein Rollladen kann im Modus „Wetterschutz“ eigene Werte eintragen; Position und „Auslöser einschalten“ legst du dort fest.": "When storm, thunderstorm and rain apply and how long to wait (hail only has the waiting times) – for all roller shutters. Empty fields = default (grey). A roller shutter can enter its own values in the “Weather protection” mode; you set position and “enable trigger” there.",
  "Die Sicherung enthält die Einstellungen für alle Rollläden und alle Rollläden mit ihren Modi. Nicht enthalten ist der laufende Zustand (Pausen, Schlummermodus, Protokolle). Nicht gespeicherte Änderungen auf dieser Seite sind nicht dabei.": "The backup contains the settings for all roller shutters and all roller shutters with their modes. The running state (pauses, slumber mode, logs) is not included. Unsaved changes on this page are not included.",
  "Manche Antriebe melden kurz eine falsche Position und springen zurück (z. B. Velux an der KLF200). Shuttermind zählt solche Sprünge und empfiehlt dann „Nur über Home Assistant“ bei „Wie wird dieser Rollladen bedient?“.": "Some drives briefly report a wrong position and jump back (e.g. Velux on the KLF200). Shuttermind counts such jumps and then recommends “Only via Home Assistant” for “How is this roller shutter operated?”.",
  "So oft wird der Befehl wiederholt, wenn die Position verfehlt wurde – auch wenn sich der Rollladen ein Stück bewegt hat. Danach wird nicht weiter versucht, es kommt das Ereignis „shuttermind_cover_failed“.": "The command is repeated this often if the position was missed – even if the roller shutter moved part of the way. After that it stops trying and fires the event “shuttermind_cover_failed”.",
  "Zeigt Funktionen, die noch erprobt werden (zurzeit: Markise und Jalousie). Gibt es nur in Beta-Versionen; in einer stabilen Version sind sie aus.": "Shows features still being tried out (currently: awning and venetian blind). Only in beta versions; off in a stable version.",
  "Alle Wettersensoren an einer Stelle. Einmal hier festgelegt gelten sie für alle Rollläden; einzelne Rollläden können im jeweiligen Modus eigene Sensoren eintragen. Nur eintragen, was du nutzt.": "All weather sensors in one place. Once set here they apply to all roller shutters; individual roller shutters can enter their own sensors in the respective mode. Only enter what you use.",
  "Wiederholungen gleich nach der Prüfzeit, bevor die Pausen beginnen. Standard 0: gegen einen festgefrorenen Rollladen nicht anfahren (schont Motor und Behang).": "Retries right after the check time, before the pauses start. Default 0: do not drive against a frozen roller shutter (protects motor and curtain).",
  "Mehrere Rollläden gemeinsam bedienen und mit gemeinsamen Regeln versehen, z. B. alle Dachfenster. Bedient werden sie über die Gruppenkarte im Dashboard.": "Operate several roller shutters together and give them shared rules, e.g. all roof windows. You operate them with the group card on the dashboard.",
  "Alles, was die Rollläden tun und erkennen, steht im Protokoll oben, eine Datei je Tag im Ordner shuttermind_protokoll der Home-Assistant-Konfiguration.": "Everything the roller shutters do and detect is in the log above, one file per day in the shuttermind_protokoll folder of the Home Assistant configuration.",
  "So wird zwischen Sommer- und Winter-Plan unterschieden, wenn „Automatisch“ gewählt ist. Die Außentemperatur dafür steht im Reiter „Wetter“, Karte „Wetterstation“.": "This decides between summer and winter schedule when “Automatic” is selected. The outdoor temperature for it is set on the “Weather” tab, card “Weather station”.",
  "So lange bleiben die Einstellungen hinter dem Zahnrad ⚙ in den Dashboard-Karten nach der letzten Bedienung offen. Leer = 60 Sek., 0 = offen lassen.": "The settings behind the gear ⚙ in the dashboard cards stay open this long after the last operation. Empty = 60 s, 0 = keep open.",
  "Gleicht den Lux-Sensor an das Modell des Hitzeschutzes an. Misst er an einem klaren Tag nur 70 % des erwarteten Werts, trage 70 ein. Leer = 100.": "Adapts the lux sensor to the heat protection model. If it measures only 70 % of the expected value on a clear day, enter 70. Empty = 100.",
  "Für Zeitpunkte „Nach der Helligkeit“: So lange muss es durchgehend heller bzw. dunkler sein, damit Wolken und Scheinwerfer nichts auslösen.": "For times “By brightness”: it must be continuously brighter or darker this long, so clouds and headlights trigger nothing.",
  "Jetzt wiederherstellen? Die ausgewählten Einstellungen werden überschrieben, nicht gespeicherte Änderungen auf dieser Seite gehen verloren.": "Restore now? The selected settings will be overwritten; unsaved changes on this page are lost.",
  "Gleiche Meldungen desselben Rollladens kommen nicht öfter. Meldungen mehrerer Rollläden zur selben Zeit kommen als eine Nachricht.": "Identical messages of the same roller shutter are not sent more often. Messages of several roller shutters at the same time arrive as one.",
  "So lange wird nach dem Fehlschlag gewartet. Bei jedem weiteren Fehlschlag verdoppelt sich die Pause (30, 60, 120, 240 Minuten …).": "Waiting time after the failure. The pause doubles with every further failure (30, 60, 120, 240 minutes …).",
  "Meldet der Antrieb noch „fährt“ und korrigiert nur die Position, gehört das bis zu dieser Zeit nach dem Befehl zur eigenen Fahrt.": "If the drive still reports “moving” and only corrects the position, this counts as its own movement up to this time after the command.",
  "Aus: Die Untergrenze einer aktiven Grenze/Sperre gilt auch beim Alarm (z. B. Brett am Boden für die Luftauslässe der Klimaanlage).": "Off: the lower limit of an active limit/lock also applies during the alarm (e.g. a board on the floor for the air conditioning outlets).",
  "Noch kein Warnsensor. Z. B. die NINA-Warnungen (binary_sensor.warning_…); Shuttermind liest die zugehörige Überschrift selbst.": "No warning sensor yet. E.g. the NINA warnings (binary_sensor.warning_…); Shuttermind reads the matching headline itself.",
  "Der Alarm gilt, solange die Entität diesen Zustand hat (Binärsensor: on). Nicht verfügbare Entitäten lösen keinen Alarm aus.": "The alarm applies as long as the entity has this state (binary sensor: on). Unavailable entities do not trigger an alarm.",
  "Nachrichten aufs Handy über die Benachrichtigungsdienste von Home Assistant. Ohne gewählten Dienst wird nichts geschickt.": "Messages to your phone via Home Assistant's notification services. Nothing is sent without a selected service.",
  "In der Ruhezeit wird gesammelt und an ihrem Ende als eine Nachricht geschickt. Beide Felder leer = keine Ruhezeit.": "During quiet hours messages are collected and sent as one message at the end. Both fields empty = no quiet hours.",
  "Den Stand vor dem letzten Wiederherstellen zurückholen? Spätere Änderungen an diesen Einstellungen gehen verloren.": "Bring back the state before the last restore? Later changes to these settings are lost.",
  "Über alle Rollläden hinweg. Schützt Funkempfänger, die gleichzeitige Befehle verschlucken. Nichts geht verloren.": "Across all roller shutters. Protects radio receivers that drop simultaneous commands. Nothing gets lost.",
  "Die Sicherung stammt von einem anderen System. Prüfe jede Zuordnung: Gleicher Name heißt nicht gleiches Gerät.": "The backup comes from another system. Check every assignment: same name does not mean same device.",
  "So lange muss eine eingetragene Entität fehlen oder nicht verfügbar sein. Gemeldet wird einmal je Ausfall.": "An entered entity must be missing or unavailable this long. Each outage is reported once.",
  "Direkt nach dem Start soll der Hitzeschutz nicht die volle Verzögerung abwarten. Leere Felder = Vorgabe.": "Right after start-up heat protection should not wait for the full delay. Empty fields = default.",
  "Wie viel das Panel zeigt und wie sich die Dashboard-Karten verhalten. Gilt für alle Benutzer und Geräte.": "How much the panel shows and how the dashboard cards behave. Applies to all users and devices.",
  "Markisen fahren bei jedem Alarm ein; eine andere Position gilt für sie nur, wenn du sie bestätigst.": "Awnings retract on every alarm; another position applies to them only if you confirm it.",
  "Optional: an = Hagel. Hagelwarnungen erkennt Shuttermind zusätzlich über die Warnsensoren unten.": "Optional: on = hail. Shuttermind also detects hail warnings via the warning sensors below.",
  "Vorhandene Rollläden behalten ihren Probebetrieb-Schalter, neu angelegte starten im Probebetrieb.": "Existing roller shutters keep their trial mode switch, newly created ones start in trial mode.",
  "Für Hitzeschutz, Jahreszeit (Durchschnitt der letzten 7 Tage) und Frost bei den Fahrbefehlen.": "For heat protection, season (average of the last 7 days) and frost for move commands.",
  "So lange nach dem Ende einer Fahrt zählen weitere Positionsmeldungen nicht als Handbedienung.": "Position reports this long after a movement ends do not count as manual operation.",
  "Kommt die alte Position in dieser Zeit wieder, war es ein Sprung; sonst eine echte Fahrt.": "If the old position returns within this time it was a jump, otherwise a real movement.",
  "So lange beobachtet die Messfahrt den stehenden Rollladen auf Meldungen ohne Befehl.": "The measurement run watches the standing roller shutter this long for reports without a command.",
  "0 % = geschlossen, 100 % = offen. Leer = wie bei der jeweiligen Jalousie eingestellt.": "0 % = closed, 100 % = open. Empty = as set for each venetian blind.",
  "Für Wochenenden/Feiertage im Zeit-Modus und für benannte Feiertage im Sonderzeitraum.": "For weekends/holidays in time mode and for named holidays in special periods.",
  "So viele Sprünge im Zeitraum lösen den Plausibilitätshinweis aus. 0 = kein Hinweis.": "This many jumps in the period trigger the plausibility hint. 0 = no hint.",
  "Diese Entitäten gibt es hier nicht (mehr). Du kannst sie ersetzen oder so lassen.": "These entities do not exist here (anymore). You can replace them or leave them.",
  "Nach einer Fahrt wird geprüft, ob die Position erreicht wurde. 0 = nicht prüfen.": "After a movement it checks whether the position was reached. 0 = do not check.",
  "Nur für Rollläden, die auch am Antrieb selbst bedient werden.": "Only for roller shutters that can also be operated on the drive itself.",
  "Wie oft nach den Pausen noch versucht wird (zum Antauen). 0 = gleich aufgeben.": "How often to try again after the pauses (to thaw). 0 = give up right away.",
  "Helligkeit in Lux, für den Hitzeschutz und Zeitpunkte „Nach der Helligkeit“.": "Brightness in lux, for heat protection and times “By brightness”.",
  "Nach der Auswahl siehst du zuerst eine Vorschau, geändert wird noch nichts.": "After choosing you first see a preview; nothing is changed yet.",
  "Regen jetzt in mm/h (nicht die Tagesmenge), für den Wetterschutz (Regen).": "Current rain in mm/h (not the daily amount), for weather protection (rain).",
  "Zum Beispiel ein Binärsensor eines Rauchmelders oder Windwächters.": "For example a binary sensor of a smoke detector or wind monitor.",
  "Aus: Die Obergrenze einer aktiven Grenze/Sperre gilt auch beim Alarm.": "Off: the upper limit of an active limit/lock also applies during the alarm.",
  "Es gab nichts zu ändern, alles ist schon so wie in der Sicherung.": "Nothing to change, everything already matches the backup.",
  "Liegt die Tageslänge zwischen den beiden Werten, entscheidet die 7-Tage-Durchschnittstemperatur: ab dieser Schwelle ist Sommer.": "If the day length is between the two values, the 7-day average temperature decides: from this threshold it is summer.",
  "Ab dieser Tageslänge (Sonnenaufgang bis ‑untergang) ist Sommer.": "From this day length (sunrise to sunset) it is summer.",
  "Alle wiederhergestellten Rollläden starten im Probebetrieb.": "All restored roller shutters start in trial mode.",
  "Überstimmt „darf nicht unter … zufahren“ einer Grenze/Sperre": "Overrides a limit/lock's “must not close below …”",
  "Überstimmt „darf nicht über … auffahren“ einer Grenze/Sperre": "Overrides a limit/lock's “must not open above …”",
  "So weit muss die gemeldete Position ohne Befehl springen.": "The reported position must jump this far without a command.",
  "So lange je Fahrt des anderen Covers (hin und zurück).": "This long per movement of the other cover (there and back).",
  "Bestimmt regionale Feiertage (z. B. Fronleichnam).": "Determines regional holidays.",
  "Ein älterer Blitz zählt nicht mehr als Gewitter.": "An older lightning strike no longer counts as a thunderstorm.",
  "Gilt für Zufahren und Entspannen. 0 = sofort.": "Applies to closing and relaxing. 0 = immediately.",
  "Damit alte Blitze nicht als Gewitter zählen.": "So that old strikes do not count as a thunderstorm.",
  "Erscheint im Protokoll und in der Diagnose.": "Shown in the log and in diagnostics.",
  "Zweistelliger Ländercode, z. B. DE, AT, CH.": "Two-letter country code, e.g. DE, AT, CH.",
  "✓ Geschickt – kommt sie auf dem Handy an?": "✓ Sent – does it arrive on your phone?",
  "Ältere Tage werden gelöscht. Vorgabe: 30.": "Older days are deleted. Default: 30.",
  "In km, für den Wetterschutz (Gewitter).": "In km, for weather protection (thunderstorm).",
  "Der vorherige Stand wird zurückgeholt …": "Bringing back the previous state …",
  "In km/h, für den Wetterschutz (Sturm).": "In km/h, for weather protection (storm).",
  "So kann nicht wiederhergestellt werden": "Cannot restore like this",
  "Die Datei ist keine lesbare Sicherung.": "The file is not a readable backup.",
  "Die Datei kann nicht verwendet werden": "The file cannot be used",
  "Bis zu dieser Tageslänge ist Winter.": "Up to this day length it is winter.",
  "Zahnrad-Einstellungen schließen nach": "Close gear settings after",
  "Aus einer Sicherung wiederherstellen": "Restore from a backup",
  "Es gibt nichts rückgängig zu machen.": "There is nothing to undo.",
  "Letztes Wiederherstellen rückgängig": "Undo last restore",
  "Überstimmt die Fenster-Einstellung": "Overrides the window setting",
  "Kommt auch in der Ruhezeit sofort.": "Also sent immediately during quiet hours.",
  "Gilt für alle Rollläden gemeinsam.": "Applies to all roller shutters together.",
  "Was soll wiederhergestellt werden?": "What should be restored?",
  "0 % = ganz zu, 100 % = ganz auf.": "0 % = fully closed, 100 % = fully open.",
  "Einstellungen für alle Rollläden": "Settings for all roller shutters",
  "Modus der Gruppe (abgeschaltet)": "Mode of the group (switched off)",
  "Dieselbe Meldung höchstens alle": "Same message at most every",
  "Hitzeschutz nach einem Neustart": "Heat protection after a restart",
  "Der vorherige Stand ist zurück.": "The previous state is back.",
  "Noch keine Rollläden angelegt.": "No roller shutters created yet.",
  "Frost: schnelle Wiederholungen": "Frost: quick retries",
  "Entität wählen": "Choose an entity",
  "Der Schalter „Probebetrieb“ ist noch nicht angelegt. Bitte kurz warten und die Seite neu laden.": "The “Trial mode” switch has not been created yet. Please wait a moment and reload the page.",
  "Verzögerung in der Startphase": "Delay during start-up phase",
  "Nachmeldungen nach Fahrtende": "Late reports after movement end",
  "Späte Positionsmeldungen bis": "Late position reports up to",
  "Positionssprünge ohne Befehl": "Position jumps without a command",
  "Sichern und Wiederherstellen": "Backup and restore",
  "0 = keine Sonderbehandlung.": "0 = no special treatment.",
  "Erkennung der Handbedienung": "Detecting manual operation",
  "+ Alarm-Eingang hinzufügen": "+ Add alarm input",
  "Abstand zwischen Rollläden": "Gap between roller shutters",
  "Frost: verzögerte Versuche": "Frost: delayed attempts",
  "Einstellungen gespeichert.": "Settings saved.",
  "Noch zu tun": "Still to do",
  "Dieser Modus ist ausgeschaltet („Modus aktiv“ im Reiter „Allgemein“): Er hat keinen Schalter und wird nicht ausgewertet. Seine Einstellungen sind ausgegraut.": "This mode is switched off (“Mode active” in the “General” tab): it has no switch and is not evaluated. Its settings are greyed out.",
  "Probebetrieb beenden": "End trial mode",
  "Probebetrieb einschalten": "Switch on trial mode",
  "Probebetrieb: an – der Rollladen berechnet nur und fährt nicht. Beenden geht erst, wenn die Antriebswerte bekannt sind (Reiter „Testen“, Messfahrt).": "Trial mode: on – the roller shutter only calculates and does not move. It can be ended once the drive values are known (tab “Test”, measurement run).",
  "Probebetrieb: an – der Rollladen berechnet nur und fährt nicht.": "Trial mode: on – the roller shutter only calculates and does not move.",
  "Probebetrieb: aus – der Rollladen fährt nach seinen Modi.": "Trial mode: off – the roller shutter moves according to its modes.",
  "Probebetrieb eingeschaltet.": "Trial mode switched on.",
  "Probebetrieb beendet – der Rollladen fährt jetzt nach seinen Modi.": "Trial mode ended – the roller shutter now moves according to its modes.",
  "– der Probebetrieb kann beendet werden.": "– trial mode can be ended.",
  "Ohne eigene Fensterzustände gilt das Fenster als offen, sobald irgendein Sensor „offen“ oder „gekippt“ meldet. Mit eigenen Zuständen gilt es als geschlossen, wenn keiner davon zutrifft; ein Zustand ohne Bedingung trifft nie zu.": "Without states of your own, the window counts as open as soon as any sensor reports “open” or “tilted”. With states of your own, it counts as closed when none of them applies; a state without a condition never applies.",
  "Eigene Fensterzustände festlegen": "Define your own window states",
  "(optional, z. B. „Gekippt“ anders behandeln)": "(optional, e.g. treat “Tilted” differently)",
  "Auf dieser Seite: <b>Messfahrt</b> – misst, wie der Antrieb meldet und wie lange er fährt; der Rollladen fährt dabei wirklich. <b>Vorschau</b> – rechnet nur und fährt nicht. Der <b>Probebetrieb</b> (der Rollladen fährt nicht von selbst) ist etwas anderes: ein Schalter am Gerät, in der Karte oder in der Verwaltungs-Karte.": "On this page: <b>Measurement run</b> – measures how the drive reports and how long it runs; the shutter really moves. <b>Preview</b> – only calculates and does not move. The <b>trial mode</b> (the shutter does not move on its own) is something else: a switch on the device, in the card or in the administration card.",
  "(normalerweise ermittelt die Messfahrt das)": "(normally the measurement run determines this)",
  "Standardposition (Pflicht)": "Default position (required)",
  "Pflicht. Die Position, auf der der Rollladen steht, wenn kein Modus etwas anderes will, z. B. tagsüber nach dem Auffahren. 100 % = ganz auf, so wird niemand ausgesperrt.": "Required. The position the roller shutter stays at when no mode wants anything else, e.g. during the day after opening. 100 % = fully open, so nobody is locked out.",
  "Der Assistent stellt kurze Fragen, in der Regel etwa 5 Minuten. Angelegt wird erst ganz am Ende mit „Anlegen“; bis dahin kannst du jederzeit zurück. Eine Regel, die dem Rollladen sagt, was er tun soll (z. B. Zeit, Hitzeschutz, Wetterschutz), heißt hier „Modus“; der Assistent fragt sie der Reihe nach ab.": "The assistant asks short questions, usually about 5 minutes. Nothing is created until the very end with “Create”; until then you can go back at any time. A rule that tells the roller shutter what to do (e.g. time, heat protection, weather protection) is called a “mode” here; the assistant asks about them one by one.",
  "kein Fenstersensor eingerichtet": "no window sensor set up",
  "💡 Weitere Rollläden gehen schneller: „+ Nächster Rollladen“ und dort „Wie …“ mit diesem Rollladen als Vorlage wählen. Du gehst dieselben Schritte schon ausgefüllt durch und änderst nur Name und Cover.": "💡 More shutters go faster: choose “+ Next roller shutter” and then “Like …” with this shutter as a template. You go through the same steps already filled in and only change name and cover.",
  "Messfahrt fehlt": "Measurement run missing",
  "– so weiß Shuttermind, wie der Antrieb meldet und wie lange er fährt.": "– so Shuttermind learns how the drive reports and how long it runs.",
  "Zur Messfahrt": "To the measurement run",
  "Antriebswerte bekannt": "Drive values known",
  "– der Probebetrieb kann ausgeschaltet werden (am Gerät, in der Karte oder in der Verwaltungs-Karte).": "– trial mode can be switched off (on the device, in the card or in the administration card).",
  "Jetzt einstellen": "Set it now",
  "Außentemperatur wählen: Hitzeschutz, Jahreszeit und Frost-Schutz brauchen sie.": "Choose the outdoor temperature: heat protection, season and frost protection need it.",
  "Bundesland wählen: für regionale Feiertage im Zeit-Modus und im Sonderzeitraum.": "Choose the federal state: for regional public holidays in Time mode and in special periods.",
  "Temperatur und Helligkeit": "Temperature and brightness",
  "Experimentelle Funktionen": "Experimental features",
  "z. B. Rauchmelder, Sturm": "e.g. smoke detector, storm",
  "Betrifft diese Rollläden": "Applies to these roller shutters",
  "erst einen Dienst wählen": "choose a service first",
  "Helligkeit muss anhalten": "Brightness must persist",
  "Zeit des letzten Blitzes": "Time of last lightning",
  "Anderes Cover beobachten": "Observe another cover",
  "Keine Modi eingerichtet": "No modes set up",
  "Probenachricht schicken": "Send test message",
  "Ruhezeit und Häufigkeit": "Quiet hours and frequency",
  "Sicherung herunterladen": "Download backup",
  "Position bei Auslösung": "Position when triggered",
  "Wetterschutz-Schwellen": "Weather protection thresholds",
  "Standort und Feiertage": "Location and holidays",
  "Blitz zählt höchstens": "Lightning counts at most",
  "Winter bis Tageslänge": "Winter up to day length",
  "Protokoll aufbewahren": "Keep log for",
  "Zurück zur Übersicht": "Back to overview",
  "Warnsensor entfernen": "Remove warning sensor",
  "Noch keine Rollläden": "No roller shutters yet",
  "Lamellen (Jalousien)": "Slats (venetian blinds)",
  "– nicht festgelegt –": "– not set –",
  "🔔 Alarme & Meldungen": "🔔 Alarms & messages",
  "Sommer ab Tageslänge": "Summer from day length",
  "Position prüfen nach": "Check position after",
  "Freigeben erst nach": "Release only after",
  "Ausfall melden nach": "Report outage after",
  "Temperatur-Schwelle": "Temperature threshold",
  "Sensor-Faktor (Lux)": "Sensor factor (lux)",
  "Noch keine Gruppe.": "No group yet.",
  "Auslösen erst nach": "Trigger only after",
  "Benachrichtigungen": "Notifications",
  "Frost: erste Pause": "Frost: first pause",
  "wird überschrieben": "will be overwritten",
  "Entitäten zuordnen": "Assign entities",
  "Wiederhergestellt.": "Restored.",
  "Eingang (Entität)": "Input (entity)",
  "Alarm bei Zustand": "Alarm on state",
  "Niederschlagsrate": "Precipitation rate",
  "Startphase dauert": "Start-up phase lasts",
  "wird neu angelegt": "will be created",
  "Modus der Gruppe": "Mode of the group",
  "wird geschickt …": "sending …",
  "Dashboard-Karten": "Dashboard cards",
  "nicht ausgewählt": "not selected",
  "Wiederherstellen": "Restore",
  "– bitte wählen –": "– please choose –",
  "Außentemperatur": "Outdoor temperature",
  "Sturm und Regen": "Storm and rain",
  "Blitzentfernung": "Lightning distance",
  "Wetterwarnungen": "Weather warnings",
  "Alarm-Eingänge": "Alarm inputs",
  "Wiederholungen": "Retries",
  "📡 Fahrbefehle": "📡 Move commands",
  "Wetterstation": "Weather station",
  "Zurück binnen": "Back within",
  "Expertenmodus": "Expert mode",
  "– so lassen –": "– leave as is –",
  "Erneut laden": "Reload",
  "Ruhezeit von": "Quiet hours from",
  "Ruhezeit bis": "Quiet hours until",
  "⚙️ Allgemein": "⚙️ General",
  "Messfahrt": "Measurement run",
  "Aufbewahrung": "Retention",
  "Probebetrieb": "Trial mode",
  "▼ niedriger": "▼ lower",
  "📜 Protokoll": "📜 Log",
  "Hagelsensor": "Hail sensor",
  "Fahrbefehle": "Move commands",
  "Darstellung": "Display",
  "Stopp-Probe: Schritt": "Stop test: step",
  "Bleibt ein Rollladen mit Bedienung am Antrieb vor seinem Ziel stehen, fährt Shuttermind so viel weiter, um Handstopp und Hindernis zu unterscheiden: Folgt er, war er nur angehalten, und Shuttermind fährt zurück und wertet es als Handbedienung. Kommt er nicht weiter, ist es ein Hindernis. 0 = aus. Die Probe fährt auch bei Frost; erst wenn sie nicht weiterkommt, gilt der Frostfall.": "If a roller shutter with operation at the drive stops short of its target, Shuttermind moves this far on to tell a hand stop from an obstacle: if it follows, it was only stopped, and Shuttermind moves back and counts it as manual operation. If it does not get further, it is an obstacle. 0 = off. The test also runs when it is freezing; only if it does not get further does the frost case apply.",
  "Weitere Feineinstellungen (z. B. Pausen, Mindeständerung, Symbole) sind ausgeblendet und stehen im Expertenmodus bereit: ⚙ Einstellungen → Reiter „Allgemein“ → Karte „Darstellung“.": "More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.",
  "unverändert": "unchanged",
  "Ja, fahren": "Yes, move",
  "Bearbeiten": "Edit",
  "🩺 Diagnose": "🩺 Diagnostics",
  "Bundesland": "State / region",
  "Jahreszeit": "Season",
  "Lux-Sensor": "Lux sensor",
  "Hinweis ab": "Hint from",
  "Beobachten": "Observe",
  "Mehr dazu": "More",
  "Rollläden": "Roller shutters",
  "Rollladen": "Roller shutter",
  "Jalousien": "Venetian blinds",
  "Entfernen": "Remove",
  "Freigeben": "Release",
  "Abbrechen": "Cancel",
  "Speichern": "Save",
  "🌤️ Wetter": "🌤️ Weather",
  "💾 Sichern": "💾 Backup",
  "Frost bis": "Frost up to",
  "Sprung ab": "Jump from",
  "weglassen": "omit",
  "Markisen": "Awnings",
  "Jalousie": "Venetian blind",
  "Auslösen": "Trigger",
  "Windböen": "Wind gusts",
  "Gewitter": "Thunderstorm",
  "Sprüngen": "jumps",
  "Zeitraum": "Period",
  "Weniger": "Less",
  "zentral": "central",
  "Löschen": "Delete",
  "Markise": "Awning",
  "Gruppen": "Groups",
  "▲ höher": "▲ higher",
  "Status": "Status",
  "An wen": "To whom",
  "Zurück": "Back",
  "Aktiv": "Active",
  "Regel": "Rule",
  "Modus": "Mode",
  "Hagel": "Hail",
  "Nein": "No",
  "Name": "Name",
  "Min.": "min",
  "Wann": "When",
  "Land": "Country",
  "Std.": "h",
  "Sek.": "s",
  "Tage": "days",
  "🧩 Modi ({n})": "🧩 Modes ({n})",
  "{n} ausgeblendeter Hinweis": "{n} hidden hint",
  "{n} ausgeblendete Hinweise": "{n} hidden hints",
  "Bitte prüfen": "Please check",
  "(gespeichert werden kann trotzdem)": "(you can save anyway)",
  "Hinweis konnte nicht eingeblendet werden": "Hint could not be shown",
  "Hinweis konnte nicht ausgeblendet werden": "Hint could not be hidden",
  "Antriebswerte unvollständig:": "Drive values incomplete:",
  "Position anfahrbar": "Position can be set",
  "Am einfachsten mit der Messfahrt (Reiter „Testen“) ermitteln und die Vorschläge übernehmen. Solange etwas offen ist, lässt sich der Probebetrieb nicht ausschalten.": "Easiest to determine with the measurement run (“Test” tab) and accept its suggestions. As long as something is open, trial mode cannot be switched off.",
  "– noch offen (Messfahrt) –": "– still open (measurement run) –",
  "Ja": "Yes",
  "(Pflicht)": "(required)",
  "Pflicht, weil der Antrieb nicht „öffnet/schließt“ meldet.": "Required because the drive does not report “opening/closing”.",
  "Für Antriebe, deren Position nur in Abständen abgefragt wird (z. B. FRITZ!Box alle 30 Sekunden): So lange kommt die Rückmeldung später. Shuttermind rechnet Meldungen dann so lange länger zur eigenen Fahrt (statt Handbedienung) und prüft das Ziel entsprechend später. 0 = Rückmeldung sofort.": "For drives whose position is only polled at intervals (e.g. FRITZ!Box every 30 seconds): feedback arrives this much later. Shuttermind then counts reports as its own movement that much longer (instead of manual operation) and checks the target accordingly later. 0 = immediate feedback.",
  "Richtung invertiert (0 % = ausgefahren)": "Direction inverted (0 % = extended)",
  "Richtung invertiert (0 % = offen)": "Direction inverted (0 % = open)",
  "Nur für Antriebe, bei denen 0 % „ausgefahren“ bedeutet. Shuttermind rechnet dann um.": "Only for drives where 0 % means “extended”. Shuttermind then converts.",
  "Nur für Antriebe, bei denen 0 % „offen“ bedeutet. Shuttermind rechnet dann um.": "Only for drives where 0 % means “open”. Shuttermind then converts.",
  "So lange braucht der Rollladen von ganz zu bis ganz auf. Bei Teilfahrten wird anteilig gerechnet.": "Time the roller shutter needs from fully closed to fully open. Partial movements are calculated proportionally.",
  "Antrieb und Rückmeldung": "Drive and feedback",
  "Fahrzeiten": "Travel times",
  "Pausen und Schutz": "Pauses and protection",
  "Nach einem Neustart": "After a restart",
  "Kein Wetterschutz eingerichtet: Shuttermind reagiert bei diesem Behang nicht auf Sturm, Hagel oder Regen. Ist das nötig, füge im Reiter „Modi“ den Modus „Wetterschutz“ hinzu. Manche Antriebe haben bereits selbst einen Windschutz.": "No weather protection set up: Shuttermind does not react to storm, hail or rain for this roller shutter. If needed, add the “Weather protection” mode in the “Modes” tab. Some drives already have their own wind protection.",
  "<b>Behang: Jalousie / Raffstore (experimentell)</b>, nachträglich nicht änderbar. Die Höhe zählt wie beim Rollladen (<b>100 % = ganz oben</b>), die Lamellen wie in Home Assistant (<b>0 % = geschlossen, 100 % = offen</b>).<br> Außen (Raffstore) geht der Wetterschutz allem vor und fährt ganz hoch.": "<b>Type: venetian blind / raffstore (experimental)</b>, cannot be changed later. Height counts as for roller shutters (<b>100 % = all the way up</b>), slats as in Home Assistant (<b>0 % = closed, 100 % = open</b>).<br> Outside (raffstore), weather protection comes before everything and drives all the way up.",
  "<b>Behang: Markise (experimentell)</b>, nachträglich nicht änderbar. Die Zahlen gelten wie in Home Assistant: <b>0 % = eingefahren, 100 % = ganz ausgefahren</b>.": "<b>Type: awning (experimental)</b>, cannot be changed later. The numbers are as in Home Assistant: <b>0 % = retracted, 100 % = fully extended</b>.",
  "Dieses Cover meldet sich als Markise. Lege es dann über „+ Markise“ an.": "This cover reports itself as an awning. Then create it with “+ Awning”.",
  "Probebetrieb schaltest du am Gerät, in der Karte oder in der Verwaltungs-Karte.": "Switch trial mode on the device, in the card or in the administration card.",
  "Sperre": "Lock",
  "(optional)": "(optional)",
  "Ein Schalter oder Sensor aus Home Assistant (eine „Entität“), der das automatische Fahren stoppt.": "A switch or sensor from Home Assistant (an \"entity\") that stops automatic movement.",
  "Wenn": "If",
  "oder": "or",
  "und": "and",
  "zu": "closed",
  "gekippt": "tilted",
  "ist": "is",
  "Aus den Sensoren werden benannte Zustände, z. B. „Offen“ und „Gekippt“. Die Liste wird von oben nach unten geprüft, der erste Treffer gilt (so legst du fest, welcher Sensor „führt“). Trifft keiner zu, gilt „geschlossen“. Was bei einem Zustand passieren soll, stellst du direkt hier ein; in jedem Modus kannst du es mit „Standard“ übernehmen oder etwas Eigenes festlegen.": "The sensors form named states, e.g. “Open” and “Tilted”. The list is checked from top to bottom, the first match applies (this is how you set which sensor “leads”). If none matches, “closed” applies. You set what happens in a state right here; in every mode you can take it over with “Default” or set something of its own.",
  "Ohne eigene Zustände gilt die Einstellung oben für jedes offene oder gekippte Fenster.": "Without own states the setting above applies to every open or tilted window.",
  "gilt immer, wenn keiner der Zustände oben zutrifft. Dann ändert sich nichts.": "applies whenever none of the states above matches. Then nothing changes.",
  "gilt, wenn kein Sensor offen oder gekippt meldet. Dann ändert sich nichts.": "applies when no sensor reports open or tilted. Then nothing changes.",
  "Auch bei ausgeschalteter Automatik": "Also with automation off",
  "Ist der Automatik-Schalter aus, sind die Modi stumm. Mit diesem Haken wirkt die Fenster-Einstellung trotzdem (z. B. eine offene Balkontür fährt immer auf 100 %).": "With the automation switch off the modes are silent. With this option the window setting still works (e.g. an open balcony door always moves to 100 %).",
  "Wartezeit gegen Doppelmeldungen": "Wait against double reports",
  "Verhindert, dass kurzes Kippen oder Wackeln sofort den Rollladen bewegt.": "Prevents brief tilting or rattling from moving the roller shutter right away.",
  "Dieser Rollladen hat schon einen eigenen Modus „{modus}“ – beide gelten, die Reihenfolge entscheidet.": "This roller shutter already has its own “{modus}” mode – both apply, the order decides.",
  "Kopiert ihn mit den Anpassungen als eigenen Modus „… (eigen)“ an diese Stelle; der Gruppenmodus gilt hier dann nicht mehr, Änderungen an der Gruppe wirken auf die Kopie nicht.": "Copies it with the adjustments as an own mode “… (own)” to this place; the group mode then no longer applies here, changes to the group do not affect the copy.",
  "wirkt unabhängig vom Platz": "works regardless of position",
  "angepasst": "adjusted",
  "Die Reihenfolge ist die Priorität: Wollen mehrere Modi gleichzeitig etwas, gewinnt der oberste. Wollen alle Modi nichts (oder pausieren sie bei offenem Fenster), gilt die Standardposition. Grenzen/Sperren wirken zusätzlich als Mindest-/Höchstgrenze.": "The order is the priority: if several modes want something at once, the topmost wins. If no mode wants anything (or they pause with the window open), the default position applies. Limit/locks additionally act as minimum/maximum limits.",
  "Violett: Regeln aus Gruppen – sie sind Teil dieser Liste, also zählt auch hier die Reihenfolge. Frei verschiebbar, über „gilt hier“ nur für diesen Rollladen abschaltbar; geändert wird die Regel selbst in der Gruppe und wirkt dann für alle Mitglieder. Über „Manuell“ gilt eine Regel auch gegen deine Hand.": "Purple: rules from groups – they are part of this list, so the order counts here too. Freely movable, can be switched off for this roller shutter only via “applies here”; the rule itself is changed in the group and then affects all members. Above “Manual” a rule also applies against your hand.",
  "Gilt, wenn kein Modus etwas will oder alle pausieren (nur bei Automatik an).": "Applies when no mode wants anything or all pause (only with automation on).",
  "{plan}: zufahren ab {zeit} Uhr auf {position} %": "{plan}: close from {zeit} to {position} %",
  ", ab {wann} wieder auf {position} %": ", from {wann} back to {position} %",
  ", ab {wann} Standardposition ({standard} %)": ", from {wann} default position ({standard} %)",
  "Standard ({s} Sek.)": "Default ({s} s)",
  "Standard des Rollladens": "Roller shutter default",
  "Standard (wie im Reiter „Fenster“)": "Default (as on the “Window” tab)",
  "Nichts ändern": "Change nothing",
  "Feste Position fahren": "Move to fixed position",
  "Mindestposition halten": "Keep minimum position",
  "Modus pausieren": "Pause mode",
  "Hier passiert bei diesem Zustand nichts. Ein einzelner Modus kann trotzdem etwas Eigenes festlegen.": "Nothing happens in this state. A single mode can still set something of its own.",
  "Hier passiert bei offenem Fenster nichts. Ein einzelner Modus kann trotzdem etwas Eigenes festlegen.": "Nothing happens with the window open. A single mode can still set something of its own.",
  "Es gilt, was du im Reiter „Fenster“ für diesen Zustand eingestellt hast (Feste Position, Mindestposition oder nichts).": "What you set for this state on the “Window” tab applies (fixed position, minimum position or nothing).",
  "Der Modus fährt, egal ob das Fenster offen ist.": "The mode moves regardless of whether the window is open.",
  "Der Rollladen darf nicht weiter zufahren als diese Position (Lüftungsspalt, z. B. 50 %). Fährt der Modus weiter zu, wird er auf diese Position begrenzt.": "The roller shutter must not close further than this position (ventilation gap, e.g. 50 %). If the mode closes further, it is limited to this position.",
  "Solange das Fenster offen ist, tut dieser Modus nichts. Ein anderer Modus oder die Standardposition übernimmt.": "While the window is open this mode does nothing. Another mode or the default position takes over.",
  "Bei offenem Fenster fährt der Rollladen stattdessen auf diese feste Position (z. B. 100 % = ganz auf, damit niemand ausgesperrt wird).": "With the window open the roller shutter moves to this fixed position instead (e.g. 100 % = fully open so nobody gets locked out).",
  "Bei „{zustand}“": "When “{zustand}”",
  "Gilt bei jedem Rollladen der Gruppe für jedes offene oder gekippte Fenster – die Gruppe kennt die Fensterzustände der einzelnen Rollläden nicht. „Standard“ übernimmt, was der jeweilige Rollladen im Reiter „Fenster“ eingestellt hat.": "Applies to every open or tilted window of each roller shutter in the group – the group does not know the window states of the individual roller shutters. “Default” takes over what each roller shutter has set on its “Window” tab.",
  "Winter- und Sommer-Plan können es in ihrem Reiter überschreiben.": "Winter and summer schedule can override it on their tab.",
  "Was soll dieser Modus tun, wenn ein Fenster offen oder gekippt ist?": "What should this mode do when a window is open or tilted?",
  "Das gilt für alle Pläne, die kein eigenes Verhalten haben.": "This applies to all schedules that have no behaviour of their own.",
  "„Standard“ übernimmt, was im Reiter „Fenster“ eingestellt ist. Legst du dort eigene Fensterzustände an, kannst du hier jeden einzeln einstellen.": "“Default” takes over what is set on the “Window” tab. If you create your own window states there, you can set each one here.",
  "Was soll dieser Modus tun, wenn ein Fenster offen ist? Das gilt für alle Pläne, die kein eigenes Verhalten haben – Winter- und Sommer-Plan können es in ihrem Reiter überschreiben (auch getrennt für die Alternative Position). Jeder Fensterzustand aus dem Reiter „Fenster“ steht hier einzeln. „Standard“ übernimmt, was dort für den Zustand eingestellt ist.": "What should this mode do when a window is open? This applies to all schedules without behaviour of their own – winter and summer schedule can override it on their tab (also separately for the alternative position). Every window state from the “Window” tab is listed here. “Default” takes over what is set there for the state.",
  "Was soll dieser Modus tun, wenn ein Fenster offen ist? Jeder Fensterzustand aus dem Reiter „Fenster“ steht hier einzeln. „Standard“ übernimmt, was dort für den Zustand eingestellt ist (Feste Position oder Mindestposition); mit den anderen Möglichkeiten legst du für diesen Modus etwas Eigenes fest.": "What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.",
  "Gilt nur, solange im {name}-Plan die Alternative Position gefahren wird (Bedingung erfüllt). Sonst gilt das Verhalten des Plans.": "Applies only while the {name} schedule drives the alternative position (condition met). Otherwise the schedule's behaviour applies.",
  "Solange im {name}-Plan die Alternative Position gefahren wird, gilt dasselbe Verhalten wie sonst im Plan. Du kannst hier ein eigenes festlegen, z. B. bei der Alternative trotz offenem Fenster weiterfahren.": "While the {name} schedule drives the alternative position, the same behaviour as otherwise in the schedule applies. You can set your own here, e.g. keep moving for the alternative despite an open window.",
  "Gilt nur, solange der {name}-Plan aktiv ist; das allgemeine Verhalten des Modus (Reiter „Allgemein“) wird in dieser Zeit nicht beachtet.": "Applies only while the {name} schedule is active; the mode's general behaviour (“General” tab) is ignored during that time.",
  "Im {name}-Plan gilt das allgemeine Verhalten des Modus (Reiter „Allgemein“). Du kannst hier ein eigenes festlegen, z. B. im Sommer bei offenem Fenster weiter zufahren, im Winter aber pausieren.": "In the {name} schedule the mode's general behaviour (“General” tab) applies. You can set your own here, e.g. keep closing with an open window in summer but pause in winter.",
  "Verhalten bei offenem Fenster – Alternative Position ({name})": "Behaviour with the window open – alternative position ({name})",
  "Verhalten bei offenem Fenster – {name}-Plan": "Behaviour with the window open – {name} schedule",
  "„{name}“ wurde inzwischen anderswo gespeichert (z. B. „Gilt für“ oder die Reihenfolge in einer Gruppe). Trotzdem mit diesem Stand überschreiben?": "“{name}” has meanwhile been saved elsewhere (e.g. “Applies to” or the order in a group). Overwrite with this state anyway?",
  "„{name}“ wirklich löschen?": "Really delete “{name}”?",
  "Löschen fehlgeschlagen": "Deleting failed",
  "Anderes Cover gewählt": "Different cover selected",
  "(bisher {cover}).": "(previously {cover}).",
  "Diese Einstellungen gehören zum alten Antrieb, bitte unter „Antriebswerte“ prüfen:": "These settings belong to the old drive, please check under “Drive values”:",
  "Für den alten Antrieb ist nichts Besonderes eingestellt (keine Fahrzeiten, Antriebswerte offen, nicht invertiert).": "Nothing special is set for the old drive (no travel times, behaviour open, not inverted).",
  "Antriebswerte leeren": "Clear drive values",
  "Leert Fahrzeiten, Verzögerung, Fähigkeiten und „Wie wird dieser Rollladen bedient?“ des alten Antriebs. Danach die Messfahrt durchführen.": "Clears travel times, delay, capabilities and “How is this roller shutter operated?” of the old drive. Then run the measurement run.",
  "Nach dem Speichern in den Probebetrieb schalten": "Switch to trial mode after saving",
  "Dann fährt nichts, bis du alles geprüft und den Probebetrieb wieder ausgeschaltet hast.": "Then nothing moves until you have checked everything and switched trial mode off again.",
  "Wähle zuerst das Cover aus – dann zeigt Shuttermind hier, was es kann.": "Choose the cover first – then Shuttermind shows here what it can do.",
  "von dir festgelegt: ja": "set by you: yes",
  "von dir festgelegt: nein": "set by you: no",
  "Auffahren": "Opening",
  "Zufahren": "Closing",
  "Home Assistant meldet für „{entity}“ (aktuell „{zustand}“, {position}):": "Home Assistant reports for “{entity}” (currently “{zustand}”, {position}):",
  "„öffnet/schließt“ erkennt Shuttermind bei der nächsten Fahrt. Steht hier danach noch immer „noch nicht gesehen“, meldet der Antrieb es nicht: dann unten die Fahrzeit eintragen.": "Shuttermind detects “opening/closing” during the next movement. If “not seen yet” is still shown afterwards, the drive does not report it: then enter the travel time below.",
  "Ohne Fahrstatus und ohne Fahrzeit erkennt Shuttermind laufende Fahrten nicht: Das Raum-Cover zeigt dann nie „öffnet/schließt“ und Handbedienung am Cover wird schlechter erkannt. Trage unten die Fahrzeit ein.": "Without movement status and travel time Shuttermind does not detect running movements: the room cover then never shows “opening/closing” and manual operation on the cover is detected less well. Enter the travel time below.",
  "Bei Türen kannst du dich aussperren:": "With doors you can lock yourself out:",
  "Ohne Einstellung fährt der Rollladen auch bei offener Tür zu – durch die Automatik (jeder Modus auf „Standard“), eine Gruppenfahrt oder den Wandtaster „Zu“.": "Without a setting the roller shutter also closes with the door open – by automation (every mode on “Default”), a group movement or the “Close” wall button.",
  "Der Hitzeschutz kommt tagsüber nicht zum Zug:": "Heat protection never gets its turn during the day:",
  "Der Zeit-Modus steht über ihm und fährt aktiv auf, damit gilt seine Position den ganzen Tag. Schieb den Hitzeschutz über den Zeit-Modus oder schalte das aktive Auffahren ab.": "The time mode is above it and actively opens, so its position applies all day. Move heat protection above the time mode or switch off active opening.",
  "Solange der Probebetrieb an ist, berechnet Shuttermind alles und zeigt es im Status an, schickt aber KEINE Fahrbefehle. Ideal zum Prüfen, bevor es ernst wird. Das ist nur der Startwert für einen neuen Rollladen: Bei einem schon laufenden Rollladen wirkt eine Änderung hier nicht (auch nicht nach einem Neustart). Dafür gilt der Schalter „Probebetrieb“ am Gerät, in der Karte oder in der Verwaltungs-Karte.": "While trial mode is on, Shuttermind calculates everything and shows it in the status but sends NO commands. Ideal for checking before it gets serious. This is only the start value for a new roller shutter: changing it has no effect on a roller shutter already running (not even after a restart). For that, use the “Trial mode” switch on the device, in the card or in the administration card.",
  "Im Zweifel die Auswahl so lassen: Die Messfahrt findet es später heraus. „Nur über Home Assistant“: Der Rollladen wird nur über Karten, Gruppen, Wandschalter, Automationen und Home Assistant gesteuert. „Auch am Antrieb selbst“: Der Rollladen hat eigene Bedienmöglichkeiten (Funkfernbedienung, Taster am Motor, Hersteller-App); jede Bewegung ohne Befehl von Shuttermind zählt als Handbedienung und kann bei Festfrieren oder Hindernis fälschlich anschlagen. Die Messfahrt kann das später ermitteln.": "How the roller shutter is operated; if unsure, leave the choice as it is: the measurement run finds out later. “Only via Home Assistant”: the roller shutter is controlled only through cards, groups, wall switches, automations and Home Assistant. “Also on the drive itself”: the roller shutter has controls of its own (radio remote, button on the motor, manufacturer app); every movement without a Shuttermind command counts as manual operation and can trigger wrongly when frozen or blocked. The measurement run can determine this later.",
  "Steht der Rollladen nach dem Neustart um mehr als so viele Prozent anders als zuletzt gefahren (Stromausfall, falscher Zustand des Antriebs, von Hand verstellt), fährt die Automatik ihn neu auf das berechnete Ziel. 100 = aus. Ohne Positionsmeldung des Antriebs wird nichts korrigiert.": "If after the restart the roller shutter differs by more than this many percent from where it was last driven (power failure, wrong drive state, moved by hand), the automation drives it to the calculated target again. 100 = off. Without a position report from the drive nothing is corrected.",
  "So lange wartet der Rollladen nach einem Fahrbefehl, bevor dieser Modus wieder fahren darf – z. B. größer beim Hitzeschutz, damit er nicht ständig hin- und herfährt. Leer = Standard des Rollladens (Reiter „Allgemein“ des Rollladens). Handbedienung ist davon nicht betroffen.": "The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.",
  "Gilt für jedes offene oder gekippte Fenster, solange du keine eigenen Fensterzustände anlegst. Jeder Modus, der bei „Standard“ steht, übernimmt das; mit eigenen Zuständen (unten) kannst du zwischen „Offen“ und „Gekippt“ unterscheiden.": "Applies to every open or tilted window as long as you do not create your own window states. Every mode set to “Default” takes this over; with your own states (below) you can distinguish between “Open” and “Tilted”.",
  "Höchstens so lange fährt die Automatik pro Stunde, danach wartet sie. Nie gebremst: Bedienung von Hand, Wetterschutz, Alarm und Öffnen bei offenem Fenster. Ohne gemessene Fahrzeit zählen 45 Sekunden für den ganzen Weg. 0 = aus.": "The automation drives at most this long per hour, then it waits. Never slowed: manual operation, weather protection, alarm and opening with the window open. Without a measured travel time, 45 seconds count for the full way. 0 = off.",
  "Gilt für Befehle über das Raum-Cover: Kommt ein Befehl zu früh nach dem letzten, wartet er und wird erst nach dem Abstand ausgeführt (bei mehreren gewinnt der letzte). Stopp wird nie verzögert. Leer = kein Abstand.": "For commands via the room cover: a command that comes too soon after the last one waits and runs after the gap (with several, the last wins). Stop is never delayed. Empty = no gap.",
  "Solange sie „on“ ist, fährt Shuttermind diesen Rollladen nicht automatisch (z. B. Schalter „Fenster putzen“). Danach wird nachgeholt. Nur eine Richtung sperren oder mit Bedingung: Modus „Grenze/Sperre“, Art „Sperre“.": "While it is “on”, Shuttermind does not move this roller shutter automatically (e.g. switch “Cleaning windows”). It catches up afterwards. To block only one direction or with a condition: mode “Limit/lock”, type “Block”.",
  "Meldet der Antrieb „öffnet/schließt“? Wenn nicht, nimmt Shuttermind nach einem Fahrbefehl für die Fahrzeit unten eine Fahrt an (Anzeige, Stopp, Positionskontrolle); dann sind Fahrzeiten und Verzögerung Pflicht.": "Does the drive report “opening/closing”? If not, after a command Shuttermind assumes a movement for the travel time below (display, stop, position check); travel times and delay are then required.",
  "An: Die Kachel erscheint nur an den Tagen des Zeitraums (nicht erst im Zeitfenster) – auch wenn „immer sichtbar“ gesetzt ist. Aus: Sie ist immer da, z. B. um den Modus außerhalb des Zeitraums zu schalten.": "On: the tile only appears on the days of the period (not just within the time window) – even if “always visible” is set. Off: it is always there, e.g. to switch the mode outside the period.",
  "An: Der Schalter dieses Modus steht in der Rollladenkarte direkt da (die Gruppenkarte bleibt unberührt). Aus: Er liegt hinter dem Zahnrad. Was du im Karten-Editor ausblendest, bleibt ausgeblendet.": "On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.",
  "Automatisch: lange Tage = Sommer, kurze Tage = Winter; dazwischen entscheidet die 7-Tage-Durchschnittstemperatur. Die Schwellen stellst du unter „Einstellungen für alle Rollläden“ ein.": "Automatic: long days = summer, short days = winter; in between the 7-day average temperature decides. Set the thresholds under “Settings for all roller shutters”.",
  "Nach einem Neustart von Home Assistant fahren Automatik und Wandschalter erst nach dieser Zeit, damit alle Sensoren verfügbar sind. Nach dem Speichern oder Neuladen gilt sie nicht.": "After a restart of Home Assistant, automation and wall switches only act after this time, so that all sensors are available. It does not apply after saving or reloading.",
  "Verschiebt Zeitpunkte nach Sonne oder Uhrzeit, z. B. −15 = eine Viertelstunde früher (zusammen höchstens ±720). Nicht: Zeitpunkte nach Helligkeit und das Ende des Schlummermodus.": "Shifts times by sun or clock, e.g. −15 = a quarter of an hour earlier (at most ±720 in total). Not: times by brightness and the end of slumber mode.",
  "Hierhin fährt der Rollladen, wenn kein Modus etwas will (z. B. morgens nach dem Zufahren). 100 % = ganz offen. Gilt nur, wenn der Automatik-Schalter an ist.": "The roller shutter moves here when no mode wants anything (e.g. in the morning after closing). 100 % = fully open. Only applies while the automation switch is on.",
  "Hier legst du fest, welche Sensoren zu diesem Rollladen gehören. Ein Fenster kann mehrere haben, z. B. Türgriff plus Kontakt je Flügel einer Balkontür.": "Set here which sensors belong to this roller shutter. A window can have several, e.g. door handle plus a contact per wing of a balcony door.",
  "An: Bei ausgeschaltetem Automatik-Schalter ist dieser Modus stumm. Aus: Er wirkt immer (sinnvoll z. B. für Handbedienung oder Sicherheitsfunktionen).": "On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).",
  "Dieser Modus ist noch in Entwicklung und hat noch keine eigenen Einstellungen. Du kannst ihn schon anlegen und einordnen; er meldet vorerst nichts.": "This mode is still in development and has no settings yet. You can already create and order it; it reports nothing for now.",
  "Wartet nach dem Schließen, bevor der Rollladen wieder zufährt – hilfreich, wenn der Griff beim Wechsel von „gekippt“ zu „offen“ kurz „zu“ meldet.": "Waits after closing before the roller shutter closes again – helpful if the handle briefly reports “closed” when changing from “tilted” to “open”.",
  "Kann der Antrieb beliebige Prozentwerte anfahren? Bei „nein“ sind Zwischenwerte (z. B. 30 %) nicht erlaubt. Wird mit der Messfahrt ermittelt.": "Can the drive move to any percentage? With “no”, intermediate values (e.g. 30 %) are not allowed. Determined by the measurement run.",
  "Kachel anklicken, um den Modus anzulegen. Mehrere Modi lassen sich kombinieren; mit der Maus auf einer Kachel steht mehr dazu.": "Click a tile to create the mode. Several modes can be combined; hover over a tile to read more.",
  "Standard für automatische Fahrbefehle dieses Rollladens. Jeder Modus kann einen eigenen Wert festlegen; sonst gilt dieser.": "Default for automatic commands of this roller shutter. Each mode can set its own value; otherwise this applies.",
  "Fein-Einstellungen dafür, wie und wann Befehle an den Rollladen gehen. Die Vorgaben passen für die meisten Antriebe.": "Fine settings for how and when commands go to the roller shutter. The defaults suit most drives.",
  "Gespeichert. Hinweis: Auffahren nach Helligkeit ohne „Spätestens um“ – an sehr trüben Tagen bleibt der Rollladen zu.": "Saved. Note: opening by brightness without “At the latest” – on very dull days the roller shutter stays closed.",
  "Kleinere Positionsänderungen werden nicht gefahren (schont den Motor). Ganz auf/zu wird immer gefahren.": "Smaller position changes are not driven (protects the motor). Fully open/closed is always driven.",
  "An: Die Fenster-Einstellung wirkt auch bei ausgeschalteter Automatik (feste Position wird gefahren, Mindestposition eingehalten). Aus: bei ausgeschalteter Automatik bewegt sich nichts.": "On: the window setting also applies with automation off (fixed position is moved to, minimum position is kept). Off: with automation off nothing moves.",
  "Ist der Modus nicht aktiv, ist er ausgeblendet: er hat keinen Schalter und wird nicht ausgewertet.": "An inactive mode is hidden: it has no switch and is not evaluated.",
  "Gilt auch für die Standardposition und alle Stellen, die noch kein eigenes Lamellen-Feld haben.": "Also applies to the default position and all places that have no slat field of their own.",
  "Wird im Schalter und auf den Karten angezeigt, z. B. Katze, Klimaanlage, Weihnachten, Ostern.": "Shown in the switch and on the cards, e.g. cat, air conditioning, Christmas, Easter.",
  "Die Einstellung ist so gewollt. Der Hinweis erscheint wieder, wenn sich etwas daran ändert.": "The setting is intended. The hint reappears if something about it changes.",
  "Hält der Antrieb auf „Stopp“ wirklich an? Die Messfahrt hält ihn dazu beim Zufahren an.": "Does the drive really stop on “Stop”? The measurement run stops it while closing.",
  "Leer = wie „Name“. Gilt nur in den Karten; Gerät, Entitäten und Panel behalten den Namen.": "Empty = same as “Name”. Applies only in the cards; device, entities and panel keep the name.",
  "0 % = geschlossen, 100 % = offen. Leer = wie unter „Allgemein“ der Jalousie eingestellt.": "0 % = closed, 100 % = open. Empty = as set under “General” of the venetian blind.",
  "Wie heißt der Rollladen, und welche Entität in Home Assistant soll Shuttermind steuern?": "What is the roller shutter called, and which Home Assistant entity should Shuttermind control?",
  "Wann ein Fenster als offen oder geschlossen gilt und ob es auch ohne Automatik wirkt.": "When a window counts as open or closed and whether it also works without automation.",
  "Was bei offenem Fenster passieren soll, stellst du ein, sobald ein Sensor da ist.": "You set what happens with the window open once there is a sensor.",
  "Der Sensor muss so lange „offen“ melden, bevor der Zustand wechselt (0 = sofort).": "The sensor must report “open” this long before the state changes (0 = immediately).",
  "Der Rollladen, wie Home Assistant ihn kennt (eine „Entität“ mit dem Namen cover.…). Shuttermind fährt ihn auf, zu und auf Position.": "The roller shutter as Home Assistant knows it (an \"entity\" named cover.…). Shuttermind opens, closes and moves it to a position.",
  "Noch kein Sensor. Ohne Sensor kennt Shuttermind nur den Zustand „geschlossen“.": "No sensor yet. Without a sensor Shuttermind only knows the state “closed”.",
  "Symbol und Farbe dieses Modus sind fest, damit alle Karten gleich aussehen.": "Symbol and colour of this mode are fixed so that all cards look the same.",
  "Erscheint als Gerätename und in den Entitäten (z. B. „Büro OG“).": "Used as device name and in the entities (e.g. “Office”).",
  "Zufahr-Position (Sommer und Winter). Leer = wie in der Gruppe.": "Closing position (summer and winter). Empty = as in the group.",
  "Noch ohne Funktion – wird in einer der nächsten Stufen ergänzt": "No function yet – will be added later",
  "Entscheidet, ob der Winter- oder der Sommer-Plan benutzt wird.": "Decides whether the winter or the summer schedule is used.",
  "Nur zur Anzeige, z. B. „Fenster“, „Türgriff“, „Flügel links“.": "For display only, e.g. “Window”, “Door handle”, “Left wing”.",
  "Fenster-Einstellung gilt auch bei ausgeschalteter Automatik": "Window setting also applies with automation off",
  "Noch keine Modi. Ohne Modus gilt nur die Standardposition.": "No modes yet. Without a mode only the default position applies.",
  "„on“ oder „sommer“ = Sommer, „off“ oder „winter“ = Winter.": "“on” or “sommer” = summer, “off” or “winter” = winter.",
  "Offenes Fenster: Was gesperrt ist, bleibt auch dann aus.": "Open window: what is blocked stays off even then.",
  "Ein Raffstore (außen) ist Sturm und Hagel ausgesetzt.": "A raffstore (outside) is exposed to storm and hail.",
  "Ein Türgriff-Sensor kann zusätzlich „gekippt“ melden.": "A door handle sensor can additionally report “tilted”.",
  "Noch keine Bedingung – dieser Zustand trifft nie zu.": "No condition yet – this state never applies.",
  "Name des Modus; auch Name des Schalters am Gerät.": "Name of the mode; also the name of the switch on the device.",
  "Griff (zu / gekippt / offen)": "Handle (closed / tilted / open)",
  "Wenn bei einem Modus kein Lamellenwert steht": "When a mode has no slat value",
  "Auffahr-Position. Leer = wie in der Gruppe.": "Opening position. Empty = as in the group.",
  "Nicht gespeicherte Änderungen verwerfen?": "Discard unsaved changes?",
  "Neuen Rollladen im Probebetrieb starten": "Start a new roller shutter in trial mode",
  "Der Sensor am Fenster oder an der Tür.": "The sensor on the window or door.",
  "In den Karten nur im Zeitraum anzeigen": "Show in the cards only during the period",
  "Pause zwischen Fahrten (dieser Modus)": "Pause between movements (this mode)",
  "Wird vom Automatik-Schalter gesteuert": "Controlled by the automation switch",
  "Positionskorrektur nach Neustart ab": "Position correction after restart from",
  "Bei offenem oder gekipptem Fenster": "With the window open or tilted",
  "Pause zwischen Fahrten (Standard)": "Pause between movements (default)",
  "0 % = geschlossen, 100 % = offen.": "0 % = closed, 100 % = open.",
  "Fenster gilt als geschlossen nach": "Window counts as closed after",
  "Motorschutz: Fahrzeit je Stunde": "Motor protection: travel time per hour",
  "Füge zuerst einen Sensor hinzu.": "Add a sensor first.",
  "So arbeitet dieser Modus jetzt": "How this mode works now",
  "Pause zwischen Bedienbefehlen": "Pause between operating commands",
  "Verhalten bei offenem Fenster": "Behaviour with the window open",
  "✓ ja, bei einer Fahrt gesehen": "✓ yes, seen during a movement",
  "Als eigenen Modus übernehmen": "Take over as own mode",
  "Gelten für den ganzen Modus.": "Apply to the whole mode.",
  "Verzögerung der Rückmeldung": "Feedback delay",
  "+ Fensterzustand hinzufügen": "+ Add window state",
  "Fenster gilt als offen nach": "Window counts as open after",
  "In der Karte immer sichtbar": "Always visible in the card",
  "Eigenes Verhalten entfernen": "Remove own behaviour",
  "Eigenes Verhalten festlegen": "Set own behaviour",
  "Auch am Antrieb selbst": "Also on the drive itself",
  "Nur über Home Assistant": "Only via Home Assistant",
  "Wie wird dieser Rollladen bedient?": "How is this roller shutter operated?",
  "Art der Bedienung": "Type of operation",
  "Bedienung": "Operation",
  "Anzeigename in den Karten": "Display name in the cards",
  "UND (alle müssen stimmen)": "AND (all must match)",
  "Beide Pläne ausgeschaltet": "Both schedules switched off",
  "ohne Positionsrückmeldung": "without position feedback",
  "Meldet „öffnet/schließt“": "Reports “opening/closing”",
  "In der Gruppe bearbeiten": "Edit in the group",
  "Wartezeit nach HA-Start": "Wait after HA start",
  "Welche Jahreszeit gilt?": "Which season applies?",
  "Lamellen: Standardwert": "Slats: default value",
  "Zeitpunkte verschieben": "Shift times",
  "Diesen Modus entfernen": "Remove this mode",
  "Zur Auswahl anklicken": "Click to choose",
  "Rollladen bearbeiten": "Edit roller shutter",
  "Kontakt (zu / offen)": "Contact (closed / open)",
  "Reihenfolge der Modi": "Order of the modes",
  "Jahreszeit bestimmen": "Determine season",
  "⏳ noch nicht gesehen": "⏳ not seen yet",
  "Standardwert nehmen": "Use default value",
  "Zustand des Sensors": "State of the sensor",
  "Bedingung entfernen": "Remove condition",
  "Bei offenem Fenster": "With the window open",
  "Richtung invertiert": "Direction inverted",
  "🔧 Zur Messfahrt": "🔧 Go to measurement run",
  "Lamellen so lassen": "Leave slats as they are",
  "ODER (eine genügt)": "OR (one is enough)",
  "Grundeinstellungen": "Basic settings",
  "Außen oder innen?": "Outside or inside?",
  "Außen (Raffstore)": "Outside (raffstore)",
  "Rollladen (Cover)": "Roller shutter (cover)",
  "Name des Zustands": "Name of the state",
  "Priorität erhöhen": "Raise priority",
  "Über eine Entität": "By an entity",
  "Zurück zur Liste": "Back to the list",
  "Innen (Jalousie)": "Inside (venetian blind)",
  "Standardposition": "Default position",
  "Priorität senken": "Lower priority",
  "Modus hinzufügen": "Add mode",
  "Neuer Rollladen": "New roller shutter",
  "Wieder anzeigen": "Show again",
  "Mindeständerung": "Minimum change",
  "Art des Sensors": "Type of sensor",
  "Fensterkontakte": "Window contacts",
  "Fensterzustände": "Window states",
  "🔘 Wandschalter": "🔘 Wall switches",
  "ungespeichert": "unsaved",
  "Stopp möglich": "Stop possible",
  "Sperr-Entität": "Lock entity",
  "Antriebswerte": "Drive values",
  "Früher prüfen": "Check earlier",
  "Später prüfen": "Check later",
  "Gruppe öffnen": "Open group",
  "Fahrzeit auf": "Travel time up",
  "Position auf": "Position open",
  "Immer Sommer": "Always summer",
  "Immer Winter": "Always winter",
  "kein Abstand": "no gap",
  "Gespeichert.": "Saved.",
  "Fahrzeit zu": "Travel time down",
  "Bedingungen": "Conditions",
  "+ Bedingung": "+ Condition",
  "Position zu": "Position closed",
  "Automatisch": "Automatic",
  "⚙ Allgemein": "⚙ General",
  "Modus aktiv": "Mode active",
  "Ausblenden": "Hide",
  "🪟 Fenster": "🪟 Window",
  "Zum Modus": "Go to mode",
  "Verhalten": "Behaviour",
  "gilt hier": "applies here",
  "Gelöscht.": "Deleted.",
  "🔧 Testen": "🔧 Test",
  "+ Sensor": "+ Sensor",
  "Anpassen": "Adjust",
  "Standard": "Default",
  "Position": "Position",
  "Lamellen": "Slats",
  "Entität": "Entity",
  "Sensor": "Sensor",
  "Fertig": "Done",
  "Symbol": "Symbol",
  "Winter": "Winter",
  "Sommer": "Summer",
  "✗ nein": "✗ no",
  "Farbe": "Colour",
  "Dann": "Then",
  "✓ ja": "✓ yes",
  "Ereignis-Entität (jede Meldung zählt)": "Event entity (every report counts)",
  "Taster (jedes Drücken zählt)": "Button (every press counts)",
  "Taster-Helfer (jedes Drücken zählt)": "Button helper (every press counts)",
  "Schalter (Wechsel auf „an“ zählt)": "Switch (change to “on” counts)",
  "Schalter-Helfer (Wechsel auf „an“ zählt)": "Switch helper (change to “on” counts)",
  "Binärsensor (Wechsel auf „an“ zählt)": "Binary sensor (change to “on” counts)",
  "Gilt nur, solange der Schalter an ist und die Bedingung erfüllt ist.": "Applies only while the switch is on and the condition is met.",
  "Gilt, solange der Schalter an ist.": "Applies while the switch is on.",
  "nicht automatisch auffahren": "do not open automatically",
  "nicht automatisch zufahren": "do not close automatically",
  "nicht automatisch fahren": "do not move automatically",
  "(der Wetterschutz darf trotzdem)": "(weather protection may still)",
  "fährt auf {wert} %{lamellen} und hält diese Position": "moves to {wert} %{lamellen} and holds this position",
  "darf nicht unter {wert} % zufahren": "must not close below {wert} %",
  "(geht vor jeder Höchstposition und dem Alarm)": "(has priority over any maximum position and the alarm)",
  "darf nicht über {wert} % auffahren": "must not open above {wert} %",
  "Noch keine Position eingestellt – die Grenze/Sperre tut nichts.": "No position set yet – the limit/lock does nothing.",
  "frühestens {zeit}": "not before {zeit}",
  "spätestens {zeit}": "at the latest {zeit}",
  "dunkler als {wert} Lux": "darker than {wert} lux",
  "heller als {wert} Lux": "brighter than {wert} lux",
  "(heute {zeit} Uhr)": "(today {zeit})",
  "(heute nicht vorhanden)": "(not present today)",
  "{zeit} Uhr": "{zeit}",
  "sobald es {wann}": "as soon as it is {wann}",
  "ab": "from",
  "Lux ist": "lux",
  "(Lamellen {wert} %)": "(slats {wert} %)",
  "Der {plan}-Plan ist ausgeschaltet – in dieser Jahreszeit meldet der Modus nichts.": "The {plan} schedule is switched off – in this season the mode reports nothing.",
  "Zufahren{wann} auf {position} %": "Close{wann} to {position} %",
  "bei erfüllter Bedingung auf {position} %": "with the condition met to {position} %",
  "Auffahren{wann} auf {position} %": "Open{wann} to {position} %",
  "Sobald es {wann}, meldet der Modus nichts mehr, die Standardposition übernimmt.": "As soon as it is {wann}, the mode reports nothing more and the default position takes over.",
  "Ab {wann} meldet der Modus nichts mehr, die Standardposition übernimmt.": "From {wann} the mode reports nothing more and the default position takes over.",
  "An Wochenenden und Feiertagen erst{wann}.": "On weekends and public holidays only{wann}.",
  "An Wochenenden und Feiertagen wird nicht aufgefahren.": "On weekends and public holidays it does not open.",
  "Vom {start} bis {ende} {wiederholung}, täglich von {von} bis {bis}: Rollladen auf {position} %{lamellen}. Außerhalb meldet der Modus nichts.": "From {start} to {ende} {wiederholung}, daily from {von} to {bis}: roller shutter to {position} %{lamellen}. Outside of that the mode reports nothing.",
  "(jedes Jahr)": "(every year)",
  "(einmalig, danach schaltet sich der Modus aus)": "(once, then the mode switches off)",
  "ausgeschaltet.": "switched off.",
  "zufahren ab {zeiten} auf {position} %": "close from {zeiten} to {position} %",
  "(kein Zeitpunkt)": "(no time)",
  "Danach bleibt der Rollladen zu, bis jemand ihn aufhebt": "Afterwards the roller shutter stays closed until someone lifts it",
  "durch Öffnen von Hand": "by opening by hand",
  "per Schalter": "by switch",
  "per Reset": "by reset",
  "automatisch ab {zeit}": "automatically from {zeit}",
  "bis zur nächsten Fahrt der Automatik (ein Modus wird neu aktiv oder ändert seine Position) – spätestens nach {stunden} Stunden": "until the automation's next movement (a mode newly becomes active or changes its position) – at the latest after {stunden} hours",
  "bis zum nächsten dieser Ereignisse: {namen} – spätestens aber nach {stunden} Stunden": "until the next of these events: {namen} – at the latest after {stunden} hours",
  "nach {stunden} Stunden": "for {stunden} hours",
  "Spielschutz: {anzahl} Betätigungen innerhalb von {sekunden} Sekunden sperren das Raum-Cover für {minuten} Minuten.": "Play protection: {anzahl} operations within {sekunden} seconds lock the room cover for {minuten} minutes.",
  "Wird der Rollladen von Hand bedient (Raum-Cover, Wandschalter, App), pausiert die Automatik {bis}.": "When the roller shutter is operated by hand (room cover, wall switch, app), the automation pauses {bis}.",
  "Die Pause endet auch, wenn der Automatik-Schalter aus- und wieder eingeschaltet wird.": "The pause also ends when the automation switch is turned off and on again.",
  "Dunkler als": "Darker than",
  "Heller als": "Brighter than",
  "Zählt nur nach dem Sonnenhöchststand. Passende Werte hängen davon ab, wo der Sensor sitzt.": "Counts only after solar noon. Suitable values depend on where the sensor sits.",
  "Zählt nur vor dem Sonnenhöchststand. Passende Werte hängen davon ab, wo der Sensor sitzt.": "Counts only before solar noon. Suitable values depend on where the sensor sits.",
  "Ohne „Spätestens um“ bleibt der Rollladen an sehr trüben Tagen zu.": "Without “At the latest” the roller shutter stays closed on very dull days.",
  "Fällt der Lux-Sensor aus und ist kein „Spätestens um“ angegeben, gilt der Sonnenuntergang.": "If the lux sensor fails and no “At the latest” is given, sunset applies.",
  "Fällt der Lux-Sensor aus und ist kein „Spätestens um“ angegeben, gilt der Sonnenaufgang.": "If the lux sensor fails and no “At the latest” is given, sunrise applies.",
  "heute {zeit}": "today {zeit}",
  "nicht vorhanden": "not present",
  "Heute:": "Today:",
  "nicht bestimmbar": "cannot be determined",
  "(ohne Zufallsversatz)": "(without random offset)",
  "Feinjustierung: Versatz, Grenzen, Zufall": "Fine tuning: offset, limits, random",
  "Winter-Plan": "Winter schedule",
  "Sommer-Plan": "Summer schedule",
  "Alternative Position (Winter)": "Alternative position (winter)",
  "Alternative Position (Sommer)": "Alternative position (summer)",
  "Wann der Rollladen in dieser Jahreszeit zufährt. Ein Zeitpunkt gilt von seinem Eintritt bis zum Ereignis „Auslöser gilt bis“ (Reiter „Bleibt zu“) – so fährt er nach einem Neustart mitten am Tag nicht rückwirkend zu.": "When the roller shutter closes in this season. A time applies from when it occurs until the event “Trigger valid until” (tab “Stays closed”) – so after a restart in the middle of the day it does not close retroactively.",
  "Zufahren ab {zeiten} auf {position} %.": "Close from {zeiten} to {position} %.",
  "Hat etwas anderes den Rollladen übernommen (manuelle Pause, höherer Modus, Grenze/Sperre), fährt er danach wieder auf die Schlummermodus-Position, <b>sofern der Auslöser dann noch gilt</b> („Auslöser gilt bis“). Sonst endet das Halten.": "If something else took over the roller shutter (manual pause, higher mode, limit/lock), it then returns to the slumber mode position <b>provided the trigger still applies</b> (“Trigger valid until”). Otherwise holding ends.",
  "Jede Änderung steht mit Zeit und Grund im Protokoll: Sensor „Schlummermodus-Zustand“ (Attribut <code>log</code>), im Logbuch und als Ereignis <code>shuttermind_slumber_latch</code>. Der Knopf „Schlummermodus aufheben“ hebt ihn von Hand auf.": "Every change is logged with time and reason: sensor “Slumber mode state” (attribute <code>log</code>), in the logbook and as event <code>shuttermind_slumber_latch</code>. The “Cancel slumber mode” button lifts it by hand.",
  "Nach Aufheben des Schlummermodus pausieren": "Pause after lifting slumber mode",
  "Ereignis {n}": "Event {n}",
  "Erkannt: {art}.": "Detected: {art}.",
  "Die Sperre bleibt auch nach einem Neustart bestehen. Sie ist sichtbar im Sensor „Bedienung gesperrt bis“ und im Ereignis <code>shuttermind_play_protection</code>.": "The lock also remains after a restart. It is visible in the sensor “Operation locked until” and in the event <code>shuttermind_play_protection</code>.",
  "<b>Beispiel Frost:</b> „Jede Fahrt“ mit der Bedingung „Außentemperatur unter 0 °C“ und Freigabe erst ab 2 °C. Auch die Fenster-Einstellung fährt dann nicht. Ist die Sperre vorbei, fährt der Rollladen auf das, was dann gilt.": "<b>Example frost:</b> “Every movement” with the condition “outside temperature below 0 °C” and release only from 2 °C. The window setting does not move it then either. Once the block is over, the roller shutter moves to whatever applies then.",
  "<b>Reihenfolge entscheidet:</b> Steht er über „Manuell“, haben die Wandtaster keine Wirkung, solange er wirkt, auch nicht nachträglich. Steht sie darunter, geht deine Hand vor.": "<b>Order decides:</b> if it is above “Manual”, the wall buttons have no effect while it is active, not even afterwards. If it is below, your hand comes first.",
  "<b>Beispiel Mittagsschlaf:</b> Feste Position 10 %. Stelle die Grenze/Sperre in der Modus-Liste über den Schlummermodus und den Zeit-Modus, dann hält sie ihre Position, bis du den Schalter ausschaltest.": "<b>Example midday nap:</b> fixed position 10 %. Place the limit/lock in the mode list above slumber mode and time mode, then it holds its position until you switch the switch off.",
  "<b>Reihenfolge entscheidet:</b> Steht die Grenze/Sperre über „Manuell“, gelten die Grenzen auch gegen deine Hand (Wandtaster fahren nur bis dahin). Steht sie darunter, darfst du darüber hinaus fahren, und der Stand bleibt während der manuellen Pause stehen.": "<b>Order decides:</b> if the limit/lock is above “Manual”, the limits also apply against your hand (wall buttons only move up to them). If it is below, you may go beyond, and the position stays during the manual pause.",
  "<b>Beispiele:</b> Katzenschutz = „darf nicht unter 15 % zufahren“, nur wenn eine Bedingung erfüllt ist (z. B. Katze draußen). Lüften = „darf nicht unter 30 % zufahren“; Klimaanlage mit Luftauslass am Boden = „darf nicht unter 10 % zufahren“. Beide Grenzen können einzeln oder zusammen gesetzt werden, leer = nicht benutzt. Grenzen fahren den Rollladen nie von selbst, sie begrenzen nur, was andere Modi wollen.": "<b>Examples:</b> cat protection = “must not close below 15 %”, only while a condition is met (e.g. cat outside). Airing = “must not close below 30 %”; air conditioner with outlet on the floor = “must not close below 10 %”. Both limits can be set alone or together, empty = not used. Limits never move the roller shutter on their own, they only limit what other modes want.",
  "Modus „{name}“ ein/aus": "Mode “{name}” on/off",
  "Taster mit Dauer: kurz unter {s} s, lang darüber": "Push button with duration: short below {s} s, long above",
  "Impuls fester Länge: nur eine Druckart": "Fixed-length pulse: only one kind of press",
  "Rastschalter, bleibt in der Stellung": "Latching switch, stays in position",
  "Jeder Druck wechselt an/aus": "Every press toggles on/off",
  "Ereignis-Taster: kurz „{kurz}“, lang „{lang}“": "Event button: short “{kurz}”, long “{lang}”",
  "Gedrückt und losgelassen: lang ab {s} s": "Pressed and released: long from {s} s",
  "Nur eine Druckart erkennbar": "Only one kind of press detectable",
  "Meldung als Text: kurz „{kurz}“, lang „{lang}“": "Message as text: short “{kurz}”, long “{lang}”",
  "Eigene Entität für lang: {lang_entity}": "Separate entity for long: {lang_entity}",
  "Keine Meldung angekommen: Dieser Schalter ist noch nicht erkennbar": "No message arrived: this switch cannot be recognised yet",
  "Noch nicht eindeutig": "Not yet unambiguous",
  "Auf": "Up",
  "Zu": "Down",
  "Angelernt:": "Taught in:",
  "Welche Meldungen zählen?": "Which reports count?",
  "Halte die Taste {taste} etwa 3 Sekunden und lass dann los.": "Hold the {taste} button for about 3 seconds and then release.",
  "Drücke die Taste {taste} noch einmal kurz.": "Press the {taste} button briefly once more.",
  "Drücke die Taste {taste} einmal kurz.": "Press the {taste} button briefly once.",
  "Schritt {n} von {gesamt}:": "Step {n} of {gesamt}:",
  "{namen} steht noch auf „an“. Bleibt der Schalter in der Stellung stehen, stelle ihn zurück. Dann „Weiter“.": "{namen} is still “on”. If the switch stays in that position, set it back. Then “Continue”.",
  "Taster an der Wand (z. B. Homematic) steuern den Rollladen über Shuttermind. Pro Wandschalter gibst du die Entität der Auf- und der Zu-Taste an. Nach dem Anlernen wählst du je Taste, was ein kurzer und ein langer Druck tut; bis dahin zählt jede Meldung als „Auf“ bzw. „Zu“. Mit „Anlernen“ erkennt Shuttermind den Schaltertyp selbst; dafür braucht er keine eingetragenen Entitäten.": "Buttons on the wall (e.g. Homematic) control the roller shutter through Shuttermind. For each wall switch you give the entity of the open and the close button. After teaching in you choose per button what a short and a long press does; until then every report counts as “open” or “close”. With “Teach in” Shuttermind detects the switch type itself; no entities need to be entered for that.",
  "Wird zu oft in kurzer Zeit bedient, sperrt Shuttermind das Raum-Cover für eine Zeit – gegen Dauerspielen der Kinder. Gezählt werden Bedienungen über das Raum-Cover und Wandschalter-Tasten. Gesperrt wird das Raum-Cover; ein Wandschalter am Antrieb lässt sich von Shuttermind nicht sperren. Stopp bleibt immer möglich.": "If it is operated too often in a short time, Shuttermind locks the room cover for a while – against children playing with it. Operations via the room cover and wall switch buttons are counted. The room cover is locked; a switch wired to the drive cannot be locked by Shuttermind. Stop always remains possible.",
  "Der Rollladen öffnet nie weiter als bis hierher – z. B. 60 %, damit er nicht ganz hochfährt. Bei Widerspruch gewinnt „nicht über … auffahren“, außer eine Mindestposition „geht vor“. Ein Alarm überstimmt diese Grenzen nur, wenn du es beim Alarm-Eingang einstellst.": "The roller shutter never opens further than this – e.g. 60 % so it does not go all the way up. In case of conflict “must not open above” wins unless a minimum position has priority. An alarm overrides these limits only if you set that at the alarm input.",
  "Sobald jemand den Rollladen von Hand bedient, hält die Automatik an. Wann sie wieder übernimmt, wählst du hier; spätestens nach der Höchstdauer endet die Pause immer. Dieselbe Wahl gibt es als Entität „Manuelle Pause endet“ am Gerät und in der Karte.": "As soon as someone operates the roller shutter by hand, the automation stops. Choose here when it takes over again; at the latest after the maximum duration the pause always ends. The same choice exists as the entity “Manual pause ends” on the device and in the card.",
  "fährt ganz auf bzw. zu, die Automatik pausiert. Bei offener Tür oder offenem Fenster gilt für „Zu“ die Einstellung aus dem Reiter „Fenster“ (eine Mindestposition bzw. feste Position wird nicht unterschritten; bei „Nichts ändern“ fährt er ganz zu).": "moves fully open or closed, the automation pauses. With a door or window open, the setting from the “Window” tab applies to “close” (it does not go below a minimum or fixed position; with “Change nothing” it closes fully).",
  "Für Grenzen, die den Rollladen schützen (z. B. Lüftungskanal einer Klimaanlage im Rollladen): Dann gilt sie auch, wenn eine andere Grenze/Sperre (z. B. Katzenschutz) weiter zu will, und auch beim Alarm, bei Wandtastern und in den Karten.": "For limits that protect the roller shutter (e.g. the air duct of an air conditioner through the roller shutter): then it also applies when another limit/lock (e.g. cat protection) wants to close further, and also on alarm, with wall buttons and in the cards.",
  "Ohne Bedingung wirkt die Grenze/Sperre, solange ihr Schalter an ist. Mit Bedingung zusätzlich nur, solange sie erfüllt ist. Fällt eine Entität aus, gilt die Bedingung als nicht erfüllt (Standard) – dann wird niemand ausgesperrt.": "Without a condition the limit/lock applies while its switch is on. With a condition additionally only while it is met. If an entity fails, the condition counts as not met (default) – so nobody gets locked out.",
  "Nur ein Öffnen (Raum-Cover, Gruppentaste, Wandschalter, App) hebt ihn auf – ohne manuelle Pause; der nächste Modus entscheidet sofort. „Zu“ und „Stopp“ lassen ihn bestehen. Derselbe Auslöser löst ihn nicht gleich wieder aus.": "Only opening (room cover, group button, wall switch, app) lifts it – without a manual pause; the next mode decides immediately. “Close” and “Stop” leave it in place. The same trigger does not set it again right away.",
  "Fährt der Rollladen, ohne dass Shuttermind ihn losgeschickt hat (Wandschalter, Hersteller-App, Fernbedienung), zählt das ebenfalls. Fahrten nach einem Neustart und kurz nach eigenen Fahrbefehlen werden nicht mitgezählt.": "If the roller shutter moves without Shuttermind having sent it (wall switch, manufacturer app, remote control), that counts too. Movements after a restart and shortly after own commands are not counted.",
  "Der Rollladen fährt auf diese Position und hält sie, solange die Grenze/Sperre wirkt – z. B. 10 % beim Mittagsschlaf. Zählt wie ein normaler Modus nach seiner Stelle in der Modus-Liste: steht er weiter oben, gewinnt er.": "The roller shutter moves to this position and holds it while the limit/lock is active – e.g. 10 % for a midday nap. Counts like a normal mode by its place in the mode list: the higher it is, the more it wins.",
  "Nächste Fahrt: Ein Modus wird neu aktiv oder ändert seine Position und gewinnt damit. Was beim Handeingriff schon aktiv war, fährt nicht zurück; das bloße Zurückfallen auf die Standardposition zählt nicht.": "Next movement: a mode newly becomes active or changes its position and thereby wins. What was already active at the manual intervention does not move back; merely falling back to the default position does not count.",
  "Der Rollladen bekommt von Shuttermind ein eigenes Cover (heißt wie der Rollladen). Alles, was du darüber bedienst, zählt sicher als manuell – nutze es in deinen Oberflächen statt des Original-Covers.": "Shuttermind gives the roller shutter its own cover (named like the roller shutter). Everything you operate through it definitely counts as manual – use it in your dashboards instead of the original cover.",
  "Ab diesem Zeitpunkt hebt sich der Schlummermodus auf; der Rollladen wird dann neu entschieden (z. B. Zeit-Modus oder Standardposition). Der Auslöser, der ihn gesetzt hatte, gilt dann als verbraucht.": "From this time slumber mode lifts itself; the roller shutter is then decided anew (e.g. time mode or default position). The trigger that set it then counts as used up.",
  "Der Rollladen schließt nie weiter als bis hierher – z. B. 15 % beim Katzenschutz (die Katze kommt noch durch). Gilt für die Automatik immer, egal wo die Grenze/Sperre in der Modus-Liste steht.": "The roller shutter never closes further than this – e.g. 15 % for cat protection (the cat still fits through). Always applies to the automation, wherever the limit/lock is in the mode list.",
  "Überdeckt ein höherer Modus den Schlummermodus, hält er erst, wenn er wirklich fährt. Wird er wieder Gewinner oder endet eine Grenze/Sperre, hält er nur weiter, wenn sein Auslöser noch gilt.": "If a higher mode covers slumber mode, it only holds once it actually moves. When it wins again or a limit/lock ends, it only keeps holding if its trigger still applies.",
  "Gilt statt der normalen Position, solange die Bedingung unter „Alternative Position“ erfüllt ist (z. B. nur auf 50 % zufahren, wenn niemand auf dem Balkon ist). Leer = nicht benutzt.": "Applies instead of the normal position while the condition under “Alternative position” is met (e.g. only close to 50 % when nobody is on the balcony). Empty = not used.",
  "Feiertage richten sich nach dem Bundesland unter „Einstellungen für alle Rollläden“. „Gar nicht“ lässt den Rollladen das ganze freie Wochenende zu, bis wieder ein Werktag beginnt.": "Public holidays follow the federal state under “Settings for all roller shutters”. “Not at all” keeps the roller shutter closed over the whole free weekend until a working day begins.",
  "Nur wenn eine Bedingung erfüllt ist, wird die „Alternative Position“ aus dem Plan benutzt, sonst die normale. Beispiel: Bewegungsmelder auf dem Balkon muss 10 Minuten „aus“ sein.": "Only while a condition is met is the schedule's “alternative position” used, otherwise the normal one. Example: motion sensor on the balcony must be “off” for 10 minutes.",
  "Normalerweise gilt der Lux-Sensor aus „Einstellungen für alle Rollläden“ (Karte „Wetterstation“). Nur wenn dieser Rollladen einen anderen braucht, trägst du ihn hier ein.": "Normally the lux sensor from “Settings for all roller shutters” (card “Weather station”) applies. Only if this roller shutter needs a different one, enter it here.",
  "Der Schlummermodus fährt nie von selbst auf. Sobald er zufährt, hält er den Rollladen. Das gilt dann unabhängig von Tageszeit und Jahreszeit – bis er aufgehoben wird.": "Slumber mode never opens on its own. As soon as it closes, it holds the roller shutter. This then applies regardless of time of day and season – until it is lifted.",
  "Der Schalter hängt am Antrieb: Beim Übernehmen wird „Shuttermind fährt den Rollladen auf Tastendruck“ ausgeschaltet (gilt für alle Wandschalter dieses Rollladens).": "The switch is wired to the drive: on apply, “Shuttermind moves the roller shutter on button press” is switched off (applies to all wall switches of this roller shutter).",
  "Aus (Standard): Der Modus meldet danach nichts mehr, die Standardposition übernimmt. An: Der Modus fährt selbst auf die Position unten und hält sie bis zum Abend.": "Off (default): the mode reports nothing afterwards, the default position takes over. On: the mode moves to the position below itself and holds it until the evening.",
  "Aus: Auch Sturm, Regen oder Hagel fahren nicht (ein festgefrorener Rollladen soll nicht am Motor reißen). Ein Alarm fährt immer. Von Hand kannst du immer fahren.": "Off: storm, rain or hail do not move it either (a frozen roller shutter should not strain the motor). An alarm always moves it. You can always move it by hand.",
  "An: Öffnen hebt ihn auf, es gilt sofort der nächste Modus. „Zu“ und „Stopp“ lassen ihn bestehen. Aus: Bedienen startet nur die manuelle Pause, er hält weiter.": "On: opening lifts it, the next mode applies immediately. “Close” and “Stop” leave it in place. Off: operating only starts the manual pause, it keeps holding.",
  "je Taste und Druckart einstellbar (Stopp, Position, Modus ein/aus, Automatik pausieren oder fortsetzen); die folgenden Regeln gelten für „Rollladen auf/zu“.": "adjustable per button and press type (stop, position, mode on/off, pause or resume automation); the following rules apply to “roller shutter open/close”.",
  "Während der Fahrt und so lange danach bleibt die Bedingung auf dem Stand von vorher – gegen Sensoren, die der fahrende Rollladen selbst auslöst. 0 = aus.": "During the movement and this long afterwards the condition keeps its previous state – against sensors triggered by the moving roller shutter itself. 0 = off.",
  "Bis zu diesem Ereignis (nach dem Auslöser) darf er noch auslösen. Standard: Goldene Stunde Ende (Morgen) – so wird tagsüber nicht rückwirkend zugefahren.": "Up to this event (after the trigger) it may still trigger. Default: end of golden hour (morning) – so it does not close retroactively during the day.",
  "An: Der Zeit-Modus meldet nach dem Aufheben bis zu seinem nächsten Zeitpunkt nichts – sonst würde er direkt wieder zufahren. Aus: Er entscheidet sofort.": "On: after lifting, the time mode reports nothing until its next time – otherwise it would close again right away. Off: it decides immediately.",
  "Ein langer Druck sendet oft mehrere Meldungen (Start, Halten, Loslassen). Nur eine davon sollte „Langer Druck“ sein, sonst löst er mehrfach aus.": "A long press often sends several reports (start, hold, release). Only one of them should be “Long press”, otherwise it triggers several times.",
  "bei Alarm, bei Spielschutz-Sperre (Stopp geht) und solange eine Grenze/Sperre mit fester Position (z. B. Schlafen) wirkt, der über „Manuell“ steht.": "during an alarm, during a play-protection lock (stop works) and while a limit/lock with a fixed position (e.g. sleeping) above “Manual” is active.",
  "Er hält eine feste Position, begrenzt den Rollladen auf einen Bereich oder sperrt automatische Fahrten. 0 % = ganz zu, 100 % = ganz auf.": "It holds a fixed position, limits the roller shutter to a range or blocks automatic movements. 0 % = fully closed, 100 % = fully open.",
  "Ein Ziel in der gesperrten Richtung wird gar nicht angefahren, auch nicht teilweise. Ist die Position unbekannt, wird nicht gefahren.": "A target in the blocked direction is not approached at all, not even partly. If the position is unknown, nothing moves.",
  "Wandschalter gehören zum Modus „Manuell“. Füge ihn im Reiter „Modi“ hinzu, dann kannst du hier Schalter eintragen und anlernen.": "Wall switches belong to the “Manual” mode. Add it on the “Modes” tab, then you can enter and teach in switches here.",
  "Hysterese: erst bei Unterschreiten (bei „über“) bzw. Überschreiten (bei „unter“) endet die Bedingung. Leer = gleiche Schwelle.": "Hysteresis: the condition only ends when going below (for “above”) or above (for “below”). Empty = same threshold.",
  "Es kam keine Meldung an. Dieser Schalter liefert vermutlich keine Entität (nur Geräte-Auslöser) und ist noch nicht erkennbar.": "No report arrived. This switch probably provides no entity (only device triggers) and cannot be detected yet.",
  "Schaltest du den Schlummermodus aus, endet das Halten. Wieder eingeschaltet gilt ein noch gültiger Auslöser sofort wieder.": "If you switch slumber mode off, holding ends. Switched on again, a still valid trigger applies immediately.",
  "Wandschalter: So lange danach fährt eine Taste, ohne die Automatik zu pausieren (gegen versehentliches Doppeldrücken).": "Wall switches: this long afterwards a button moves without pausing the automation (against accidental double presses).",
  "Aus: In dieser Jahreszeit meldet der Modus nichts (z. B. im Sommer bleibt abends offen, damit Wärme entweichen kann).": "Off: in this season the mode reports nothing (e.g. in summer it stays open in the evening so heat can escape).",
  "Ab diesem Zeitpunkt wird zugefahren und bleibt zu, bis der Auffahr-Zeitpunkt erreicht ist (auch über Mitternacht).": "From this time it closes and stays closed until the opening time is reached (also past midnight).",
  "Reiter „Wandschalter“ – Taster, über die Shuttermind fährt, oder Schalter am Antrieb, die das Cover nicht meldet.": "Tab “Wall switches” – buttons through which Shuttermind moves, or switches on the drive that the cover does not report.",
  "Jede Taste stoppt. Kann der Antrieb nicht stoppen, fährt er in die gedrückte Richtung (die Gegentaste dreht um).": "Every button stops. If the drive cannot stop, it moves in the pressed direction (the opposite button reverses).",
  "Monat-Tag (z. B. 12-24 = jedes Jahr am 24.12.) oder Jahr-Monat-Tag (z. B. 2026-07-01 = nur dieses Jahr).": "Month-day (e.g. 12-24 = every year on 24 December) or year-month-day (e.g. 2026-07-01 = only that year).",
  "Nach „Los“ läuft die Aufnahme für jeden Schritt von selbst an. Drücke, sobald „Jetzt drücken“ erscheint.": "After “Go” the recording starts by itself for each step. Press as soon as “Press now” appears.",
  "Mit dem Knopf „Manuelle Pause beenden“ am Gerät; der Sensor „Manuell bis“ zeigt, wann die Pause endet.": "With the “End manual pause” button on the device; the sensor “Manual until” shows when the pause ends.",
  "Letzter Tag. Liegt er vor dem Beginn, endet der Zeitraum im Folgejahr (z. B. 1. Advent bis 6. Januar).": "Last day. If it is before the start, the period ends in the following year (e.g. 1st of Advent to 6 January).",
  "Wann der Rollladen in dieser Jahreszeit zufährt und wann er wieder aufhört, zugefahren zu bleiben.": "When the roller shutter closes in this season and when it stops staying closed.",
  "Zufälliger Versatz pro Tag – wirkt, als wäre jemand zu Hause (Anwesenheitssimulation). 0 = aus.": "Random offset per day – looks as if someone is at home (presence simulation). 0 = off.",
  "Noch kein Wandschalter. Ohne Wandschalter erkennt Shuttermind nur Bewegungen des Covers selbst.": "No wall switch yet. Without one Shuttermind only detects movements of the cover itself.",
  "Danach ist die Bedienung wieder frei. Mit dem Knopf „Bedienungssperre aufheben“ geht es sofort.": "Afterwards operation is free again. The “Lift operation lock” button does it immediately.",
  "An: gilt jedes Jahr. Aus: einmalig – nach dem Endtag schaltet sich dieser Modus selbst aus.": "On: applies every year. Off: once – after the last day this mode switches itself off.",
  "Aus, wenn der Schalter direkt am Antrieb hängt: Dann pausiert die Taste nur die Automatik.": "Off if the switch is wired directly to the drive: then the button only pauses the automation.",
  "Die Uhrzeit hinter jedem Ereignis ist die heutige – sie ändert sich mit den Jahreszeiten. Blaue und Goldene Stunde sind Dämmerungszeiten rund um Sonnenauf- und -untergang (Sonnenstand knapp unter bzw. über dem Horizont).": "The time after each event is today's – it changes with the seasons. Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon).",
  "Ende des Fensters. Liegt es vor dem Beginn (z. B. 00:00), endet das Fenster am Folgetag.": "End of the window. If it is before the start (e.g. 00:00), the window ends on the following day.",
  "Außerhalb des Zeitfensters meldet der Modus nichts – dann entscheiden die anderen Modi.": "Outside the time window the mode reports nothing – then the other modes decide.",
  "Die Liste richtet sich nach dem Bundesland unter „Einstellungen für alle Rollläden“.": "The list follows the federal state under “Settings for all roller shutters”.",
  "Verschiebt den Zeitpunkt: + später, − früher (z. B. 30 = eine halbe Stunde danach).": "Shifts the time: + later, − earlier (e.g. 30 = half an hour after).",
  "Die Bedingung muss so lange ununterbrochen erfüllt sein (z. B. Ruhezeit am Balkon).": "The condition must be met without interruption this long (e.g. quiet time on the balcony).",
  "An: Wer die Automatik aus- und wieder einschaltet, beendet damit die Pause sofort.": "On: turning the automation off and on ends the pause immediately.",
  "Erst nach dem Anlernen wählbar. Bis dahin zählt jede Meldung als „Auf“ bzw. „Zu“.": "Selectable only after teaching in. Until then every report counts as “open” or “close”.",
  "Der Rollladen ist beim Drücken losgefahren. Hängt der Schalter direkt am Antrieb?": "The roller shutter started moving on the press. Is the switch wired directly to the drive?",
  "Erkannt als Ereignis ohne Entität. Solche Schalter werden noch nicht unterstützt.": "Detected as an event without entity. Such switches are not supported yet.",
  "Es ist keine Meldung angekommen. Noch einmal versuchen, oder ohne Meldung weiter.": "No report arrived. Try again, or continue without a report.",
  "Keine Bedingung eingestellt – die alternative Position wird dann nie benutzt.": "No condition set – the alternative position is then never used.",
  "Kurz und lang sehen gleich aus. Hast du bei „lang“ etwa 3 Sekunden gehalten?": "Short and long look the same. Did you hold for about 3 seconds on “long”?",
  "Auch ohne Ereignis endet die Pause nach dieser Zeit (Standard 12 Stunden).": "Even without an event the pause ends after this time (default 12 hours).",
  "0 % = ganz zu. Auf diese Position fährt der Schlummermodus und hält sie.": "0 % = fully closed. Slumber mode moves to this position and holds it.",
  "Keine Bedingung – die Grenze/Sperre wirkt, solange ihr Schalter an ist.": "No condition – the limit/lock applies while its switch is on.",
  "Wie sich der Schlummermodus aufheben lässt und was danach passiert.": "How slumber mode can be lifted and what happens afterwards.",
  "„Auf“ und „Zu“ senden dasselbe und lassen sich nicht unterscheiden.": "“Open” and “close” send the same and cannot be told apart.",
  "Die Automatik übernimmt beim nächsten der Sonnenereignisse unten.": "The automation takes over at the next of the sun events below.",
  "Es wird nichts gesendet, im Protokoll steht, was gefahren würde.": "Nothing is sent; the log shows what would have moved.",
  "Während des Anlernens fährt Shuttermind auf keinen Wandschalter.": "While teaching in, Shuttermind does not react to any wall switch.",
  "Nur für Geräte, die den langen Druck als eigene Entität melden.": "Only for devices that report the long press as a separate entity.",
  "Hat der Schalter nur diese eine Taste (für auf, stopp und zu)?": "Does the switch only have this one button (for open, stop and close)?",
  "Aus: In dieser Jahreszeit löst der Schlummermodus nichts aus.": "Off: in this season slumber mode triggers nothing.",
  "Pause endet beim Aus- und Einschalten des Automatik-Schalters": "Pause ends when the automation switch is turned off and on",
  "Keine Ereignisse – die Pause endet nur nach der Höchstdauer.": "No events – the pause ends only after the maximum duration.",
  "Der Rollladen hält an, sobald der Schalter wieder „aus“ ist.": "The roller shutter stops as soon as the switch is “off” again.",
  "Zu welcher Uhrzeit an diesen Tagen und auf welche Position?": "At what time on these days and to which position?",
  "So lange wirkt sie nach dem Ende noch. 0 = sofort aufheben.": "It stays in effect this long after ending. 0 = lift immediately.",
  "Optional – leer lassen, wenn es diese Richtung nicht gibt.": "Optional – leave empty if this direction does not exist.",
  "Mehrere Entitäten haben reagiert. Welche gehört zur Taste?": "Several entities reacted. Which one belongs to the button?",
  "Ab diesem Zeitpunkt fährt der Rollladen zu und bleibt zu.": "From this time the roller shutter closes and stays closed.",
  "✓ Angekommen. Gleich geht es weiter – noch nicht drücken.": "✓ Received. It continues shortly – do not press yet.",
  "Empfohlen: „gilt nicht“ – dann wird niemand ausgesperrt.": "Recommended: “does not apply” – then nobody gets locked out.",
  "Weiterer Zeitpunkt – es gilt der erste, der eintritt.": "Further time – the first one to occur applies.",
  "Springt die Taste nach dem Drücken von selbst zurück?": "Does the button spring back by itself after pressing?",
  "Wird jedes Jahr neu berechnet (z. B. der 1. Advent).": "Calculated anew every year (e.g. the 1st of Advent).",
  "Ab diesem Zeitpunkt ist der Zufahr-Zustand vorbei.": "From this time the closed state is over.",
  "Ein-Taster-Bedienung wird noch nicht unterstützt.": "Single-button operation is not supported yet.",
  "Nicht nach dieser Uhrzeit (leer = keine Grenze).": "Not after this time (empty = no limit).",
  "An welchen Tagen soll der Sonderzeitraum gelten?": "On which days should the special period apply?",
  "Nicht vor dieser Uhrzeit (leer = keine Grenze).": "Not before this time (empty = no limit).",
  "Shuttermind fährt den Rollladen auf Tastendruck": "Shuttermind moves the roller shutter on button press",
  "⚠ Mehrere Meldungen stehen auf „Langer Druck“.": "⚠ Several reports are set to “Long press”.",
  "Woran erkennt Shuttermind eine Handbedienung?": "How does Shuttermind detect manual operation?",
  "Mehrere mit Komma trennen, z. B. Wetterlagen.": "Separate several with commas, e.g. weather conditions.",
  "Noch kein Zeitpunkt – der Plan löst nie aus.": "No time yet – the schedule never triggers.",
  "Er bleibt auch nach einem Neustart bestehen.": "It remains after a restart.",
  "Keine Pause nach Aufheben des Schlummermodus": "No pause after lifting slumber mode",
  "⚠ Dieser Entitätstyp wird nicht unterstützt.": "⚠ This entity type is not supported.",
  "Die Taster fahren nur bis zu dessen Grenzen.": "The buttons only move up to its limits.",
  "Optional: dann wird in jedem Fall gefahren.": "Optional: then it moves in any case.",
  "So lange muss das letzte Ereignis her sein.": "The last event must be this long ago.",
  "Wann gilt die alternative Zufahr-Position?": "When does the alternative closing position apply?",
  "So viele Bedienungen lösen die Sperre aus.": "This many operations trigger the lock.",
  "Langer Druck als eigene Entität (optional)": "Long press as a separate entity (optional)",
  "−1 = ein Tag davor, +1 = ein Tag danach.": "−1 = one day before, +1 = one day after.",
  "Hitzeschutz heute aussetzen / wieder ein": "Suspend heat protection today / resume",
  "Gilt nur an Wochenenden und Feiertagen.": "Applies only on weekends and public holidays.",
  "Nur zur Anzeige, z. B. „Schalter Flur“.": "For display only, e.g. “Hallway switch”.",
  "Aus: Die Bedienung wird nie gesperrt.": "Off: operation is never locked.",
  "Fährt, solange „an“ (Stopp bei „aus“)": "Moves while “on” (stops on “off”)",
  "Leer = wie „Lamellen beim Zufahren“.": "Empty = as “Slats when closing”.",
  "Feste Position (z. B. Mittagsschlaf)": "Fixed position (e.g. midday nap)",
  "Sensor nach eigener Fahrt ignorieren": "Ignore sensor after own movement",
  "bei der nächsten Fahrt der Automatik": "at the next movement of the automation",
  "„Auf“ hebt ihn auf, „Zu“ tut nichts.": "“Open” lifts it, “Close” does nothing.",
  "Optional: nicht vor dieser Uhrzeit.": "Optional: not before this time.",
  "Eigener Lux-Sensor für diesen Modus": "Own lux sensor for this mode",
  "Ein Druck kam nicht vollständig an.": "A press did not arrive completely.",
  "Wie lange bleibt der Rollladen zu?": "How long does the roller shutter stay closed?",
  "Wetterschutz darf trotzdem fahren": "Weather protection may still move",
  "Wie lange pausiert die Automatik?": "How long does the automation pause?",
  "Wie wird der Zeitpunkt bestimmt?": "How is the time determined?",
  "Bewegungsmelder in Ruhe = „aus“.": "Motion sensor at rest = “off”.",
  "Eigene Entität für langen Druck": "Own entity for long press",
  "+ Automatisches Ende festlegen": "+ Set automatic end",
  "Beginn des täglichen Fensters.": "Start of the daily window.",
  "Die Aufnahme endet von selbst.": "The recording ends by itself.",
  "Zufahren endet / Auffahren ab": "Closing ends / open from",
  "An Wochenenden und Feiertagen": "On weekends and public holidays",
  "+ Zufahr-Zeitpunkt hinzufügen": "+ Add closing time",
  "Jede Änderung zählt als Druck": "Every change counts as a press",
  "Auffahren an freien Tagen ab": "Open on free days from",
  "Grenzen (z. B. Katzenschutz)": "Limits (e.g. cat protection)",
  "Automatisches Ende entfernen": "Remove automatic end",
  "Öffnen von Hand hebt ihn auf": "Opening by hand lifts it",
  "Darf nicht unter … zufahren": "Must not close below …",
  "Darf nicht über … auffahren": "Must not open above …",
  "Was soll die Grenze/Sperre tun?": "What should the limit/lock do?",
  "Letztes Ereignis mindestens": "Last event at least",
  "Wochenenden und Feiertage": "Weekends and public holidays",
  "Wann wirkt die Grenze/Sperre?": "When does the limit/lock apply?",
  "Grenze/Sperre über „Manuell“:": "Limit/lock above “Manual”:",
  "+ Wandschalter hinzufügen": "+ Add wall switch",
  "Erster Tag des Zeitraums.": "First day of the period.",
  "Endet am (einschließlich)": "Ends on (inclusive)",
  "unter der Schwelle liegen": "be below the threshold",
  "Diese Taste gibt es nicht": "This button does not exist",
  "Mindestposition geht vor": "Minimum position has priority",
  "🕓 Tageszeit und Position": "🕓 Time of day and position",
  "über der Schwelle liegen": "be above the threshold",
  "UND (alle müssen gelten)": "AND (all must apply)",
  "Nur „an“ zählt als Druck": "Only “on” counts as a press",
  "Position beim Auffahren": "Position when opening",
  "Lamellen beim Auffahren": "Slats when opening",
  "Der Reset hebt ihn auf.": "The reset lifts it.",
  "Spielschutz einschalten": "Switch play protection on",
  "Position im Zeitfenster": "Position in the time window",
  "Lamellen im Zeitfenster": "Slats in the time window",
  "Manuelle Pause aufheben": "Lift manual pause",
  "Schlummermodus aufheben": "Lift slumber mode",
  "Position beim Zufahren": "Position when closing",
  "Lamellen beim Zufahren": "Slats when closing",
  "⚖ Alternative Position": "⚖ Alternative position",
  "Wie wirken die Tasten?": "What do the buttons do?",
  "Jedes Jahr wiederholen": "Repeat every year",
  "Tageszeit und Position": "Time of day and position",
  "+ Bedingung hinzufügen": "+ Add condition",
  "Schalter / Binärsensor": "Switch / binary sensor",
  "Danach noch speichern.": "Then save.",
  "Gesetzlicher Feiertag": "Public holiday",
  "+ Ereignis hinzufügen": "+ Add event",
  "Die Entität muss sein": "The entity must be",
  "Fällt die Entität aus": "If the entity fails",
  "Nach dem Sonnenstand": "By sun position",
  "Alternative Position": "Alternative position",
  "Sperre (z. B. Frost)": "Block (e.g. frost)",
  "Endet automatisch ab": "Ends automatically from",
  "Schlummermodus hält:": "Slumber mode holding:",
  "Bedingung gilt nicht": "Condition does not apply",
  "Schritte wiederholen": "Repeat steps",
  "Nach der Helligkeit": "By brightness",
  "Gar nicht auffahren": "Do not open at all",
  "Zeitpunkt entfernen": "Remove time",
  "beim Sonnenereignis": "at the sun event",
  "Mehrere Bedingungen": "Several conditions",
  "+ Weitere Bedingung": "+ Another condition",
  "Position anfahren …": "Move to position …",
  "Automatik pausieren": "Pause automation",
  "Ohne Meldung weiter": "Continue without report",
  "Art der Grenze/Sperre": "Type of limit/lock",
  "Ereignis entfernen": "Remove event",
  "Während der Fahrt:": "While moving:",
  "Auslöser gilt bis": "Trigger valid until",
  "Nach dem Aufheben": "After lifting",
  "Freigabe-Schwelle": "Release threshold",
  "Erlaubte Zustände": "Allowed states",
  "Art der Bedingung": "Type of condition",
  "Nein, noch einmal": "No, again",
  "Plan einschalten": "Switch schedule on",
  "Wie an Werktagen": "Like working days",
  "Später auffahren": "Open later",
  "Benannter Termin": "Named date",
  "Bestimmtes Datum": "Specific date",
  "Tage verschieben": "Shift days",
  "Andere Aktionen:": "Other actions:",
  "Am echten Cover:": "On the real cover:",
  "Ereignis (Alter)": "Event (age)",
  "Selbst auffahren (statt Standardposition)": "Open by itself (instead of default position)",
  "Leer = zentral.": "Empty = central.",
  "Die Pause endet": "The pause ends",
  "Spätestens nach": "At the latest after",
  "Zeitfenster von": "Time window from",
  "Zeitfenster bis": "Time window to",
  "Sonnenereignis": "Sun event",
  "0 % = ganz zu.": "0 % = fully closed.",
  "Feste Position": "Fixed position",
  "Ausgeschaltet.": "Switched off.",
  "Höherer Modus:": "Higher mode:",
  "Bedingung gilt": "Condition applies",
  "Alles aufheben": "Lift everything",
  "Jetzt drücken.": "Press now.",
  "Frühestens um": "Not before",
  "Spätestens um": "At the latest",
  "Feste Uhrzeit": "Fixed time",
  "In einem Satz": "In one sentence",
  "❄ Winter-Plan": "❄ Winter schedule",
  "☀ Sommer-Plan": "☀ Summer schedule",
  "Nur Auffahren": "Opening only",
  "Ohne Wirkung:": "No effect:",
  "innerhalb von": "within",
  "Sperre dauert": "Lock lasts",
  "Wandschalter:": "Wall switches:",
  "🛡 Spielschutz": "🛡 Play protection",
  "Der Wert muss": "The value must",
  "Rollladen auf": "Roller shutter open",
  "▶ Noch einmal": "▶ Again",
  "Gesperrt ist": "Blocked",
  "Nur Zufahren": "Closing only",
  "📏 Positionen": "📏 Positions",
  "Wandschalter": "Wall switches",
  "Probebetrieb:": "Trial mode:",
  "Betätigungen": "Operations",
  "Kurzer Druck": "Short press",
  "Langer Druck": "Long press",
  "Rollladen zu": "Roller shutter close",
  "Neu anlernen": "Teach in again",
  "✔ Übernehmen": "✔ Apply",
  "Zufahren ab": "Close from",
  "⚖ Bedingung": "⚖ Condition",
  "🔒 Bleibt zu": "🔒 Stays closed",
  "Taste „Auf“": "“Open” button",
  "Spielschutz": "Play protection",
  "Raum-Cover:": "Room cover:",
  "Textzustand": "Text state",
  "Jede Fahrt": "Every movement",
  "Taste „Zu“": "“Close” button",
  "Beginnt am": "Starts on",
  "📆 Zeitraum": "📆 Period",
  "Zahlenwert": "Numeric value",
  "Ignorieren": "Ignore",
  "Nichts tun": "Do nothing",
  "Bedingung": "Condition",
  "🔒 Wirkung": "🔒 Effect",
  "Von Hand:": "By hand:",
  "Schalter:": "Switch:",
  "Neustart:": "Restart:",
  "angelernt": "taught in",
  "Auf / Zu:": "Open / close:",
  "aus (off)": "off (off)",
  "Erst nach": "Only after",
  "Zufall ±": "Random ±",
  "Feiertag": "Holiday",
  "Beenden:": "Ending:",
  "Schwelle": "Threshold",
  "Nachlauf": "Follow-on time",
  "Anlernen": "Teach in",
  "▶ Weiter": "▶ Continue",
  "Uhrzeit": "Time",
  "Versatz": "Offset",
  "⏱ Pause": "⏱ Pause",
  "an (on)": "on (on)",
  "Betrieb": "Operation",
  "Termin": "Date",
  "Reset:": "Reset:",
  "Datum": "Date",
  "Druck": "Press",
  "Stopp": "Stop",
  "„Auf“": "“open”",
  "▶ Los": "▶ Go",
  "„Zu“": "“close”",
  "Lux": "lux",
  "<b>Beispiel Weihnachten:</b> 1. Advent bis Heilige Drei Könige, 16:00 bis 00:00, Position 100 %. Der Rollladen bleibt abends offen; um Mitternacht übernehmen Zeit- bzw. Schlummermodus.": "<b>Example Christmas:</b> 1st of Advent to Epiphany, 16:00 to 00:00, position 100 %. The roller shutter stays open in the evening; at midnight time or slumber mode take over.",
  "Gegen versehentliches Antippen in der Rollladen- und Gruppenkarte. Geräteseite und Automationen schalten weiter direkt.": "Against accidental taps in the roller shutter and group card. Device page and automations still switch directly.",
  "Zweimal tippen (innerhalb von 2 Sekunden)": "Tap twice (within 2 seconds)",
  "Beim Schalten in der Karte bestätigen": "Confirm when switching in the card",
  "Zweimal tippen und dann nachfragen": "Tap twice and then ask",
  "Nachfragen (Dialog)": "Ask (dialog)",
  "Beim Ausschalten": "When switching off",
  "Beim Einschalten": "When switching on",
  "Wie bestätigen": "How to confirm",
  "Immer": "Always",
  "zu {wert} %": "closed {wert} %",
  "auf {wert} %": "open {wert} %",
  "N": "N",
  "NO": "NE",
  "O": "E",
  "SO": "SE",
  "S": "S",
  "SW": "SW",
  "W": "W",
  "NW": "NW",
  "Fenster nach {richtung}": "Window facing {richtung}",
  "{n} Verschattung": "{n} shading",
  "{n} Verschattungen": "{n} shadings",
  "ab {grad}° Sonnenhöhe": "from {grad}° sun height",
  "ab {morgens}° Sonnenhöhe morgens bzw. {abends}° abends": "from {morgens}° sun height in the morning or {abends}° in the evening",
  "bis": "until",
  "innen über {grad} °C": "inside above {grad} °C",
  "außen über {grad} °C": "outside above {grad} °C",
  "Fährt auf {position} %{lamellen}, wenn die Helligkeit mindestens {minuten} Min. ununterbrochen bei {klarheit} % des Klarhimmel-Werts oder darüber liegt und beide Temperaturen über ihren Schwellen sind": "Moves to {position} %{lamellen} when the brightness is at {klarheit} % of the clear-sky value or above for at least {minuten} min without interruption and both temperatures are above their thresholds",
  "(bleibt zu, solange {bedingungen}; fällt eine darunter, entspannt er)": "(stays closed while {bedingungen}; if one drops below, it relaxes)",
  "Entspannt, wenn sie {minuten} Min. ununterbrochen unter {klarheit} % liegt, und fährt nie selbst auf – dann übernimmt der nächste Modus bzw. die Standardposition.": "Relaxes when it is below {klarheit} % for {minuten} min without interruption, and never opens on its own – then the next mode or the default position takes over.",
  "Noch kein Auslöser eingeschaltet – der Wetterschutz tut nichts.": "No trigger switched on yet – weather protection does nothing.",
  "Böen über {wert} km/h": "gusts above {wert} km/h",
  "Regen über {wert} mm/h": "rain above {wert} mm/h",
  "Blitz näher als {wert} km": "lightning closer than {wert} km",
  "Warnung mit „{wort}“": "warning containing “{wort}”",
  "oder Warnung": "or warning",
  "fehlt ein Sensor länger als {minuten} Min., fährt der Raffstore ganz hoch": "if a sensor is missing for more than {minuten} min, the raffstore moves all the way up",
  "fehlt ein Sensor länger als {minuten} Min., fährt sie ein": "if a sensor is missing for more than {minuten} min, it retracts",
  "ist ein Sensor weg, bleibt ein laufender Schutz bestehen": "if a sensor is gone, a running protection stays in place",
  "Bei mehreren gilt der oberste Auslöser; {ausfall}.": "With several, the topmost trigger applies; {ausfall}.",
  "{wert} % Klarheit": "{wert} % clarity",
  "(klarer Himmel wäre {klar} lx; zufahren ab {zu} lx, entspannen unter {auf} lx)": "(clear sky would be {klar} lx; close from {zu} lx, relax below {auf} lx)",
  "Helligkeit jetzt:": "Brightness now:",
  "Status:": "Status:",
  "Höhe {hoehe}°, Richtung {richtung}°": "height {hoehe}°, direction {richtung}°",
  "scheint nicht aufs Fenster (Kosinus {wert})": "does not shine on the window (cosine {wert})",
  "scheint aufs Fenster, ist aber verschattet durch „{name}“": "shines on the window but is shaded by “{name}”",
  "scheint aufs Fenster (Kosinus {wert}), nicht verschattet": "shines on the window (cosine {wert}), not shaded",
  "Sonne jetzt:": "Sun now:",
  "Der Sonnenverlauf konnte nicht berechnet werden": "The sun path could not be calculated",
  "Wo die Sonne im Jahresverlauf steht (heute, Sonnenwenden, Tag-und-Nachtgleiche) – mit dem, was dem Fenster die Sonne nimmt. Die Grafik folgt deinen Eingaben sofort, auch ohne zu speichern.": "Where the sun is over the year (today, solstices, equinox) – with what takes the sun away from the window. The chart follows your input immediately, even without saving.",
  "Ohne Ausrichtung des Fensters siehst du nur das Horizontprofil.": "Without a window orientation you only see the horizon profile.",
  "Der Helligkeitsverlauf konnte nicht berechnet werden": "The brightness history could not be calculated",
  "vor {n} Tagen": "{n} days ago",
  "heute nie": "never today",
  "nie": "never",
  "Der Verlauf von {entity} ist nicht lesbar (Verlauf/Recorder von Home Assistant nötig).": "The history of {entity} cannot be read (Home Assistant history/recorder needed).",
  "Für {entity} gibt es heute noch keine Messwerte.": "There are no readings for {entity} yet today.",
  "Für {entity} gibt es an diesem Tag keine Messwerte.": "There are no readings for {entity} on this day.",
  "Gemessen: {entity} (Mittel je 10 Minuten).": "Measured: {entity} (average per 10 minutes).",
  "Nach den Messwerten wäre der Hitzeschutz zugefahren gewesen:": "According to the readings heat protection would have been closed:",
  "für Innen- und/oder Außentemperatur gibt es keine aufgezeichneten Werte; ohne Temperaturen fährt der Hitzeschutz nie zu (wie im echten Betrieb)": "there are no recorded values for indoor and/or outdoor temperature; without temperatures heat protection never closes (as in real operation)",
  "Die Leiste „Ist“ zeigt die tatsächliche Position des Rollladens (0–100 %).": "The “Actual” bar shows the real position of the roller shutter (0–100 %).",
  "Für den Rollladen gibt es an diesem Tag keine Positionen im Verlauf.": "There are no positions of the roller shutter in the history for this day.",
  "klarer Himmel (100 %, inkl. Sensor-Faktor)": "clear sky (100 %, incl. sensor factor)",
  "zufahren ab": "close from",
  "entspannen unter": "relax below",
  "Sonne passt heute (scheint aufs Fenster, nicht verschattet, hoch genug, im Zeitfenster):": "Sun fits today (shines on the window, not shaded, high enough, within the time window):",
  "Sonne passt an diesem Tag (scheint aufs Fenster, nicht verschattet, hoch genug, im Zeitfenster):": "Sun fits on this day (shines on the window, not shaded, high enough, within the time window):",
  "Helligkeit und Temperaturen sind dabei noch nicht berücksichtigt, ob zugefahren worden wäre, zeigt „berechnet“.": "Brightness and temperatures are not yet taken into account here; “calculated” shows whether it would have closed.",
  "Die Schwellen sind außerhalb der aktiven Zeiten blass gezeichnet.": "Outside the active times the thresholds are drawn faintly.",
  "Die Berechnung nutzt die aktuellen Einstellungen, nicht die damals gültigen.": "The calculation uses the current settings, not the ones valid back then.",
  "{was} entfernen": "Remove {was}",
  "{was} festlegen": "Set {was}",
  "Der aktuelle Zustand und die Werte, auf denen die Entscheidung beruht, stehen im Sensor „Hitzeschutz“ am Gerät (mit Protokoll der letzten Änderungen).": "The current state and the values the decision is based on are in the sensor “Heat protection” on the device (with a log of the last changes).",
  "Eine Warnung allein fährt den Raffstore hier nicht hoch:": "A warning alone does not move the raffstore up here:",
  "Eine Warnung allein fährt die Markise hier nicht ein:": "A warning alone does not retract the awning here:",
  "Der Überschrift-Sensor ist deaktiviert, Shuttermind erkennt nicht, wovor gewarnt wird. Bitte in Home Assistant aktivieren:": "The headline sensor is disabled, Shuttermind cannot tell what the warning is about. Please enable in Home Assistant:",
  "🛡 Sicherheit geht vor: Solange ein Auslöser wirkt, fährt der Raffstore ganz hoch – egal, an welcher Stelle der Modus steht, und trotz Handbedienung, Grenzen/Sperren, Sperren, Fenster-Einstellung und Alarm. Darüber stehen nur: der Hauptschalter, die Sperr-Entität, der Probebetrieb, „Wetterschutz aufheben“ in der Karte, das Ausschalten dieses Modus und der Haken „Wird vom Automatik-Schalter gesteuert“.": "🛡 Safety first: while a trigger is active the raffstore moves all the way up – no matter where the mode is, and despite manual operation, limits/locks, locks, window setting and alarm. Only the following rank higher: the main switch, the lock entity, trial mode, “Lift weather protection” in the card, switching this mode off and the option “Controlled by the automation switch”.",
  "🛡 Sicherheit geht vor: Solange ein Auslöser wirkt, fährt die Markise ein – egal, an welcher Stelle der Modus steht, und trotz Handbedienung, Grenzen/Sperren, Sperren und Fenster-Einstellung. Darüber stehen nur: ein Alarm, der Hauptschalter, die Sperr-Entität, der Probebetrieb, „Wetterschutz aufheben“ in der Karte, das Ausschalten dieses Modus und der Haken „Wird vom Automatik-Schalter gesteuert“.": "🛡 Safety first: while a trigger is active the awning retracts – no matter where the mode is, and despite manual operation, limits/locks, locks and window setting. Only the following rank higher: an alarm, the main switch, the lock entity, trial mode, “Lift weather protection” in the card, switching this mode off and the option “Controlled by the automation switch”.",
  "Liegen mehrere gleichzeitig an, gilt der oberste Auslöser; mit ▲▼ änderst du die Reihenfolge.": "If several are active at once, the topmost trigger applies; change the order with ▲▼.",
  "Sensorausfall: hochfahren nach": "Sensor failure: move up after",
  "Sensorausfall: einfahren nach": "Sensor failure: retract after",
  "So lange darf ein Sensor oder eine Warnquelle eines eingeschalteten Auslösers fehlen, dann fährt der Raffstore sicher hoch. Leer = 5 Minuten.": "A sensor or warning source of an enabled trigger may be missing this long, then the raffstore moves up safely. Empty = 5 minutes.",
  "So lange darf ein Sensor oder eine Warnquelle eines eingeschalteten Auslösers fehlen, dann fährt die Markise sicher ein. Leer = 5 Minuten.": "A sensor or warning source of an enabled trigger may be missing this long, then the awning retracts safely. Empty = 5 minutes.",
  "Der Raffstore bleibt oben, bis wieder Werte kommen und Ruhe ist.": "The raffstore stays up until values arrive again and it is calm.",
  "Die Markise bleibt eingefahren, bis wieder Werte kommen und Ruhe ist.": "The awning stays retracted until values arrive again and it is calm.",
  "Die Blitzentfernung darf „unbekannt“ sein (kein Blitz in der Nähe), nur „nicht verfügbar“ zählt als Ausfall.": "The lightning distance may be “unknown” (no lightning nearby), only “unavailable” counts as a failure.",
  "Fällt ein Sensor oder die Warnquelle während eines laufenden Schutzes aus, bleibt der Schutz bestehen, bis wieder Werte kommen. Ein ausgefallener Sensor löst nie neu aus. Von Hand beendest du ihn dann in der Karte mit „Zurücksetzen“ oder indem du den Modus ausschaltest.": "If a sensor or the warning source fails during a running protection, the protection stays until values arrive again. A failed sensor never triggers anew. You end it by hand in the card with “Reset” or by switching the mode off.",
  "zentral: {id}": "central: {id}",
  "zentral: keiner": "central: none",
  "Ausrichtung": "Orientation",
  "Vordach (Kante)": "Canopy (edge)",
  "Dach (First)": "Roof (ridge)",
  "Horizont (Bereiche)": "Horizon (ranges)",
  "(über Nord)": "(across north)",
  "Rollläden in dieser Gruppe": "Roller shutters in this group",
  "{namen} hat schon einen eigenen Modus „{modus}“; beide gelten, die Reihenfolge entscheidet.": "{namen} already has its own “{modus}” mode; both apply, the order decides.",
  "{namen} haben schon einen eigenen Modus „{modus}“; beide gelten, die Reihenfolge entscheidet.": "{namen} already have their own “{modus}” mode; both apply, the order decides.",
  "gilt für {an} von {gesamt}": "applies to {an} of {gesamt}",
  "hier aus": "off here",
  "nach oben": "up",
  "nach unten": "down",
  "Gruppe „{name}“ löschen? Die Rollläden selbst bleiben, die Regeln der Gruppe entfallen.": "Delete group “{name}”? The roller shutters themselves remain, the group's rules are removed.",
  "Gruppe löschen? Die Rollläden selbst bleiben, die Regeln der Gruppe entfallen.": "Delete group? The roller shutters themselves remain, the group's rules are removed.",
  "{namen} wurde inzwischen anderswo geändert. Nichts gespeichert – bitte die Gruppe schließen, neu öffnen und „Gilt für“ bzw. die Reihenfolge noch einmal einstellen.": "{namen} has meanwhile been changed elsewhere. Nothing saved – please close the group, reopen it and set “Applies to” or the order again.",
  "(eigen)": "(own)",
  "Die Gruppe ist gespeichert, aber nicht alle Rollläden:": "The group is saved, but not all roller shutters:",
  "So sehen die Schwellen im Tagesverlauf aus – heute und an den letzten Tagen – gemessen an deiner echten Helligkeit. Liegt die orange Linie lange über der roten, fährt der Rollladen zu; liegt sie an einem klaren Tag deutlich unter der grauen Kurve, hilft der Sensor-Faktor. Die Grafik folgt deinen Eingaben sofort, auch ohne zu speichern.": "This is how the thresholds look over the day – today and on recent days – compared with your real brightness. If the orange line stays above the red one for long, the roller shutter closes; if on a clear day it is clearly below the grey curve, the sensor factor helps. The chart follows your input immediately, even without saving.",
  "Was dem Fenster die Sonne nimmt. Du kannst mehrere kombinieren (z. B. Dach und Nachbarhaus): verschattet ist das Fenster, sobald eine davon es verschattet. Ein verschatteter Hitzeschutz verhält sich wie „zu dunkel“: er fährt nicht zu, und ein zugefahrener entspannt erst nach der Entspann-Verzögerung.": "What takes the sun away from the window. You can combine several (e.g. roof and neighbouring house): the window is shaded as soon as one of them shades it. A shaded heat protection behaves like “too dark”: it does not close, and a closed one only relaxes after the relax delay.",
  "Gemessen wird die Helligkeit im Verhältnis zu dem, was bei klarem Himmel bei der aktuellen Sonnenhöhe zu erwarten wäre (Klarheit in Prozent). Die Schwellen wandern so stetig mit der Sonne mit – es gibt keine Stufen, an denen der Rollladen am Abend hin- und herfährt.": "Brightness is measured relative to what would be expected under a clear sky at the current sun height (clarity in percent). The thresholds move continuously with the sun – there are no steps at which the roller shutter moves back and forth in the evening.",
  "Links gewinnt: Wollen mehrere Modi gleichzeitig etwas, gilt der weiter links. Ziehen zum Verschieben oder antippen und mit ◀ ▶ bewegen. Violett: Regeln aus Gruppen, blau: eigene Modi des Rollladens, grau: aus. Wird mit der Gruppe gespeichert.": "Left wins: if several modes want something at once, the one further left applies. Drag to move, or tap and use ◀ ▶. Purple: rules from groups, blue: the roller shutter's own modes, grey: off. Saved with the group.",
  "Optional (Hysterese): Zugefahren bleibt der Hitzeschutz, bis die Innentemperatur unter diesen Wert fällt – dann entspannt er nach der Verzögerung. Muss unter „Innen über“ liegen. Leer = Temperatur zählt nur zum Zufahren.": "Optional (hysteresis): heat protection stays closed until the indoor temperature drops below this value – then it relaxes after the delay. Must be below “Inside above”. Empty = temperature only counts for closing.",
  "Normalerweise gilt die Wetterstation, die du einmal unter „Einstellungen für alle Rollläden“ festlegst. Nur wenn dieser Rollladen andere Sensoren braucht (z. B. ein Lux-Sensor auf der Südseite), trägst du sie hier ein.": "Normally the weather station you set once under “Settings for all roller shutters” applies. Only if this roller shutter needs other sensors (e.g. a lux sensor on the south side), enter them here.",
  "Grenze/Sperre, Zeit- und Schlummermodus für die Rollläden dieser Gruppe; jeder Rollladen bekommt einen eigenen Schalter dafür. Wo er gilt, steht unter „Gilt für“, seinen Platz stellst du unter „☰ Reihenfolge“ ein. Eine Gruppenregel ersetzt nicht die Modi des Rollladens: Sie steht im Reiter „Modi“ jedes Mitglieds als violette Zeile zwischen dessen eigenen Modi, und es gilt immer der oberste Modus, der etwas will. Hat ein Rollladen zusätzlich einen eigenen Modus derselben Art, laufen beide; die Reihenfolge entscheidet.": "Limit/lock, time and slumber mode for the roller shutters of this group; every roller shutter gets its own switch for it. Where it applies is set under “Applies to”, its place under “☰ Order”. A group rule does not replace the roller shutter's own modes: it appears in each member's “Modes” tab as a purple row between its own modes, and the topmost mode that wants something always wins. If a roller shutter also has its own mode of the same kind, both run; the order decides.",
  "Gleicht deinen Lux-Sensor an das Modell an. Misst der Sensor an einem klaren Tag nur 70 % des erwarteten Werts (Klarheit ca. 70 %), trage 70 ein. Leer = zentraler Wert (bei eigenem Lux-Sensor: 100 %).": "Adjusts your lux sensor to the model. If on a clear day the sensor measures only 70 % of the expected value (clarity about 70 %), enter 70. Empty = central value (with own lux sensor: 100 %).",
  "An: Steht der Rollladen schon tiefer als die Position beim Zufahren, bleibt er dort, statt dafür aufzufahren. Nach dem Entspannen entscheidet wie immer der nächste Modus bzw. die Standardposition.": "On: if the roller shutter is already lower than the closing position, it stays there instead of opening for it. After relaxing, the next mode or the default position decides as usual.",
  "Auch solange eine passende Warnung anliegt (oft Stunden vorher). Ende erst, wenn Sensor und Warnung Ruhe geben. Stichwörter: „Einstellungen für alle Rollläden“, Karte „Wetterstation“.": "Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.",
  "So lange muss die Helligkeit ununterbrochen unter „Entspannen unter“ liegen. Danach meldet der Hitzeschutz nichts mehr; der nächste Modus bzw. die Standardposition öffnet.": "The brightness must stay below “Relax below” this long without interruption. Afterwards heat protection reports nothing; the next mode or the default position opens.",
  "Woher die Sonne aufs Fenster fällt. Ohne Ausrichtung wird die Sonne nicht geprüft: der Hitzeschutz arbeitet dann nur mit Helligkeit, Sonnenhöhe und Temperaturen.": "Where the sun falls on the window from. Without an orientation the sun is not checked: heat protection then works only with brightness, sun height and temperatures.",
  "Normalerweise gelten die Sensoren aus „Einstellungen für alle Rollläden“ (Wetterstation). Nur wenn dieser Rollladen andere braucht, trägst du sie hier ein.": "Normally the sensors from “Settings for all roller shutters” (weather station) apply. Only if this roller shutter needs others, enter them here.",
  "Zugefahren wird nur, wenn es hell genug ist und innen und außen gleichzeitig über den Schwellen liegen. Die Sonne muss außerdem über dem Horizont stehen.": "It only closes when it is bright enough and inside and outside are above the thresholds at the same time. The sun must also be above the horizon.",
  "So lange muss die Helligkeit ununterbrochen über „Zufahren ab“ liegen. Jede Unterbrechung startet neu – ein kurzer Wolkenschatten löst nichts aus.": "The brightness must stay above “Close from” this long without interruption. Every interruption restarts – a brief cloud shadow triggers nothing.",
  "Am Griff ⠿ ziehen oder mit ▲▼ verschieben. Gruppentasten fahren in dieser Reihenfolge; die Automatik auch, wenn versetztes Fahren eingestellt ist.": "Drag the handle ⠿ or move with ▲▼. Group buttons move in this order; so does the automation when a stagger is set.",
  "Gilt für Automatik und Gruppentasten, nicht für Alarm, Wetterschutz und einzelne Handbedienung. 0 = nur der „Abstand zwischen Rollläden“.": "Applies to automation and group buttons, not to alarm, weather protection and individual manual operation. 0 = only the “gap between roller shutters”.",
  "Außerhalb dieser Bedingungen tut der Hitzeschutz nichts; ein schon zugefahrener entspannt erst nach der Verzögerung (kein Flattern).": "Outside these conditions heat protection does nothing; one already closed only relaxes after the delay (no flapping).",
  "Nachmittags und abends (Sonne westlich der Südrichtung) ist der Hitzeschutz nur aktiv, solange die Sonne mindestens so hoch steht.": "In the afternoon and evening (sun west of south) heat protection is only active while the sun is at least this high.",
  "Optional (Hysterese): dasselbe für die Außentemperatur. Muss unter „Außen über“ liegen. Leer = Temperatur zählt nur zum Zufahren.": "Optional (hysteresis): the same for the outdoor temperature. Must be below “Outside above”. Empty = temperature only counts for closing.",
  "Steht dieses Wort in der Überschrift einer aktiven Warnung, gilt sie als Hagelwarnung. Mehrere mit Komma trennen. Leer = zentral.": "If this word is in the headline of an active warning, it counts as a hail warning. Separate several with commas. Empty = central.",
  "Entfernung des letzten Blitzes. Auslösen, wenn er näher kommt, freigeben, wenn er weiter weg ist oder alt geworden ist.": "Distance of the last lightning. Trigger when it comes closer, release when it is farther away or has become old.",
  "Seitlicher Versatz des Firsts von der Fenstermitte (0 = mittig, rechts positiv, vom Fenster nach draußen gesehen).": "Lateral offset of the ridge from the window centre (0 = centred, right positive, seen from the window looking out).",
  "Und gleichzeitig draußen wärmer ist (Außentemperatur aus der Wetterstation). Beide Bedingungen müssen stimmen.": "And at the same time it is warmer outside (outdoor temperature from the weather station). Both conditions must be met.",
  "Ab dieser Klarheit (ununterbrochen, siehe Verzögerung) wird zugefahren. 100 % = so hell wie bei klarem Himmel.": "From this clarity (without interruption, see delay) it closes. 100 % = as bright as under a clear sky.",
  "🌤 Helligkeit jetzt: noch nicht bekannt (der Rollladen muss gespeichert sein, die Wetterstation eingerichtet).": "🌤 Brightness now: not yet known (the roller shutter must be saved and the weather station set up).",
  "Direkt nach dem Start von Home Assistant soll der Hitzeschutz nicht die volle Verzögerung abwarten müssen.": "Right after Home Assistant starts, heat protection should not have to wait the full delay.",
  "Sonne jetzt: noch nicht bekannt (der Rollladen muss gespeichert sein und einen Hitzeschutz-Modus haben).": "Sun now: not yet known (the roller shutter must be saved and have a heat protection mode).",
  "Kosinus des Einfallswinkels (1 = Sonne genau von vorne). Streiflicht darunter zählt nicht. Standard 0,1.": "Cosine of the angle of incidence (1 = sun straight from the front). Grazing light below it does not count. Default 0.1.",
  "Unter dieser Klarheit (ununterbrochen) wird entspannt. Muss kleiner sein als „Zufahren ab“ (Hysterese).": "Below this clarity (without interruption) it relaxes. Must be less than “Close from” (hysteresis).",
  "Vormittags (Sonne östlich der Südrichtung) erst ab dieser Höhe. Darunter ist die Klarheit zu ungenau.": "Before noon (sun east of south) only from this height. Below it the clarity is too inaccurate.",
  "So lange nach dem Start gilt die verkürzte Verzögerung. 0 = keine Sonderbehandlung. Leer = zentral.": "This long after the start the shortened delay applies. 0 = no special treatment. Empty = central.",
  "Richtung, in die das Fenster zeigt: 0 = Nord, 90 = Ost, 180 = Süd, 270 = West. Leer = nicht prüfen.": "Direction the window faces: 0 = north, 90 = east, 180 = south, 270 = west. Empty = do not check.",
  "Windböen der Wetterstation. Auslösen über der oberen, freigeben unter der unteren Schwelle.": "Wind gusts from the weather station. Trigger above the upper, release below the lower threshold.",
  "Eine aktive Warnung, die das Stichwort nennt (z. B. NINA), oder ein eigener Hagelsensor.": "An active warning that mentions the keyword (e.g. NINA), or an own hail sensor.",
  "Erst die Gruppe speichern, dann lässt sich hier die Reihenfolge je Rollladen einstellen.": "Save the group first, then you can set the order per roller shutter here.",
  "Die Sonne ist verdeckt, solange sie in diesem Richtungsbereich unter dieser Höhe steht.": "The sun is hidden while it is below this height within this direction range.",
  "Optional: Vor diesem Zeitpunkt wird nicht zugefahren (z. B. morgens erst ab 9:30 Uhr).": "Optional: it does not close before this time (e.g. in the morning only from 9:30).",
  "Nach dem ersten Speichern lässt sich hier wählen, für welche Rollläden die Regel gilt.": "After the first save you can choose here which roller shutters the rule applies to.",
  "So lange muss die Bedingung ununterbrochen anliegen (0 = sofort). Leer = zentral.": "The condition must be present this long without interruption (0 = immediately). Empty = central.",
  "Über der Fenster-Unterkante. Der First läuft waagerecht von der Wand nach außen.": "Above the lower edge of the window. The ridge runs horizontally outwards from the wall.",
  "Gilt in der Startphase für Zufahren und Entspannen. 0 = sofort. Leer = zentral.": "Applies in the start phase to closing and relaxing. 0 = immediately. Empty = central.",
  "Gruppe gelöscht, aber die Reihenfolge nicht bei allen Rollläden angepasst:": "Group deleted, but the order was not adjusted for all roller shutters:",
  "Nur für die Dach-Verschattung: das ganze Fenster muss im Schatten liegen.": "Only for roof shading: the whole window must be in the shade.",
  "Niederschlagsrate der Wetterstation (Regen jetzt, nicht die Tagesmenge).": "Precipitation rate from the weather station (rain now, not the daily amount).",
  "An diesem Ort steht die Sonne an diesem Tag nicht über dem Horizont.": "At this location the sun does not rise above the horizon on this day.",
  "Kein Lux-Sensor eingerichtet – dann zeigt die Grafik nur die Kurven.": "No lux sensor set up – the chart then only shows the curves.",
  "90 = senkrechte Wand, kleine Werte = flach liegendes Dachfenster.": "90 = vertical wall, small values = flat roof window.",
  "Ein älterer Blitz zählt nicht mehr als Gewitter. Leer = zentral.": "Older lightning no longer counts as a thunderstorm. Empty = central.",
  "So lange muss Ruhe sein, bevor der Schutz endet. Leer = zentral.": "It must be calm this long before the protection ends. Empty = central.",
  "Die Rollläden selbst bleiben, die Regeln der Gruppe entfallen.": "The roller shutters themselves remain, the group's rules are removed.",
  "Nicht gespeicherte Änderungen an diesem Rollladen verwerfen?": "Discard unsaved changes to this roller shutter?",
  "Optional: Nach diesem Zeitpunkt wird nicht mehr zugefahren.": "Optional: it no longer closes after this time.",
  "Details eines Modus stehen beim Rollladen (Reiter „Modi“).": "The details of a mode are at the roller shutter (tab “Modes”).",
  "Fenster nicht angegeben, es wird nur der Horizont geprüft": "window not specified, only the horizon is checked",
  "Zeit, in der die Sonne passt (Fenster, Höhe, Zeitfenster)": "time in which the sun fits (window, height, time window)",
  "✎ = beim Rollladen angepasst (Position oder Zeitpunkte).": "✎ = adjusted at the roller shutter (position or times).",
  "Nie weiter auffahren (nur beschatten, was offen ist)": "Never open further (only shade what is open)",
  "Keine eigenen: Es gelten die zentralen Warnsensoren.": "None of its own: the central warning sensors apply.",
  "Antippen nimmt einen Rollladen auf oder heraus.": "Tap to add or remove a roller shutter.",
  "Erscheint im Status („verschattet durch …“).": "Shown in the status (“shaded by …”).",
  "Ein Rollladen darf in mehreren Gruppen sein.": "A roller shutter may be in several groups.",
  "Auch der Name des Geräts in Home Assistant.": "Also the name of the device in Home Assistant.",
  "Nur zufahren, wenn es im Raum wärmer ist.": "Only close if the room is warmer.",
  "Kein Bereich – dann wird nichts verdeckt.": "No range – then nothing is hidden.",
  "Der Raffstore fährt ganz hoch (100 %).": "The raffstore moves all the way up (100 %).",
  "Wie weit die Kante vor der Wand steht.": "How far the edge stands out from the wall.",
  "Optional: an = Hagel. Leer = zentral.": "Optional: on = hail. Empty = central.",
  "Wie weit das Dach vor der Wand steht.": "How far the roof stands out from the wall.",
  "Berechnete und tatsächliche Fahrten": "Calculated and actual movements",
  "Noch keine Rollläden in der Gruppe.": "No roller shutters in the group yet.",
  "Reihenfolge der Modi je Rollladen": "Order of the modes per roller shutter",
  "Gruppe und Rollläden gespeichert.": "Group and roller shutters saved.",
  "Seitliche Breite der Dachfläche.": "Lateral width of the roof surface.",
  "Wann ist der Hitzeschutz aktiv?": "When is heat protection active?",
  "Wetterstation dieses Rollladens": "Weather station of this roller shutter",
  "Versetzt fahren: Abstand zwischen den Fahrten": "Stagger between movements",
  "Bleibt zu, solange Innen über": "Stays closed while inside above",
  "Bleibt zu, solange Außen über": "Stays closed while outside above",
  "Wohin fährt der Hitzeschutz?": "Where does heat protection move to?",
  "Innentemperatur dieses Raums": "Indoor temperature of this room",
  "Auch bei einer Wetterwarnung": "Also on a weather warning",
  "Die Markise fährt ein (0 %).": "The awning retracts (0 %).",
  "Über der Fenster-Unterkante.": "Above the lower edge of the window.",
  "Noch kein gemeinsamer Modus.": "No shared mode yet.",
  "Verzögerung beim Entspannen": "Delay when relaxing",
  "Mindest-Sonnenhöhe morgens": "Minimum sun height in the morning",
  "Sonne scheint aufs Fenster": "Sun shines on the window",
  "│ Ausrichtung des Fensters": "│ Window orientation",
  "Sensoren dieses Rollladens": "Sensors of this roller shutter",
  "Temperatursensor im Raum.": "Temperature sensor in the room.",
  "Verzögerung beim Zufahren": "Delay when closing",
  "Mindest-Sonnenhöhe abends": "Minimum sun height in the evening",
  "Helligkeitsverlauf heute": "Brightness today",
  "Lamellen beim Beschatten": "Slats when shading",
  "🖼 Ausrichtung & Schatten": "🖼 Orientation & shade",
  "für diesen Rollladen aus": "off for this roller shutter",
  "Sonne über dem Horizont": "Sun above the horizon",
  "für diesen Rollladen an": "on for this roller shutter",
  "Reihenfolge beim Fahren": "Order when moving",
  "Wie warm muss es sein?": "How warm must it be?",
  "Wie hell muss es sein?": "How bright must it be?",
  "Ziehen zum Verschieben": "Drag to move",
  "🕘 Zeiten und Neustart": "🕘 Times and restart",
  "berechnet: zugefahren": "calculated: closed",
  "Weitere Einstellungen": "More settings",
  "gemessene Helligkeit": "measured brightness",
  "Auslöser einschalten": "Switch trigger on",
  "Mindest-Einstrahlung": "Minimum irradiation",
  "+ Bereich hinzufügen": "+ Add range",
  "↕ Position & Zeiten": "↕ Position & times",
  "davon unverschattet": "of which unshaded",
  "Stichwort für Hagel": "Keyword for hail",
  "Eigene Warnsensoren": "Own warning sensors",
  "Keine Verschattung.": "No shading.",
  "Gruppe gespeichert.": "Group saved.",
  "unter dem Horizont": "below the horizon",
  "Sonne aufs Fenster": "Sun on the window",
  "Höhe der Dachkante": "Height of the roof edge",
  "Abstand des Firsts": "Ridge offset",
  "Verdeckt bis Höhe": "Covered up to height",
  "Bereich entfernen": "Remove range",
  "z. B. Nachbarhaus": "e.g. neighbouring house",
  "Gruppe bearbeiten": "Edit group",
  "Entspannen unter": "Relax below",
  "Wird berechnet …": "Calculating …",
  "Rollladen öffnen": "Open roller shutter",
  "Gruppe gelöscht.": "Group deleted.",
  "🌤 Wetterstation": "🌤 Weather station",
  "Höhe des Firsts": "Height of the ridge",
  "Regel entfernen": "Remove rule",
  "Gemeinsame Modi": "Shared modes",
  "kein Plan aktiv": "no schedule active",
  "Bahn der Sonne": "Path of the sun",
  "Name der Regel": "Name of the rule",
  "Gruppe löschen": "Delete group",
  "Sonnenverlauf": "Sun path",
  "Sensor-Faktor": "Sensor factor",
  "Sensorausfall": "Sensor failure",
  "Fensterbreite": "Window width",
  "☰ Reihenfolge": "☰ Order",
  "gilt für alle": "applies to all",
  "☀ Helligkeit": "☀ Brightness",
  "Verschattung": "Shading",
  "verschattet": "shaded",
  "Sonne jetzt": "Sun now",
  "Das Fenster": "The window",
  "Dachneigung": "Roof pitch",
  "+ Grenze/Sperre": "+ Limit/lock",
  "+ Schlummer": "+ Slumber",
  "Neue Gruppe": "New group",
  "nach rechts": "to the right",
  "Innen über": "Inside above",
  "Außen über": "Outside above",
  "☀ Auslösen": "☀ Trigger",
  "🌪 Auslöser": "🌪 Triggers",
  "📡 Sensoren": "📡 Sensors",
  "Dachbreite": "Roof width",
  "nach links": "to the left",
  "Nach unten": "Down",
  "berechnet": "calculated",
  "Startzeit": "start time",
  "Aktiv bis": "Active until",
  "Überstand": "Overhang",
  "Zuklappen": "Collapse",
  "Nach oben": "Up",
  "Aktiv ab": "Active from",
  "◀ früher": "◀ earlier",
  "später ▶": "later ▶",
  "👥 Gruppe": "👥 Group",
  "Gilt für": "Applies to",
  "geändert": "changed",
  "Endzeit": "end time",
  "Gestern": "Yesterday",
  "Verlauf": "History",
  "Neigung": "Tilt",
  "+ Zeit": "+ Time",
  "Heute": "Today",
  "Tiefe": "Depth",
  "Ist": "Actual",
  "Von": "From",
  "Bis": "To",
  "Art": "Type",
  "Auf diese Position fährt der Hitzeschutz, meist fast ganz zu (z. B. 5 %).": "Heat protection moves to this position, usually almost fully closed (e.g. 5 %).",
  "Die Lücke zur Auslöse-Schwelle verhindert Hin- und Herfahren. Leer = zentral.": "The gap to the trigger threshold prevents moving back and forth. Empty = central.",
  "Innentemperatur": "Indoor temperature",
  "Warnsensor": "Warning sensor",
  "Wandschalter auf": "Wall switch open",
  "Wandschalter zu": "Wall switch close",
  "Kontakt „{name}“": "Contact “{name}”",
  "Fensterzustand „{name}“": "Window state “{name}”",
  "Bedingung bei „{name}“": "Condition of “{name}”",
  "Position bei „{name}“": "Position for “{name}”",
  "„{name}“: Bei der Bedingung fehlt die Entität.": "“{name}”: the condition has no entity.",
  "Bitte noch ausfüllen: {felder}.": "Please also fill in: {felder}.",
  "Noch {n} aus der Vorlage ohne Angabe: wählen, „wie Vorlage“ oder „weglassen“.": "{n} from the template still without a choice: select, “as template” or “omit”.",
  "Anlegen fehlgeschlagen": "Creating failed",
  "In den <b>Einstellungen für alle Rollläden</b> fehlt noch: {felder}. Du kannst trotzdem weitermachen und es später nachtragen.": "The <b>settings for all roller shutters</b> are still missing: {felder}. You can continue anyway and add it later.",
  "Soll „{name}“ nach dem Anlegen ein- oder ausgeschaltet sein?": "Should “{name}” be on or off after creating?",
  "„{name}“ entfernen": "Remove “{name}”",
  "In der Vorlage:": "In the template:",
  "Wie „{name}“": "Like “{name}”",
  "Eine Vorlage wird einmalig kopiert; spätere Änderungen dort wirken nicht auf den neuen Rollladen. Du gehst dieselben Schritte durch wie bei den geführten Fragen, nur schon ausgefüllt.": "A template is copied once; later changes there do not affect the new roller shutter. You go through the same steps as with the guided questions, just already filled in.",
  "Dieses Cover wird schon von „{name}“ gesteuert. Zwei Behänge auf einem Antrieb arbeiten gegeneinander.": "This cover is already controlled by “{name}”. Two roller shutters on one drive work against each other.",
  "Weitere Einstellungen zum Fahren": "More movement settings",
  "Sensor „{name}“": "Sensor “{name}”",
  "Das Fenster gilt als offen, sobald einer der Sensoren offen ist (gekippt, sobald ein Griff gekippt und keiner offen ist).": "The window counts as open as soon as one of the sensors is open (tilted as soon as a handle is tilted and none is open).",
  "Winter- und Sommer-Plan werden getrennt eingeschaltet. Morgens endet das Zufahren, dann übernimmt die Standardposition ({position} %); „Selbst auffahren (statt Standardposition)“ braucht es nur für eine andere Position.": "Winter and summer schedule are switched on separately. In the morning closing ends, then the default position ({position} %) takes over; “Open by itself (instead of default position)” is only needed for a different position.",
  "<b>Ausrichtung und Verschattungen sind leer</b>, weil jedes Fenster anders liegt. Vorlage: Ausrichtung {wert}. Bitte unten in der Karte „Das Fenster“ prüfen, auch die Fensterbreite.": "<b>Orientation and shading are empty</b> because every window is different. Template: orientation {wert}. Please check in the card “The window” below, also the window width.",
  "nicht angegeben": "not specified",
  "Anzeigename": "Display name",
  "Cover": "Cover",
  "Standardwert": "Default value",
  "Handbedienung": "Manual operation",
  "(Schalter aus)": "(switch off)",
  "Durch „weglassen“ greift jetzt öfter: {was}. Wenn das nicht passt, ordne die Entität zu oder prüfe die Bedingung später im Editor.": "Because of “omit” this now applies more often: {was}. If that does not fit, assign the entity or check the condition later in the editor.",
  "Der Rollladen startet im <b>Probebetrieb</b>: Es wird gerechnet und angezeigt, aber noch nicht gefahren.": "The roller shutter starts in <b>trial mode</b>: it calculates and displays but does not move yet.",
  "„{name}“ ist angelegt": "“{name}” has been created",
  "Der Rollladen läuft im Probebetrieb. Als Nächstes kannst du mit der Messfahrt prüfen lassen, wie der Antrieb meldet (Fahrzeiten, Verzögerung, Handbedienung), oder die Einstellungen durchsehen. Achtung: Die Messfahrt bewegt den Rollladen wirklich und dauert einige Minuten.": "The roller shutter is running in trial mode. Next you can use the measurement run to check how the drive reports (travel times, delay, manual operation), or look through the settings. Note: the measurement run really moves the roller shutter and takes a few minutes.",
  "Einrichtungsassistent": "Setup assistant",
  "Schritt {n} von {gesamt}": "Step {n} of {gesamt}",
  "Damit der Rollladen z. B. bei offener Terrassentür nicht zufährt. Hat das Fenster mehrere Sensoren (z. B. Tür und Fenster), trage alle ein.": "So that the roller shutter does not close e.g. while the patio door is open. If the window has several sensors (e.g. door and window), enter all of them.",
  "Anders als der Zeitplan geht er morgens nicht von selbst auf: Der Schlummermodus fährt zur Zeit zu, die du gleich einstellst, und bleibt zu, bis jemand ihn aufhebt (z. B. durch Öffnen von Hand) – auch wenn andere Modi auffahren würden.": "Unlike the time schedule it does not open by itself in the morning: slumber mode closes at the time you set next and stays closed until someone lifts it (e.g. by opening by hand) – even if other modes would open.",
  "Nichts wird stillschweigend übernommen. „Weglassen“ entfernt Kontakt, Taste oder Bedingung.": "Nothing is taken over silently. “Omit” removes the contact, button or condition.",
  "Er wirkt erst, wenn du seinen Schalter einschaltest (Karte, Gerät oder Automation).": "It only takes effect once you switch its switch on (card, device or automation).",
  "Soll der Rollladen z. B. in der Früh zubleiben, bis ihn jemand von Hand öffnet?": "Should the roller shutter stay closed, e.g. in the morning, until someone opens it by hand?",
  "Zum Beispiel Weihnachten: abends länger offen. Wenn nicht, einfach „Weiter“.": "For example Christmas: open longer in the evening. If not, just “Next”.",
  "Sonst überschreibt die Automatik, was du von Hand eingestellt hast.": "Otherwise the automation overrides what you set by hand.",
  "Gilt, wenn gerade kein Modus etwas anderes will. 100 % = ganz auf.": "Applies when no mode wants anything else. 100 % = fully open.",
  "Bitte mindestens einen Auslöser einschalten oder „Nein“ antippen.": "Please switch on at least one trigger or tap “No”.",
  "So heißt der Rollladen in Shuttermind, z. B. „Wohnzimmer links“.": "The roller shutter's name in Shuttermind, e.g. “Living room left”.",
  "Mehrere sind möglich. Wenn nichts davon passt, einfach „Weiter“.": "Several are possible. If none fits, just “Next”.",
  "Noch keine Modi – der Rollladen bleibt auf der Standardposition.": "No modes yet – the roller shutter stays at the default position.",
  "Soll bei Sturm, Regen, Gewitter oder Hagel geschützt werden?": "Should there be protection in storm, rain, thunderstorm or hail?",
  "Oben gewinnt. Die Vorbelegung passt für die meisten Räume.": "The top one wins. The preset fits most rooms.",
  "Er wirkt sofort (mit Bedingung: sobald sie erfüllt ist).": "It takes effect immediately (with a condition: as soon as it is met).",
  "Soll der Rollladen abends zu- und morgens auffahren?": "Should the roller shutter close in the evening and open in the morning?",
  "Soll Bedienung von Hand die Automatik pausieren?": "Should manual operation pause the automation?",
  "Gibt es etwas, das den Rollladen begrenzen soll?": "Is there anything that should limit the roller shutter?",
  "Bitte den Sensor wählen oder „Nein“ antippen.": "Please choose the sensor or tap “No”.",
  "Sonst liegt der Schalter hinter dem Zahnrad.": "Otherwise the switch is behind the gear.",
  "Soll bei Hitze und Sonne beschattet werden?": "Should there be shading in heat and sun?",
  "Gibt es einen Fenster- oder Türkontakt?": "Is there a window or door contact?",
  "In welcher Reihenfolge gelten die Modi?": "In which order do the modes apply?",
  "Bitte den Rollladen (Cover) wählen.": "Please choose the roller shutter (cover).",
  "Ohne Assistent (leeres Formular)": "Without assistant (empty form)",
  "+ Mittagsschlaf (feste Position)": "+ Midday nap (fixed position)",
  "nur über Home Assistant": "only via Home Assistant",
  "auch am Antrieb selbst": "also on the drive itself",
  "Bitte einen Namen eintragen.": "Please enter a name.",
  "z. B. Tür oder Fenster links": "e.g. door or left window",
  "+ Haustier / Lüften (Grenze)": "+ Pet / airing (limit)",
  "Womit möchtest du anfangen?": "How do you want to start?",
  "Was gehört zu diesem Raum?": "What belongs to this room?",
  "noch offen (Messfahrt)": "still open (measurement run)",
  "Gibt es Sonderzeiträume?": "Are there special periods?",
  "Entität für diesen Raum": "Entity for this room",
  "+ Nächster Rollladen": "+ Next roller shutter",
  "Welcher Rollladen?": "Which roller shutter?",
  "✨ Geführte Fragen": "✨ Guided questions",
  "+ Weiterer Sensor": "+ Another sensor",
  "außen (Raffstore)": "outside (raffstore)",
  "wird weggelassen": "will be omitted",
  "Sensor entfernen": "Remove sensor",
  "+ Frost (Sperre)": "+ Frost (block)",
  "<b>Beispiel Einbruchschutz:</b> Art „Feste Position“ mit 0 %, Bedingung auf eine beliebige Entität, z. B. ein abgeschlossenes Türschloss (weitere Bedingungen mit UND, z. B. Licht aus oder niemand zu Hause). Mit „Erst nach“ (z. B. 2 Min.) löst ein versehentliches Abschließen nichts aus. Steht die Grenze/Sperre in der Modus-Liste über dem Zeit-Modus, fährt sie schon vor der regulären Schließzeit zu; endet die Bedingung, entscheiden die anderen Modi wieder neu, und Verpasstes wird so nachgeholt. Mit der Art „Grenze“ lässt sich ebenso begrenzen, z. B. nie ganz zu, solange eine Entität an ist.": "<b>Example burglary protection:</b> type “Fixed position” at 0 %, condition on any entity, e.g. a locked door lock (more conditions with AND, e.g. light off or nobody home). With “Only after” (e.g. 2 min) an accidental lock does nothing. If the limit/lock is above the Time mode in the mode list, it closes before the regular closing time; when the condition ends, the other modes decide anew and anything missed is caught up. With the type “Limit” you can limit in the same way, e.g. never fully closed while an entity is on.",
  "Die Standardposition fehlt – bitte im Schritt „Antrieb“ eintragen.": "The default position is missing – please enter it in the “Drive” step.",
  "Mittagsschlaf: hält zu bestimmten Zeiten eine feste Position (z. B. 30 %).": "Midday nap: holds a fixed position at certain times (e.g. 30 %).",
  "Haustier / Lüften: begrenzt den Rollladen auf einen Bereich, z. B. nie ganz zu.": "Pet / airing: confines the roller shutter to a range, e.g. never fully closed.",
  "Jede Grenze/Sperre kann zusätzlich an eine Bedingung geknüpft werden: eine Entität wie ein Licht, ein Türschloss oder die Anwesenheit. Dann wirkt sie nur, solange die Bedingung erfüllt ist. Du stellst das nach dem Hinzufügen unter „Wann wirkt die Grenze/Sperre?“ ein.": "Any limit/lock can also be tied to a condition: an entity such as a light, a door lock or presence. It then only applies while the condition is met. You set this after adding it, under “When does the limit/lock apply?”.",
  "Frost: sperrt automatische Fahrten, solange es friert.": "Frost: blocks automatic moves while it is freezing.",
  "+ Sonderzeitraum": "+ Special period",
  "Außen oder innen": "Outside or inside",
  "Haustierschutz": "Pet protection",
  "Mittagsschlaf": "Midday nap",
  "Zur Übersicht": "To the overview",
  "Uhrzeit „von“": "Time “from”",
  "Uhrzeit „bis“": "Time “to”",
  "Hagelwarnung": "Hail warning",
  "kein Kontakt": "no contact",
  "Passt alles?": "Is everything right?",
  "Frostsperre": "Frost block",
  "wie Vorlage": "as template",
  "oben wählen": "choose above",
  "noch offen": "still open",
  "so lassen": "leave as is",
  "‹ Zurück": "‹ Back",
  "Weiter ›": "Next ›",
  "Gekippt": "Tilted",
  "Fenster": "Window",
  "Anlegen": "Create",
  "Offen": "Open",
  "innen": "inside",
  "Ein": "On",
  "Aus": "Off",
  "ganz auf": "fully open",
  "ganz zu": "fully closed",
  "von Hand": "by hand",
  "beobachten": "observe",
  "anderes Cover": "other cover",
  "Komplett": "Everything",
  "Alles: Fahrten mit allen Meldungen, Stopp, Position, Handbedienung und Beobachten. Ergibt Vorschläge für alle Antriebswerte.": "Everything: runs with all reports, stop, position, manual operation and observation. Gives suggestions for the whole drive values.",
  "Nur Fahrzeiten": "Travel times only",
  "Mehrere Durchläufe ganz zu und ganz auf mit Pause gegen Überhitzung; vorgeschlagen wird die längste Zeit plus Puffer (10 %, mindestens 2 Sekunden).": "Several cycles fully closed and fully open with a pause against overheating; suggested is the longest time plus a margin (10 %, at least 2 seconds).",
  "Nur Stopp und Position": "Stop and position only",
  "Ganz zu und auf (als Grundlage), dann unterwegs anhalten und eine Position anfahren.": "Fully close and open (as a basis), then stop on the way and move to a position.",
  "Nur Handbedienung": "Manual operation only",
  "Du fährst den Rollladen einmal selbst; danach wird kurz beobachtet.": "You operate the roller shutter yourself once; after that it is observed briefly.",
  "Nur Sprünge beobachten": "Observe jumps only",
  "Der Rollladen steht; gemeldet wird jede Bewegung ohne Befehl, auf Wunsch während ein anderes Cover fährt.": "The roller shutter stands still; every movement without a command is reported, optionally while another cover is running.",
  "Pause": "Pause",
  "ja": "yes",
  "nein": "no",
  "noch {zeit}": "{zeit} left",
  "seit {zeit}": "for {zeit}",
  "Letzte Meldung": "Last report",
  "vor {zeit}": "{zeit} ago",
  "zu {zu} · auf {auf}": "closing {zu} · opening {auf}",
  "Gemessen": "Measured",
  "Läuft …": "Running …",
  "Erst „Fertig“ drücken, wenn der Rollladen nach der Handbedienung steht.": "Press “Done” only when the roller shutter has stopped after the manual operation.",
  "Überspringen": "Skip",
  "Angekommen": "Arrived",
  "Test abbrechen": "Cancel test",
  "Was soll gemessen werden?": "What should be measured?",
  "Shuttermind startet die Fahrt, du drückst „Angekommen“, sobald der Rollladen steht. Für Antriebe, die die Ankunft spät oder gar nicht melden (z. B. FRITZ!Box).": "Shuttermind starts the run, you press “Arrived” as soon as the roller shutter has stopped. For drives that report the arrival late or not at all (e.g. FRITZ!Box).",
  "Die Ankunft kommt aus den Meldungen des Antriebs. Meldet er nur selten (z. B. alle 30 Sekunden), ist die Stoppuhr genauer.": "The arrival comes from the reports of the drive. If it reports only rarely (e.g. every 30 seconds), the stopwatch is more accurate.",
  "Von Hand fahren": "Operate by hand",
  "Keine Bedienung am Rollladen": "No control at the roller shutter",
  "Nicht testen": "Do not test",
  "Der Test bittet dich, den Rollladen einmal direkt zu fahren (Wandschalter, Fernbedienung oder App des Herstellers). Daran sieht er, ob Handbedienung gemeldet wird. „Fertig“ erst drücken, wenn er wieder steht.": "The test asks you to operate the roller shutter once directly (wall switch, remote control or the manufacturer’s app). This shows whether manual operation is reported. Press “Done” only when it has stopped again.",
  "Nur über Home Assistant bedienbar. Ohne eigene Bedienung kann eine Bewegung ohne Befehl aus Home Assistant nur eine falsche Meldung sein: Vorschlag „Nur über Home Assistant“. Wandschalter und Karten in Home Assistant zählen weiter.": "Can only be operated via Home Assistant. Without controls of its own, a movement without a command from Home Assistant can only be a false report: suggestion “Only via Home Assistant”. Wall switches and cards in Home Assistant still count.",
  "„Wie wird dieser Rollladen bedient?“ bleibt offen; dann bitte selbst einstellen.": "“How is this roller shutter operated?” stays unset; please choose it yourself.",
  "Manche Antriebe (z. B. Velux an der KLF200) melden falsche Sprünge, wenn ein anderes Cover am selben Gateway fährt. Das gewählte Cover fährt dazu kurz in die Gegenrichtung und danach zurück an seinen Platz.": "Some drives (e.g. Velux on the KLF200) report false jumps when another cover on the same gateway is running. For this the chosen cover briefly moves in the opposite direction and then back to where it was.",
  "Kein anderes Cover derselben Plattform gefunden.": "No other cover of the same platform found.",
  "Dauer etwa 1 Minute.": "Takes about 1 minute.",
  "Dauer etwa {n} Minuten.": "Takes about {n} minutes.",
  "Gespeichert: auf {auf} s, zu {zu} s. Löscht beide Fahrzeiten.": "Saved: opening {auf} s, closing {zu} s. Deletes both travel times.",
  "Testfahrten, bei denen Shuttermind jede Meldung des Antriebs aufzeichnet. Daraus schlägt es die Antriebswerte vor: Meldet „öffnet/schließt“, Verzögerung der Rückmeldung, Fahrzeiten, Position anfahrbar, Stopp möglich und woran Handbedienung erkannt wird. Du kannst alles auf einmal oder nur einen Teil messen; übernommen wird nur, was du auswählst.": "Test runs during which Shuttermind records every report of the drive. From them it suggests the drive values: reports “opening/closing”, feedback delay, travel times, position can be set, stop possible and how manual operation is detected. You can measure everything at once or only a part; only what you select is applied.",
  "Der Rollladen fährt wirklich": "The roller shutter really moves",
  "– auch im Probebetrieb. Die Automatik pausiert währenddessen. Der Rollladen muss vorher gespeichert sein.": "– even in trial mode. The automation pauses meanwhile. The roller shutter must be saved beforehand.",
  "bei {t} °C": "at {t} °C",
  "sollte auf {ziel} %, stand auf {ist} %": "should have gone to {ziel} %, was at {ist} %",
  "vermutlich festgefroren": "probably frozen",
  "Nicht angekommen": "Did not arrive",
  "– Fahrten, die ihr Ziel nicht erreicht haben": "– runs that did not reach their target",
  "nicht getestet": "not tested",
  "Abstand der Meldungen": "Interval of reports",
  "bis {wert}": "up to {wert}",
  "Fahrzeit zu / auf": "Closing / opening time",
  "(längste)": "(longest)",
  "Endlagen (zu / auf)": "End positions (closed / open)",
  "Position angefahren": "Moved to position",
  "steht auf {wert}": "stands at {wert}",
  "Stopp hält an": "Stop halts the roller shutter",
  "Handbedienung gemeldet": "Manual operation reported",
  "Sprünge ohne Befehl": "Jumps without a command",
  "schon so eingestellt": "already set like this",
  "Übernommen – bitte oben „Speichern“.": "Applied – please press “Save” above.",
  "Ausgewählte übernehmen": "Apply selected",
  "Danach speichern.": "Then save.",
  "– alles übernommen": "– all applied",
  "Vorschläge zum Übernehmen": "Suggestions to apply",
  "Vorschläge – alles übernommen": "Suggestions – all applied",
  "(außer im Probebetrieb). Ein festgehaltener Modus endet <b>automatisch nach 30 Minuten</b>, beim Zurücksetzen oder mit „Test beenden“.": "(except in trial mode). A forced mode ends <b>automatically after 30 minutes</b>, on reset or with “End test”.",
  "Es gilt der zuletzt <b>gespeicherte</b> Stand des Rollladens": "The last <b>saved</b> state of the roller shutter applies",
  "– du hast ungespeicherte Änderungen": "– you have unsaved changes",
  "Dasselbe geht auch über die Entitäten „Test: Modus festhalten“ und „Test: Schlummermodus auslösen“ sowie die Aktionen": "The same also works via the entities “Test: hold mode” and “Test: trigger slumber mode” and the actions",
  "keine Fahrt": "no movement",
  "nicht unter {p} %": "not below {p} %",
  "nicht über {p} %": "not above {p} %",
  "Grund": "Reason",
  "Nur Rechnen – es wird nichts gefahren und nichts gespeichert. Gerechnet wird mit den gespeicherten Einstellungen und dem aktuellen Stand (Schalter, Schlummermodus, Pausen). Hitzeschutz und künftige Zeitpunkte „Nach der Helligkeit“ hängen von Sensorwerten ab und werden nicht vorhergesagt; Bedingungen (Alternative Position, Grenze/Sperre) gelten so wie zuletzt ausgewertet.": "Calculation only – nothing is moved and nothing is saved. It uses the saved settings and the current state (switches, slumber mode, pauses). Heat protection and future points in time “By brightness” depend on sensor values and are not predicted; conditions (alternative position, limit/lock) apply as last evaluated.",
  "Fahrzeit auf und Fahrzeit zu löschen?": "Delete opening time and closing time?",
  "Fehlgeschlagen: {fehler}": "Failed: {fehler}",
  "Modus „{modus}“ ist festgehalten bis {bis} Uhr.": "Mode “{modus}” is forced until {bis}.",
  "Der Schlummermodus wird sofort ausgelöst, danach lässt sich das Aufheben ausprobieren (Öffnen von Hand, Knopf „Schlummermodus aufheben“ oder Reset).": "Slumber mode is triggered immediately; then you can try out ending it (opening by hand, the “Cancel slumber mode” button or reset).",
  "Der Modus gilt unabhängig von Zeiten und Bedingungen als aktiv und liefert seine Position. Fenster-Verhalten, Grenze/Sperre und Sperren wirken weiter.": "The mode counts as active regardless of times and conditions and supplies its position. Window behaviour, limits/locks and locks still apply.",
  "Einen Modus von Hand festhalten, um Positionen und Verhalten auszuprobieren, ohne auf Zeiten zu warten.": "Force a mode by hand to try out positions and behaviour without waiting for times.",
  "Je Durchlauf einmal ganz zu und ganz auf. Mehr Durchläufe = genauere Fahrzeit.": "Each cycle fully closed and fully open once. More cycles = more accurate travel time.",
  "Vorschläge der Messfahrt übernommen – bitte speichern.": "Measurement run suggestions applied – please save.",
  "Damit der Motor nicht überhitzt. Standard 2 Minuten.": "So that the motor does not overheat. Default 2 minutes.",
  "Ein anderes Cover derselben Plattform fahren lassen": "Let another cover of the same platform run",
  "Test beendet – die normale Automatik gilt wieder.": "Test ended – the normal automation applies again.",
  "Geöffnet (ein Sensor ist offen oder gekippt)": "Open (one sensor is open or tilted)",
  "Was gilt zu einer anderen Uhrzeit?": "What applies at another time?",
  "Position überschreiben (optional)": "Override position (optional)",
  "Pause zwischen den Durchläufen": "Pause between cycles",
  "Welches Cover darf fahren?": "Which cover may run?",
  "Modus festhalten (30 Min.)": "Force mode (30 min)",
  "leer = Position des Modus": "empty = position of the mode",
  "Schlummermodus ausgelöst.": "Slumber mode triggered.",
  "Ich bestätige (Stoppuhr)": "I confirm (stopwatch)",
  "Fahrzeiten zurücksetzen": "Reset travel times",
  "Schlummermodus testen": "Test slumber mode",
  "Verlauf an diesem Tag": "Course of this day",
  "Messfahrt starten": "Start measurement run",
  "Meldet der Antrieb": "Reported by the drive",
  "Vorschau berechnen": "Calculate preview",
  "Wie es dazu kommt": "How this comes about",
  "Modus festhalten": "Force mode",
  "Fehlgeschlagen.": "Failed.",
  "Jetzt auslösen": "Trigger now",
  "Fensterzustand": "Window state",
  "Test beenden": "End test",
  "Geschlossen": "Closed",
  "Durchläufe": "Cycles",
  "Vorschau": "Preview",
  "Ankunft": "Arrival",
  "Warnung": "Warning",
  "Fehler": "Error",
  "Datum;Uhrzeit;Rollladen;Stufe;Text": "Date;Time;Roller shutter;Level;Text",
  "Letzte 7 Tage": "Last 7 days",
  "Letzte 30 Tage": "Last 30 days",
  "Von – bis": "From – to",
  "Alle Rollläden": "All roller shutters",
  "z. B. Handbedienung": "e.g. manual operation",
  "CSV herunterladen": "Download CSV",
  "Protokoll konnte nicht geladen werden:": "Could not load the log:",
  "Keine Einträge in diesem Zeitraum.": "No entries in this period.",
  "Angezeigt: die neuesten {n} von {gesamt} Einträgen. Die CSV-Datei enthält alle.": "Shown: the newest {n} of {gesamt} entries. The CSV file contains all of them.",
  "Es gibt noch ältere Einträge in diesem Zeitraum. Zeitraum verkleinern oder filtern.": "There are older entries in this period. Narrow the period or filter.",
  "Aufbewahrt werden {n} Tage (einstellbar unten).": "Kept for {n} days (adjustable below).",
  "Lädt …": "Loading …",
  "Protokoll aller Rollläden": "Log of all roller shutters",
  "Neueste zuerst: Fahrten, Cover-Wechsel, erkannte Handbedienung, Meldungen.": "Newest first: runs, cover changes, detected manual operation, messages.",
  "Noch keine Einträge.": "No entries yet.",
  "Der Rollladen ist noch nicht gespeichert oder geladen.": "The roller shutter has not been saved or loaded yet.",
  "Rollladen jetzt": "Roller shutter now",
  "Aus den Einstellungen im Reiter „Allgemein“; Motorschutz und Sprünge aus dem laufenden Betrieb.": "From the settings on the “General” tab; motor protection and jumps from live operation.",
  "Beteiligte Entitäten": "Entities involved",
  "Alle Entitäten, die dieser Rollladen benutzt, mit Zustand und wann sie sich zuletzt gemeldet haben.": "All entities this roller shutter uses, with their state and when they last reported.",
  "Kopiert – du kannst den Text jetzt einfügen.": "Copied – you can paste the text now.",
  "Automatisch kopieren ging nicht. Den Text unten markieren und kopieren.": "Automatic copying did not work. Select and copy the text below.",
  "Herunterladen fehlgeschlagen: {fehler}": "Download failed: {fehler}",
  "Diagnose konnte nicht geladen werden:": "Could not load the diagnostics:",
  "Als Text kopieren": "Copy as text",
  "Vollständig herunterladen": "Download full report",
  "Stand": "As of",
  "Text ansehen": "View text",
  "Auffälligkeiten": "Findings",
  "Nichts Auffälliges.": "Nothing unusual.",
  "Keine Entitäten eingetragen.": "No entities entered.",
  "gerade eben": "just now",
  "vor {n} Min.": "{n} min ago",
  "vor {n} Std.": "{n} h ago",
  "deaktiviert": "disabled",
  "fehlt": "missing",
  "Verwendung": "Use",
  "Zustand": "State",
  "Gemeldet": "Reported",
  "Ziel": "Target",
  "Jetzt": "Now",
  "Auffällig": "Findings",
  "Diagnose dieses Rollladens öffnen": "Open the diagnostics of this roller shutter",
  "Keine Gruppen.": "No groups.",
  "Was bei den Einstellungen für alle Rollläden auffällt, darunter alle Rollläden in Kürze. Ein Klick auf den Namen öffnet dessen Diagnose.": "What stands out in the settings for all roller shutters, below that all roller shutters in brief. A click on the name opens its diagnostics.",
  "Was gerade auffällt, wichtigstes zuerst. Mit „Als Text kopieren“ lässt sich alles in eine Nachricht einfügen, z. B. für eine Fehlermeldung.": "What currently stands out, most important first. With “Copy as text” you can paste everything into a message, e.g. for a bug report.",
  "Entitäten der Einstellungen für alle Rollläden": "Entities of the settings for all roller shutters",
  "Wetterstation, Warnsensoren, Alarme und Benachrichtigungen.": "Weather station, warning sensors, alarms and notifications.",
  "Einstellung der Diagnose": "Diagnostics setting",
  "Messwert gilt als veraltet nach": "Reading counts as stale after",
  "Meldet sich ein Sensor (z. B. Lux, Temperatur) so lange nicht, nennt die Diagnose ihn als auffällig. Schalter, Kontakte und Cover zählen nicht. 0 = nie. Vorgabe: 24.": "If a sensor (e.g. lux, temperature) does not report for this long, the diagnostics list it as a finding. Switches, contacts and covers do not count. 0 = never. Default: 24.",
  "Noch keine Entscheidung bekannt – der Rollladen muss gespeichert und geladen sein.": "No decision known yet – the roller shutter must be saved and loaded.",
  "Automatik aus": "Automation off",
  "Automatik an": "Automation on",
  "Probebetrieb (fährt nicht)": "Trial mode (does not move)",
  "Schlummermodus hält": "Slumber mode is holding",
  "Handbedienung bis {zeit}": "Manual operation until {zeit}",
  "Fahrbefehle gesperrt bis {zeit}": "Move commands locked until {zeit}",
  "gewinnt": "wins",
  "überstimmt": "overruled",
  "inaktiv": "inactive",
  "stumm": "silent",
  "Grenzen": "Limits",
  "wartet": "waiting",
  "Was los ist": "What is going on",
  "Keine aktiven Modi.": "No active modes.",
  "jetzt {p} %": "now {p} %",
  "Der oberste Modus mit einer Position gewinnt (Reihenfolge wie im Reiter „Modi“). Fenster-Verhalten, Grenzen und Handbedienung wirken zusätzlich.": "The topmost mode with a position wins (order as on the “Modes” tab). Window behaviour, limits and manual operation apply in addition.",
  "Fahrplan": "Schedule",
  "Diagnose – warum steht der Rollladen so?": "Diagnostics – why is the roller shutter like this?",
  "Live aus der laufenden Steuerung: welcher Modus gerade entscheidet, wer überstimmt wurde und warum die anderen nichts melden.": "Live from the running control: which mode currently decides, which was overruled and why the others report nothing.",
  "„{name}“": "“{name}”",
  "wie in der Gruppe": "as in the group",
  "„{name}“ fährt auf die berechnete Position.": "“{name}” is moving to the calculated position.",
  "Neuer Zustand": "New state",
  "Nicht gespeicherte Änderungen an der Gruppe verwerfen?": "Discard unsaved changes to the group?",
  "Die letzten 20 Ereignisse dieses Rollladens, neueste zuerst: Cover-Wechsel (Zustand und Position), eigene Fahrten, erkannte Handbedienung mit Begründung und Meldungen. Alles Weitere steht im Protokoll (⚙ Einstellungen → Reiter „📜 Protokoll“).": "The last 20 events of this roller shutter, newest first: cover changes (state and position), own runs, detected manual operation with reason and messages. Everything else is in the log (⚙ Settings → “📜 Log” tab).",
  "Neu laden": "Reload",
  "Protokoll": "Log",
  "Suche": "Search",
};

const STIL = `
  :host { display:block; font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); color: var(--primary-text-color); }
  [hidden] { display: none !important; }
  * { box-sizing: border-box; }
  .seite { max-width: 1100px; margin: 0 auto; padding: 16px 16px 80px; }
  h1 { font-weight: 400; font-size: 1.9em; margin: 4px 0 12px; }
  h2 { font-weight: 500; font-size: 1.35em; margin: 0; }
  h3 { font-weight: 500; font-size: 1.05em; margin: 0; display:flex; align-items:center; gap:8px; }
  .klein { font-size: .82em; color: var(--secondary-text-color); }
  .fv-offen { margin: 4px 0 8px; padding-left: 20px; font-weight: 400; }
  [data-fahrverhalten-offen] .klein-knopf { margin-top: 8px; }
  .tp-balken { flex: 1; height: 10px; border-radius: 5px; background: var(--divider-color, #ddd); overflow: hidden; }
  .tp-balken > div { height: 100%; background: var(--primary-color, #03a9f4); }
  .sv { width: 100%; height: auto; background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-radius: 8px; }
  .sv-gitter { stroke: var(--divider-color, #ddd); stroke-width: 1; }
  .sv-text { fill: var(--secondary-text-color, #666); font-size: 11px; }
  .sv-schatten { fill: rgba(120, 120, 120, .45); }
  .sv-frei { fill: rgba(255, 193, 7, .35); }
  .sv-ausrichtung { stroke: var(--primary-text-color, #333); stroke-width: 1.5; stroke-dasharray: 4 3; }
  .sv-bahn { fill: none; stroke-width: 2; stroke-linejoin: round; }
  .sv-legende { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 6px 0; }
  .sv-kaestchen { display: inline-block; width: 12px; height: 12px; border-radius: 2px; vertical-align: -2px; margin-right: 4px; }
  i.sv-kaestchen.sv-schatten { background: rgba(120, 120, 120, .55); }
  i.sv-kaestchen.sv-frei { background: rgba(255, 193, 7, .55); }
  .hv-tag { fill: rgba(120, 120, 120, .12); }
  .hv-aktiv { fill: rgba(76, 175, 80, .18); }
  .hv-klar { fill: none; stroke: #777; stroke-width: 2; }
  .hv-zu { fill: none; stroke: #e53935; stroke-width: 2; stroke-dasharray: 6 4; }
  .hv-auf { fill: none; stroke: #42a5f5; stroke-width: 2.5; stroke-dasharray: 6 4; }
  .hv-gemessen { fill: none; stroke: #ff9800; stroke-width: 2.5; stroke-linejoin: round; }
  .hv-blass { opacity: .4; }
  .diag-flaggen { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 10px; }
  .chip { display: inline-block; padding: 2px 10px; border-radius: 12px; background: var(--secondary-background-color, #eee); font-size: 12px; }
  .chip.chip-warn { background: rgba(255, 152, 0, .3); }
  .diag-tabelle td, .diag-tabelle th { padding: 4px 10px 4px 0; text-align: left; vertical-align: top; }
  .diag-status { white-space: nowrap; }
  .diag-tabelle { border-collapse: collapse; width: 100%; }
  .dg-zeile { padding: 6px 10px; margin: 4px 0; border-radius: 6px; background: rgba(127, 127, 127, .1); overflow-wrap: anywhere; }
  .dg-zeile.dg-fehler { background: rgba(198, 40, 40, .18); }
  .dg-zeile.dg-warnung { background: rgba(255, 152, 0, .2); }
  .dg-zeile.dg-gut { background: rgba(67, 160, 71, .18); }
  .dg-knoepfe { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .dg-text textarea { width: 100%; box-sizing: border-box; font-family: monospace; font-size: .85em; }
  .dg-werte th { width: 40%; font-weight: normal; color: var(--secondary-text-color); }
  tr.dg-schlecht td { color: var(--error-color, #c62828); }
  .experte-markiert { border-left: 3px solid var(--warning-color, #ff9800); padding-left: 8px; }
  .experte-hinweis { display: block; font-size: .8em; color: var(--secondary-text-color); margin-top: 2px; }
  .link-knopf { background: none; border: none; padding: 0; color: var(--primary-color, #03a9f4); cursor: pointer; font: inherit; text-decoration: underline; text-align: left; }
  .verlauf-tabelle { width: 100%; border-collapse: collapse; font-size: .9em; }
  .verlauf-tabelle th, .verlauf-tabelle td { text-align: left; vertical-align: top; padding: 4px 10px 4px 0; overflow-wrap: anywhere; }
  @media (max-width: 520px) {
    .diag-tabelle, .diag-tabelle tbody { display: block; }
    .diag-tabelle tr { display: flex; flex-wrap: wrap; column-gap: 8px; padding: 6px 4px; border-top: 1px solid var(--divider-color, #444); }
    .diag-tabelle tr:first-child { display: none; }
    .diag-tabelle td { display: block; padding: 0; }
    .diag-tabelle td:last-child { flex-basis: 100%; overflow-wrap: anywhere; }
    tr.diag-gewinner { background: rgba(76, 175, 80, .15); }
    tr.diag-gewinner td { background: transparent; }
  }
  tr.diag-gewinner td { background: rgba(76, 175, 80, .15); }
  tr.diag-inaktiv td, tr.diag-stumm td { opacity: .65; }
  .hv-sim { fill: rgba(229, 57, 53, .7); }
  .hv-ist-flaeche { fill: rgba(66, 165, 245, .25); stroke: none; }
  .hv-ist { fill: none; stroke: #42a5f5; stroke-width: 2; }
  .hv-leiste { margin-top: 4px; }
  .hv-tage { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 6px; }
  .hv-messpunkt { fill: #ff9800; }
  .hv-jetzt { stroke: var(--primary-text-color, #333); stroke-width: 1.5; stroke-dasharray: 2 3; }
  .hv-leg { display: inline-block; width: 16px; height: 3px; vertical-align: 3px; margin-right: 4px; }
  .sv-punkt { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }
  .sv-tabelle td, .sv-tabelle th { padding: 4px 10px 4px 0; text-align: left; vertical-align: top; }
  .sv-tabelle td:first-child { position: relative; padding-left: 18px; }
  .sv-tabelle td:first-child .sv-punkt { position: absolute; left: 0; top: .6em; }
  @media (max-width: 520px) {
    .sv-tabelle { font-size: .85em; }
    .tab, .modus-tab, .unter-tab { padding: 8px 9px; }
  }
  .protokoll { max-height: 420px; overflow-y: auto; font-size: .9em; }
  .protokoll-lang { max-height: 70vh; }
  .protokoll-zeile { padding: 2px 0; border-bottom: 1px solid var(--divider-color, #ddd); }
  .protokoll-zeile.fehler { color: var(--error-color, #c00); }
  .icon { font-size: 1.15em; } .icon.gross { font-size: 1.8em; }

  /* Karten */
  .stapel { display: flex; flex-direction: column; gap: 14px; }
  .karte { background: var(--card-background-color, #fff); border-radius: 12px; border: 1px solid var(--divider-color, #ddd); overflow: hidden; }
  .karte > header { padding: 12px 16px 0; }
  .karte .intro { margin: 6px 0 0; color: var(--secondary-text-color); font-size: .9em; line-height: 1.45; }
  .karte-inhalt { padding: 12px 16px 16px; display: flex; flex-direction: column; gap: 12px; }
  .karte + .karte { margin-top: 14px; }
  .stapel > .karte + .karte, .karte-inhalt > .karte + .karte { margin-top: 0; }
  .karte-inhalt > p { margin: 0; }
  h4.zwischen { margin: 4px 0 0; font-size: .95em; }
  .raster + h4.zwischen, .warn-liste + h4.zwischen { border-top: 1px dashed var(--divider-color, #ddd); padding-top: 12px; }
  .warn-liste + h4.zwischen { margin-top: 12px; } .fehlt { overflow-wrap: anywhere; }
  .auswahl-voll { display: none; font-size: .9em; }
  @media (max-width: 520px) { .auswahl-voll { display: block; overflow-wrap: anywhere; } }
  .as-frage { margin-bottom: 8px; font-size: 1.15em; }
  .as-janein { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
  .as-balken { margin: 0 0 12px; height: 6px; flex: none; }
  .as-balken > div { height: 100%; background: var(--primary-color, #03a9f4); }
  .as-fuss { display: flex; justify-content: space-between; gap: 8px; margin-top: 12px; }
  .as-schalter { display: flex; flex-direction: column; margin: 8px 0 12px; }
  .as-schalter .as-janein { margin: 6px 0; }
  .as-block { border-top: 1px solid var(--divider-color, #444); padding-top: 12px; margin-top: 12px; display: flex; flex-direction: column; gap: 12px; }
  .as-block > button, .schritt-inhalt > button.gefahr { align-self: flex-start; }
  .as-block .as-schalter { margin: 0; }
  .as-raum { border: 1px solid var(--primary-color, #03a9f4); border-radius: 10px; padding: 0 12px 4px; margin-bottom: 14px; }
  .as-eingerueckt { margin-left: 28px; }
  .as-rang { display: flex; align-items: center; gap: 10px; }
  .as-rang .knoepfe { margin-left: auto; }
  .as-liste { display: grid; grid-template-columns: auto 1fr; gap: 4px 16px; margin: 0 0 8px; }
  @media (max-width: 600px) { .as-liste { grid-template-columns: 1fr; gap: 0; } .as-liste dt { margin-top: 6px; } }
  .as-liste dd { margin: 0; overflow-wrap: anywhere; }
  .hv-schieben { overflow-x: auto; }
  .hv-schieben > div { min-width: 600px; }
  .karte.info-box { border-color: var(--primary-color, #03a9f4); }
  /* Gruppen-Editor: in der Regel keine weiteren Kästen, nur Abschnitte mit Trennlinie (spart Breite am Handy) */
  .regel .karte { background: transparent; border: 0; border-top: 1px solid var(--divider-color, #ddd); border-radius: 0; }
  .regel .karte > header { padding: 12px 0 0; }
  .regel .karte-inhalt { padding: 12px 0 4px; }
  .reihenfolge { list-style: none; margin: 4px 0; padding: 0; display: flex; flex-direction: column; gap: 6px; max-width: 520px; }
  .rf-zeile { display: flex; align-items: center; gap: 10px; padding: 6px 10px; border: 1px solid var(--divider-color, #ddd); border-radius: 8px; background: var(--secondary-background-color, #f6f6f6); }
  .rf-zeile.zieht { opacity: .5; }
  .zeile-karte.gruppen-regel { border-left: 4px solid #8e5bd6; background: rgba(142, 91, 214, .07); }
  .chip.chip-gruppe { background: rgba(142, 91, 214, .22); border-color: rgba(142, 91, 214, .6); }
  .chip.chip-gruppe.chip-aus { background: var(--secondary-background-color, #eee); color: var(--secondary-text-color); text-decoration: line-through; }
  .gruppen-karte .gruppen-modi { margin-bottom: 6px; }
  .gr-etikett { display: inline-block; font-size: .78em; padding: 1px 8px; border-radius: 10px; background: rgba(142, 91, 214, .25); color: var(--primary-text-color); margin-right: 4px; }
  .rb-leiste { display: flex; flex-wrap: wrap; gap: 6px; align-items: stretch; }
  .rb { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px 5px 6px; border-radius: 8px; border: 1px solid transparent; font: inherit; text-align: left; cursor: grab; max-width: 230px; color: var(--primary-text-color); }
  .rb-text { display: flex; flex-direction: column; min-width: 0; }
  .rb-text b, .rb-text .klein { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .rb-nr { font-size: .75em; font-weight: 600; min-width: 1.4em; text-align: center; opacity: .8; }
  .rb-regel { background: rgba(142, 91, 214, .14); border-color: rgba(142, 91, 214, .55); }
  .rb-regel.fremd { border-style: dashed; }
  .raster.anpassen { margin-top: 6px; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); }
  .uebernehmen .hinweis { margin: 4px 0 0; }
  .regel-liste { display: flex; flex-direction: column; gap: 10px; }
  .zwei-zeilen { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .gilt-fuer { margin-bottom: 8px; }
  .gilt-fuer .hinweis { margin: 6px 0 0; }
  .zeile-karte.gruppen-regel { align-items: flex-start; }
  .zeile-karte.gruppen-regel > .knoepfe { align-self: flex-start; }
  .doppelt { color: var(--warning-color, #e0a000); }
  @media (max-width: 600px) {
    .modus-tabs { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: thin; }
    .modus-tabs .modus-tab { flex: 0 0 auto; }
  }
  .rb-modus { background: rgba(3, 169, 244, .12); border-color: rgba(3, 169, 244, .5); }
  .rb.aus { background: var(--secondary-background-color, #eee); border-color: var(--divider-color, #ccc); opacity: .65; }
  .rb.gewaehlt { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
  .rb.zieht { opacity: .4; }
  .rb.rb-ziel { box-shadow: -5px 0 0 var(--primary-text-color, #fff), -5px 0 10px rgba(255, 255, 255, .5); }
  .rb.rb-ziel-hinten { box-shadow: 5px 0 0 var(--primary-text-color, #fff), 5px 0 10px rgba(255, 255, 255, .5); }
  .rb-standard { background: transparent; border: 1px dashed var(--divider-color, #ccc); cursor: default; opacity: .8; }
  .rb-steuer { flex-basis: 100%; display: flex; gap: 6px; flex-wrap: wrap; align-items: center; padding: 2px 0 4px 8px; border-left: 2px solid var(--primary-color, #03a9f4); }
  .rf-zeile.rf-ziel { outline: 2px solid var(--primary-color, #03a9f4); }
  .rf-griff { cursor: grab; touch-action: none; user-select: none; font-size: 1.2em; padding: 2px 4px; color: var(--secondary-text-color, #666); }
  .rf-nr { width: 2em; color: var(--secondary-text-color, #666); }
  .rf-name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .zeile-karte { border: 1px solid var(--divider-color, #ddd); border-radius: 10px; padding: 12px; display: flex; flex-direction: column; gap: 10px; background: var(--secondary-background-color, #f6f6f6); }
  .zeile-karte > button, .karte-inhalt > button, .karte-inhalt > p > button { align-self: flex-start; }
  .zeile-karte.as-rang { flex-direction: row; align-items: center; }
  .zeile-karte.schwach { flex-direction: row; align-items: center; gap: 10px; opacity: .75; background: transparent; border-style: dashed; }
  .zeile-kopf { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: flex-end; }
  .warn-liste { display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
  .warn-zeile { display: flex; gap: 10px; align-items: flex-start; align-self: stretch; max-width: 720px; } .warn-zeile > .feld { flex: 1; min-width: 0; } .warn-zeile > button { margin-top: 26px; flex: none; }
  .wand-kopf { align-items: flex-start; justify-content: flex-start; flex-wrap: nowrap; } .wand-kopf > .rang, .wand-kopf > .knoepfe { margin-top: 26px; flex: none; }
  .wand-kopf > .knoepfe { margin-left: auto; } .wand-name { flex: 0 1 calc(50% - 6px); min-width: 0; } .wand-name .feld { width: 100%; }
  .wand-tasten { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  .wand-taste { border: 1px solid var(--divider-color, #444); border-radius: 8px; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; min-width: 0; }
  .wand-rollen summary, .wand-regeln summary { cursor: pointer; font-size: .9em; } .wand-regeln { margin: 6px 0 10px; } .wand-rollenliste { margin-bottom: 8px; } .wand-taste select:disabled { opacity: .5; cursor: not-allowed; } .wand-rollenliste { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px; margin-top: 8px; }
  .wand-taste h4 { margin: 0; font-size: .95em; } .wand-gelernt { margin: 0; font-size: .85em; color: var(--primary-text-color); opacity: .85; overflow-wrap: anywhere; }
  @media (max-width: 600px) { .wand-tasten { grid-template-columns: minmax(0, 1fr); } .wand-name { flex: 1 1 auto; } }
  .karte-inhalt > p.as-zustand, p.as-zustand { margin: 14px 0 0; }
  .fz-kopf { display:flex; flex-wrap: wrap; gap: 8px 16px; align-items: flex-end; }
  .fz-kopf .fz-name { min-width: 200px; flex: 1 1 200px; } .fz-kopf .fz-verkn { min-width: 220px; }
  .fz-bedingungen { display:flex; flex-direction: column; gap: 8px; align-items: flex-start; margin-left: 34px; }
  .bed-zeile { display:flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .bed-zeile select { width: auto; min-width: 170px; max-width: 320px; flex: 0 1 auto; }
  .bed-zeile .klein-knopf { flex: none; }
  .bed-wort { color: var(--secondary-text-color); min-width: 36px; font-size: .92em; }
  .fz-verhalten { display:flex; gap: 10px; align-items: flex-start; margin-left: 34px; padding-top: 10px; border-top: 1px dashed var(--divider-color, #555); }
  .fz-verhalten .fv-zeile, .fz-verhalten .fv-block { flex: 1; min-width: 0; }
  .fv-block .info-hinweis { margin-top: 8px; border-left: 3px solid var(--warning-color, #ffa600); }
  .karten-raster + .karte { margin-top: 16px; }
  .kopfzeile { margin-bottom: 12px; }
  .stand { margin: -8px 0 8px; }
  .stand-neustart { color: var(--warning-color, #ff9800); }
  .regel > .info-hinweis, .regel > .raster { margin-bottom: 12px; }
  .regel { border: 1px solid var(--divider-color, #444); border-radius: 10px; padding: 12px; margin-bottom: 12px; }
  @media (max-width: 480px) { .zeile-karte.schwach { flex-wrap: wrap; } .zeile-karte.schwach .satz { flex-basis: 100%; } }
  /* Handy: Nummer in eigener Zeile, „Wenn“, „ist“ und „Dann“ in einer Spalte, alle Felder daneben bündig */
  @media (max-width: 600px) { .fz-kopf > .rang { margin-right: 100%; } .fz-bedingungen, .fz-verhalten { margin-left: 0; } .bed-zeile { display: grid; grid-template-columns: 36px minmax(0, 1fr) 32px; align-self: stretch; gap: 8px 10px; } .bed-zeile > .bed-wort { grid-column: 1; } .bed-zeile > select { grid-column: 2; width: 100%; min-width: 0; max-width: none; } .bed-zeile > .klein-knopf { grid-column: 3; grid-row: 1; } .fz-bedingungen > .klein-knopf { margin-left: 46px; } }
  .fv-zustand { padding: 8px 10px; border-left: 3px solid var(--divider-color, #888); background: var(--secondary-background-color, #f2f2f2); border-radius: 6px; margin-bottom: 8px; }
  .zeile-fuss { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .satz { color: var(--secondary-text-color); font-size: .88em; }
  .rang { display:inline-flex; align-items:center; justify-content:center; min-width: 24px; height: 24px; padding: 0 6px; border-radius: 12px; background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); font-size: .8em; font-weight: 600; }
  .schwach .rang { background: var(--divider-color, #888); }

  /* Kopf des Editors */
  .kopfzeile { display:flex; justify-content: space-between; align-items:center; flex-wrap: wrap; gap: 8px; }
  .kopf-knoepfe, .ek-knoepfe, .rk-knoepfe { display:flex; gap: 8px; }
  .editor-kopf { position: sticky; top: 0; z-index: 5; display:flex; justify-content: space-between; align-items:center; gap: 12px; padding: 10px 0; background: var(--primary-background-color, #111); border-bottom: 1px solid var(--divider-color, #ddd); margin-bottom: 8px; flex-wrap: wrap; }
  .ek-titel { display:flex; align-items:center; gap: 12px; }
  .zurueck { font-size: 1.3em; padding: 2px 12px; }

  /* Tabs */
  .tabs, .modus-tabs, .unter-tabs { display:flex; gap: 4px; flex-wrap: nowrap; overflow-x: auto; overflow-y: hidden; scrollbar-width: thin; box-shadow: inset 0 -2px 0 var(--divider-color, #ddd); margin: 8px 0 14px; }
  .tabs > *, .modus-tabs > *, .unter-tabs > * { flex: 0 0 auto; white-space: nowrap; }
  /* Verlauf am Rand, solange die Leiste seitlich weiterläuft */
  .leiste-huelle { position: relative; }
  .leiste-pfeil { display: none; position: absolute; top: 50%; transform: translateY(-55%); width: 26px; height: 26px; padding: 0; border-radius: 50%; border: 1px solid var(--divider-color, #555); background: var(--card-background-color, #1c1c1c); color: var(--primary-text-color); font-size: 1.1em; line-height: 1; cursor: pointer; box-shadow: 0 1px 4px rgba(0,0,0,.4); z-index: 1; }
  .leiste-pfeil.links { left: 2px; } .leiste-pfeil.rechts { right: 2px; }
  .leiste-huelle.mehr-links > .leiste-pfeil.links, .leiste-huelle.mehr-rechts > .leiste-pfeil.rechts { display: block; }
  .vorschlaege { max-height: 40vh; overflow-y: auto; margin-top: 4px; border: 1px solid var(--divider-color, #555); border-radius: 8px; background: var(--card-background-color, #1c1c1c); }
  .vorschlag { padding: 10px 12px; border-bottom: 1px solid var(--divider-color, #333); cursor: pointer; }
  .vorschlag:last-child { border-bottom: 0; }
  .vorschlag b { display: block; font-weight: 500; }
  .vorschlag span { display: block; opacity: .7; font-size: .85em; }
  .leiste-huelle > nav { margin-top: 0; margin-bottom: 0; }
  .leiste-huelle.mehr-rechts > nav { padding-right: 34px; }
  .leiste-huelle.mehr-links > nav { padding-left: 34px; }
  .leiste-huelle { margin: 8px 0 14px; }
  /* schmal: bei den Hauptreitern zeigt nur der gewählte den Namen, die anderen nur ihr Symbol */
  /* schmal: Symbol mit kleiner Beschriftung darunter, damit alle Reiter ohne Wischen zu sehen und zu erkennen sind */
  @media (max-width: 560px) {
    nav.tabs-symbole .tab { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 6px 5px; }
    nav.tabs-symbole .r-symbol { font-size: 1.25em; line-height: 1.1; }
    nav.tabs-symbole .r-name { display: block; font-size: .66em; line-height: 1.1; text-align: center; white-space: normal; max-width: 70px; }
  }
  nav.mehr-rechts { -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(to right, #000 calc(100% - 36px), transparent); }
  nav.mehr-links { -webkit-mask-image: linear-gradient(to left, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(to left, #000 calc(100% - 36px), transparent); }
  nav.mehr-links.mehr-rechts { -webkit-mask-image: linear-gradient(to right, transparent, #000 36px, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(to right, transparent, #000 36px, #000 calc(100% - 36px), transparent); }
  .tab, .modus-tab, .unter-tab { background: transparent; border: none; border-bottom: 3px solid transparent; border-radius: 0; padding: 10px 16px; font-size: 1em; color: var(--secondary-text-color); cursor: pointer; }
  .tab.aktiv, .modus-tab.aktiv, .unter-tab.aktiv { color: var(--primary-text-color); border-bottom-color: var(--primary-color, #03a9f4); font-weight: 600; }
  .modus-tab { padding: 8px 12px; font-size: .95em; } .modus-tab.aus { opacity: .55; }
  .modus-tabs { margin-top: 0; }
  @media (max-width: 520px) { .tab { padding: 8px 9px; } }
  .unter-tabs { margin-top: 0; }

  /* Felder */
  .symbol-zeile { display: flex; gap: 12px; align-items: center; margin: 8px 0; }
  .symbol-vorschau { width: 44px; height: 44px; border-radius: 12px; border: 1px solid var(--divider-color, #444); display: inline-flex; align-items: center; justify-content: center; flex: none; --mdc-icon-size: 28px; }
  .symbol-raster { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 10px; }
  .symbol-knopf { width: 38px; height: 38px; padding: 0; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center; }
  .symbol-knopf.aktiv { border-color: var(--primary-color, #03a9f4); box-shadow: 0 0 0 1px var(--primary-color, #03a9f4); }
  .raster { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(260px, 100%), 1fr)); gap: 14px 18px; align-items: start; }
  .raster.thema + .raster.thema { border-top: 1px dashed var(--divider-color, #ddd); padding-top: 12px; }
  .raster.fein { padding-top: 10px; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); }
  .fehlt { color: var(--warning-color, #ffa726); }
  @media (min-width: 900px) {
    .raster:not(.paar):not(.fein):not(.anpassen) > .feld.weit { grid-column: span 2; }
    .raster:not(.paar):not(.fein):not(.anpassen) > .feld.weit > :is(input, select, .mit-einheit) { max-width: calc(50% - 9px); }
  }
  .raster.paar { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: end; }
  .raster.paar.oben { align-items: start; }
  @media (max-width: 480px) { .raster.paar { grid-template-columns: 1fr; } }
  details.fein-details { border: 1px dashed var(--divider-color, #ccc); border-radius: 8px; padding: 6px 10px 10px; }
  details.fein-details > summary { cursor: pointer; font-size: .88em; color: var(--secondary-text-color); padding: 2px 0; }
  .zeitpunkt + .zeitpunkt { border-top: 1px solid var(--divider-color, #ddd); padding-top: 14px; margin-top: 6px; }
  label.feld { display:flex; flex-direction: column; gap: 4px; min-width: 0; }
  label.feld.breit { grid-column: 1 / -1; }
  .label { font-size: .9em; font-weight: 500; }
  .hinweis { color: var(--secondary-text-color); font-size: .8em; line-height: 1.4; }
  input[type=text], input[type=number], input[type=time], input[type=date], select {
    width: 100%; padding: 8px 10px; border: 1px solid var(--divider-color, #bbb); border-radius: 8px;
    background: var(--card-background-color, #fff); color: var(--primary-text-color); font-size: 1em; font-family: inherit; min-height: 38px; }
  input:focus, select:focus { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: -1px; }
  .mit-einheit { position: relative; display:block; }
  .mit-einheit input { padding-right: 52px; }
  .einheit { position:absolute; right: 10px; top: 50%; transform: translateY(-50%); color: var(--primary-text-color); opacity: .75; font-size: 1em; pointer-events: none; }
  input[type="checkbox"] { accent-color: var(--primary-color, #03a9f4); }
  .raster > div.breit { grid-column: 1 / -1; }
  label.haken { display:flex; gap: 10px; align-items: flex-start; padding: 4px 0; cursor: pointer; }
  label.haken:has(input:disabled) { opacity: .6; cursor: default; }
  label.haken input { margin-top: 3px; width: 18px; height: 18px; flex: none; }
  label.haken > span, p.haken > span { display:flex; flex-direction: column; gap: 3px; }
  p.haken { display:flex; gap: 10px; align-items: flex-start; margin: 0; padding: 4px 0; }
  .at-ergebnis > summary { cursor: pointer; }
  .gefunden { color: var(--success-color, #43a047); font-size: .8em; }
  .erkannt { list-style: none; margin: 6px 0 0; padding: 0; }
  .erkannt li { display: flex; flex-wrap: wrap; gap: 0 12px; padding: 3px 0; }
  .erkannt .merkmal { flex: 0 0 14em; font-weight: 600; }
  .erkannt .gefunden, .erkannt .fehlt { font-size: 1em; }
  .erkannt .offen, .erkannt .fest { color: var(--secondary-text-color, #777); }
  .fehlt { color: var(--warning-color, #ffa000); font-size: .8em; }
  .bedingung { display:flex; flex-wrap: wrap; gap: 8px 14px; align-items: flex-end; margin-left: 28px; }

  /* Buttons */
  button { padding: 7px 14px; border-radius: 8px; border: 1px solid var(--divider-color, #bbb); background: var(--card-background-color, #fff); color: var(--primary-text-color); cursor: pointer; font-size: .95em; font-family: inherit; }
  button:hover { border-color: var(--primary-color, #03a9f4); }
  button.primaer { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); border-color: transparent; }
  button.gefahr { color: var(--error-color, #c62828); }
  button.klein-knopf { padding: 4px 10px; font-size: .85em; }
  .anlernen { margin-top: 8px; border-top: 1px solid var(--divider-color, #444); padding-top: 4px; overflow-wrap: anywhere; }
  .anlernen button { margin: 0 8px 8px 0; min-height: 36px; }
  button[disabled] { opacity: .45; cursor: default; }
  .knoepfe { display:inline-flex; gap: 4px; flex-wrap: wrap; }

  /* Listenkarten */
  .block-kopf { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
  .karte .block-intro { margin: 4px 16px 0; }
  .feld-haken { display: flex; align-items: flex-end; }
  .chip-wahl { cursor: pointer; position: relative; border: 1px solid var(--divider-color, #ddd); }
  .chip-wahl input { position: absolute; opacity: 0; width: 1px; height: 1px; pointer-events: none; }
  .chip-wahl.an { background: rgba(3, 169, 244, .18); border-color: var(--primary-color, #03a9f4); }
  .chip-wahl:not(.an) { color: var(--secondary-text-color); }
  .chip-wahl:focus-within { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
  .zeile-kopf { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .zeile-kopf .knoepfe { display: flex; gap: 6px; flex-shrink: 0; }
  .karte.gefahrbereich { border-color: var(--error-color, #db4437); }
  .karte-inhalt:empty { display: none; }
  .karte.nur-kopf > header { padding-bottom: 14px; }
  .kopf-mit-knopf { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .zk-kopf { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .schwellen-raster { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(380px, 100%), 1fr)); gap: 12px; align-items: start; }
  .zustand-punkt { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 7px; vertical-align: 1px; background: var(--disabled-text-color, #888); }
  .zustand-punkt.offen { background: var(--success-color, #43a047); } .zustand-punkt.faehrt { background: var(--info-color, #039be5); }
  .zustand-punkt.zu { background: var(--secondary-text-color, #9e9e9e); } .zustand-punkt.fehlt { background: var(--error-color, #db4437); }
  .hilfe-lang .hilfe-rest { display: none; }
  .hilfe-lang.offen .hilfe-rest { display: inline; }
  .hilfe-knopf { display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px; padding: 0; margin-left: 4px; border-radius: 50%; font-size: 10px; line-height: 1; vertical-align: 1px; cursor: help; }
  .karte-inhalt > h4.zwischen:not(:first-child) { border-top: 1px dashed var(--divider-color, #ddd); padding-top: 12px; }
  .karte.block + .karte.block, [data-behang] + [data-behang], [data-behang] + .karte.block { margin-top: 16px; }
  .gruppen-karte .rk-knoepfe { margin-top: auto; }
  .karten-raster { display:grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
  .rollladen-karte { background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-radius: 12px; padding: 16px; display:flex; flex-direction: column; gap: 8px; }
  .rk-kopf { display:flex; justify-content: space-between; align-items:center; gap: 8px; }
  .rk-zeile { font-size: .92em; }
  .chips { display:flex; flex-wrap: wrap; gap: 6px; }
  .chip { background: var(--secondary-background-color, #eee); border-radius: 14px; padding: 3px 10px; font-size: .85em; }
  .rk-knoepfe { margin-top: 6px; }
  .etikett { border-radius: 10px; padding: 2px 9px; font-size: .75em; background: var(--divider-color, #999); color: var(--primary-text-color); white-space: nowrap; }
  .etikett.warn { background: var(--warning-color, #ffa000); color: #fff; } .etikett.gruen { background: var(--success-color, #43a047); color: #fff; }

  /* Meldungen */
  .meldung { border-radius: 10px; padding: 10px 16px; margin: 10px 0; }
  .meldung.fehler { background: var(--error-color, #c62828); color: #fff; } .meldung ul { margin: 6px 0 0; padding-left: 20px; }
  fieldset.abhaengig { border: 0; padding: 0; margin: 0; min-width: 0; }
  fieldset.abhaengig.ausgegraut { opacity: .42; filter: grayscale(.7); pointer-events: none; user-select: none; }
  .rk-zeile.at-fehlt { color: var(--warning-color, #ffa000); } .rk-zeile.at-ok { color: var(--success-color, #43a047); }
  .noch-zu-tun ul { margin: 6px 0 0; padding-left: 20px; } .noch-zu-tun li { margin: 4px 0; color: var(--primary-text-color); }
  .meldung.warn { border: 1px solid var(--warning-color, #ffa000); color: var(--warning-color, #ffa000); }
  /* Hinweis mit Inhalt (Liste, Knöpfe): ruhiger Text, nur Rand und Überschrift tragen die Warnfarbe */
  .meldung.cover-wechsel { color: var(--primary-text-color); border-width: 1px 1px 1px 4px; }
  .meldung.plausibel { color: var(--primary-text-color); border-width: 1px 1px 1px 4px; } .plausibel ul { margin: 6px 0 0; padding-left: 20px; }
  .plausibel li { margin: 4px 0; } .plausibel li > span:first-child { margin-right: 8px; } .pl-knoepfe { white-space: nowrap; } .pl-knoepfe button { margin-right: 4px; }
  .plausibel.still { margin: 6px 0; color: var(--secondary-text-color); } .pl-weg summary { cursor: pointer; margin-top: 6px; color: var(--secondary-text-color); }
  .bn-liste { gap: 2px; }
  .etikett.laeuft { background: var(--primary-color, #03a9f4); color: #fff; margin-right: 6px; animation: sm-puls-text 2s ease-in-out infinite; }
  @keyframes sm-puls-text { 50% { opacity: .65; } }
  .fortschritt { border: 1px solid var(--divider-color, #ccc); border-radius: 8px; padding: 10px 12px; margin: 8px 0; }
  .stepper { display: flex; flex-wrap: wrap; gap: 4px 6px; list-style: none; padding: 0; margin: 0 0 8px; }
  .stepper li { display: flex; align-items: center; gap: 5px; font-size: .8em; color: var(--secondary-text-color); padding: 2px 8px 2px 2px; border-radius: 12px; }
  .stepper .punkt { width: 18px; height: 18px; border-radius: 50%; border: 2px solid var(--divider-color, #999); box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; font-size: .75em; }
  .stepper li.fertig .punkt { background: var(--success-color, #43a047); border-color: var(--success-color, #43a047); color: #fff; }
  .stepper li.aktiv { color: var(--primary-text-color); font-weight: 600; background: rgba(3, 169, 244, .12); }
  .stepper li.aktiv .punkt { border-color: var(--primary-color, #03a9f4); animation: sm-puls 1.4s ease-in-out infinite; }
  @keyframes sm-puls { 0%, 100% { box-shadow: 0 0 0 0 rgba(3, 169, 244, .5); } 50% { box-shadow: 0 0 0 5px rgba(3, 169, 244, 0); } }
  @media (max-width: 600px) { .stepper { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: thin; } .stepper li { flex: 0 0 auto; } }
  .fs-jetzt { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
  .kreisel { display: inline-block; width: 14px; height: 14px; border: 2px solid var(--primary-color, #03a9f4); border-right-color: transparent; border-radius: 50%; animation: sm-dreh .9s linear infinite; margin-right: 4px; flex: none; }
  @keyframes sm-dreh { to { transform: rotate(360deg); } }
  .balken { height: 6px; background: var(--divider-color, #ddd); border-radius: 3px; overflow: hidden; margin: 8px 0 2px; }
  .balken > div { height: 100%; background: var(--primary-color, #03a9f4); transition: width 1s linear; }
  .feld.pflicht .label { font-weight: 600; }
  .etikett.hinweise { background: none; border: 1px solid var(--warning-color, #ffa000); color: var(--warning-color, #ffa000); margin-left: auto; margin-right: 6px; }
  .cover-wechsel > b { color: var(--warning-color, #ffa000); }
  /* Trennlinie: in Flex-Spalten schrumpft sie sonst zu einem Punkt */
  hr { align-self: stretch; width: 100%; margin: 6px 0; border: 0; border-top: 1px solid var(--divider-color, #bbb); }
  .meldung.ok { background: #2e7d32; color: #fff; }
  .meldung.ok .klein { color: rgba(255, 255, 255, .9); }
  details.blockaden { margin-bottom: 12px; }

  /* Modi */
  .mk-jahreszeit { border-top: 1px dashed var(--divider-color, #444); padding-top: 10px; display: flex; flex-direction: column; gap: 8px; }
  .warn-text { color: var(--warning-color, #ff9800); margin: 6px 0 0; }
  .karte-inhalt > .feld { display: flex; flex-direction: column; gap: 4px; }
  .karte-inhalt > h4 { margin: 0; }
  label.haken > span.label { padding-top: 2px; }
  .liste-text { margin: 0; padding-left: 20px; }
  .liste-text li { margin: 6px 0; color: var(--secondary-text-color); }
  .liste-text b { color: var(--primary-text-color); }
  .mk-allgemein { border-top: 1px dashed var(--divider-color, #444); padding-top: 10px; display: flex; flex-direction: column; gap: 8px; }
  .modus-kopf { background: var(--secondary-background-color, #f2f2f2); border-radius: 12px; padding: 14px 16px; display:flex; flex-direction: column; gap: 8px; border-left: 4px solid var(--primary-color, #03a9f4); }
  .mk-titel { display:flex; align-items:center; gap: 12px; flex-wrap: wrap; } .mk-titel .knoepfe { margin-left: auto; }
  .zusammenfassung { background: var(--card-background-color, #fff); border-radius: 8px; padding: 10px 12px; font-size: .92em; line-height: 1.5; display:flex; flex-direction: column; gap: 4px; }
  .z-titel { font-size: .78em; text-transform: uppercase; letter-spacing: .04em; color: var(--primary-color, #03a9f4); font-weight: 600; }
  .modus-zeile { flex-direction: row; align-items: center; flex-wrap: wrap; } .modus-zeile .mz-text { flex: 1 1 220px; } .modus-zeile .knoepfe { margin-left: auto; } .modus-zeile.aus { opacity: .6; } .mz-text { flex: 1; min-width: 0; }
  .angebote { display:grid; grid-template-columns: repeat(auto-fill, minmax(min(230px, 100%), 1fr)); gap: 10px; }
  .modus-angebot { border: 1px solid var(--divider-color, #ddd); border-radius: 10px; padding: 10px 12px; display:flex; flex-direction: column; gap: 4px; text-align: left; background: transparent; color: inherit; font: inherit; cursor: pointer; }
  .modus-angebot:hover { border-color: var(--primary-color, #03a9f4); }
  .modus-angebot .ma-satz { font-size: .85em; color: var(--secondary-text-color); line-height: 1.35; }
  .ma-plus { margin-left: auto; color: var(--primary-color, #03a9f4); font-weight: 600; }
  .modus-angebot.bald { opacity: .7; } .ma-kopf { display:flex; align-items:center; gap: 8px; }

  /* Zeit-Modus */
  .schritt { display:flex; gap: 12px; padding-top: 6px; border-top: 1px dashed var(--divider-color, #ddd); }
  .schritt-nr { flex: none; width: 26px; height: 26px; border-radius: 50%; background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); display:flex; align-items:center; justify-content:center; font-weight: 600; font-size: .85em; margin-top: 4px; }
  .schritt-inhalt { flex: 1; display:flex; flex-direction: column; gap: 10px; min-width: 0; }
  .zeitpunkt { display:flex; flex-direction: column; gap: 8px; }
  .zp-titel { display:flex; flex-direction: column; gap: 2px; }
  .vorschau { background: var(--secondary-background-color, #eee); border-radius: 8px; padding: 6px 10px; font-size: .9em; align-self: flex-start; }
  .fv-zeile { display:flex; flex-wrap: wrap; gap: 10px 18px; align-items: flex-start; } .fv-zeile label.feld { min-width: min(260px, 100%); max-width: 520px; flex: 1; } .fv-zeile .mit-einheit { min-width: 140px; }
  .fv-ausnahme { display:flex; align-items:flex-start; gap: 8px; padding: 8px 10px; border-left: 3px solid var(--divider-color, #888); background: var(--secondary-background-color, #f2f2f2); border-radius: 6px; }
  .info-hinweis { background: var(--secondary-background-color, #eee); border-radius: 8px; padding: 10px 12px; font-size: .9em; line-height: 1.45; }
  ol.schritte { padding-left: 20px; line-height: 1.7; }
`;

if (typeof customElements !== "undefined" && !customElements.get("shuttermind-panel")) {
  customElements.define("shuttermind-panel", ShuttermindPanel);
}
