/* Shuttermind – Lovelace-Karten
 *
 *   custom:shuttermind-card         Karte für EINEN Rollladen (Cover-Steuerung, Status, Modus-Kacheln ...)
 *   custom:shuttermind-admin-card   Karte für die Verwaltung (Hauptschalter, Reset, Liste aller Rollläden)
 *
 * Beide erscheinen in der Kartenauswahl und haben einen Editor. Je Bereich stellst du nur ein, ob er
 * angezeigt wird. Wer die Karte (oder eine Variante davon) sehen darf, regelt Home Assistant selbst
 * (Karteneinstellung „Sichtbarkeit“ je Benutzer): dafür legst du bei Bedarf mehrere Karten an.
 *
 * Die Entitäten eines Rollladens werden über die Attribute shuttermind_rollladen / shuttermind_rolle
 * gefunden – es muss also nichts einzeln ausgewählt werden.
 */

const VERSION = "1.2.0b1";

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
/** Sicht auf ``hass.states``, die erst beim Lesen übersetzt; alle Karten teilen sich dieselbe. */
const sichten = new WeakMap(); // states -> Sicht
const rohVon = new WeakMap(); // Sicht -> states
const gefunden = new WeakMap(); // states -> { registry, liste: Zustände von Shuttermind }
const eigeneIds = new WeakMap(); // hass.entities -> Kennungen der Integration
function sichtAuf(states) {
  let sicht = sichten.get(states);
  if (!sicht) {
    sicht = neueSicht(states);
    sichten.set(states, sicht);
    rohVon.set(sicht, states);
  }
  return sicht;
}
/** Nur die Zustände von Shuttermind. Home Assistant meldet jeder Karte jede Änderung im Haus, und jede Karte
 * fragt mehrfach: deshalb wird je ``states`` nur einmal gesucht, nicht je Karte und Rollladen. */
function shuttermindZustaende(hass) {
  const states = hass?.states;
  if (!states) return [];
  const roh = rohVon.get(states) || states;
  const registry = hass.entities;
  const merk = gefunden.get(roh);
  if (merk && merk.registry === registry) return merk.liste;
  const liste = [];
  for (const k of kennungen(registry) || Object.keys(roh)) {
    const a = roh[k]?.attributes;
    if (a && (a.shuttermind_role || a.shuttermind_rolle || a.shuttermind_group || a.shuttermind_gruppe)) liste.push(zustandIntern(roh[k]));
  }
  gefunden.set(roh, { registry, liste });
  return liste;
}
/** Kennungen der Entitäten von Shuttermind laut Registry; ``null``, wenn sie keine nennt (dann alles durchsehen). */
function kennungen(registry) {
  if (!registry) return null;
  let ids = eigeneIds.get(registry);
  if (ids === undefined) {
    ids = Object.values(registry).filter((e) => e?.platform === "shuttermind").map((e) => e.entity_id);
    if (!ids.length) ids = null;
    eigeneIds.set(registry, ids);
  }
  return ids;
}
function neueSicht(states) {
  const hat = (k) => Object.prototype.hasOwnProperty.call(states, k);
  return new Proxy({}, {
    get: (_, k) => (hat(k) ? zustandIntern(states[k]) : undefined),
    has: (_, k) => hat(k),
    set: (_, k, v) => { states[k] = v; gefunden.delete(states); return true; },
    deleteProperty: (_, k) => { gefunden.delete(states); return delete states[k]; },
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

// --- Sprache ---------------------------------------------------------------------------------------------
// Der deutsche Text ist der Schlüssel; ``EN`` (unten in dieser Datei) liefert Englisch. Deutsch sieht, wer
// in Home Assistant Deutsch eingestellt hat, alle anderen Englisch. Fehlt ein Eintrag, bleibt es Deutsch.
let SPRACHE = "de";
let ORTSFORMAT = "de-DE"; // für Uhrzeit und Datum

export const spracheVon = (hass) => (String(hass?.locale?.language || hass?.language || "de").toLowerCase().startsWith("de") ? "de" : "en");

export function setzeSprache(hass) {
  SPRACHE = spracheVon(hass);
  ORTSFORMAT = SPRACHE === "de" ? "de-DE" : String(hass.locale?.language || hass.language);
}

/** Text in der eingestellten Sprache; ``{name}`` wird aus ``werte`` ersetzt. */
export function t(text, werte) {
  const roh = (SPRACHE === "en" && EN[text]) || text;
  return werte ? roh.replace(/\{(\w+)\}/g, (_, k) => String(werte[k] ?? "")) : roh;
}

const uebersetzt = (optionen) => optionen.map((o) => ({ ...o, label: t(o.label) }));

// --- Bereiche und Beschriftungen ----------------------------------------------------------------------

// Positionsregler der Cover-Steuerung: gar nicht / per Schaltfläche umschalten / dauerhaft unter den Tasten
export const REGLER_OPTIONEN = [
  { value: "aus", label: "Kein Positionsregler (nur Tasten)" },
  { value: "umschalten", label: "Umschalten: Tasten oder Regler (Schaltfläche)" },
  { value: "darunter", label: "Regler dauerhaft unter den Tasten" },
];

/** Alte Karten: true = unter den Tasten, sonst aus. */
export function reglerModus(config) {
  const w = config ? config.position_regler : undefined;
  if (w === true) return "darunter";
  return REGLER_OPTIONEN.some((o) => o.value === w) ? w : "aus";
}

// --- Kartenschlüssel: außen englisch, innen deutsch ----------------------------------------------------------
// In den Dashboards stehen englische Schlüssel (`cover`, `group`, `title` ...). Gelesen werden auch die alten deutschen,
// bestehende Karten laufen also unverändert weiter; der Karten-Editor schreibt immer englisch.
export const KARTEN_SCHLUESSEL = {
  rollladen: "cover", gruppe: "group", titel: "title", einklappen: "collapse", position_regler: "position_slider",
  reset_bestaetigen: "confirm_reset", modi_ausblenden: "hide_modes", liste_fest: "pinned_covers",
  liste_zuklappen_ab: "collapse_list_from", rollladen_nur: "only_covers", liste_status: "list_status",
  liste_automatik: "list_automation", liste_testbetrieb: "list_test_mode", liste_reset: "list_reset", liste_test: "list_test",
};
export const KARTEN_BEREICHE = {
  cover: "cover", status: "status", naechste: "next_change", manuell: "manual_pause", spielschutz: "play_protection",
  latch: "slumber_latch", wetterschutz: "weather_protection", hitze_aussetzen: "heat_skip", fenster: "window",
  automatik: "automation", testbetrieb: "test_mode", modi: "modes", pause_art: "pause_kind", reset: "reset", test: "test",
  hauptschalter: "master_switch", reset_alle: "reset_all", liste: "list",
};
export const KARTEN_WERTE = {
  position_regler: { aus: "off", umschalten: "toggle", darunter: "below" },
  reset_bestaetigen: { tippen: "tap", beides: "both", nein: "no" },
};
const umkehr = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [v, k]));
const KARTEN_INNEN = {
  ...umkehr(KARTEN_SCHLUESSEL),
  ...Object.fromEntries(Object.entries(KARTEN_BEREICHE).map(([de, en]) => [`show_${en}`, `${de}_anzeigen`])),
};
const KARTEN_AUSSEN = {
  ...KARTEN_SCHLUESSEL,
  ...Object.fromEntries(Object.entries(KARTEN_BEREICHE).map(([de, en]) => [`${de}_anzeigen`, `show_${en}`])),
};
function kartenWandeln(config, schluessel, werte) {
  if (!config || typeof config !== "object") return config;
  const neu = {};
  for (const [k, v] of Object.entries(config)) {
    const name = schluessel[k] || k;
    const tabelle = werte[name];
    neu[name] = tabelle && typeof v === "string" && tabelle[v] ? tabelle[v] : v;
  }
  return neu;
}
/** Konfiguration einer Karte mit den deutschen Namen, mit denen die Karte rechnet (alte deutsche Karten bleiben gleich). */
export const kartenInnen = (config) => kartenWandeln(config, KARTEN_INNEN, KARTEN_WERTE_INNEN);
/** Konfiguration mit den englischen Namen, wie sie in Dashboards gespeichert wird. */
export const kartenAussen = (config) => kartenWandeln(config, KARTEN_AUSSEN, KARTEN_WERTE_AUSSEN);
const KARTEN_WERTE_INNEN = Object.fromEntries(Object.entries(KARTEN_WERTE).map(([k, v]) => [k, umkehr(v)]));
// Die Wertetabellen heißen nach dem Namen, den die Einstellung nach dem Umwandeln trägt
const KARTEN_WERTE_AUSSEN = Object.fromEntries(Object.entries(KARTEN_WERTE).map(([k, v]) => [KARTEN_SCHLUESSEL[k], v]));

export const EINZEL_BEREICHE = [
  ["cover", "Cover-Steuerung (Auf / Stopp / Zu)"],
  ["status", "Statustext"],
  ["naechste", "Nächste Änderung"],
  ["manuell", "Manuelle Pause (mit Beenden-Knopf)"],
  ["spielschutz", "Spielschutz-Sperre (mit Aufheben-Knopf)"],
  ["latch", "Schlummermodus hält (mit Aufheben-Knopf)"],
  ["wetterschutz", "Wetterschutz (mit Aufheben-Knopf)"],
  ["hitze_aussetzen", "Kachel „Hitzeschutz heute aussetzen“ (nur solange er wirkt)"],
  ["fenster", "Fensterzustand"],
  ["automatik", "Kachel „Automatik“"],
  ["testbetrieb", "Kachel „Probebetrieb“"],
  ["modi", "Kacheln der Modi"],
  ["pause_art", "Kachel „Pause endet“"],
  ["reset", "Kachel „Zurücksetzen“"],
  ["test", "Testbereich (Modus festhalten, Schlummermodus auslösen) – standardmäßig aus"],
];

export const GRUPPE_BEREICHE = [
  ["cover", "Tasten Auf / Stopp / Zu"],
  ["automatik", "Kachel „Automatik“"],
  ["modi", "Kacheln der Modi"],
  ["manuell", "Kachel „Pause beenden“ (nur bei laufender Pause)"],
  ["latch", "Kachel „Schlummermodus aufheben“ (nur solange er hält)"],
  ["spielschutz", "Kachel „Bediensperre aufheben“ (nur bei Sperre)"],
  ["wetterschutz", "Kachel „Wetterschutz aufheben“ (nur solange er wirkt)"],
  ["hitze_aussetzen", "Kachel „Hitzeschutz heute aussetzen“ (nur solange er wirkt)"],
  ["reset", "Kachel „Alle zurücksetzen“"],
  ["liste", "Liste der Rollläden"],
];

export const ADMIN_BEREICHE = [
  ["hauptschalter", "Hauptschalter"],
  ["reset_alle", "Kachel „Alle zurücksetzen“"],
  ["liste", "Liste der Rollläden"],
];


/** Rückfrage unabhängig von der Einstellung „Zurücksetzen bestätigen“. */
const frageImmer = (text) => typeof window === "undefined" || !window.confirm || window.confirm(text);

const ZUSTAND_TEXT = { open: "Offen", closed: "Geschlossen", opening: "Öffnet", closing: "Schließt", unavailable: "Nicht verfügbar", unknown: "Unbekannt" };

// --- Hilfsfunktionen (exportiert, getestet) -----------------------------------------------------------

/**
 * Wird der Bereich angezeigt? ``config.<bereich>_anzeigen`` (Standard: ja).
 * Alte Karten mit Benutzerregeln: „niemand“ gilt weiter als ausgeblendet, alles andere als angezeigt.
 */
export function sichtbar(config, bereich) {
  // Karten von vor der eigenen Kachel: „Pause endet“ folgt dem Haken „Manuelle Pause“
  if (bereich === "pause_art" && config?.pause_art_anzeigen === undefined) return sichtbar(config, "manuell");
  const wert = config ? config[`${bereich}_anzeigen`] : undefined;
  return !(wert === false || wert === "niemand");
}

/** Alle Rollläden, die Shuttermind in Home Assistant bereitstellt: [{id, name}]. */
// Name des Geräts (Anfang aller Entitätsnamen) und Name, den die Karten zeigen
const echterName = (status) => String(status?.attributes?.friendly_name || "").replace(/\s+Status$/, "");
const anzeigeName = (status) => status?.attributes?.shuttermind_anzeigename || echterName(status);

export function findeRollladen(hass) {
  const liste = [];
  for (const z of shuttermindZustaende(hass)) {
    if (z.attributes?.shuttermind_rolle === "status") {
      const name = anzeigeName(z) || z.entity_id;
      // in Auswahllisten zusätzlich der Name, damit gleiche Anzeigenamen unterscheidbar bleiben
      const auswahl = echterName(z) && echterName(z) !== name ? `${name} (${echterName(z)})` : name;
      liste.push({ id: z.attributes.shuttermind_rollladen, name, ...(auswahl !== name && { auswahl }) });
    }
  }
  return liste.sort((a, b) => a.name.localeCompare(b.name, "de"));
}

/** ☀️/❄️ neben dem Namen; Antippen zeigt den Grund. */
function jahreszeitZeichen(z) {
  if (!verfuegbar(z)) return "";
  const sommer = istSommer(z);
  const text = esc(jahreszeitText(z));
  return ` <button class="jahreszeit" data-aktion="jahreszeit" data-id="${esc(z.entity_id)}" title="${text}" aria-label="${text}"><ha-icon icon="${sommer ? "mdi:white-balance-sunny" : "mdi:snowflake"}" style="color: ${sommer ? "#ffa600" : "#4fc3f7"}"></ha-icon></button>`;
}
const pauseArtText = (w) => (w === "sun_event" ? t("Beim Sonnenereignis") : w === "next_move" ? t("Bei der nächsten Fahrt") : w);
const istSommer = (z) => String(z.state).toLowerCase() === "sommer";
const jahreszeitText = (z) => `${t("{zeit}-Plan", { zeit: t(istSommer(z) ? "Sommer" : "Winter") })}${z.attributes?.grund ? `: ${z.attributes.grund}` : ""}`;

/** Entitäten eines Rollladens nach Rolle: {rolle: zustand, modi: [{modus, zustand}]} */
export function entitaetenVon(hass, rollladenId) {
  const ergebnis = { modi: [] };
  for (const z of shuttermindZustaende(hass)) {
    const a = z.attributes || {};
    if (a.shuttermind_rollladen !== rollladenId || !a.shuttermind_rolle) continue;
    if (a.shuttermind_rolle.startsWith("modus_")) ergebnis.modi.push({ modus: a.shuttermind_modus || a.shuttermind_rolle.slice(6), zustand: z });
    else ergebnis[a.shuttermind_rolle] = z;
  }
  return ergebnis;
}

function zentraleEntitaeten(hass) {
  const ergebnis = {};
  for (const z of shuttermindZustaende(hass)) {
    const rolle = z.attributes?.shuttermind_rolle;
    if (rolle === "hauptschalter" || rolle === "reset_alle") ergebnis[rolle] = z;
  }
  return ergebnis;
}

/** Woran eine Taste nach dem Neuzeichnen wiederzuerkennen ist. */
const tastenKennung = (el) => JSON.stringify(["data-aktion", "data-entity", "data-rolle", "data-id", "data-name", "data-wert"].map((a) => el.getAttribute(a)));

function esc(text) {
  return String(text ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function verfuegbar(z) {
  return z && z.state !== "unavailable" && z.state !== "unknown";
}

function uhrzeit(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const heute = new Date();
  const zeit = d.toLocaleTimeString(ORTSFORMAT, { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === heute.toDateString()) return t("{zeit} Uhr", { zeit });
  const morgen = new Date(heute.getTime() + 86400000);
  if (d.toDateString() === morgen.toDateString()) return t("morgen {zeit} Uhr", { zeit });
  return `${d.toLocaleDateString(ORTSFORMAT, { day: "2-digit", month: "2-digit" })} ${t("{zeit} Uhr", { zeit })}`;
}

/** Sonderzeitraum, der nur im Zeitraum gezeigt werden soll, aber gerade nicht gilt. */
export function ausserhalbZeitraum(z) {
  const a = z?.attributes || {};
  return a.shuttermind_karte_nur_im_zeitraum === true && a.shuttermind_im_zeitraum === false;
}

function modusName(z, rollladenName) {
  // Der Modusname kommt als eigenes Attribut; der Anzeigename der Entität kann umbenannt sein
  const eigen = z.attributes?.shuttermind_modus_name;
  if (eigen) return String(eigen);
  const n = String(z.attributes?.friendly_name || z.entity_id);
  return rollladenName && n.startsWith(rollladenName) ? n.slice(rollladenName.length).trim() || n : n;
}

// --- Schemas für den Editor (ha-form) -------------------------------------------------------------------

function bereichsFelder(bereiche) {
  return [{
    type: "expandable",
    name: "",
    title: t("Was wird angezeigt?"),
    expanded: true,
    schema: bereiche.map(([schluessel]) => ({ name: `${schluessel}_anzeigen`, selector: { boolean: {} } })),
  }];
}

const BEREICH_TITEL = Object.fromEntries([...EINZEL_BEREICHE, ...ADMIN_BEREICHE]);

// so viele nicht fest gezeigte Rollläden braucht es, damit die Liste zuklappt (0 = nie)
const ZUKLAPPEN_AB_STANDARD = 4;
const zuklappenAb = (config) => {
  const wert = Number(config?.liste_zuklappen_ab ?? NaN);
  if (Number.isFinite(wert) && wert >= 0) return wert;
  return config?.liste_offen === true ? 0 : ZUKLAPPEN_AB_STANDARD; // „immer offen“ aus 0.52
};

const RESET_OPTIONEN = [
  { value: "dialog", label: "Nachfragen (Dialog)" },
  { value: "tippen", label: "Zweimal tippen (innerhalb von 2 Sekunden)" },
  { value: "beides", label: "Zweimal tippen und dann nachfragen" },
  { value: "nein", label: "Sofort zurücksetzen" },
];
/** Wie wird das Zurücksetzen bestätigt? Alte Karten hatten an/aus (an = Dialog). */
function resetModus(config) {
  const wert = config?.reset_bestaetigen;
  if (wert === false) return "nein";
  return RESET_OPTIONEN.some((o) => o.value === wert) ? wert : "dialog";
}
const RESET_FELD = { name: "reset_bestaetigen", selector: { select: { mode: "dropdown", options: RESET_OPTIONEN } } };
const resetFeld = () => ({ ...RESET_FELD, selector: { select: { mode: "dropdown", options: uebersetzt(RESET_OPTIONEN) } } });

export function baueGruppeSchema(gruppenOptionen, modiOptionen, mitgliederOptionen = []) {
  return [
    { name: "gruppe", required: true, selector: { select: { mode: "dropdown", options: gruppenOptionen } } },
    { name: "titel", selector: { text: {} } },
    { name: "einklappen", selector: { boolean: {} } },
    { name: "liste_fest", selector: { select: { multiple: true, mode: "dropdown", options: mitgliederOptionen } } },
    { name: "liste_zuklappen_ab", selector: { number: { min: 0, max: 99, mode: "box" } } },
    resetFeld(),
    { name: "modi_ausblenden", selector: { select: { multiple: true, mode: "dropdown", options: modiOptionen } } },
    ...bereichsFelder(GRUPPE_BEREICHE),
  ];
}

export function baueEinzelSchema(rollladenListe, modiOptionen) {
  return [
    { name: "rollladen", required: true, selector: { select: { mode: "dropdown", options: rollladenListe.map((r) => ({ value: r.id, label: r.auswahl || r.name })) } } },
    { name: "titel", selector: { text: {} } },
    { name: "einklappen", selector: { boolean: {} } },
    { name: "position_regler", selector: { select: { mode: "dropdown", options: uebersetzt(REGLER_OPTIONEN) } } },
    resetFeld(),
    { name: "modi_ausblenden", selector: { select: { multiple: true, mode: "dropdown", options: modiOptionen } } },
    ...bereichsFelder(EINZEL_BEREICHE),
  ];
}

export function baueAdminSchema(rollladenListe) {
  return [
    { name: "titel", selector: { text: {} } },
    { name: "rollladen_nur", selector: { select: { multiple: true, mode: "dropdown", options: rollladenListe.map((r) => ({ value: r.id, label: r.auswahl || r.name })) } } },
    { name: "liste_status", selector: { boolean: {} } },
    { name: "liste_automatik", selector: { boolean: {} } },
    { name: "liste_testbetrieb", selector: { boolean: {} } },
    { name: "liste_reset", selector: { boolean: {} } },
    { name: "liste_test", selector: { boolean: {} } },
    resetFeld(),
    ...bereichsFelder(ADMIN_BEREICHE),
  ];
}

const FELD_TEXT = {
  rollladen: "Rollladen",
  titel: "Titel (leer = Name des Rollladens bzw. der Gruppe)",
  gruppe: "Gruppe",
  einklappen: "Einstellungen einklappen (Zahnrad oben rechts)",
  position_regler: "Positionsregler",
  liste_fest: "Immer sichtbare Rollläden (stehen oben in der Liste)",
  liste_zuklappen_ab: "Liste zuklappen ab so vielen weiteren Rollläden (0 = nie)",
  reset_bestaetigen: "Zurücksetzen bestätigen",
  modi_ausblenden: "Modus-Kacheln ausblenden (einzelne Modi)",
  rollladen_nur: "Nur diese Rollläden zeigen (leer = alle)",
  liste_status: "In der Liste: Status zeigen",
  liste_automatik: "In der Liste: Schalter „Automatik“",
  liste_testbetrieb: "In der Liste: Schalter „Probebetrieb“",
  liste_reset: "In der Liste: Knopf „Zurücksetzen“",
  liste_test: "In der Liste: Testfunktionen (Modus festhalten, Schlummermodus auslösen)",
};

function feldText(feld) {
  if (FELD_TEXT[feld.name]) return t(FELD_TEXT[feld.name]);
  if (feld.name.endsWith("_anzeigen")) return t(BEREICH_TITEL[feld.name.slice(0, -"_anzeigen".length)] || feld.name);
  return feld.name;
}

// --- Gemeinsame Basis ---------------------------------------------------------------------------------------

const STIL = `
  .wartet { animation: wartet 0.9s ease-in-out infinite; }
  @keyframes wartet { 0%, 100% { opacity: 0.75; } 50% { opacity: 0.35; } }
  @media (prefers-reduced-motion: reduce) { .wartet { animation: none; opacity: 0.5; } }
  :host { display: block; }
  ha-card { padding: 12px; }
  .kopf { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }
  .kopf .symbol { width: 40px; height: 40px; border-radius: 50%; background: var(--secondary-background-color, #333); display: flex; align-items: center; justify-content: center; flex: none; }
  .kopf .titel { font-weight: 500; font-size: 1.05em; }
  .kopf .zustand { color: var(--secondary-text-color); font-size: .9em; }
  button.jahreszeit { border: none; background: none; padding: 0 2px; margin: 0; min-width: 0; height: auto; cursor: pointer; vertical-align: middle; line-height: 1; --mdc-icon-size: 18px; }
  .jahreszeit-grund { color: var(--secondary-text-color); font-size: .85em; font-weight: 400; }
  .steuerung { display: flex; gap: 8px; margin-bottom: 8px; }
  .steuerung button { flex: 1; height: 44px; border: none; border-radius: 12px; background: var(--secondary-background-color, #333); color: var(--primary-text-color); font-size: 1.1em; cursor: pointer; }
  .steuerung button[disabled] { opacity: .4; cursor: default; }
  .regler-feld { position: relative; margin: 4px 0 10px; }
  .regler { width: 100%; margin: 0; display: block; }
  .blase { position: absolute; z-index: 2; bottom: calc(100% + 10px); left: calc(8px + (100% - 16px) * var(--anteil, 0)); transform: translateX(calc(var(--anteil, 0) * -100%)); padding: 5px 11px; border-radius: 10px; background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); font-size: 1.15em; font-weight: 600; white-space: nowrap; box-shadow: 0 2px 8px rgba(0, 0, 0, .4); pointer-events: none; }
  .blase::after { content: ""; position: absolute; top: 100%; left: clamp(10px, calc(var(--anteil, 0) * 100%), calc(100% - 10px)); transform: translateX(-50%); border: 6px solid transparent; border-top-color: var(--primary-color, #03a9f4); }
  .blase[hidden] { display: none; }
  td.testzelle { padding: 0 6px 12px; border-top: none; }
  .testbereich { margin-top: 10px; }
  .test { display: flex; gap: 10px 12px; align-items: center; flex-wrap: wrap; padding: 10px 12px; border-radius: 12px; border: 1px dashed var(--warning-color, #ffa600); background: color-mix(in srgb, var(--warning-color, #ffa600) 10%, transparent); }
  .test.laeuft { border-style: solid; background: color-mix(in srgb, var(--warning-color, #ffa600) 22%, transparent); }
  .test .test-titel { font-weight: 600; white-space: nowrap; }
  .test .test-feld { display: flex; flex-direction: column; gap: 2px; flex: 1 1 180px; min-width: 0; }
  .test .test-feld span { font-size: .78em; color: var(--secondary-text-color); }
  .test select { width: 100%; box-sizing: border-box; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--divider-color, #555); background: var(--secondary-background-color, #333); color: var(--primary-text-color); font: inherit; }
  .test button { border: 1px solid var(--warning-color, #ffa600); background: transparent; color: var(--primary-text-color); border-radius: 8px; padding: 8px 12px; cursor: pointer; font: inherit; }
  .test .test-laeuft { flex-basis: 100%; font-weight: 500; }
  .steuerung .umschalter { flex: 0 0 44px; background: transparent; border: 1px solid var(--divider-color, #555); }
  .steuerung.regler-zeile { align-items: center; }
  .steuerung.regler-zeile .regler-feld { flex: 1; margin: 0; }
  .text { text-align: center; color: var(--primary-text-color); margin: 8px 4px; font-size: .95em; line-height: 1.35; }
  .text.klein { color: var(--secondary-text-color); font-size: .85em; }
  .hinweis { display: flex; align-items: center; gap: 10px; justify-content: space-between; background: var(--secondary-background-color, #333); border-radius: 12px; padding: 8px 12px; margin: 8px 0; font-size: .9em; }
  .summe, .rollo { width: 100%; border: none; cursor: pointer; font: inherit; color: var(--primary-text-color); text-align: left; }
  .summe { display: flex; justify-content: space-between; align-items: center; gap: 10px; background: var(--secondary-background-color, #333); border-radius: 12px; padding: 8px 12px; margin: 8px 0 0; font-size: .9em; }
  .rollos { margin-top: 6px; }
  .rollo { display: grid; grid-template-columns: minmax(0, 1fr) fit-content(45%) 3.4em; gap: 10px; align-items: center; background: none; border-top: 1px solid var(--divider-color, rgba(127,127,127,.25)); padding: 7px 4px; font-size: .9em; }
  .rollo b { font-weight: 500; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .rollo .kurz { color: var(--secondary-text-color); font-size: .92em; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .rollo .pos { text-align: right; font-variant-numeric: tabular-nums; }
  .rollo-text { color: var(--secondary-text-color); font-size: .85em; line-height: 1.35; padding: 0 4px 8px; }
  .hinweis .betroffen { line-height: 1.4; min-width: 0; }
  .hinweis.warn { border-left: 4px solid var(--warning-color, #ff9800); }
  .hinweis button { border: none; border-radius: 8px; padding: 6px 10px; background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); cursor: pointer; flex: none; }
  .kacheln { display: grid; gap: 8px; margin-top: 8px; container-type: inline-size; }
  .kachel { display: flex; align-items: center; gap: 10px; text-align: left; border: 1px solid var(--divider-color, #444); border-radius: 12px; padding: 10px 12px; background: var(--card-background-color, #222); color: var(--primary-text-color); cursor: pointer; font: inherit; min-height: 54px; min-width: 0; overflow-wrap: anywhere; }
  .kachel .name { font-weight: 500; font-size: .95em; hyphens: auto; }
  .kachel .name.lang { font-size: .8em; }
  @container (max-width: 400px) { .kachel { flex-direction: column; justify-content: center; text-align: center; gap: 4px; padding: 8px 4px; } .kachel > * { max-width: 100%; } }
  .kachel .wert { color: var(--secondary-text-color); font-size: .85em; }
  .kachel .symbol { --mdc-icon-size: 28px; color: var(--secondary-text-color, #9b9b9b); }
  .kachel.an .symbol { color: var(--state-active-color, var(--primary-color, #03a9f4)); }
  .kachel .farbig { color: var(--symbolfarbe); }
  .kachel[disabled] { opacity: .5; cursor: default; }
  .kachel[data-zeitweise] { user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
  .zeitmenue { grid-column: 1 / -1; border: 1px solid var(--primary-color, #03a9f4); border-radius: 12px; padding: 10px 12px; }
  .zeitmenue .frage { font-weight: 500; margin-bottom: 8px; overflow-wrap: anywhere; }
  .zeitmenue .wahl, .zeitmenue .bis { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .zeitmenue button, .zeitmenue input { font: inherit; color: var(--primary-text-color); background: var(--secondary-background-color, #333); border: 1px solid var(--divider-color, #444); border-radius: 8px; min-height: 40px; padding: 6px 12px; box-sizing: border-box; }
  .zeitmenue button { cursor: pointer; }
  .kacheln:has(.zeitmenue) { grid-auto-flow: row dense; }
  .kachel.aus-gruppe { border-color: rgba(142, 91, 214, .7); border-left-width: 4px; }
  .kachel .gruppe-zeile { font-size: .75em; color: var(--secondary-text-color); }
  .kachel.bestaetigen { border-color: var(--warning-color, #ffa600); background: rgba(255, 166, 0, .18); }
  td button.bestaetigen { border-color: var(--warning-color, #ffa600); background: rgba(255, 166, 0, .18); }
  .kachel.bestaetigen .wert { color: var(--warning-color, #ffa600); font-weight: 500; }
  .kacheln.kompakt { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); container-type: normal; }
  .kompakt .kachel { flex-direction: row; justify-content: flex-start; text-align: left; gap: 8px; padding: 6px 8px; min-height: 44px; }
  .kompakt .kachel > span { min-width: 0; }
  .kompakt .kachel .symbol { --mdc-icon-size: 24px; flex: none; }
  .kopf .eck { margin-left: auto; flex: none; width: 40px; height: 40px; padding: 0; border: none; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: var(--secondary-background-color, #333); color: var(--secondary-text-color); cursor: pointer; }
  .kopf .eck.offen { background: color-mix(in srgb, var(--primary-color, #03a9f4) 25%, transparent); color: var(--primary-color, #03a9f4); }
  .leer { color: var(--secondary-text-color); padding: 8px; text-align: center; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; }
  th { text-align: left; font-weight: 500; font-size: .8em; color: var(--secondary-text-color); padding: 4px 6px; }
  td { padding: 6px; border-top: 1px solid var(--divider-color, #444); vertical-align: middle; font-size: .92em; }
  td .klein { color: var(--secondary-text-color); font-size: .85em; }
  td button { border: 1px solid var(--divider-color, #444); background: transparent; color: var(--primary-text-color); border-radius: 8px; padding: 4px 10px; cursor: pointer; }
  td button.an { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); border-color: transparent; }
  .tabelle { overflow-x: auto; }
  .tabelle.liste { container-type: inline-size; }
  @container (max-width: 420px) {
    .liste table, .liste tbody { display: block; }
    .liste tr { display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 0; border-top: 1px solid var(--divider-color, #444); }
    .liste tr:first-child { display: none; }
    .liste td { display: block; border-top: 0; padding: 0; }
    .liste td:first-child, .liste td.testzelle { flex-basis: 100%; }
    .liste td button[data-titel]::before { content: attr(data-titel) ": "; }
  }
  @media (max-width: 450px) { th { padding: 4px 4px; font-size: .72em; } td { padding: 5px 2px; } td button { padding: 4px 5px; font-size: .85em; } td:first-child { overflow-wrap: anywhere; } }
`;

/** Markise im Kartenkopf: Wand links, das Tuch reicht so weit nach rechts, wie sie ausgefahren ist (HA: 100 % = ganz). */
function markiseSymbol(cover) {
  let pos = Number(cover?.attributes?.current_position ?? (cover?.state === "closed" ? 0 : 100));
  pos = Math.max(0, Math.min(100, Number.isNaN(pos) ? 0 : pos));
  const x = 5 + 15 * pos / 100;
  const tuch = pos > 0 ? `<path d="M4 6L${x.toFixed(2)} ${(6 + 6 * pos / 100).toFixed(2)}v3L4 9z"/>` : '<rect x="4" y="6" width="3" height="3" rx=".8"/>';
  const farbe = pos <= 0 ? "var(--secondary-text-color, #9b9b9b)" : "var(--state-cover-open-color, var(--warning-color, #ffa600))";
  return `<span class="symbol" style="color:${farbe}" title="${t("{pos} % ausgefahren", { pos })}"><svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden="true"><rect x="2" y="3" width="2" height="18" rx=".6"/>${tuch}</svg></span>`;
}

/**
 * Rollladen-Symbol im Kartenkopf: Fenster mit Rollladenkasten, dessen Lamellen von oben so weit herunterreichen,
 * wie der Rollladen geschlossen ist (0 % = ganz zu, 100 % = ganz offen). Ohne Positionsangabe
 * zählt „zu" als 0 % und alles andere als 100 %.
 */
function rollladenSymbol(cover) {
  let pos = Number(cover?.attributes?.current_position);
  if (cover?.attributes?.current_position === undefined || cover?.attributes?.current_position === null || Number.isNaN(pos)) {
    pos = cover?.state === "closed" ? 0 : 100;
  }
  pos = Math.max(0, Math.min(100, pos));
  const hoehe = 13 * (100 - pos) / 100; // geschlossener Teil, oben unter dem Kasten beginnend (y = 8 … 21)
  let lamellen = "";
  for (let y = 8; y < 8 + hoehe - 0.01; y += 2) {
    lamellen += `<rect class="lamelle" x="5.2" y="${y}" width="13.6" height="${Math.min(1.5, 8 + hoehe - y).toFixed(2)}" rx=".3"/>`;
  }
  // Offen: Glanzstriche im Glas, damit es als Fenster erkennbar ist und nicht wie ein leeres Quadrat aussieht
  const glanz = pos >= 100 ? '<path fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" d="M8 17.5l6-6M11.5 19.5l5.5-5.5"/>' : "";
  const farbe = pos >= 100 ? "var(--secondary-text-color, #9b9b9b)" : pos <= 0 ? "var(--primary-text-color, #fff)" : "var(--state-cover-open-color, var(--warning-color, #ffa600))";
  return `<span class="symbol" style="color:${farbe}" title="${t("{pos} % offen", { pos })}"><svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden="true"><rect x="3" y="2.5" width="18" height="3" rx=".8"/><path fill="none" stroke="currentColor" stroke-width="1.3" d="M4.5 7.5h15v13.5h-15z"/>${glanz}${lamellen}</svg></span>`;
}

const ICON = (name, farbe) => `<ha-icon class="symbol" icon="${name}"${farbe ? ` style="color:${farbe}"` : ""}></ha-icon>`;

// Feste Symbole und Farben; Modi bringen ihre eigenen über die Entität mit
const KACHEL = {
  automatik: ["mdi:window-shutter-auto", "#8e5bd6"],
  testbetrieb: ["mdi:test-tube", "#ff9800"],
  reset: ["mdi:restore", "#e53935"],
  pause_art: ["mdi:timer-pause-outline", "#2f7fe0"],
  hauptschalter: ["mdi:power", "#4caf50"],
  reset_alle: ["mdi:restore-alert", "#e53935"],
};

const ZUKLAPPEN_STANDARD_S = 60;
const LANGDRUCK_MS = 500;
const WARTET_MS = 5000; // so lange höchstens bleibt eine angetippte Taste gekennzeichnet
const ZEITWEISE_STUNDEN = [1, 2, 4];

/** Modus auf Zeit (Dienst „set_mode_temporarily“): „ bis 18:00 Uhr“, danach gilt wieder der Zustand von vorher. */
const fristText = (z) => (z?.attributes?.shuttermind_bis ? ` ${t("bis {zeit}", { zeit: uhrzeit(z.attributes.shuttermind_bis) })}` : "");

/** Kachelname: ein sehr langes Wort bekommt kleinere Schrift, statt mitten im Wort umzubrechen. */
// Zeitweise schalten: das Gegenteil des jetzigen Stands; läuft schon eine Frist, wird deren Stand verlängert
const zeitweiseZiel = (z) => (z.attributes?.shuttermind_bis ? z.state === "on" : z.state !== "on");
const kachelName = (name) => `<div class="name${String(name || "").split(/\s+/).some((w) => w.length >= 14) ? " lang" : ""}">${esc(name)}</div>`;

const kachelRaster = (kacheln) => (kacheln.length ? `<div class="kacheln kompakt" lang="${SPRACHE}">${kacheln.join("")}</div>` : "");

const zahnrad = (offen) => `<button class="eck ${offen ? "offen" : ""}" data-aktion="einstellungen" aria-expanded="${offen}" title="${offen ? t("Einstellungen zuklappen") : t("Einstellungen zeigen")}"><ha-icon icon="mdi:cog-outline"></ha-icon></button>`;

const SPERR_TEXT = { "kein Auffahren": "Auffahren gesperrt", "kein Zufahren": "Zufahren gesperrt", "keine Fahrt": "Fahren gesperrt" };

// --- Markise: Wörter (steht gleich in panel.js und shuttermind-karten.js, ein Test vergleicht beide) --------------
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

const MARKISE_ZUSTAND = { open: "Ausgefahren", closed: "Eingefahren", opening: "Fährt aus", closing: "Fährt ein" };

const istMarkise = (hass, id) => entitaetenVon(hass, id).status?.attributes?.shuttermind_behang === "markise";
/** Sind alle genannten Rollläden Markisen? (Gruppen mischen nicht, die Admin-Karte kann es.) */
const nurMarkisen = (hass, ids) => ids.length > 0 && ids.every((id) => istMarkise(hass, id));

class KartenBasis extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._signatur = null;
    this._offen = false; // Einstellungen ausgeklappt (gilt nur auf diesem Gerät)
    this._zuklappUhr = null;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (e) => { this._klick(e); this._starteZuklappUhr(); });
    // Modus-Kachel lange drücken (oder Rechtsklick): zeitweise schalten
    this.shadowRoot.addEventListener("pointerdown", (e) => this._starteLangdruck(e));
    this.shadowRoot.addEventListener("pointermove", (e) => this._bewegeLangdruck(e));
    for (const art of ["pointerup", "pointercancel"]) this.shadowRoot.addEventListener(art, () => this._stoppeLangdruck());
    this.shadowRoot.addEventListener("contextmenu", (e) => {
      const el = e.target.closest?.("[data-zeitweise]");
      if (!el || el.disabled) return;
      e.preventDefault();
      this._oeffneZeitmenue(el.getAttribute("data-entity"));
    });
    this.shadowRoot.addEventListener("input", (e) => { if (e.target.matches?.("[data-zeit]")) this._zeitWert = e.target.value; });
    this.shadowRoot.addEventListener("change", (e) => { this._aenderung(e); this._starteZuklappUhr(); });
    // Positionsregler: beim Ziehen den eingestellten Wert über dem Griff zeigen
    this.shadowRoot.addEventListener("input", (e) => this._zeigeWert(e.target));
    this.shadowRoot.addEventListener("pointerdown", (e) => this._zeigeWert(e.target));
    for (const art of ["change", "pointerup", "pointercancel", "focusout"]) {
      this.shadowRoot.addEventListener(art, (e) => this._versteckeWert(e.target));
    }
  }

  connectedCallback() {
    this._starteZuklappUhr();
  }

  disconnectedCallback() {
    clearTimeout(this._zuklappUhr);
    clearTimeout(this._tippUhr);
    this._wartetAufTipp = null;
    this._stoppeLangdruck();
    this._zeitMenue = null;
  }

  _starteLangdruck(ereignis) {
    this._stoppeLangdruck();
    this._schluckeKlick = false;
    const el = ereignis.target.closest?.("[data-zeitweise]");
    if (!el || el.disabled || ereignis.button > 0) return;
    const entity = el.getAttribute("data-entity");
    this._druck = { entity, x: ereignis.clientX || 0, y: ereignis.clientY || 0 };
    this._druckUhr = setTimeout(() => this._oeffneZeitmenue(entity), LANGDRUCK_MS);
  }

  _bewegeLangdruck(ereignis) {
    if (this._druck && Math.hypot((ereignis.clientX || 0) - this._druck.x, (ereignis.clientY || 0) - this._druck.y) > 10) this._stoppeLangdruck();
  }

  _stoppeLangdruck() {
    clearTimeout(this._druckUhr);
    this._druck = null;
  }

  _oeffneZeitmenue(entity) {
    // Das Loslassen nach dem langen Druck darf die Kachel nicht auch noch umschalten
    if (this._druck?.entity === entity) this._schluckeKlick = true;
    this._stoppeLangdruck();
    this._zeitMenue = entity;
    this._zeitWert = "";
    this._wartetAufTipp = null;
    this._zeichne();
    this._starteZuklappUhr();
  }

  /** Auswahl „für … / bis …“ unter den Kacheln, wenn für diese Entität offen. */
  _htmlZeitmenue(z, name) {
    if (!z || this._zeitMenue !== z.entity_id || !verfuegbar(z)) return "";
    const an = zeitweiseZiel(z);
    const stunden = ZEITWEISE_STUNDEN.map((h) => `<button data-aktion="zeit-dauer" data-wert="${h}">${t("für {h} Std.", { h })}</button>`).join("");
    return `<div class="zeitmenue" data-entity="${esc(z.entity_id)}"><div class="frage">${esc(t(an ? "„{name}“ zeitweise einschalten – danach wieder wie vorher" : "„{name}“ zeitweise ausschalten – danach wieder wie vorher", { name }))}</div>
      <div class="wahl">${stunden}<span class="bis">${t("bis")} <input type="time" data-zeit value="${esc(this._zeitWert || "")}" aria-label="${t("Uhrzeit")}"><button data-aktion="zeit-bis">${t("Übernehmen")}</button></span><button data-aktion="zeit-abbrechen">${t("Abbrechen")}</button></div></div>`;
  }

  _zeitAktion(aktion, el) {
    const entity = this._zeitMenue;
    const z = this._hass?.states?.[entity];
    let ende = null;
    if (aktion === "zeit-dauer") ende = { duration: { hours: Number(el.getAttribute("data-wert")) } };
    else if (aktion === "zeit-bis") {
      const feld = this.shadowRoot.querySelector("[data-zeit]");
      if (!feld?.value) { feld?.focus(); return; }
      ende = { until: feld.value };
    }
    this._zeitMenue = null;
    this._zeichne();
    if (ende && z) this._dienst("shuttermind", "set_mode_temporarily", { entity_id: entity, enabled: zeitweiseZiel(z), ...ende });
  }

  /** Braucht das Umschalten dieser Entität (im jetzigen Zustand) eine Bestätigung (zweites Tippen, Dialog)? */
  _bestaetigung(z, name) {
    const verlangt = z.attributes?.shuttermind_karte_bestaetigen;
    const richtung = z.state === "on" ? "aus" : "ein";
    if (verlangt !== richtung && verlangt !== "immer") return { attribut: "", klasse: "", wert: null };
    const art = z.attributes?.shuttermind_karte_bestaetigen_art || "tippen";
    const schluessel = `${z.entity_id}:${z.state}`;
    const wartet = art !== "dialog" && this._wartetAufTipp === schluessel;
    const attribute = [];
    if (art !== "dialog") attribute.push(`data-bestaetigen="${esc(schluessel)}"`);
    if (art !== "tippen") attribute.push(`data-dialog="${esc(t(richtung === "aus" ? "„{name}“ ausschalten?" : "„{name}“ einschalten?", { name }))}"`);
    return {
      attribut: attribute.join(" "),
      klasse: wartet ? " bestaetigen" : "",
      wert: wartet ? t(richtung === "aus" ? "Nochmal tippen: ausschalten" : "Nochmal tippen: einschalten") : null,
    };
  }

  /** Zurücksetzen mit „zweimal tippen“: Attribut, Klasse und ob gerade auf den zweiten Tipp gewartet wird. */
  _resetTipp(schluessel) {
    const tippen = ["tippen", "beides"].includes(resetModus(this._config));
    const wartet = tippen && this._wartetAufTipp === schluessel;
    return { attribut: tippen ? `data-bestaetigen="${esc(schluessel)}"` : "", klasse: wartet ? " bestaetigen" : "", wartet };
  }

  /** Erstes Tippen merken (true = noch nicht schalten); nach 2 Sekunden verfällt es. */
  _ersterTipp(el) {
    const schluessel = el.getAttribute("data-bestaetigen");
    if (!schluessel) return false;
    clearTimeout(this._tippUhr);
    const zweiter = this._wartetAufTipp === schluessel;
    this._wartetAufTipp = zweiter ? null : schluessel;
    if (!zweiter) this._tippUhr = setTimeout(() => { this._wartetAufTipp = null; this._zeichne(); }, 2000);
    this._zeichne();
    return !zweiter;
  }

  /** Sekunden bis zum Zuklappen aus den Einstellungen für alle Rollläden; 0 = offen lassen. */
  _zuklappenNach() {
    const wert = zentraleEntitaeten(this._hass).hauptschalter?.attributes?.shuttermind_zuklappen_s;
    return typeof wert === "number" && wert >= 0 ? wert : ZUKLAPPEN_STANDARD_S;
  }

  /** (Neu) starten: jede Bedienung in der Karte setzt die Zeit zurück. */
  _starteZuklappUhr() {
    clearTimeout(this._zuklappUhr);
    const sekunden = this._offen ? this._zuklappenNach() : 0;
    if (!sekunden) return;
    this._zuklappUhr = setTimeout(() => {
      this._offen = false;
      this._zeichne();
    }, sekunden * 1000);
  }

  _klappe() {
    this._offen = !this._offen;
    this._zeitMenue = null;
    this._zeichne();
  }

  set hass(hass) {
    hass = eingangHass(hass);
    this._hass = hass;
    setzeSprache(hass);
    const signatur = `${SPRACHE}|${this._berechneSignatur()}`;
    if (signatur === this._signatur) return;
    const aktiv = this.shadowRoot.activeElement;
    if (this._zieht || aktiv?.tagName === "SELECT" || aktiv?.type === "time") return; // Regler, Auswahl und Uhrzeit nicht stören
    this._signatur = signatur;
    this._zeichne();
  }

  get hass() {
    return this._hass;
  }

  _benutzer() {
    return this._hass?.user || null;
  }

  _zeigt(bereich) {
    return sichtbar(this._config, bereich);
  }

  _dienst(domain, dienst, daten) {
    this._rueckmeldung();
    return this._hass.callService(domain, dienst, daten);
  }

  // Cover-Befehl der Karte: Lehnt Shuttermind ihn ab (z. B. „Mittagsschlaf geht vor“), steht die Meldung
  // in der Karte statt als Fehler-Hinweis unten am Bildschirm; sie verschwindet nach 10 s.
  _bedienen(dienst, daten) {
    this._setzeMeldung(null);
    this._rueckmeldung();
    return Promise.resolve(this._hass.callService("cover", dienst, daten, undefined, false))
      .catch((fehler) => this._setzeMeldung(fehler?.message || String(fehler)));
  }

  _setzeMeldung(text) {
    if ((this._meldung || null) === text) return;
    this._meldung = text;
    clearTimeout(this._meldungUhr);
    if (text) this._meldungUhr = setTimeout(() => this._setzeMeldung(null), 10000);
    this._signatur = null;
    this._zeichne();
  }

  /** Rückfragen in denselben Wörtern wie die Karte. */
  _worte(text) {
    return text;
  }

  _frage(text) {
    if (!["dialog", "beides"].includes(resetModus(this._config))) return true;
    return typeof window === "undefined" || !window.confirm || window.confirm(this._worte(text));
  }

  /** Testfunktionen einer Zeile: Auswahl „Modus festhalten“, Laufzeit und Knopf „Schlummern“. */
  _htmlTest(e) {
    if (!e.test_modus || !verfuegbar(e.test_modus)) return "";
    const optionen = (e.test_modus.attributes?.options || [])
      .map((o) => `<option value="${esc(o)}" ${o === e.test_modus.state ? "selected" : ""}>${esc(o === "off" ? t("Aus (normale Automatik)") : o)}</option>`).join("");
    const laeuft = verfuegbar(e.test_bis);
    const latch = e.latch_setzen ? `<button data-aktion="latch-setzen" data-entity="${esc(e.latch_setzen.entity_id)}" title="${t("Schlummermodus sofort auslösen")}">🔒 ${t("Schlummern")}</button>` : "";
    return `<div class="test ${laeuft ? "laeuft" : ""}"><span class="test-titel">🔧 ${t("Testen")}</span>
      <label class="test-feld"><span>${t("Modus 30 Minuten festhalten")}</span><select data-auswahl="1" data-entity="${esc(e.test_modus.entity_id)}">${optionen}</select></label>
      ${latch}
      ${laeuft ? `<div class="test-laeuft">⏱ ${esc(t("Test läuft bis {zeit} – danach gilt wieder die normale Automatik.", { zeit: uhrzeit(e.test_bis.state) }))}</div>` : ""}</div>`;
  }

  _klick(ereignis) {
    const el = ereignis.target.closest("[data-aktion]");
    if (!el || el.disabled) return;
    if (this._schluckeKlick && el.hasAttribute("data-zeitweise")) {
      this._schluckeKlick = false;
      return;
    }
    if (el.getAttribute("data-aktion").startsWith("zeit-")) {
      this._zeitAktion(el.getAttribute("data-aktion"), el);
      return;
    }
    if (el.hasAttribute("data-zeitweise")) this._zeitMenue = null; // normales Tippen schließt die Auswahl
    if (el.getAttribute("data-aktion") === "einstellungen") {
      this._klappe();
      return;
    }
    if (el.getAttribute("data-aktion") === "jahreszeit") {
      const id = el.getAttribute("data-id");
      this._grundOffen = this._grundOffen === id ? null : id;
      this._zeichne();
      return;
    }
    const taste = tastenKennung(el);
    if (this._ersterTipp(el)) return;
    const frage = el.getAttribute("data-dialog");
    if (frage && typeof window !== "undefined" && window.confirm && !window.confirm(frage)) return;
    // Der zweite Tipp zeichnet neu: gekennzeichnet wird die Taste, die jetzt in der Karte steht
    this._angetippt = el.isConnected ? el : this._findeTaste(taste) || el;
    try {
      this._aktion(el.getAttribute("data-aktion"), el);
    } finally {
      this._angetippt = null;
    }
  }

  _findeTaste(kennung) {
    return [...this.shadowRoot.querySelectorAll("[data-aktion]")].find((el) => tastenKennung(el) === kennung);
  }

  /** Die angetippte Taste sofort kennzeichnen, ohne auf Home Assistant zu warten. Das nächste Zeichnen (der neue
   * Zustand) räumt die Kennzeichnung weg; ändert sich nichts, verschwindet sie nach ein paar Sekunden. */
  _rueckmeldung() {
    const el = this._angetippt;
    if (!el) return;
    el.classList.add("wartet");
    el.setAttribute("aria-busy", "true");
    clearTimeout(el._wartetUhr);
    el._wartetUhr = setTimeout(() => {
      el.classList.remove("wartet");
      el.removeAttribute("aria-busy");
    }, WARTET_MS);
  }

  _jahreszeitGrund(z) {
    return verfuegbar(z) && this._grundOffen === z.entity_id ? `<div class="jahreszeit-grund">${esc(jahreszeitText(z))}</div>` : "";
  }

  _zeigeWert(regler) {
    if (!regler?.matches?.("[data-regler]") || regler.disabled) return;
    this._zieht = true;
    const blase = regler.parentElement.querySelector(".blase");
    blase.textContent = `${regler.value} %`;
    blase.style.setProperty("--anteil", String(Number(regler.value) / 100));
    blase.hidden = false;
  }

  _versteckeWert(regler) {
    if (!regler?.matches?.("[data-regler]")) return;
    this._zieht = false;
    regler.parentElement.querySelector(".blase").hidden = true;
  }

  _aenderung(ereignis) {
    const el = ereignis.target.closest("[data-regler]");
    if (el) this._aktion(el.getAttribute("data-regler") === "lamellen" ? "lamellen" : "position", el);
    const auswahl = ereignis.target.closest("[data-auswahl]");
    if (auswahl) this._aktion("auswahl", auswahl);
  }

  _zeichne() {
    if (!this._config) return;
    this.shadowRoot.innerHTML = `<style>${STIL}</style><ha-card>${this._html()}</ha-card>`;
  }

  getCardSize() {
    return 4;
  }
}

// --- Karte für einen Rollladen -----------------------------------------------------------------------------

export class ShuttermindKarte extends KartenBasis {
  static getConfigElement() {
    return document.createElement("shuttermind-card-editor");
  }

  static getStubConfig(hass) {
    const erster = findeRollladen(hass)[0];
    return { cover: erster ? erster.id : "" };
  }

  setConfig(config) {
    this._config = { reset_bestaetigen: true, ...kartenInnen(config) };
    this._signatur = null;
    if (this._hass) this.hass = this._hass;
    else this._zeichne();
  }

  _name() {
    const status = entitaetenVon(this._hass, this._config.rollladen).status;
    return this._config.titel || anzeigeName(status) || t("Rollladen");
  }

  _behangTyp() {
    if (!this._hass || !this._config?.rollladen) return null;
    return entitaetenVon(this._hass, this._config.rollladen).status?.attributes?.shuttermind_behang || null;
  }

  _markise() {
    return this._behangTyp() === "markise";
  }

  _worte(text) {
    return behangText(text, this._behangTyp(), [this._name()]);
  }

  _zeichne() {
    super._zeichne();
    if (!this._behangTyp()) return;
    const e = entitaetenVon(this._hass, this._config.rollladen);
    const uebersetze = this._markise() ? uebersetzeMarkise : uebersetzeJalousie;
    uebersetze(this.shadowRoot.querySelector("ha-card"), [this._name(), ...e.modi.map((m) => m.zustand.attributes?.shuttermind_modus_name)]);
  }

  _berechneSignatur() {
    if (!this._config) return null;
    const e = entitaetenVon(this._hass, this._config.rollladen);
    const teile = [JSON.stringify(this._benutzer() && [this._benutzer().id, this._benutzer().is_admin])];
    for (const [rolle, z] of Object.entries(e)) {
      if (rolle === "modi") continue;
      teile.push(rolle, z.state, z.attributes?.current_position, z.attributes?.current_tilt_position, z.attributes?.was, z.attributes?.ende_grund);
      if (rolle === "status") teile.push(z.attributes?.shuttermind_anzeigename, JSON.stringify(z.attributes?.sperren), z.attributes?.sperre_blockiert, JSON.stringify(z.attributes?.warnungen), z.attributes?.wetterschutz, z.attributes?.automatik_gesperrt, z.attributes?.hand_vorrang);
      if (rolle === "schlummer_latch") teile.push(JSON.stringify(z.attributes?.nach_pause));
      if (rolle === "jahreszeit") teile.push(z.attributes?.grund);
    }
    for (const m of e.modi) teile.push(`modus:${m.modus}`, m.zustand.state, m.zustand.attributes?.shuttermind_im_zeitraum, m.zustand.attributes?.shuttermind_karte_nur_im_zeitraum, m.zustand.attributes?.shuttermind_karte_immer, m.zustand.attributes?.shuttermind_karte_bestaetigen, m.zustand.attributes?.shuttermind_karte_bestaetigen_art, m.zustand.attributes?.shuttermind_bis);
    return teile.join("|");
  }

  _html() {
    if (!this._hass) return `<div class="leer">${t("Lade …")}</div>`;
    if (!this._config.rollladen) return `<div class="leer">${t("Bitte im Editor einen Rollladen auswählen.")}</div>`;
    const e = entitaetenVon(this._hass, this._config.rollladen);
    if (!e.status) return `<div class="leer">${esc(t("Rollladen „{name}“ nicht gefunden. Wurde er gelöscht oder umbenannt?", { name: this._config.rollladen }))}</div>`;
    const teile = [];
    const raum = e.raum_cover;

    // Kopf mit Zustand
    const pos = raum?.attributes?.current_position;
    const markise = this._markise();
    const lamellen = raum?.attributes?.current_tilt_position; // nur Jalousien
    const hatLamellen = lamellen !== undefined && lamellen !== null;
    const zustand = raum ? `${t((markise && MARKISE_ZUSTAND[raum.state]) || ZUSTAND_TEXT[raum.state] || raum.state)}${pos !== undefined && pos !== null ? ` · ${pos} %` : ""}${hatLamellen ? ` · ${t("Lamellen {pos} %", { pos: lamellen })}` : ""}` : "";
    const kopf = `${markise ? markiseSymbol(raum) : rollladenSymbol(raum)}<div><div class="titel">${esc(this._name())}${jahreszeitZeichen(e.jahreszeit)}</div>${this._jahreszeitGrund(e.jahreszeit)}${zustand ? `<div class="zustand">${esc(zustand)}</div>` : ""}</div>`;
    teile.push(""); // Kopfzeile folgt am Ende: das Zahnrad gibt es nur, wenn etwas einzuklappen ist

    // Cover-Steuerung
    if (this._zeigt("cover")) {
      if (raum) {
        const f = Number(raum.attributes.supported_features) || 0;
        const zu = raum.state === "closed" || pos === 0;
        const auf = raum.state === "open" && (pos === undefined || pos === null || pos === 100);
        const aus = !verfuegbar(raum);
        const vorrang = e.status?.attributes?.hand_vorrang; // ein Modus über „Manuell“ hält die Position
        const gesperrt = aus || Boolean(vorrang);
        const modus = f & 4 ? reglerModus(this._config) : "aus";
        const reglerHtml = `<div class="regler-feld"><input class="regler" type="range" min="0" max="100" step="1" value="${pos ?? 0}" data-regler="1" aria-label="${t("Position in Prozent")}" ${gesperrt ? "disabled" : ""}><output class="blase" hidden></output></div>`;
        if (modus === "umschalten" && this._ansicht === "regler") {
          teile.push(`<div class="steuerung regler-zeile">${reglerHtml}
            <button class="umschalter" data-aktion="ansicht" title="${t("Zu den Tasten wechseln")}"><ha-icon icon="mdi:gesture-tap-button"></ha-icon></button></div>`);
        } else {
          teile.push(`<div class="steuerung">
          <button data-aktion="auf" ${gesperrt || auf ? "disabled" : ""} title="${markise ? t("Ausfahren") : t("Auf")}"><ha-icon icon="${markise ? "mdi:arrow-expand-vertical" : "mdi:arrow-up"}"></ha-icon></button>
          ${f & 8 ? `<button data-aktion="stopp" ${aus ? "disabled" : ""} title="${t("Stopp")}"><ha-icon icon="mdi:stop"></ha-icon></button>` : ""}
          <button data-aktion="zu" ${gesperrt || zu ? "disabled" : ""} title="${markise ? t("Einfahren") : t("Zu")}"><ha-icon icon="${markise ? "mdi:arrow-collapse-vertical" : "mdi:arrow-down"}"></ha-icon></button>
          ${modus === "umschalten" ? `<button class="umschalter" data-aktion="ansicht" title="${t("Zum Positionsregler wechseln")}"><ha-icon icon="mdi:gesture-swipe-horizontal"></ha-icon></button>` : ""}</div>`);
          if (modus === "darunter") teile.push(reglerHtml);
        }
        if (hatLamellen) teile.push(`<div class="regler-feld"><span class="klein">${t("Lamellen")}</span><input class="regler" type="range" min="0" max="100" step="1" value="${lamellen}" data-regler="lamellen" aria-label="${t("Lamellen in Prozent (0 = geschlossen)")}" ${gesperrt ? "disabled" : ""}><output class="blase" hidden></output></div>`);
        if (vorrang) teile.push(`<div class="hinweis"><span>🔒 ${esc(vorrang)}. ${t("Von Hand fährt der Rollladen erst wieder, wenn der Modus endet oder ausgeschaltet wird.")}</span></div>`);
        if (this._meldung) teile.push(`<div class="hinweis warn"><span>${esc(this._meldung)}</span></div>`);
      } else {
        teile.push(`<div class="hinweis warn">${t("Dieser Rollladen hat kein Raum-Cover. Es entsteht, sobald im Rollladen der Modus „Manuell“ angelegt ist.")}</div>`);
      }
    }

    if (this._zeigt("status") && e.status) {
      teile.push(e.status.attributes?.automatik_gesperrt
        ? `<div class="hinweis warn"><span>⏻ ${esc(e.status.state)}</span></div>`
        : `<div class="text">${esc(e.status.state)}</div>`);
    }
    if (this._zeigt("naechste") && e.naechste_aenderung) {
      const was = e.naechste_aenderung.attributes?.was;
      if (verfuegbar(e.naechste_aenderung)) {
        teile.push(`<div class="text klein">${t("Nächste Änderung")}: ${esc(uhrzeit(e.naechste_aenderung.state))}${was ? ` – ${esc(was)}` : ""}</div>`);
      } else if (e.naechste_aenderung.attributes?.ohne_uhrzeit && was) {
        teile.push(`<div class="text klein">${t("Nächste Änderung")}: ${esc(was)}</div>`);
      }
    }
    if (this._zeigt("manuell") && e.manuell_bis) {
      if (verfuegbar(e.manuell_bis)) {
        teile.push(`<div class="hinweis"><span>✋ ${e.manuell_bis.attributes?.naechste_fahrt
          ? esc(t("Manuelle Pause bis zur nächsten Fahrt: voraussichtlich {fahrt} ({modus}), spätestens {ende}", { fahrt: uhrzeit(e.manuell_bis.attributes.naechste_fahrt), modus: e.manuell_bis.attributes.naechste_fahrt_modus, ende: uhrzeit(e.manuell_bis.state) }))
          : `${esc(t("Manuelle Pause bis {ende}", { ende: uhrzeit(e.manuell_bis.state) }))}${e.manuell_bis.attributes?.ende_grund ? ` (${esc(e.manuell_bis.attributes.ende_grund)})` : ""}`}</span>${e.pause_beenden ? `<button data-aktion="pause-beenden">${t("Pause beenden")}</button>` : ""}</div>`);
      }
    }
    const status = e.status?.attributes;
    if (this._zeigt("wetterschutz") && status?.wetterschutz) {
      teile.push(`<div class="hinweis warn"><span>🌪️ ${t("Wetterschutz")} – ${esc(status.wetterschutz)}</span>${e.wetterschutz_aufheben ? `<button data-aktion="wetter-aufheben">${t("Aufheben")}</button>` : ""}</div>`);
    }
    if ((this._zeigt("naechste") || this._zeigt("status")) && status?.sperren?.length) {
      for (const s of status.sperren) {
        teile.push(`<div class="hinweis warn"><span><ha-icon icon="${esc(s.icon)}"></ha-icon> ${esc(s.name)}: ${esc(t(SPERR_TEXT[s.was] || s.was))}</span></div>`);
      }
      if (status.sperre_blockiert && status.sperre_art !== "motorschutz") teile.push(`<div class="text klein">${t("Fahrt fällt gerade aus")} – ${esc(status.sperre_blockiert)}</div>`);
    }
    if ((this._zeigt("naechste") || this._zeigt("status")) && status?.sperre_art === "motorschutz") {
      teile.push(`<div class="text klein">${t("Fahrt wartet")} – ${esc(status.sperre_blockiert)}</div>`);
    }
    if (this._zeigt("naechste") || this._zeigt("status")) {
      for (const w of status?.warnungen || []) teile.push(`<div class="hinweis warn"><span>⚠️ ${esc(w)}</span></div>`);
    }
    if (this._zeigt("spielschutz") && e.gesperrt_bis && verfuegbar(e.gesperrt_bis)) {
      teile.push(`<div class="hinweis warn"><span>🔒 ${esc(t("Bedienung gesperrt bis {zeit}", { zeit: uhrzeit(e.gesperrt_bis.state) }))}</span>${e.sperre_aufheben ? `<button data-aktion="sperre-aufheben">${t("Sperre aufheben")}</button>` : ""}</div>`);
    }
    if (this._zeigt("latch") && e.schlummer_latch && e.schlummer_latch.state === "gesetzt") {
      const seit = e.schlummer_latch.attributes?.gesetzt_um;
      const nach = e.schlummer_latch.attributes?.nach_pause; // läuft eine manuelle Pause?
      let was = `${t("Rollladen bleibt zu")}${seit ? ` (${t("seit {zeit}", { zeit: uhrzeit(seit) })})` : ""}`;
      if (nach) {
        const wohin = nach.position > 0 ? t("wieder auf {pos} %", { pos: nach.position }) : t("wieder zu");
        const um = nach.um ? uhrzeit(nach.um) : "";
        const wann = um ? (/^\d\d:/.test(um) ? t("um {zeit}", { zeit: um }) : um) : t("nach der Pause");
        if (nach.faehrt === true) was = t("fährt {wann} {wohin}", { wann, wohin });
        else if (nach.faehrt === false) was = t("endet mit der Pause, fährt nicht mehr zu");
        else was = t("wird beim Ende der Pause neu geprüft");
      }
      teile.push(`<div class="hinweis"><span>🧸 ${t("Schlummermodus")}: ${esc(was)}</span>${e.latch_aufheben ? `<button data-aktion="latch-aufheben">${t("Aufheben")}</button>` : ""}</div>`);
    }
    if (this._zeigt("fenster") && e.fensterzustand && e.fensterzustand.attributes?.hat_kontakt !== false) {
      teile.push(`<div class="text klein">${t("Fenster")}: ${esc(e.fensterzustand.state)}</div>`);
    }

    // Kacheln: „immer“ bleibt sichtbar, „kacheln“ liegt (wenn gewünscht) hinter dem Zahnrad
    const einklappen = this._config.einklappen !== false;
    const kacheln = [];
    const immer = einklappen ? [] : kacheln;
    // Symbol in der eigenen Farbe, solange der Schalter an ist; aus = grau
    const schalter = (z, name, [icon, farbe], zeitweise = false) => {
      const b = this._bestaetigung(z, name);
      // Modus aus einer Gruppe: farbig umrandet, die Gruppe steht unter dem Zustand (schaltet nur diesen Rollladen)
      const gruppe = z.attributes?.shuttermind_aus_gruppe_name;
      const gr = gruppe ? { klasse: " aus-gruppe", titel: ` title="${esc(t("Modus der Gruppe „{gruppe}“ – schaltet nur diesen Rollladen", { gruppe }))}"`, zeile: `<div class="gruppe-zeile">👥 ${esc(gruppe)}</div>` } : { klasse: "", titel: "", zeile: "" };
      return `<button class="kachel ${z.state === "on" ? "an" : ""}${b.klasse}${gr.klasse}" data-aktion="schalter" data-entity="${esc(z.entity_id)}"${zeitweise ? " data-zeitweise" : ""}${gr.titel} ${b.attribut} ${verfuegbar(z) ? "" : "disabled"}>${ICON(icon, z.state === "on" ? farbe : "")}<span>${kachelName(name)}<div class="wert">${b.wert || `${t(z.state === "on" ? "Ein" : z.state === "off" ? "Aus" : "Nicht verfügbar")}${fristText(z)}`}</div>${gr.zeile}</span></button>`;
    };
    if (this._zeigt("automatik") && e.automatik) kacheln.push(schalter(e.automatik, t("Automatik"), KACHEL.automatik));
    if (this._zeigt("testbetrieb") && e.testbetrieb) kacheln.push(schalter(e.testbetrieb, t("Probebetrieb"), KACHEL.testbetrieb));
    if (this._zeigt("hitze_aussetzen") && e.hitze_aussetzen && verfuegbar(e.hitze_aussetzen)) {
      immer.push(schalter(e.hitze_aussetzen, t("Hitzeschutz aussetzen"), ["mdi:sun-thermometer-outline", ""]));
    }
    if (this._zeigt("modi")) {
      const aus = this._config.modi_ausblenden || [];
      const rname = echterName(e.status);
      for (const m of e.modi) {
        if (aus.includes(m.modus) || ausserhalbZeitraum(m.zustand)) continue;
        const ziel = m.zustand.attributes?.shuttermind_karte_immer ? immer : kacheln;
        const name = modusName(m.zustand, rname);
        ziel.push(schalter(m.zustand, name, [m.zustand.attributes?.shuttermind_symbol || m.zustand.attributes?.icon || "mdi:toggle-switch-outline", m.zustand.attributes?.shuttermind_farbe || ""], true));
        const menue = this._htmlZeitmenue(m.zustand, name);
        if (menue) ziel.push(menue);
      }
    }
    if (this._zeigt("pause_art") && e.pause_art && verfuegbar(e.pause_art)) {
      // Antippen wechselt zur nächsten Auswahl
      const optionen = e.pause_art.attributes?.options || [];
      const naechste = optionen[(optionen.indexOf(e.pause_art.state) + 1) % optionen.length] ?? "";
      kacheln.push(`<button class="kachel an" data-aktion="pause-art" data-wert="${esc(naechste)}" data-entity="${esc(e.pause_art.entity_id)}" title="${t("Wann endet eine manuelle Pause? Antippen wechselt.")}">${ICON(KACHEL.pause_art[0], KACHEL.pause_art[1])}<span><div class="name">${t("Pause endet")}</div><div class="wert">${esc(pauseArtText(e.pause_art.state))}</div></span></button>`);
    }
    if (this._zeigt("reset") && e.reset) {
      const r = this._resetTipp("reset");
      kacheln.push(`<button class="kachel${r.klasse}" data-aktion="reset" ${r.attribut}>${ICON(KACHEL.reset[0], KACHEL.reset[1])}<span><div class="name">${t("Zurücksetzen")}</div>${r.wartet ? `<div class="wert">${t("Nochmal tippen")}</div>` : ""}</span></button>`);
    }
    const zahn = einklappen && kacheln.length > 0;
    teile[0] = `<div class="kopf">${kopf}${zahn ? zahnrad(this._offen) : ""}</div>`;
    if (einklappen) teile.push(kachelRaster(immer));
    if (!einklappen || this._offen) teile.push(kachelRaster(kacheln));
    // Testbereich: nur auf ausdrücklichen Wunsch (der Rollladen fährt dabei wirklich)
    if (this._config.test_anzeigen === true) {
      const test = this._htmlTest(e);
      if (test) teile.push(`<div class="testbereich">${test}<div class="hinweis warn">🔧 ${t("Der Rollladen fährt wirklich (außer im Probebetrieb). Ein festgehaltener Modus endet automatisch nach 30 Minuten.")}</div></div>`);
    }
    if (!zahn && !teile.slice(1).join("")) teile.push(`<div class="leer">${t("Alle Bereiche sind für dich ausgeblendet.")}</div>`);
    return teile.join("");
  }

  _aktion(aktion, el) {
    const e = entitaetenVon(this._hass, this._config.rollladen);
    const raum = e.raum_cover;
    switch (aktion) {
      case "ansicht":
        this._ansicht = this._ansicht === "regler" ? "tasten" : "regler";
        this._zeichne();
        break;
      case "auf": if (raum) this._bedienen("open_cover", { entity_id: raum.entity_id }); break;
      case "zu": if (raum) this._bedienen("close_cover", { entity_id: raum.entity_id }); break;
      case "stopp": if (raum) this._bedienen("stop_cover", { entity_id: raum.entity_id }); break;
      case "position": if (raum) this._bedienen("set_cover_position", { entity_id: raum.entity_id, position: Number(el.value) }); break;
      case "lamellen": if (raum) this._bedienen("set_cover_tilt_position", { entity_id: raum.entity_id, tilt_position: Number(el.value) }); break;
      case "schalter": this._dienst("homeassistant", "toggle", { entity_id: el.getAttribute("data-entity") }); break;
      case "auswahl": this._dienst("select", "select_option", { entity_id: el.getAttribute("data-entity"), option: el.value }); break;
      case "latch-setzen": this._dienst("button", "press", { entity_id: el.getAttribute("data-entity") }); break;
      case "pause-art": this._dienst("select", "select_option", { entity_id: el.getAttribute("data-entity"), option: el.getAttribute("data-wert") }); break;
      case "pause-beenden": if (e.pause_beenden) this._dienst("button", "press", { entity_id: e.pause_beenden.entity_id }); break;
      case "latch-aufheben": if (e.latch_aufheben) this._dienst("button", "press", { entity_id: e.latch_aufheben.entity_id }); break;
      case "wetter-aufheben":
        if (e.wetterschutz_aufheben && frageImmer(this._worte(t("Wetterschutz für „{name}“ aufheben? Der Rollladen fährt dann wieder normal, auch wenn das Unwetter noch da ist. Der Schutz greift erst beim nächsten Ereignis wieder.", { name: this._name() })))) {
          this._dienst("button", "press", { entity_id: e.wetterschutz_aufheben.entity_id });
        }
        break;
      case "sperre-aufheben": if (e.sperre_aufheben) this._dienst("button", "press", { entity_id: e.sperre_aufheben.entity_id }); break;
      case "reset":
        if (e.reset && this._frage(t("„{name}“ zurücksetzen? Gemerkte Zustände (Pause, Sperre, Fensterzeiten) werden vergessen; Einstellungen und Schalter bleiben.", { name: this._name() }))) {
          this._dienst("button", "press", { entity_id: e.reset.entity_id });
        }
        break;
      default: break;
    }
  }
}

// --- Admin-Karte ----------------------------------------------------------------------------------------------

export class ShuttermindAdminKarte extends KartenBasis {
  static getConfigElement() {
    return document.createElement("shuttermind-admin-card-editor");
  }

  static getStubConfig() {
    return { list_status: true, list_automation: true, list_test_mode: true, list_reset: true };
  }

  setConfig(config) {
    this._config = { liste_status: true, liste_automatik: true, liste_testbetrieb: true, liste_reset: true, reset_bestaetigen: true, ...kartenInnen(config) };
    this._signatur = null;
    if (this._hass) this.hass = this._hass;
    else this._zeichne();
  }

  _behang() {
    const liste = this._hass ? this._rollladen() : [];
    const markisen = liste.filter((r) => istMarkise(this._hass, r.id)).length;
    const art = !markisen ? null : markisen === liste.length ? "markise" : "gemischt";
    const namen = liste.flatMap((r) => [r.name, ...entitaetenVon(this._hass, r.id).modi.map((m) => m.zustand.attributes?.shuttermind_modus_name)]);
    return { art, namen: [...namen, this._config?.titel] };
  }

  _worte(text) {
    const { art, namen } = this._behang();
    const ergebnis = behangText(text, art, namen);
    return art === "markise" ? ergebnis.replace(/\bRollläden\b(?! und Markisen)/g, "Markisen") : ergebnis;
  }

  _zeichne() {
    super._zeichne();
    const { art, namen } = this._behang();
    const karte = this.shadowRoot.querySelector("ha-card");
    if (art === "markise") {
      uebersetzeMarkise(karte, namen, true);
    } else if (art === "gemischt") {
      for (const zeile of this.shadowRoot.querySelectorAll('tr[data-behang="markise"]')) uebersetzeMarkise(zeile, namen);
      uebersetzeGemischt(karte, namen);
    }
  }

  _rollladen() {
    const nur = this._config.rollladen_nur || [];
    return findeRollladen(this._hass).filter((r) => !nur.length || nur.includes(r.id));
  }

  _berechneSignatur() {
    if (!this._config) return null;
    const teile = [JSON.stringify(this._benutzer() && [this._benutzer().id, this._benutzer().is_admin])];
    for (const z of Object.values(zentraleEntitaeten(this._hass))) teile.push(z.entity_id, z.state);
    for (const r of this._rollladen()) {
      const e = entitaetenVon(this._hass, r.id);
      teile.push(r.name);
      for (const rolle of ["status", "automatik", "testbetrieb", "manuell_bis", "gesperrt_bis", "test_modus", "test_bis", "jahreszeit"]) teile.push(rolle, e[rolle]?.state, e[rolle]?.attributes?.grund);
    }
    return teile.join("|");
  }

  _html() {
    if (!this._hass) return `<div class="leer">${t("Lade …")}</div>`;
    const teile = [`<div class="kopf">${ICON("mdi:window-shutter-cog")}<div><div class="titel">${esc(this._config.titel || t("Shuttermind – Verwaltung"))}</div></div></div>`];
    const z = zentraleEntitaeten(this._hass);
    const kacheln = [];
    if (this._zeigt("hauptschalter") && z.hauptschalter) {
      const an = z.hauptschalter.state === "on";
      kacheln.push(`<button class="kachel ${an ? "an" : ""}" data-aktion="schalter" data-entity="${esc(z.hauptschalter.entity_id)}">${ICON(KACHEL.hauptschalter[0], an ? KACHEL.hauptschalter[1] : "")}<span><div class="name">${t("Hauptschalter")}</div><div class="wert">${an ? t("Ein – Automatik läuft") : t("Aus – nirgends wird automatisch gefahren")}</div></span></button>`);
    }
    if (this._zeigt("reset_alle") && z.reset_alle) {
      const r = this._resetTipp("reset-alle");
      kacheln.push(`<button class="kachel${r.klasse}" data-aktion="reset-alle" ${r.attribut}>${ICON(KACHEL.reset_alle[0], KACHEL.reset_alle[1])}<span><div class="name">${t("Alle zurücksetzen")}</div><div class="wert">${r.wartet ? t("Nochmal tippen") : t("Gemerktes aller Rollläden vergessen")}</div></span></button>`);
    }
    if (kacheln.length) teile.push(`<div class="kacheln" style="grid-template-columns: repeat(2, minmax(0, 1fr))">${kacheln.join("")}</div>`);

    if (this._zeigt("liste")) {
      const c = this._config;
      const zeilen = this._rollladen().map((r) => {
        const e = entitaetenVon(this._hass, r.id);
        const test = c.liste_test ? this._htmlTest(e) : "";
        const rt = this._resetTipp(`reset:${r.id}`);
        const spaltenZahl = 1 + (c.liste_automatik ? 1 : 0) + (c.liste_testbetrieb ? 1 : 0) + (c.liste_reset ? 1 : 0);
        const knopf = (z, aktion, titel) => (z ? `<button class="${z.state === "on" ? "an" : ""}" data-aktion="${aktion}" data-entity="${esc(z.entity_id)}" data-titel="${titel}">${t(z.state === "on" ? "Ein" : "Aus")}</button>` : "");
        const marke = ` data-behang="${istMarkise(this._hass, r.id) ? "markise" : "rollladen"}"`;
        return `<tr${marke}><td><b>${esc(r.name)}</b>${jahreszeitZeichen(e.jahreszeit)}${this._jahreszeitGrund(e.jahreszeit)}${c.liste_status && e.status ? `<div class="klein">${esc(e.status.state)}</div>` : ""}${verfuegbar(e.manuell_bis) ? `<div class="klein">✋ ${esc(e.manuell_bis.attributes?.naechste_fahrt ? t("Pause bis ca. {zeit} (nächste Fahrt)", { zeit: uhrzeit(e.manuell_bis.attributes.naechste_fahrt) }) : t("Pause bis {zeit}", { zeit: uhrzeit(e.manuell_bis.state) }))}</div>` : ""}${verfuegbar(e.gesperrt_bis) ? `<div class="klein">🔒 ${esc(t("gesperrt bis {zeit}", { zeit: uhrzeit(e.gesperrt_bis.state) }))}</div>` : ""}${e.status?.attributes?.wetterschutz ? `<div class="klein">🌪️ ${t("Wetterschutz")}</div>` : ""}</td>
          ${c.liste_automatik ? `<td>${knopf(e.automatik, "schalter", t("Automatik"))}</td>` : ""}
          ${c.liste_testbetrieb ? `<td>${knopf(e.testbetrieb, "schalter", t("Probebetrieb"))}</td>` : ""}
          ${c.liste_reset ? `<td>${e.reset ? `<button class="${rt.klasse.trim()}" ${rt.attribut} data-aktion="reset" data-entity="${esc(e.reset.entity_id)}" data-name="${esc(r.name)}">${rt.wartet ? t("Nochmal tippen") : t("Zurücksetzen")}</button>` : ""}</td>` : ""}</tr>${test ? `<tr class="testzeile"${marke}><td class="testzelle" colspan="${spaltenZahl}">${test}</td></tr>` : ""}`;
      });
      const kopf = `<tr><th>${t("Rollladen")}</th>${c.liste_automatik ? `<th>${t("Automatik")}</th>` : ""}${c.liste_testbetrieb ? `<th>${t("Probebetrieb")}</th>` : ""}${c.liste_reset ? "<th></th>" : ""}</tr>`;
      teile.push(zeilen.length ? `<div class="tabelle liste"><table>${kopf}${zeilen.join("")}</table></div>` : `<div class="leer">${t("Keine Rollläden gefunden.")}</div>`);
      if (c.liste_test && zeilen.length) teile.push(`<div class="hinweis warn">🔧 ${t("Testfunktion: Der Rollladen fährt wirklich (außer im Probebetrieb). Ein festgehaltener Modus endet automatisch nach 30 Minuten.")}</div>`);
    }
    if (teile.length === 1) teile.push(`<div class="leer">${t("Alle Bereiche sind für dich ausgeblendet.")}</div>`);
    return teile.join("");
  }

  _aktion(aktion, el) {
    const z = zentraleEntitaeten(this._hass);
    switch (aktion) {
      case "auswahl":
        this._dienst("select", "select_option", { entity_id: el.getAttribute("data-entity"), option: el.value });
        break;
      case "latch-setzen": this._dienst("button", "press", { entity_id: el.getAttribute("data-entity") }); break;
      case "schalter": this._dienst("homeassistant", "toggle", { entity_id: el.getAttribute("data-entity") }); break;
      case "reset":
        if (this._frage(t("„{name}“ zurücksetzen?", { name: el.getAttribute("data-name") }))) this._dienst("button", "press", { entity_id: el.getAttribute("data-entity") });
        break;
      case "reset-alle":
        if (z.reset_alle && this._frage(t("ALLE Rollläden zurücksetzen? Gemerkte Zustände (Pause, Sperre, Fensterzeiten) werden vergessen; Einstellungen und Schalter bleiben."))) {
          this._dienst("button", "press", { entity_id: z.reset_alle.entity_id });
        }
        break;
      default: break;
    }
  }
}

// --- Gruppenkarte ---------------------------------------------------------------------------------------------

/** Alle Gruppen, die Shuttermind bereitstellt: id -> {id, name, mitglieder, entitaeten: Rolle -> Zustand}. */
export function findeGruppen(hass) {
  const gruppen = {};
  for (const z of shuttermindZustaende(hass)) {
    const a = z.attributes || {};
    if (!a.shuttermind_gruppe) continue;
    const g = (gruppen[a.shuttermind_gruppe] ||= { id: a.shuttermind_gruppe, name: a.shuttermind_gruppe_name || a.shuttermind_gruppe, mitglieder: a.shuttermind_mitglieder || [], entitaeten: {}, modi: [] });
    if (!a.shuttermind_rolle.startsWith("modus_")) g.entitaeten[a.shuttermind_rolle] = z;
    // nur Modi, die gerade bei mindestens einem Mitglied vorkommen (alte Schalter sind „nicht verfügbar“)
    else if (verfuegbar(z) && a.shuttermind_gesamt > 0) g.modi.push(z);
  }
  return gruppen;
}

const rollladenName = (e) => anzeigeName(e.status);

// (Rolle der Gruppentaste, Hinweis, Knopf, Warnfarbe, ist der Rollladen betroffen?, Anzeige-Option)
const GRUPPEN_AUFHEBUNGEN = [
  ["pause_beenden", "✋ Manuelle Pause", "Pause beenden", false, (e) => verfuegbar(e.manuell_bis), "manuell"],
  ["sperre_aufheben", "🔒 Bedienung gesperrt", "Sperre aufheben", true, (e) => verfuegbar(e.gesperrt_bis), "spielschutz"],
  ["latch_aufheben", "🧸 Schlummermodus", "Aufheben", false, (e) => e.schlummer_latch?.state === "gesetzt", "latch"],
  ["wetterschutz_aufheben", "🌪️ Wetterschutz", "Aufheben", true, (e) => !!e.status?.attributes?.wetterschutz, "wetterschutz"],
];

export class ShuttermindGruppeKarte extends KartenBasis {
  static getConfigElement() {
    return document.createElement("shuttermind-group-card-editor");
  }

  static getStubConfig(hass) {
    return { group: Object.keys(findeGruppen(hass))[0] || "" };
  }

  setConfig(config) {
    this._config = { ...kartenInnen(config) };
    this._signatur = null;
    if (this._hass) this.hass = this._hass;
    else this._zeichne();
  }

  connectedCallback() {
    super.connectedCallback();
    this._beobachteBreite();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._breitenWaechter?.disconnect();
  }

  /** Eigene Namen der Gruppe, wenn sie aus Markisen besteht, sonst ``null``. */
  _markisenNamen() {
    const g = this._hass && findeGruppen(this._hass)[this._config?.gruppe];
    if (!g || !nurMarkisen(this._hass, g.mitglieder)) return null;
    const namen = g.mitglieder.map((id) => rollladenName(entitaetenVon(this._hass, id)));
    return [this._config.titel, g.name, ...namen, ...g.modi.map((m) => m.attributes.shuttermind_modus_name)];
  }

  _worte(text) {
    const namen = this._markisenNamen();
    return namen ? behangText(text, "markise", namen).replace(/\bRollläden\b/g, "Markisen") : text;
  }

  _zeichne() {
    super._zeichne();
    const namen = this._markisenNamen();
    if (namen) uebersetzeMarkise(this.shadowRoot.querySelector("ha-card"), namen, true);
    this._kuerzeNamen();
    this._beobachteBreite();
  }

  /** Bei anderer Breite (Drehen des Handys, erstes Anzeigen) neu entscheiden, ob die Namen passen. */
  _beobachteBreite() {
    this._breitenWaechter?.disconnect();
    const karte = this.shadowRoot.querySelector("ha-card");
    if (!karte || typeof ResizeObserver === "undefined") return;
    let breite = null;
    this._breitenWaechter = new ResizeObserver(([eintrag]) => {
      if (eintrag.contentRect.width === breite) return;
      breite = eintrag.contentRect.width;
      this._kuerzeNamen();
    });
    this._breitenWaechter.observe(karte);
  }

  /** Würde ein Hinweis mehr als zwei Zeilen hoch, steht statt der Namen die Anzahl da. */
  _kuerzeNamen() {
    for (const text of this.shadowRoot.querySelectorAll(".betroffen")) {
      const namen = text.querySelector("[data-namen]");
      namen.textContent = namen.getAttribute("data-namen");
      const anzahl = Number(namen.getAttribute("data-anzahl"));
      const zeile = (typeof getComputedStyle === "function" && parseFloat(getComputedStyle(text).lineHeight)) || 20;
      if (anzahl > 1 && text.offsetHeight > zeile * 2.5) namen.textContent = `${anzahl} ${t(nurMarkisen(this._hass, findeGruppen(this._hass)[this._config.gruppe]?.mitglieder || []) ? "Markisen" : "Rollläden")}`;
    }
  }

  _berechneSignatur() {
    if (!this._config) return null;
    const g = findeGruppen(this._hass)[this._config.gruppe];
    if (!g) return "fehlt";
    const teile = [g.name, g.entitaeten.automatik?.state, g.entitaeten.hitze_aussetzen?.state, g.entitaeten.hitze_aussetzen?.attributes?.shuttermind_namen?.join(",")];
    for (const m of g.modi) teile.push(m.entity_id, m.state, m.attributes.shuttermind_an, m.attributes.shuttermind_gesamt, m.attributes.shuttermind_ausblenden, m.attributes.shuttermind_karte_bestaetigen, m.attributes.shuttermind_karte_bestaetigen_art, m.attributes.shuttermind_bis);
    for (const id of g.mitglieder) {
      const e = entitaetenVon(this._hass, id);
      teile.push(id, anzeigeName(e.status), e.status?.attributes?.shuttermind_kurz, e.status?.attributes?.shuttermind_position, e.testbetrieb?.state, e.status?.state, e.raum_cover?.attributes?.current_position, e.manuell_bis?.state, e.schlummer_latch?.state, e.gesperrt_bis?.state, e.jahreszeit?.state, e.jahreszeit?.attributes?.grund, e.status?.attributes?.wetterschutz);
    }
    return teile.join("|");
  }

  _html() {
    if (!this._hass) return `<div class="leer">${t("Lade …")}</div>`;
    const g = findeGruppen(this._hass)[this._config.gruppe];
    if (!g) return `<div class="leer">${this._config.gruppe ? t("Gruppe nicht gefunden. Wurde sie gelöscht?") : t("Bitte im Editor eine Gruppe auswählen.")}</div>`;
    const auto = g.entitaeten.automatik;
    // nur wenn sich alle Mitglieder mit Jahreszeit einig sind
    const zeiten = g.mitglieder.map((id) => entitaetenVon(this._hass, id).jahreszeit).filter((z) => verfuegbar(z));
    const jz = zeiten.length && zeiten.every((z) => z.state === zeiten[0].state) ? zeiten[0] : null;
    const kopf = `${ICON("mdi:window-shutter-cog")}<div><div class="titel">${esc(this._config.titel || g.name)}${jahreszeitZeichen(jz)}</div>${this._jahreszeitGrund(jz)}<div class="zustand">${t("{n} Rollläden", { n: g.mitglieder.length })}</div></div>`;
    const teile = [""];
    const markise = nurMarkisen(this._hass, g.mitglieder);
    if (this._zeigt("cover")) teile.push(`<div class="steuerung">
      <button data-aktion="gruppe" data-rolle="auf" title="${markise ? t("Alle ausfahren") : t("Alle öffnen")}"><ha-icon icon="mdi:${markise ? "arrow-expand-vertical" : "arrow-up"}"></ha-icon></button>
      <button data-aktion="gruppe" data-rolle="stopp" title="${t("Alle stoppen")}"><ha-icon icon="mdi:stop"></ha-icon></button>
      <button data-aktion="gruppe" data-rolle="zu" title="${markise ? t("Alle einfahren") : t("Alle schließen")}"><ha-icon icon="mdi:${markise ? "arrow-collapse-vertical" : "arrow-down"}"></ha-icon></button></div>`);
    const einklappen = this._config.einklappen !== false;
    const kacheln = [];
    const immer = einklappen ? [] : kacheln; // „Hitzeschutz aussetzen“ bleibt sichtbar
    if (auto && this._zeigt("automatik")) kacheln.push(`<button class="kachel ${auto.state === "on" ? "an" : ""}" data-aktion="automatik">${ICON(KACHEL.automatik[0], auto.state === "on" ? KACHEL.automatik[1] : "")}<span><div class="name">${t("Automatik")}</div><div class="wert">${auto.state === "on" ? t("Alle ein") : t("Nicht alle ein")}</div></span></button>`);
    if (this._zeigt("modi")) {
      const aus = this._config.modi_ausblenden || [];
      for (const m of [...g.modi].sort((a, b) => a.entity_id.localeCompare(b.entity_id))) {
        const a = m.attributes;
        // bis 0.73 hieß ein Gruppenmodus wie die eigenen Modi („modus_<typ>_<name>“): alte Einträge gelten weiter,
        // solange es keinen eigenen Modus mit dieser Rolle gibt
        const alt = a.shuttermind_alte_rolle;
        const altAus = alt && aus.includes(alt) && !g.modi.some((x) => x.attributes.shuttermind_rolle === alt);
        if (aus.includes(a.shuttermind_rolle) || altAus || a.shuttermind_ausblenden) continue;
        const an = m.state === "on";
        const b = this._bestaetigung(m, a.shuttermind_modus_name);
        const wert = b.wert || `${an ? t("Ein") : a.shuttermind_an ? t("{an} von {gesamt} ein", { an: a.shuttermind_an, gesamt: a.shuttermind_gesamt }) : t("Aus")}${fristText(m)}`;
        // Modus aus einer Gruppenregel: wie in der Rollladen-Karte umrandet und mit Gruppenname
        const gruppe = a.shuttermind_aus_gruppe_name;
        const gr = gruppe
          ? { klasse: " aus-gruppe", titel: ` title="${esc(t("Modus der Gruppe „{gruppe}“ – schaltet ihn bei allen Rollläden der Gruppe", { gruppe }))}"`, zeile: `<div class="gruppe-zeile">👥 ${esc(gruppe)}</div>` }
          : { klasse: "", titel: ` title="${esc(t("Eigene Modi „{name}“ der Rollläden – schaltet sie bei allen", { name: a.shuttermind_modus_name }))}"`, zeile: "" };
        kacheln.push(`<button class="kachel ${an ? "an" : ""}${b.klasse}${gr.klasse}" data-aktion="modus" data-entity="${esc(m.entity_id)}" data-zeitweise${gr.titel} ${b.attribut}>${ICON(a.shuttermind_symbol || "mdi:toggle-switch-outline", an ? a.shuttermind_farbe || "" : "")}<span>${kachelName(a.shuttermind_modus_name)}<div class="wert">${esc(wert)}</div>${gr.zeile}</span></button>`);
        const menue = this._htmlZeitmenue(m, a.shuttermind_modus_name);
        if (menue) kacheln.push(menue);
      }
    }
    const hitze = g.entitaeten.hitze_aussetzen;
    if (hitze && verfuegbar(hitze) && this._zeigt("hitze_aussetzen")) {
      const an = hitze.state === "on";
      immer.push(`<button class="kachel ${an ? "an" : ""}" data-aktion="hitze" style="grid-column: 1 / -1">${ICON("mdi:sun-thermometer-outline", "")}<span><div class="name">${t("Hitzeschutz aussetzen")}</div><div class="wert">${an ? `${t("Für heute")}: ` : ""}${esc((hitze.attributes.shuttermind_namen || []).join(", "))}</div></span></button>`);
    }
    // Aufhebungen nur, solange sie bei mindestens einem Rollladen etwas bewirken
    // (Hinweiszeilen wie in der Einzelkarte; der Knopf wirkt auf alle genannten Rollläden)
    for (const [rolle, hinweis, knopf, warnung, betroffen, bereich] of GRUPPEN_AUFHEBUNGEN) {
      if (!g.entitaeten[rolle] || !this._zeigt(bereich)) continue;
      const namen = g.mitglieder.map((id) => entitaetenVon(this._hass, id)).filter(betroffen).map((e) => rollladenName(e));
      if (!namen.length) continue;
      const alle = esc(namen.join(", "));
      teile.push(`<div class="hinweis ${warnung ? "warn" : ""}"><span class="betroffen" title="${alle}">${t(hinweis)}: <span data-namen="${alle}" data-anzahl="${namen.length}">${alle}</span></span><button data-aktion="gruppe" data-rolle="${rolle}">${t(knopf)}</button></div>`);
    }
    if (g.entitaeten.reset && this._zeigt("reset")) {
      const r = this._resetTipp("gruppe-reset");
      kacheln.push(`<button class="kachel${r.klasse}" data-aktion="gruppe" data-rolle="reset" ${r.attribut}>${ICON(KACHEL.reset[0], KACHEL.reset[1])}<span><div class="name">${t("Zurücksetzen")}</div><div class="wert">${r.wartet ? t("Nochmal tippen") : t("Bei allen")}</div></span></button>`);
    }
    teile[0] = `<div class="kopf">${kopf}${einklappen && kacheln.length ? zahnrad(this._offen) : ""}</div>`;
    if (einklappen) teile.push(kachelRaster(immer));
    if (!einklappen || this._offen) teile.push(kachelRaster(kacheln));
    if (this._zeigt("liste")) teile.push(this._htmlListe(g.mitglieder));
    return teile.join("");
  }

  /** Summenzeile zum Aufklappen, darunter eine Zeile je Rollladen; Antippen zeigt den vollen Status. */
  _htmlListe(mitglieder) {
    const zeilen = mitglieder.map((id) => {
      const e = entitaetenVon(this._hass, id);
      // ohne Raum-Cover (kein Modus „Manuell“) meldet der Status die Position des Antriebs
      return { id, e, name: rollladenName(e) || id, pos: e.raum_cover?.attributes?.current_position ?? e.status?.attributes?.shuttermind_position ?? null };
    });
    const fest = this._config.liste_fest || [];
    const oben = zeilen.filter((z) => fest.includes(z.id));
    const rest = zeilen.filter((z) => !fest.includes(z.id));
    const ab = zuklappenAb(this._config);
    const zeile = ({ id, e, name, pos }) => {
      const offen = this._zeilenOffen?.has(id);
      const kurz = [e.status?.attributes?.shuttermind_kurz, e.testbetrieb?.state === "on" ? t("Test") : ""].filter(Boolean).join(" · ");
      return `<button class="rollo" data-aktion="zeile" data-id="${esc(id)}" aria-expanded="${!!offen}"><b>${esc(name)}</b><span class="kurz">${esc(kurz)}</span><span class="pos">${pos === null ? "–" : `${pos} %`}</span></button>${offen ? `<div class="rollo-text">${esc(e.status?.state || "")}</div>` : ""}`;
    };
    const block = (liste) => (liste.length ? `<div class="rollos">${liste.map(zeile).join("")}</div>` : "");
    if (!ab || rest.length < ab) return block([...oben, ...rest]);
    let html = block(oben);
    {
      const anzahl = (passt) => rest.filter((z) => passt(z.pos)).length;
      const summe = [
        [anzahl((p) => p === 0), t(nurMarkisen(this._hass, mitglieder) ? "eingefahren" : "zu")], [anzahl((p) => p === 100), t(nurMarkisen(this._hass, mitglieder) ? "ausgefahren" : "offen")],
        [anzahl((p) => p !== null && p > 0 && p < 100), t("teilweise")], [anzahl((p) => p === null), t("ohne Stand")],
      ].filter(([n]) => n).map(([n, text]) => `${n} ${text}`).join(" · ");
      html += `<button class="summe" data-aktion="liste" aria-expanded="${!!this._listeOffen}"><span>${oben.length ? `${t("{n} weitere", { n: rest.length })}: ` : ""}${summe}</span><ha-icon icon="mdi:chevron-${this._listeOffen ? "up" : "down"}"></ha-icon></button>`;
    }
    return this._listeOffen ? html + block(rest) : html;
  }

  _aktion(aktion, el) {
    if (aktion === "liste") {
      this._listeOffen = !this._listeOffen;
      this._zeichne();
      return;
    }
    if (aktion === "zeile") {
      const id = el.getAttribute("data-id");
      this._zeilenOffen ||= new Set();
      if (!this._zeilenOffen.delete(id)) this._zeilenOffen.add(id);
      this._zeichne();
      return;
    }
    const g = findeGruppen(this._hass)[this._config.gruppe];
    if (!g) return;
    if (aktion === "hitze" && g.entitaeten.hitze_aussetzen) {
      const z = g.entitaeten.hitze_aussetzen;
      this._dienst("switch", z.state === "on" ? "turn_off" : "turn_on", { entity_id: z.entity_id });
    } else if (aktion === "modus") {
      const z = g.modi.find((m) => m.entity_id === el.getAttribute("data-entity"));
      if (z) this._dienst("switch", z.state === "on" ? "turn_off" : "turn_on", { entity_id: z.entity_id });
    } else if (aktion === "automatik" && g.entitaeten.automatik) {
      const z = g.entitaeten.automatik;
      this._dienst("switch", z.state === "on" ? "turn_off" : "turn_on", { entity_id: z.entity_id });
    } else if (aktion === "gruppe") {
      const knopf = g.entitaeten[el.getAttribute("data-rolle")];
      if (el.getAttribute("data-rolle") === "reset" && !this._frage(t("Alle Rollläden der Gruppe „{name}“ zurücksetzen? Gemerkte Zustände (Pause, Sperre, Fensterzeiten) werden vergessen; Einstellungen und Schalter bleiben.", { name: g.name }))) return;
      if (el.getAttribute("data-rolle") === "wetterschutz_aufheben") {
        const namen = g.mitglieder.map((id) => entitaetenVon(this._hass, id)).filter((e) => e.status?.attributes?.wetterschutz).map((e) => rollladenName(e));
        if (!frageImmer(this._worte(t("Wetterschutz aufheben für: {namen}? Sie fahren dann wieder normal, auch wenn das Unwetter noch da ist. Der Schutz greift erst beim nächsten Ereignis wieder.", { namen: namen.join(", ") })))) return;
      }
      if (knopf) this._dienst("button", "press", { entity_id: knopf.entity_id });
    }
  }
}

// --- Editor (nutzt ha-form von Home Assistant) ------------------------------------------------------------------

class EditorBasis extends HTMLElement {
  _titel() {
    return {};
  }

  constructor() {
    super();
    this._config = {};
    this._hass = null;
    this.attachShadow({ mode: "open" });
  }

  setConfig(config) {
    this._config = { ...kartenInnen(config) };
    this._zeichne();
  }

  set hass(hass) {
    hass = eingangHass(hass);
    this._hass = hass;
    setzeSprache(hass);
    this._zeichne();
  }

  _schema() {
    return [];
  }

  _zeichne() {
    if (!this._hass) return;
    let form = this.shadowRoot.querySelector("ha-form");
    if (!form) {
      this.shadowRoot.innerHTML = '<ha-form></ha-form>';
      form = this.shadowRoot.querySelector("ha-form");
      form.addEventListener("value-changed", (ev) => {
        this._config = { ...ev.detail.value };
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: kartenAussen(this._config) }, bubbles: true, composed: true }));
      });
    }
    form.hass = this._hass;
    form.data = this._daten();
    form.schema = this._schema();
    const art = findeRollladen(this._hass).some((r) => istMarkise(this._hass, r.id)) ? "gemischt" : null;
    form.computeLabel = (feld) => behangText(this._titel()[feld.name] ? t(this._titel()[feld.name]) : feldText(feld), art);
  }

  _daten() {
    const d = { ...this._config };
    if (!(this instanceof ShuttermindAdminKarteEditor)) d.einklappen = this._config.einklappen !== false;
    d.position_regler = reglerModus(this._config); // alte Karten: true = darunter
    d.reset_bestaetigen = resetModus(this._config); // alte Karten: an/aus
    // Schalter „anzeigen“: Standard an; alte Benutzerregeln werden zu an/aus übersetzt
    for (const bereich of Object.keys(BEREICH_TITEL)) d[`${bereich}_anzeigen`] = sichtbar(this._config, bereich);
    return d;
  }
}

export class ShuttermindKarteEditor extends EditorBasis {
  _schema() {
    const e = entitaetenVon(this._hass, this._config.rollladen);
    const rname = echterName(e.status);
    const modi = e.modi.map((m) => ({ value: m.modus, label: m.zustand.attributes?.shuttermind_aus_gruppe_name ? `${modusName(m.zustand, rname)} (👥 ${m.zustand.attributes.shuttermind_aus_gruppe_name})` : modusName(m.zustand, rname) }));
    return baueEinzelSchema(findeRollladen(this._hass), modi);
  }
}

export class ShuttermindAdminKarteEditor extends EditorBasis {
  _schema() {
    return baueAdminSchema(findeRollladen(this._hass));
  }
}

export class ShuttermindGruppeKarteEditor extends EditorBasis {
  _titel() {
    return Object.fromEntries(GRUPPE_BEREICHE.map(([k, titel]) => [`${k}_anzeigen`, titel]));
  }

  _schema() {
    const gruppen = findeGruppen(this._hass);
    const modi = (gruppen[this._config.gruppe]?.modi || []).map((m) => ({ value: m.attributes.shuttermind_rolle, label: m.attributes.shuttermind_aus_gruppe_name ? `${m.attributes.shuttermind_modus_name} (👥 ${m.attributes.shuttermind_aus_gruppe_name})` : m.attributes.shuttermind_modus_name }));
    const namen = Object.fromEntries(findeRollladen(this._hass).map((r) => [r.id, r.auswahl || r.name]));
    const mitglieder = (gruppen[this._config.gruppe]?.mitglieder || []).map((id) => ({ value: id, label: namen[id] || id }));
    return baueGruppeSchema(Object.values(gruppen).map((g) => ({ value: g.id, label: g.name })), modi, mitglieder);
  }

  _daten() {
    const d = { ...this._config };
    d.reset_bestaetigen = resetModus(this._config);
    d.einklappen = this._config.einklappen !== false;
    d.liste_zuklappen_ab = zuklappenAb(this._config);
    for (const [bereich] of GRUPPE_BEREICHE) d[`${bereich}_anzeigen`] = sichtbar(this._config, bereich);
    return d;
  }
}

// --- Englisch (Schlüssel = deutscher Text) ----------------------------------------------------------------
export const EN = {
  "{zeit}-Plan": "{zeit} schedule",
  "Sommer": "Summer",
  "Winter": "Winter",
  "{zeit} Uhr": "{zeit}",
  "morgen {zeit} Uhr": "tomorrow {zeit}",
  "Offen": "Open",
  "Geschlossen": "Closed",
  "Öffnet": "Opening",
  "Schließt": "Closing",
  "Nicht verfügbar": "Unavailable",
  "Unbekannt": "Unknown",
  "Ausgefahren": "Extended",
  "Eingefahren": "Retracted",
  "Fährt aus": "Extending",
  "Fährt ein": "Retracting",
  "Kein Positionsregler (nur Tasten)": "No position slider (buttons only)",
  "Umschalten: Tasten oder Regler (Schaltfläche)": "Toggle: buttons or slider (switch button)",
  "Regler dauerhaft unter den Tasten": "Slider always below the buttons",
  "Cover-Steuerung (Auf / Stopp / Zu)": "Cover controls (open / stop / close)",
  "Statustext": "Status text",
  "Nächste Änderung": "Next change",
  "Manuelle Pause (mit Beenden-Knopf)": "Manual pause (with end button)",
  "Spielschutz-Sperre (mit Aufheben-Knopf)": "Play protection lock (with lift button)",
  "Schlummermodus hält (mit Aufheben-Knopf)": "Slumber mode holding (with lift button)",
  "Wetterschutz (mit Aufheben-Knopf)": "Weather protection (with lift button)",
  "Kachel „Hitzeschutz heute aussetzen“ (nur solange er wirkt)": "Tile “Suspend heat protection today” (only while active)",
  "Fensterzustand": "Window state",
  "Kachel „Automatik“": "Tile “Automation”",
  "Kachel „Probebetrieb“": "Tile “Trial mode”",
  "Kacheln der Modi": "Mode tiles",
  "Kachel „Pause endet“": "Tile “Pause ends”",
  "Kachel „Zurücksetzen“": "Tile “Reset”",
  "Testbereich (Modus festhalten, Schlummermodus auslösen) – standardmäßig aus": "Test area (hold a mode, trigger slumber mode) – off by default",
  "Tasten Auf / Stopp / Zu": "Open / stop / close buttons",
  "Kachel „Pause beenden“ (nur bei laufender Pause)": "Tile “End pause” (only during a pause)",
  "Kachel „Schlummermodus aufheben“ (nur solange er hält)": "Tile “Cancel slumber mode” (only while holding)",
  "Kachel „Bediensperre aufheben“ (nur bei Sperre)": "Tile “Lift operation lock” (only when locked)",
  "Kachel „Wetterschutz aufheben“ (nur solange er wirkt)": "Tile “Lift weather protection” (only while active)",
  "Kachel „Alle zurücksetzen“": "Tile “Reset all”",
  "Liste der Rollläden": "List of roller shutters",
  "Hauptschalter": "Master switch",
  "Was wird angezeigt?": "What is shown?",
  "Nachfragen (Dialog)": "Ask (dialog)",
  "Zweimal tippen (innerhalb von 2 Sekunden)": "Tap twice (within 2 seconds)",
  "Zweimal tippen und dann nachfragen": "Tap twice, then ask",
  "Sofort zurücksetzen": "Reset immediately",
  "Rollladen": "Roller shutter",
  "Titel (leer = Name des Rollladens bzw. der Gruppe)": "Title (empty = name of the roller shutter or group)",
  "Gruppe": "Group",
  "Einstellungen einklappen (Zahnrad oben rechts)": "Collapse settings (gear at top right)",
  "Positionsregler": "Position slider",
  "Immer sichtbare Rollläden (stehen oben in der Liste)": "Always visible roller shutters (at the top of the list)",
  "Liste zuklappen ab so vielen weiteren Rollläden (0 = nie)": "Collapse list from this many further roller shutters (0 = never)",
  "Zurücksetzen bestätigen": "Confirm reset",
  "Modus-Kacheln ausblenden (einzelne Modi)": "Hide mode tiles (individual modes)",
  "Nur diese Rollläden zeigen (leer = alle)": "Show only these roller shutters (empty = all)",
  "In der Liste: Status zeigen": "In the list: show status",
  "In der Liste: Schalter „Automatik“": "In the list: switch “Automation”",
  "In der Liste: Schalter „Probebetrieb“": "In the list: switch “Trial mode”",
  "In der Liste: Knopf „Zurücksetzen“": "In the list: button “Reset”",
  "In der Liste: Testfunktionen (Modus festhalten, Schlummermodus auslösen)": "In the list: test functions (hold a mode, trigger slumber mode)",
  "{pos} % ausgefahren": "{pos} % extended",
  "{pos} % offen": "{pos} % open",
  "bis {zeit}": "until {zeit}",
  "Einstellungen zuklappen": "Hide settings",
  "Einstellungen zeigen": "Show settings",
  "Auffahren gesperrt": "opening blocked",
  "Zufahren gesperrt": "closing blocked",
  "Fahren gesperrt": "moving blocked",
  "für {h} Std.": "for {h} h",
  "„{name}“ zeitweise einschalten – danach wieder wie vorher": "Turn on “{name}” temporarily – then back as before",
  "„{name}“ zeitweise ausschalten – danach wieder wie vorher": "Turn off “{name}” temporarily – then back as before",
  "bis": "until",
  "Uhrzeit": "Time",
  "Übernehmen": "Apply",
  "Abbrechen": "Cancel",
  "„{name}“ ausschalten?": "Turn off “{name}”?",
  "„{name}“ einschalten?": "Turn on “{name}”?",
  "Nochmal tippen: ausschalten": "Tap again: turn off",
  "Nochmal tippen: einschalten": "Tap again: turn on",
  "Schlummermodus sofort auslösen": "Trigger slumber mode now",
  "Schlummern": "Slumber",
  "Testen": "Test",
  "Modus 30 Minuten festhalten": "Hold a mode for 30 minutes",
  "Test läuft bis {zeit} – danach gilt wieder die normale Automatik.": "Test running until {zeit} – then normal automation applies again.",
  "Lade …": "Loading …",
  "Bitte im Editor einen Rollladen auswählen.": "Please select a roller shutter in the editor.",
  "Rollladen „{name}“ nicht gefunden. Wurde er gelöscht oder umbenannt?": "Roller shutter “{name}” not found. Was it deleted or renamed?",
  "Lamellen {pos} %": "Slats {pos} %",
  "Position in Prozent": "Position in percent",
  "Zu den Tasten wechseln": "Switch to buttons",
  "Ausfahren": "Extend",
  "Auf": "Open",
  "Stopp": "Stop",
  "Einfahren": "Retract",
  "Zu": "Close",
  "Zum Positionsregler wechseln": "Switch to position slider",
  "Lamellen": "Slats",
  "Lamellen in Prozent (0 = geschlossen)": "Slats in percent (0 = closed)",
  "Von Hand fährt der Rollladen erst wieder, wenn der Modus endet oder ausgeschaltet wird.": "The roller shutter can only be operated by hand again when the mode ends or is turned off.",
  "Dieser Rollladen hat kein Raum-Cover. Es entsteht, sobald im Rollladen der Modus „Manuell“ angelegt ist.": "This roller shutter has no room cover. It is created once the roller shutter has the “Manual” mode.",
  "Manuelle Pause bis zur nächsten Fahrt: voraussichtlich {fahrt} ({modus}), spätestens {ende}": "Manual pause until the next movement: expected {fahrt} ({modus}), at the latest {ende}",
  "Aus (normale Automatik)": "Off (normal automation)",
  "Beim Sonnenereignis": "At the sun event",
  "Bei der nächsten Fahrt": "At the next movement",
  "Manuelle Pause bis {ende}": "Manual pause until {ende}",
  "Pause beenden": "End pause",
  "Wetterschutz": "Weather protection",
  "Aufheben": "Lift",
  "Fahrt fällt gerade aus": "Movement currently skipped",
  "Fahrt wartet": "Movement waiting",
  "Bedienung gesperrt bis {zeit}": "Operation locked until {zeit}",
  "Sperre aufheben": "Lift lock",
  "Rollladen bleibt zu": "Roller shutter stays closed",
  "seit {zeit}": "since {zeit}",
  "wieder auf {pos} %": "back to {pos} %",
  "wieder zu": "closed again",
  "um {zeit}": "at {zeit}",
  "nach der Pause": "after the pause",
  "fährt {wann} {wohin}": "moves {wohin} {wann}",
  "endet mit der Pause, fährt nicht mehr zu": "ends with the pause, will not close again",
  "wird beim Ende der Pause neu geprüft": "will be re-checked when the pause ends",
  "Schlummermodus": "Slumber mode",
  "Fenster": "Window",
  "Modus der Gruppe „{gruppe}“ – schaltet nur diesen Rollladen": "Mode of group “{gruppe}” – switches only this roller shutter",
  "Ein": "On",
  "Aus": "Off",
  "Automatik": "Automation",
  "Probebetrieb": "Trial mode",
  "Hitzeschutz aussetzen": "Suspend heat protection",
  "Wann endet eine manuelle Pause? Antippen wechselt.": "When does a manual pause end? Tap to change.",
  "Pause endet": "Pause ends",
  "Zurücksetzen": "Reset",
  "Nochmal tippen": "Tap again",
  "Der Rollladen fährt wirklich (außer im Probebetrieb). Ein festgehaltener Modus endet automatisch nach 30 Minuten.": "The roller shutter really moves (except in trial mode). A held mode ends automatically after 30 minutes.",
  "Alle Bereiche sind für dich ausgeblendet.": "All sections are hidden for you.",
  "Wetterschutz für „{name}“ aufheben? Der Rollladen fährt dann wieder normal, auch wenn das Unwetter noch da ist. Der Schutz greift erst beim nächsten Ereignis wieder.": "Lift weather protection for “{name}”? The roller shutter then moves normally again, even if the storm is still there. The protection applies again at the next event.",
  "„{name}“ zurücksetzen? Gemerkte Zustände (Pause, Sperre, Fensterzeiten) werden vergessen; Einstellungen und Schalter bleiben.": "Reset “{name}”? Remembered states (pause, lock, window times) are forgotten; settings and switches stay.",
  "Shuttermind – Verwaltung": "Shuttermind – Administration",
  "Ein – Automatik läuft": "On – automation running",
  "Aus – nirgends wird automatisch gefahren": "Off – nothing moves automatically",
  "Alle zurücksetzen": "Reset all",
  "Gemerktes aller Rollläden vergessen": "Forget remembered states of all roller shutters",
  "Pause bis ca. {zeit} (nächste Fahrt)": "Pause until about {zeit} (next movement)",
  "Pause bis {zeit}": "Pause until {zeit}",
  "gesperrt bis {zeit}": "locked until {zeit}",
  "Keine Rollläden gefunden.": "No roller shutters found.",
  "Testfunktion: Der Rollladen fährt wirklich (außer im Probebetrieb). Ein festgehaltener Modus endet automatisch nach 30 Minuten.": "Test function: the roller shutter really moves (except in trial mode). A held mode ends automatically after 30 minutes.",
  "„{name}“ zurücksetzen?": "Reset “{name}”?",
  "ALLE Rollläden zurücksetzen? Gemerkte Zustände (Pause, Sperre, Fensterzeiten) werden vergessen; Einstellungen und Schalter bleiben.": "Reset ALL roller shutters? Remembered states (pause, lock, window times) are forgotten; settings and switches stay.",
  "✋ Manuelle Pause": "✋ Manual pause",
  "🔒 Bedienung gesperrt": "🔒 Operation locked",
  "🧸 Schlummermodus": "🧸 Slumber mode",
  "🌪️ Wetterschutz": "🌪️ Weather protection",
  "Markisen": "awnings",
  "Rollläden": "roller shutters",
  "Gruppe nicht gefunden. Wurde sie gelöscht?": "Group not found. Was it deleted?",
  "Bitte im Editor eine Gruppe auswählen.": "Please select a group in the editor.",
  "{n} Rollläden": "{n} roller shutters",
  "Alle ausfahren": "Extend all",
  "Alle öffnen": "Open all",
  "Alle stoppen": "Stop all",
  "Alle einfahren": "Retract all",
  "Alle schließen": "Close all",
  "Alle ein": "All on",
  "Nicht alle ein": "Not all on",
  "{an} von {gesamt} ein": "{an} of {gesamt} on",
  "Modus der Gruppe „{gruppe}“ – schaltet ihn bei allen Rollläden der Gruppe": "Mode of group “{gruppe}” – switches it for all roller shutters of the group",
  "Eigene Modi „{name}“ der Rollläden – schaltet sie bei allen": "The roller shutters' own “{name}” modes – switches them all",
  "Für heute": "For today",
  "Bei allen": "For all",
  "Test": "Test",
  "eingefahren": "retracted",
  "zu": "closed",
  "ausgefahren": "extended",
  "offen": "open",
  "teilweise": "partly",
  "ohne Stand": "unknown",
  "{n} weitere": "{n} more",
  "Alle Rollläden der Gruppe „{name}“ zurücksetzen? Gemerkte Zustände (Pause, Sperre, Fensterzeiten) werden vergessen; Einstellungen und Schalter bleiben.": "Reset all roller shutters of group “{name}”? Remembered states (pause, lock, window times) are forgotten; settings and switches stay.",
  "Wetterschutz aufheben für: {namen}? Sie fahren dann wieder normal, auch wenn das Unwetter noch da ist. Der Schutz greift erst beim nächsten Ereignis wieder.": "Lift weather protection for: {namen}? They then move normally again, even if the storm is still there. The protection applies again at the next event.",
  "Shuttermind – Rollladen / Markise": "Shuttermind – Roller shutter / Awning",
  "Ein Rollladen oder eine Markise: Cover-Steuerung, Status und Modus-Kacheln. Alles per Option ein- und ausblendbar.": "One roller shutter or awning: cover controls, status and mode tiles. Everything can be shown or hidden by option.",
  "Shuttermind – Gruppe": "Shuttermind – Group",
  "Eine Gruppe: alle auf/stopp/zu, Automatik, Pause beenden und der Stand je Rollladen oder Markise.": "One group: all open/stop/close, automation, end pause and the state of each roller shutter or awning.",
  "Hauptschalter, Alle zurücksetzen und die Liste aller Rollläden und Markisen.": "Master switch, reset all and the list of all roller shutters and awnings.",
};

// --- Registrierung ---------------------------------------------------------------------------------------------------

function definiere(name, klasse) {
  if (!customElements.get(name)) customElements.define(name, klasse);
}

if (typeof customElements !== "undefined") {
  definiere("shuttermind-card", ShuttermindKarte);
  definiere("shuttermind-admin-card", ShuttermindAdminKarte);
  definiere("shuttermind-card-editor", ShuttermindKarteEditor);
  definiere("shuttermind-admin-card-editor", ShuttermindAdminKarteEditor);
  definiere("shuttermind-group-card", ShuttermindGruppeKarte);
  definiere("shuttermind-group-card-editor", ShuttermindGruppeKarteEditor);
  // alte Namen: bestehende Dashboards laufen weiter (ein Element lässt sich nur einmal registrieren, daher Unterklassen)
  definiere("shuttermind-karte", class extends ShuttermindKarte {});
  definiere("shuttermind-admin-karte", class extends ShuttermindAdminKarte {});
  definiere("shuttermind-gruppe-karte", class extends ShuttermindGruppeKarte {});
  window.customCards = window.customCards || [];
  const karten = [
    { type: "shuttermind-card", name: "Shuttermind – Rollladen / Markise", description: "Ein Rollladen oder eine Markise: Cover-Steuerung, Status und Modus-Kacheln. Alles per Option ein- und ausblendbar." },
    { type: "shuttermind-group-card", name: "Shuttermind – Gruppe", description: "Eine Gruppe: alle auf/stopp/zu, Automatik, Pause beenden und der Stand je Rollladen oder Markise." },
    { type: "shuttermind-admin-card", name: "Shuttermind – Verwaltung", description: "Hauptschalter, Alle zurücksetzen und die Liste aller Rollläden und Markisen." },
  ];
  // Die Kartenauswahl wird beim Laden gefüllt, da ist oft nur die Sprache des Browsers bekannt
  setzeSprache(document.querySelector("home-assistant")?.hass || { language: window.navigator?.language });
  for (const k of karten) {
    if (!window.customCards.some((c) => c.type === k.type)) window.customCards.push({ ...k, name: t(k.name), description: t(k.description), preview: false });
  }
  setzeSprache(null);
  console.info(`%c SHUTTERMIND-KARTEN %c ${VERSION}`, "color:white;background:#03a9f4;font-weight:700", "color:#03a9f4");
}
