// Tests: Lovelace-Karten (Rollladen-Karte, Admin-Karte, Schemas des Editors) in jsdom.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";

const hier = path.dirname(fileURLToPath(import.meta.url));
const nodeModules = process.env.SHUTTERMIND_JS_MODULES;
if (!nodeModules) throw new Error("Umgebungsvariable SHUTTERMIND_JS_MODULES fehlt (Ordner mit den Node-Modulen)");
const require = createRequire(path.join(nodeModules, "x.js"));
const { JSDOM } = require("jsdom");

const dom = new JSDOM("<!doctype html><body></body>", { pretendToBeVisual: true });
for (const k of ["window", "document", "HTMLElement", "customElements", "Event", "CustomEvent"]) globalThis[k] = dom.window[k];
let frageAntwort = true;
const fragen = [];
globalThis.window.confirm = (t) => { fragen.push(t); return frageAntwort; };

const quelle = path.join(hier, "..", "custom_components", "shuttermind", "frontend", "shuttermind-karten.js");
const tmp = path.join(os.tmpdir(), `shuttermind-karten-${process.pid}.mjs`);
fs.copyFileSync(quelle, tmp);
const modul = await import(pathToFileURL(tmp).href);
fs.unlinkSync(tmp);
const { sichtbar, findeRollladen, entitaetenVon, baueEinzelSchema, baueAdminSchema, EINZEL_BEREICHE, ADMIN_BEREICHE, kartenInnen, kartenAussen } = modul;

// --- Testdaten --------------------------------------------------------------------------------------------

function z(entityId, state, attributes = {}) {
  return [entityId, { entity_id: entityId, state, attributes }];
}

function rollladenStates(id = "buero", name = "Büro OG", optionen = {}) {
  const a = (rolle, extra = {}) => ({ shuttermind_rollladen: id, shuttermind_rolle: rolle, ...extra });
  const eintraege = [
    z(`sensor.${id}_status`, "0 %: Zeit: Zufahren seit 27.11. 20:00", a("status", { friendly_name: `${name} Status` })),
    z(`switch.${id}_automatik`, "on", a("automatik", { friendly_name: `${name} Automatik` })),
    z(`switch.${id}_testbetrieb`, "off", a("testbetrieb", { friendly_name: `${name} Probebetrieb` })),
    z(`switch.${id}_modus_zeit`, "on", a("modus_zeit", { shuttermind_modus: "zeit", friendly_name: `${name} Zeit` })),
    z(`switch.${id}_modus_schlummer`, "off", a("modus_schlummer", { shuttermind_modus: "schlummer", friendly_name: `${name} Schlummermodus` })),
    z(`sensor.${id}_fensterzustand`, "geschlossen", a("fensterzustand")),
    z(`sensor.${id}_naechste_aenderung`, "2099-01-01T20:00:00+00:00", a("naechste_aenderung", { was: "Zufahren (Zeit)" })),
    z(`button.${id}_reset`, "unknown", a("reset", { friendly_name: `${name} Zurücksetzen` })),
  ];
  if (optionen.raum !== false) {
    eintraege.push(z(`cover.${id}`, optionen.coverZustand || "open", a("raum_cover", { current_position: optionen.position ?? 100, supported_features: 15 })));
  }
  if (optionen.manuell) {
    eintraege.push(z(`sensor.${id}_manuell_bis`, "2099-01-01T07:00:00+00:00", a("manuell_bis", { ende_grund: "Sonnenaufgang Beginn" })));
    eintraege.push(z(`button.${id}_pause_beenden`, "unknown", a("pause_beenden")));
  }
  if (optionen.latch) {
    eintraege.push(z(`sensor.${id}_schlummer_latch`, "gesetzt", a("schlummer_latch", { gesetzt_um: "2099-01-01T20:00:00+00:00" })));
    eintraege.push(z(`button.${id}_latch_aufheben`, "unknown", a("latch_aufheben")));
  }
  if (optionen.test) {
    eintraege.push(z(`select.${id}_test_modus`, optionen.testLaeuft ? "Zeit" : "Aus (normale Automatik)", a("test_modus", { options: ["Aus (normale Automatik)", "Zeit", "Schlummermodus"] })));
    eintraege.push(z(`sensor.${id}_test_bis`, optionen.testLaeuft ? "2099-01-01T07:00:00+00:00" : "unknown", a("test_bis")));
    eintraege.push(z(`button.${id}_latch_setzen`, "unknown", a("latch_setzen")));
  }
  if (optionen.gesperrt) {
    eintraege.push(z(`sensor.${id}_gesperrt_bis`, "2099-01-01T07:00:00+00:00", a("gesperrt_bis")));
    eintraege.push(z(`button.${id}_sperre_aufheben`, "unknown", a("sperre_aufheben")));
  }
  return eintraege;
}

function zentraleStates() {
  return [
    z("switch.shuttermind_hauptschalter", "on", { shuttermind_rolle: "hauptschalter" }),
    z("button.shuttermind_alle_zuruecksetzen", "unknown", { shuttermind_rolle: "reset_alle" }),
  ];
}

function neueHass({ rollladen = [rollladenStates()], zentrale = true, user = { id: "u1", is_admin: true } } = {}) {
  const aufrufe = [];
  const states = Object.fromEntries([...rollladen.flat(), ...(zentrale ? zentraleStates() : [])]);
  return { states, user, aufrufe, callService(domain, dienst, daten) { aufrufe.push([domain, dienst, daten]); return Promise.resolve(); } };
}

function karte(config, hass, typ = "shuttermind-karte") {
  const el = document.createElement(typ);
  document.body.appendChild(el);
  el.setConfig({ einklappen: false, ...config }); // Standard der Tests: alles offen
  el.hass = hass;
  return el;
}

const root = (el) => el.shadowRoot;
const finde = (el, sel) => root(el).querySelector(sel);
const text = (el) => root(el).textContent.replace(/\s+/g, " ");
const klick = (el, sel) => { const b = finde(el, sel); assert.ok(b, `Element fehlt: ${sel}`); b.click(); };

// --- Hilfsfunktionen ---------------------------------------------------------------------------------------

test("sichtbar: nur an/aus je Bereich (alte Benutzerregeln bleiben lesbar)", () => {
  assert.equal(sichtbar({}, "cover"), true, "Standard: angezeigt");
  assert.equal(sichtbar({ cover_anzeigen: true }, "cover"), true);
  assert.equal(sichtbar({ cover_anzeigen: false }, "cover"), false);
  assert.equal(sichtbar({ cover_anzeigen: false }, "status"), true, "andere Bereiche unberührt");
  assert.equal(sichtbar({ cover_anzeigen: "niemand" }, "cover"), false, "alte Regel: niemand");
  assert.equal(sichtbar({ cover_anzeigen: "admin" }, "cover"), true, "alte Regel: Benutzerauswahl entfällt");
  assert.equal(sichtbar(null, "cover"), true);
});

test("findeRollladen und entitaetenVon lesen die Rollen-Attribute", () => {
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG"), rollladenStates("kueche", "Küche EG")] });
  assert.deepEqual(findeRollladen(hass), [{ id: "buero", name: "Büro OG" }, { id: "kueche", name: "Küche EG" }]);
  const e = entitaetenVon(hass, "kueche");
  assert.equal(e.status.entity_id, "sensor.kueche_status");
  assert.equal(e.raum_cover.entity_id, "cover.kueche");
  assert.deepEqual(e.modi.map((m) => m.modus).sort(), ["schlummer", "zeit"]);
  assert.equal(entitaetenVon(hass, "gibtsnicht").status, undefined);
});

// --- Rollladen-Karte -----------------------------------------------------------------------------------------

test("Karte zeigt Name, Zustand, Statustext, Nächste Änderung, Fenster und Kacheln", () => {
  const hass = neueHass();
  const el = karte({ rollladen: "buero" }, hass);
  const t = text(el);
  assert.match(t, /Büro OG/);
  assert.match(t, /Offen · 100 %/);
  assert.match(t, /Zufahren seit 27\.11\. 20:00/);
  assert.match(t, /Nächste Änderung:.*Zufahren \(Zeit\)/);
  assert.match(t, /Fenster: geschlossen/);
  for (const name of ["Automatik", "Probebetrieb", "Zeit", "Schlummermodus", "Zurücksetzen"]) assert.match(t, new RegExp(name));
  assert.equal(root(el).querySelectorAll(".kachel").length, 5);
});

test("Kopf-Symbol zeigt die Position: Lamellen von oben, je geschlossener desto mehr", () => {
  const lamellen = (pos, state = "open") => {
    const hass = neueHass();
    const c = hass.states["cover.buero"];
    hass.states["cover.buero"] = { ...c, state, attributes: { ...c.attributes, current_position: pos } };
    return root(karte({ rollladen: "buero" }, hass)).querySelectorAll(".kopf .symbol svg rect.lamelle").length;
  };
  const offen = lamellen(100), halb = lamellen(50), fast_zu = lamellen(10), zu = lamellen(0, "closed");
  assert.equal(offen, 0);
  assert.ok(halb > 0 && halb < fast_zu && fast_zu <= zu, `${offen}/${halb}/${fast_zu}/${zu}`);
});

test("Cover-Tasten rufen das Raum-Cover auf; Auf ist bei offenem Rollladen gesperrt", () => {
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { position: 40, coverZustand: "open" })] });
  const el = karte({ rollladen: "buero" }, hass);
  assert.equal(finde(el, '[data-aktion="auf"]').disabled, false);
  klick(el, '[data-aktion="auf"]');
  klick(el, '[data-aktion="stopp"]');
  klick(el, '[data-aktion="zu"]');
  assert.deepEqual(hass.aufrufe, [
    ["cover", "open_cover", { entity_id: "cover.buero" }],
    ["cover", "stop_cover", { entity_id: "cover.buero" }],
    ["cover", "close_cover", { entity_id: "cover.buero" }],
  ]);
  const voll = karte({ rollladen: "buero" }, neueHass());
  assert.equal(finde(voll, '[data-aktion="auf"]').disabled, true, "ganz auf: Auf gesperrt");
  const zu = karte({ rollladen: "buero" }, neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { position: 0, coverZustand: "closed" })] }));
  assert.equal(finde(zu, '[data-aktion="zu"]').disabled, true, "ganz zu: Zu gesperrt");
});

test("Positionsregler: aus (Standard), dauerhaft darunter (auch alte Karten mit true)", () => {
  const hass = neueHass();
  assert.equal(finde(karte({ rollladen: "buero" }, hass), ".regler"), null);
  assert.equal(finde(karte({ rollladen: "buero", position_regler: "aus" }, hass), '[data-aktion="ansicht"]'), null, "aus: keine Umschalt-Schaltfläche");
  for (const wert of [true, "darunter"]) {
    const el = karte({ rollladen: "buero", position_regler: wert }, hass);
    const regler = finde(el, ".regler");
    assert.ok(regler && finde(el, '[data-aktion="auf"]'), "Tasten und Regler zugleich");
    assert.equal(finde(el, '[data-aktion="ansicht"]'), null);
    regler.value = "35";
    regler.dispatchEvent(new window.Event("change", { bubbles: true }));
    assert.deepEqual(hass.aufrufe.at(-1), ["cover", "set_cover_position", { entity_id: "cover.buero", position: 35 }]);
  }
});

test("Positionsregler: Schaltfläche wechselt zwischen Tasten und Regler", () => {
  const hass = neueHass();
  const el = karte({ rollladen: "buero", position_regler: "umschalten" }, hass);
  assert.ok(finde(el, '[data-aktion="auf"]'), "Start: Tasten");
  assert.equal(finde(el, ".regler"), null);
  klick(el, '[data-aktion="ansicht"]');
  const regler = finde(el, ".regler");
  assert.ok(regler, "Regler sichtbar");
  assert.equal(finde(el, '[data-aktion="auf"]'), null, "Tasten ausgeblendet");
  regler.value = "60";
  regler.dispatchEvent(new window.Event("change", { bubbles: true }));
  assert.deepEqual(hass.aufrufe.at(-1), ["cover", "set_cover_position", { entity_id: "cover.buero", position: 60 }]);
  klick(el, '[data-aktion="ansicht"]');
  assert.ok(finde(el, '[data-aktion="auf"]') && finde(el, ".regler") === null, "zurück zu den Tasten");
});

test("Positionsregler: beim Ziehen zeigt eine Blase den Wert, gefahren wird erst beim Loslassen", () => {
  const hass = neueHass();
  const el = karte({ rollladen: "buero", position_regler: "darunter" }, hass);
  const regler = finde(el, ".regler");
  const blase = finde(el, ".blase");
  const melde = (art) => regler.dispatchEvent(new window.Event(art, { bubbles: true }));
  assert.equal(blase.hidden, true);
  const vorher = hass.aufrufe.length;
  melde("pointerdown");
  regler.value = "65";
  melde("input");
  assert.equal(blase.hidden, false);
  assert.equal(blase.textContent, "65 %");
  assert.equal(blase.style.getPropertyValue("--anteil"), "0.65");
  assert.equal(hass.aufrufe.length, vorher, "während des Ziehens kein Befehl");

  // Während des Ziehens darf eine Zustandsänderung die Karte nicht neu zeichnen
  const neu = neueHass();
  neu.states["cover.buero"] = { ...neu.states["cover.buero"], state: "closing" };
  el.hass = neu;
  assert.equal(finde(el, ".regler"), regler);

  melde("change");
  assert.equal(blase.hidden, true);
  assert.deepEqual(hass.aufrufe.length + neu.aufrufe.length, vorher + 1);

  // danach folgt die Karte wieder den Zuständen, auch wenn der Regler noch den Fokus hat
  regler.focus();
  const spaeter = neueHass();
  spaeter.states["cover.buero"] = { ...spaeter.states["cover.buero"], state: "opening" };
  el.hass = spaeter;
  assert.notEqual(finde(el, ".regler"), regler);
});

test("Kacheln schalten die Schalter um", () => {
  const hass = neueHass();
  const el = karte({ rollladen: "buero" }, hass);
  klick(el, '[data-entity="switch.buero_testbetrieb"]');
  assert.deepEqual(hass.aufrufe[0], ["homeassistant", "toggle", { entity_id: "switch.buero_testbetrieb" }]);
});

test("Bereiche lassen sich ausblenden (an/aus) und einzelne Modi", () => {
  const ohneCover = karte({ rollladen: "buero", cover_anzeigen: false }, neueHass());
  assert.equal(finde(ohneCover, ".steuerung"), null);
  assert.match(text(ohneCover), /Automatik/, "Rest bleibt");
  assert.ok(finde(karte({ rollladen: "buero" }, neueHass()), ".steuerung"), "Standard: angezeigt");

  const ohneReset = karte({ rollladen: "buero", reset_anzeigen: false, modi_anzeigen: false }, neueHass());
  assert.doesNotMatch(text(ohneReset), /Zurücksetzen|Schlummermodus/);
  assert.match(text(ohneReset), /Automatik/);

  const ohneSchlummer = karte({ rollladen: "buero", modi_ausblenden: ["schlummer"] }, neueHass());
  assert.doesNotMatch(text(ohneSchlummer), /Schlummermodus/);
  assert.match(text(ohneSchlummer), /Zeit/);

  const alles = karte({ rollladen: "buero", cover_anzeigen: false, status_anzeigen: false, naechste_anzeigen: false, fenster_anzeigen: false, automatik_anzeigen: false, testbetrieb_anzeigen: false, modi_anzeigen: false, reset_anzeigen: false }, neueHass());
  assert.match(text(alles), /Alle Bereiche sind für dich ausgeblendet|ausgeblendet/);
});

test("Einstellungen eingeklappt (Standard): Zahnrad klappt auf und zu, Bedienung und Status bleiben sichtbar", () => {
  const el = karte({ rollladen: "buero", einklappen: undefined }, neueHass());
  assert.equal(root(el).querySelectorAll(".kachel").length, 0);
  assert.ok(finde(el, '[data-aktion="auf"]'));
  assert.match(text(el), /Nächste Änderung/);
  assert.ok(!/ausgeblendet/.test(text(el)));
  klick(el, '.kopf [data-aktion="einstellungen"]');
  assert.equal(root(el).querySelectorAll(".kachel").length, 5);
  assert.equal(finde(el, ".eck").getAttribute("aria-expanded"), "true");
  klick(el, '[data-aktion="einstellungen"]');
  assert.equal(root(el).querySelectorAll(".kachel").length, 0);
  assert.equal(finde(karte({ rollladen: "buero" }, neueHass()), ".eck"), null, "ohne Einklappen kein Zahnrad");
});

test("Hitzeschutz aussetzen bleibt auch eingeklappt sichtbar", () => {
  const eintraege = [...rollladenStates(), z("switch.buero_hitze", "off", { shuttermind_rollladen: "buero", shuttermind_rolle: "hitze_aussetzen" })];
  const el = karte({ rollladen: "buero", einklappen: true }, neueHass({ rollladen: [eintraege] }));
  assert.equal(root(el).querySelectorAll(".kachel").length, 1);
  assert.match(text(el), /Hitzeschutz aussetzen/);
});

test("Zuklappen nach der eingestellten Zeit; jede Bedienung startet sie neu; 0 = offen lassen", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const mitZeit = (s) => {
    const hass = neueHass();
    if (s !== undefined) hass.states["switch.shuttermind_hauptschalter"].attributes.shuttermind_zuklappen_s = s;
    const el = karte({ rollladen: "buero", einklappen: true }, hass);
    klick(el, '[data-aktion="einstellungen"]');
    return el;
  };
  const offen = (el) => finde(el, ".kachel") !== null;
  const standard = mitZeit(undefined);
  t.mock.timers.tick(59000);
  klick(standard, '[data-aktion="schalter"]');
  t.mock.timers.tick(59000);
  assert.ok(offen(standard), "Bedienung hat die Zeit neu gestartet");
  t.mock.timers.tick(1000);
  assert.ok(!offen(standard));
  const kurz = mitZeit(10);
  t.mock.timers.tick(10000);
  assert.ok(!offen(kurz));
  const nie = mitZeit(0);
  t.mock.timers.tick(3600000);
  assert.ok(offen(nie));
});

test("Umschalt-Symbol: Wisch-Finger in der Tasten-Ansicht, Tipp-Finger in der Regler-Ansicht", () => {
  const el = karte({ rollladen: "buero", position_regler: "umschalten" }, neueHass());
  assert.equal(finde(el, ".umschalter ha-icon").getAttribute("icon"), "mdi:gesture-swipe-horizontal");
  klick(el, ".umschalter");
  assert.equal(finde(el, ".umschalter ha-icon").getAttribute("icon"), "mdi:gesture-tap-button");
});

test("Kachel „Pause endet“: Antippen wechselt die Auswahl, eigener Haken zum Ausblenden", () => {
  const states = rollladenStates("buero", "Büro OG", {});
  states.push(z("select.buero_pause_art", "Beim Sonnenereignis", { shuttermind_rollladen: "buero", shuttermind_rolle: "pause_art", options: ["Beim Sonnenereignis", "Bei der nächsten Fahrt"] }));
  const hass = neueHass({ rollladen: [states] });
  const el = karte({ rollladen: "buero" }, hass);
  const kachel = finde(el, '.kacheln [data-aktion="pause-art"]');
  assert.match(kachel.textContent, /Pause endet.*Beim Sonnenereignis/);
  klick(el, '[data-aktion="pause-art"]');
  assert.deepEqual(hass.aufrufe, [["select", "select_option", { entity_id: "select.buero_pause_art", option: "Bei der nächsten Fahrt" }]]);
  const da = (config) => finde(karte({ rollladen: "buero", ...config }, hass), '[data-aktion="pause-art"]');
  assert.equal(da({ pause_art_anzeigen: false }), null);
  assert.equal(da({ manuell_anzeigen: false }), null, "alte Karte ohne eigenen Haken folgt „Manuelle Pause“");
  assert.ok(da({ manuell_anzeigen: false, pause_art_anzeigen: true }));
});

test("Manuelle Pause und Spielschutz-Sperre erscheinen nur, wenn aktiv, mit Knopf", () => {
  const ohne = karte({ rollladen: "buero" }, neueHass());
  assert.doesNotMatch(text(ohne), /Manuelle Pause|gesperrt/);
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { manuell: true, gesperrt: true })] });
  const el = karte({ rollladen: "buero" }, hass);
  assert.match(text(el), /Manuelle Pause bis.*Sonnenaufgang Beginn/);
  assert.match(text(el), /Bedienung gesperrt bis/);
  klick(el, '[data-aktion="pause-beenden"]');
  klick(el, '[data-aktion="sperre-aufheben"]');
  assert.deepEqual(hass.aufrufe, [
    ["button", "press", { entity_id: "button.buero_pause_beenden" }],
    ["button", "press", { entity_id: "button.buero_sperre_aufheben" }],
  ]);
  const ausgeblendet = karte({ rollladen: "buero", manuell_anzeigen: "niemand", spielschutz_anzeigen: "niemand" }, hass);
  assert.doesNotMatch(text(ausgeblendet), /Manuelle Pause|gesperrt/);
});

test("Reset fragt nach (abschaltbar) und kann abgebrochen werden", () => {
  const hass = neueHass();
  fragen.length = 0;
  frageAntwort = false;
  const el = karte({ rollladen: "buero" }, hass);
  klick(el, '[data-aktion="reset"]');
  assert.equal(fragen.length, 1);
  assert.equal(hass.aufrufe.length, 0, "abgebrochen: nichts gesendet");
  frageAntwort = true;
  klick(el, '[data-aktion="reset"]');
  assert.deepEqual(hass.aufrufe.at(-1), ["button", "press", { entity_id: "button.buero_reset" }]);
  const ohneFrage = neueHass();
  fragen.length = 0;
  klick(karte({ rollladen: "buero", reset_bestaetigen: false }, ohneFrage), '[data-aktion="reset"]');
  assert.equal(fragen.length, 0);
  assert.equal(ohneFrage.aufrufe.length, 1);
});

test("Ohne Raum-Cover: Hinweis statt Tasten; unbekannter Rollladen; ohne Auswahl", () => {
  const ohne = karte({ rollladen: "buero" }, neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { raum: false })] }));
  assert.match(text(ohne), /kein Raum-Cover/);
  assert.equal(finde(ohne, ".steuerung"), null);
  assert.match(text(karte({ rollladen: "weg" }, neueHass())), /nicht gefunden/);
  assert.match(text(karte({ rollladen: "" }, neueHass())), /Rollladen auswählen/);
});

test("Eigener Titel und Aktualisierung bei Zustandsänderung", () => {
  const hass = neueHass();
  const el = karte({ rollladen: "buero", titel: "Mein Büro" }, hass);
  assert.match(text(el), /Mein Büro/);
  assert.match(text(el), /Automatik.*Ein/);
  const neu = { ...hass, states: { ...hass.states, "switch.buero_automatik": { ...hass.states["switch.buero_automatik"], state: "off" } } };
  el.hass = neu;
  assert.match(text(el), /Automatik.*Aus/);
});

test("Modus mit „immer sichtbar“ steht ohne Zahnrad da, die anderen dahinter", () => {
  const raum = rollladenStates("buero", "Büro OG");
  raum.find(([id]) => id === "switch.buero_modus_schlummer")[1].attributes.shuttermind_karte_immer = true;
  const el = karte({ rollladen: "buero", einklappen: true }, neueHass({ rollladen: [raum] }));
  const da = (id) => !!el.shadowRoot.querySelector(`[data-entity="${id}"]`);
  assert.ok(da("switch.buero_modus_schlummer"));
  assert.ok(!da("switch.buero_modus_zeit"));
  klick(el, '[data-aktion="einstellungen"]');
  assert.ok(da("switch.buero_modus_zeit"));
  assert.equal(el.shadowRoot.querySelectorAll('[data-entity="switch.buero_modus_schlummer"]').length, 1, "nicht doppelt");
  const ausgeblendet = karte({ rollladen: "buero", einklappen: true, modi_ausblenden: ["schlummer"] }, neueHass({ rollladen: [raum] }));
  assert.equal(ausgeblendet.shadowRoot.querySelector('[data-entity="switch.buero_modus_schlummer"]'), null);
});

// --- Admin-Karte -------------------------------------------------------------------------------------------------

function adminHass(user) {
  return neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { manuell: true }), rollladenStates("kueche", "Küche EG")], user });
}

test("Admin-Karte: Hauptschalter, Alle zurücksetzen und Liste mit Schaltern", () => {
  const hass = adminHass();
  fragen.length = 0;
  frageAntwort = true;
  const el = karte(ShuttermindAdminDefault(), hass, "shuttermind-admin-karte");
  const t = text(el);
  assert.match(t, /Hauptschalter.*Ein/);
  assert.match(t, /Alle zurücksetzen/);
  assert.match(t, /Büro OG/);
  assert.match(t, /Küche EG/);
  assert.match(t, /✋ Pause bis/);
  klick(el, '[data-entity="switch.shuttermind_hauptschalter"]');
  klick(el, '[data-aktion="reset-alle"]');
  klick(el, 'button[data-entity="switch.kueche_testbetrieb"]');
  klick(el, 'button[data-aktion="reset"][data-entity="button.buero_reset"]');
  assert.deepEqual(hass.aufrufe, [
    ["homeassistant", "toggle", { entity_id: "switch.shuttermind_hauptschalter" }],
    ["button", "press", { entity_id: "button.shuttermind_alle_zuruecksetzen" }],
    ["homeassistant", "toggle", { entity_id: "switch.kueche_testbetrieb" }],
    ["button", "press", { entity_id: "button.buero_reset" }],
  ]);
  assert.ok(fragen.some((f) => /ALLE/.test(f)));
});

test("Admin-Karte: schmal umbrechbare Liste, Schalter tragen ihre Beschriftung", () => {
  const el = karte(ShuttermindAdminDefault(), adminHass(), "shuttermind-admin-karte");
  assert.ok(el.shadowRoot.querySelector(".tabelle.liste table"));
  const titel = (id) => el.shadowRoot.querySelector(`button[data-entity="${id}"]`).getAttribute("data-titel");
  assert.equal(titel("switch.buero_automatik"), "Automatik");
  assert.equal(titel("switch.buero_testbetrieb"), "Probebetrieb");
});

function ShuttermindAdminDefault() {
  return { liste_status: true, liste_automatik: true, liste_testbetrieb: true, liste_reset: true };
}

test("Admin-Karte: Filter, Spalten und Sichtbarkeit", () => {
  const hass = adminHass();
  const nurKueche = karte({ ...ShuttermindAdminDefault(), rollladen_nur: ["kueche"] }, hass, "shuttermind-admin-karte");
  assert.doesNotMatch(text(nurKueche), /Büro OG/);
  assert.match(text(nurKueche), /Küche EG/);
  const schlank = karte({ liste_automatik: true, liste_testbetrieb: false, liste_reset: false, liste_status: false }, hass, "shuttermind-admin-karte");
  assert.match(text(schlank), /Automatik/);
  assert.doesNotMatch(text(schlank), /Probebetrieb|Zurücksetzen/);
  const nichts = karte({ ...ShuttermindAdminDefault(), hauptschalter_anzeigen: false, reset_alle_anzeigen: false, liste_anzeigen: false }, hass, "shuttermind-admin-karte");
  assert.match(text(nichts), /Alle Bereiche sind für dich ausgeblendet/);
  const ohneListe = karte({ ...ShuttermindAdminDefault(), liste_anzeigen: false }, hass, "shuttermind-admin-karte");
  assert.doesNotMatch(text(ohneListe), /Büro OG/);
  assert.match(text(ohneListe), /Hauptschalter/);
});

// --- Editor-Schemas und Registrierung --------------------------------------------------------------------------------------------

test("Editor-Schemas: Rollladen-Auswahl und je Bereich nur ein Schalter „anzeigen“ (keine Benutzerauswahl)", () => {
  const schema = baueEinzelSchema([{ id: "buero", name: "Büro OG" }], [{ value: "zeit", label: "Zeit" }]);
  const namen = schema.flatMap((f) => (f.schema ? f.schema.map((x) => x.name) : [f.name]));
  assert.ok(namen.includes("rollladen"));
  for (const [bereich] of EINZEL_BEREICHE) assert.ok(namen.includes(`${bereich}_anzeigen`), `${bereich}_anzeigen`);
  assert.ok(!namen.some((n) => n.endsWith("_ausblenden_fuer")), "keine Benutzerauswahl");
  const schalter = schema.flatMap((f) => f.schema || []).find((x) => x.name === "cover_anzeigen");
  assert.ok(schalter.selector.boolean, "Schalter statt Auswahl");
  assert.deepEqual(schema[0].selector.select.options, [{ value: "buero", label: "Büro OG" }]);
  const admin = baueAdminSchema([]);
  const adminNamen = admin.flatMap((f) => (f.schema ? f.schema.map((x) => x.name) : [f.name]));
  for (const [bereich] of ADMIN_BEREICHE) assert.ok(adminNamen.includes(`${bereich}_anzeigen`));
});

test("Karten sind registriert (Kartenauswahl) und die Elemente definiert", () => {
  const typen = window.customCards.map((k) => k.type);
  assert.ok(typen.includes("shuttermind-card") && typen.includes("shuttermind-admin-card") && typen.includes("shuttermind-group-card"));
  assert.ok(!typen.some((n) => n.endsWith("-karte")), "die alten Namen erscheinen nicht in der Kartenauswahl");
  for (const n of ["shuttermind-card", "shuttermind-admin-card", "shuttermind-group-card", "shuttermind-card-editor", "shuttermind-admin-card-editor", "shuttermind-group-card-editor",
    "shuttermind-karte", "shuttermind-admin-karte", "shuttermind-gruppe-karte"]) {
    assert.ok(customElements.get(n), n); // die alten Namen laufen für bestehende Dashboards weiter
  }
  const stub = customElements.get("shuttermind-card").getStubConfig(neueHass());
  assert.deepEqual(stub, { cover: "buero" });
  assert.deepEqual(customElements.get("shuttermind-group-card").getStubConfig(neueHass()).group !== undefined, true);
});

test("Kartenschlüssel: englisch und alt deutsch ergeben dieselbe Karte, der Editor schreibt englisch", () => {
  const hass = neueHass();
  assert.equal(text(karte({ rollladen: "buero", titel: "Mein Büro" }, hass)), text(karte({ cover: "buero", title: "Mein Büro" }, hass)));
  const alt = { rollladen: "buero", einklappen: false, position_regler: "darunter", reset_bestaetigen: "tippen", modi_ausblenden: ["z"], status_anzeigen: false, liste_fest: ["a"] };
  const neu = { cover: "buero", collapse: false, position_slider: "below", confirm_reset: "tap", hide_modes: ["z"], show_status: false, pinned_covers: ["a"] };
  assert.deepEqual(kartenAussen(alt), neu);
  assert.deepEqual(kartenInnen(neu), alt);
  assert.deepEqual(kartenInnen(alt), alt, "alte Karten bleiben unverändert");
  assert.deepEqual(kartenAussen(kartenAussen(alt)), neu);
  assert.deepEqual(kartenAussen({ type: "custom:shuttermind-card", reset_bestaetigen: true }), { type: "custom:shuttermind-card", confirm_reset: true });
  const alteKarte = document.createElement("shuttermind-karte");
  alteKarte.setConfig({ rollladen: "buero" });
  assert.equal(alteKarte._config.rollladen, "buero");
  const el = document.createElement("shuttermind-card-editor");
  el.setConfig({ cover: "buero" });
  el.hass = hass;
  let gesendet = null;
  el.addEventListener("config-changed", (ev) => { gesendet = ev.detail.config; });
  el.shadowRoot.querySelector("ha-form").dispatchEvent(new CustomEvent("value-changed", { detail: { value: { rollladen: "buero", titel: "X", einklappen: false, status_anzeigen: false } } }));
  assert.deepEqual(gesendet, { cover: "buero", title: "X", collapse: false, show_status: false });
});

test("Schlummermodus-Latch erscheint nur wenn gesetzt, mit Aufheben-Knopf; ausblendbar", () => {
  assert.doesNotMatch(text(karte({ rollladen: "buero" }, neueHass())), /Schlummermodus: Rollladen bleibt zu/);
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { latch: true })] });
  const el = karte({ rollladen: "buero" }, hass);
  assert.match(text(el), /Schlummermodus: Rollladen bleibt zu \(seit/);
  klick(el, '[data-aktion="latch-aufheben"]');
  assert.deepEqual(hass.aufrufe[0], ["button", "press", { entity_id: "button.buero_latch_aufheben" }]);
  assert.doesNotMatch(text(karte({ rollladen: "buero", latch_anzeigen: "niemand" }, hass)), /Schlummermodus: Rollladen bleibt zu/);
});

test("Admin-Karte: Testfunktionen nur auf Wunsch (Modus festhalten, Schlummermodus auslösen, Laufzeit, Hinweis)", () => {
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { test: true, testLaeuft: true })] });
  const ohne = karte({ liste_test: false }, hass, "shuttermind-admin-karte");
  assert.equal(finde(ohne, "[data-auswahl]"), null, "Standard: keine Testfunktionen");

  const el = karte({ liste_test: true }, hass, "shuttermind-admin-karte");
  const auswahl = finde(el, "[data-auswahl]");
  assert.ok(auswahl);
  assert.equal(auswahl.value, "Zeit");
  assert.match(text(el), /Test läuft bis/);
  assert.match(text(el), /fährt wirklich/);
  assert.match(text(el), /30 Minuten/);
  auswahl.value = "Schlummermodus";
  auswahl.dispatchEvent(new window.Event("change", { bubbles: true }));
  assert.deepEqual(hass.aufrufe.at(-1), ["select", "select_option", { entity_id: "select.buero_test_modus", option: "Schlummermodus" }]);
  klick(el, '[data-aktion="latch-setzen"]');
  assert.deepEqual(hass.aufrufe.at(-1), ["button", "press", { entity_id: "button.buero_latch_setzen" }]);

  const ruhig = karte({ liste_test: true }, neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { test: true })] }), "shuttermind-admin-karte");
  assert.doesNotMatch(text(ruhig), /Test läuft bis/);
});

test("Kacheln: Modi bringen Symbol und Farbe mit, Standard-Kacheln sind fest, aus = grau", () => {
  const states = rollladenStates("buero", "Büro OG");
  const schlummer = states.find(([id]) => id === "switch.buero_modus_schlummer")[1];
  schlummer.attributes.shuttermind_symbol = "mdi:human-male-child";
  schlummer.attributes.shuttermind_farbe = "#ff9800";
  schlummer.state = "on";
  const zeit = states.find(([id]) => id === "switch.buero_modus_zeit")[1];
  zeit.attributes.shuttermind_symbol = "mdi:cat";
  zeit.attributes.shuttermind_farbe = "#4caf50";
  zeit.state = "off";
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  const symbolVon = (entity) => finde(el, `[data-entity="${entity}"] ha-icon`);
  assert.equal(symbolVon("switch.buero_modus_schlummer").getAttribute("icon"), "mdi:human-male-child");
  assert.match(symbolVon("switch.buero_modus_schlummer").getAttribute("style"), /#ff9800/, "an: Farbe des Modus");
  assert.equal(symbolVon("switch.buero_modus_zeit").getAttribute("icon"), "mdi:cat");
  assert.equal(symbolVon("switch.buero_modus_zeit").getAttribute("style"), null, "aus: grau (keine eigene Farbe)");
  assert.equal(symbolVon("switch.buero_automatik").getAttribute("icon"), "mdi:window-shutter-auto");
  assert.match(finde(el, '[data-aktion="reset"] ha-icon').getAttribute("style"), /#e53935/, "Reset ist immer rot");
});

test("Einzelkarte: Testbereich nur auf Wunsch (Modus festhalten, Schlummermodus auslösen, Laufzeit, Hinweis)", () => {
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { test: true, testLaeuft: true })] });
  assert.equal(finde(karte({ rollladen: "buero" }, hass), "[data-auswahl]"), null, "Standard: aus");
  assert.equal(finde(karte({ rollladen: "buero", test_anzeigen: false }, hass), "[data-auswahl]"), null);
  const el = karte({ rollladen: "buero", test_anzeigen: true }, hass);
  assert.equal(finde(el, "[data-auswahl]").value, "Zeit");
  assert.match(text(el), /Test läuft bis/);
  assert.match(text(el), /fährt wirklich/);
  const auswahl = finde(el, "[data-auswahl]");
  auswahl.value = "Schlummermodus";
  auswahl.dispatchEvent(new window.Event("change", { bubbles: true }));
  assert.deepEqual(hass.aufrufe.at(-1), ["select", "select_option", { entity_id: "select.buero_test_modus", option: "Schlummermodus" }]);
  klick(el, '[data-aktion="latch-setzen"]');
  assert.deepEqual(hass.aufrufe.at(-1), ["button", "press", { entity_id: "button.buero_latch_setzen" }]);
  const ruhig = karte({ rollladen: "buero", test_anzeigen: true }, neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { test: true })] }));
  assert.doesNotMatch(text(ruhig), /Test läuft bis/);
});

test("Sonderzeitraum-Kachel: nur im Zeitraum, wenn so eingestellt; Wechsel wird übernommen", () => {
  const sonder = (nurImZeitraum, imZeitraum) => z("switch.buero_modus_weihnachten", "on", {
    shuttermind_rollladen: "buero", shuttermind_rolle: "modus_weihnachten", shuttermind_modus: "weihnachten",
    friendly_name: "Büro OG Weihnachten", shuttermind_karte_nur_im_zeitraum: nurImZeitraum, shuttermind_im_zeitraum: imZeitraum,
  });
  const hassMit = (eintrag) => neueHass({ rollladen: [[...rollladenStates(), eintrag]] });

  assert.equal(modul.ausserhalbZeitraum(sonder(true, false)[1]), true);
  assert.equal(modul.ausserhalbZeitraum(sonder(true, true)[1]), false);
  assert.equal(modul.ausserhalbZeitraum(sonder(false, false)[1]), false, "Option aus: immer zeigen");
  assert.equal(modul.ausserhalbZeitraum({ attributes: {} }), false, "andere Modi: immer zeigen");

  const aus = karte({ rollladen: "buero" }, hassMit(sonder(true, false)));
  assert.doesNotMatch(text(aus), /Weihnachten/);
  const drin = karte({ rollladen: "buero" }, hassMit(sonder(true, true)));
  assert.match(text(drin), /Weihnachten/);
  const immer = karte({ rollladen: "buero" }, hassMit(sonder(false, false)));
  assert.match(text(immer), /Weihnachten/);

  // beginnt der Zeitraum, erscheint die Kachel ohne Neuladen
  const el = karte({ rollladen: "buero" }, hassMit(sonder(true, false)));
  assert.doesNotMatch(text(el), /Weihnachten/);
  el.hass = hassMit(sonder(true, true));
  assert.match(text(el), /Weihnachten/);
});

test("Modus-Kachel zeigt den Modusnamen aus dem Attribut – auch wenn der Entitätsname einen anderen Rollladennamen trägt", () => {
  const states = rollladenStates("buero", "Büro OG");
  const zeit = states.find((s) => s[0] === "switch.buero_modus_zeit")[1];
  zeit.attributes.friendly_name = "Esszimmer Zeit OG";  // Gerät umbenannt: der Anzeigename passt nicht mehr zum Rollladennamen
  zeit.attributes.shuttermind_modus_name = "Zeit";
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  const kachel = finde(el, '[data-entity="switch.buero_modus_zeit"]');
  assert.match(kachel.textContent, /Zeit/);
  assert.ok(!/OG/.test(kachel.textContent), kachel.textContent);
});

test("Modus aus einer Gruppe: Kachel umrandet, nennt die Gruppe und schaltet nur diesen Rollladen", () => {
  const states = rollladenStates("buero", "Büro OG");
  states.push(z("switch.buero_modus_schlummer_2", "on", { shuttermind_rollladen: "buero", shuttermind_rolle: "modus_g_dach_nacht", shuttermind_modus: "g_dach_nacht", shuttermind_modus_name: "Schlummermodus", shuttermind_aus_gruppe: "dach", shuttermind_aus_gruppe_name: "Dachfenster" }));
  const hass = neueHass({ rollladen: [states] });
  const el = karte({ rollladen: "buero", einklappen: false }, hass);
  const gruppe = finde(el, '[data-entity="switch.buero_modus_schlummer_2"]');
  const eigen = finde(el, '[data-entity="switch.buero_modus_schlummer"]');
  assert.ok(gruppe.classList.contains("aus-gruppe"));
  assert.match(gruppe.textContent, /Dachfenster/);
  assert.match(gruppe.getAttribute("title"), /nur diesen Rollladen/);
  assert.ok(!eigen.classList.contains("aus-gruppe"));
  assert.ok(!/Dachfenster/.test(eigen.textContent));
  gruppe.click();
  assert.deepEqual(hass.aufrufe.at(-1), ["homeassistant", "toggle", { entity_id: "switch.buero_modus_schlummer_2" }]);
});

test("Pause bis zur nächsten Fahrt: voraussichtlicher Zeitpunkt und Obergrenze", () => {
  // Ohne Zeitzonenversatz: Die Karte zeigt Ortszeit, und der Rechner bei GitHub läuft in UTC.
  const states = rollladenStates("buero", "Büro OG", {});
  states.push(z("sensor.buero_manuell_bis", "2099-01-02T02:49:00", { shuttermind_rollladen: "buero", shuttermind_rolle: "manuell_bis", ende_grund: "x", naechste_fahrt: "2099-01-01T16:30:00", naechste_fahrt_modus: "Schlummermodus" }));
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  assert.match(text(el), /bis zur nächsten Fahrt: voraussichtlich .*16:30.*\(Schlummermodus\), spätestens .*02:49/);
});

test("Sperre: Hinweis mit Richtung und ausfallender Fahrt, verschwindet nach dem Ende", () => {
  const states = rollladenStates("buero", "Büro OG", {});
  const status = states.find((x) => x[1].attributes.shuttermind_rolle === "status")[1];
  Object.assign(status.attributes, { sperren: [{ name: "Frost", was: "kein Auffahren", icon: "mdi:snowflake" }], sperre_blockiert: "Gesperrt durch Frost (kein Auffahren)" });
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  assert.match(text(el), /Frost: Auffahren gesperrt/);
  assert.match(text(el), /Fahrt fällt gerade aus/);
  const frei = states.map((x) => (x[1] === status ? [x[0], { ...status, attributes: { ...status.attributes, sperren: [], sperre_blockiert: null } }] : x));
  el.hass = neueHass({ rollladen: [frei] });
  assert.doesNotMatch(text(el), /gesperrt/i);
});

test("Ausgefallener Grenze/Sperre-Sensor: Warnung auf der Karte, verschwindet wieder", () => {
  const states = rollladenStates("buero", "Büro OG", {});
  const status = states.find((x) => x[1].attributes.shuttermind_rolle === "status")[1];
  Object.assign(status.attributes, { warnungen: ["Katzenschutz wirkt nicht: „Balkon“ ist nicht verfügbar"] });
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  assert.match(text(el), /Katzenschutz wirkt nicht: „Balkon“ ist nicht verfügbar/);
  const heil = states.map((x) => (x[1] === status ? [x[0], { ...status, attributes: { ...status.attributes, warnungen: [] } }] : x));
  el.hass = neueHass({ rollladen: [heil] });
  assert.doesNotMatch(text(el), /wirkt nicht/);
});

test("Schlummermodus während der manuellen Pause: sagt, was danach passiert", () => {
  const mit = (nach_pause) => {
    const states = rollladenStates("buero", "Büro OG", {});
    const attr = { shuttermind_rollladen: "buero", shuttermind_rolle: "schlummer_latch", gesetzt_um: "2099-01-01T20:00:00", nach_pause };
    const rest = states.filter((x) => x[1].attributes.shuttermind_rolle !== "schlummer_latch");
    rest.push(z("sensor.buero_schlummermodus_latch", "gesetzt", attr));
    return neueHass({ rollladen: [rest] });
  };
  const el = karte({ rollladen: "buero" }, mit(null));
  assert.match(text(el), /Schlummermodus: Rollladen bleibt zu/);
  el.hass = mit({ faehrt: true, um: "2099-01-02T07:50:00", position: 0 });
  assert.match(text(el), /Schlummermodus: fährt .*07:50 Uhr wieder zu/);
  assert.doesNotMatch(text(el), /bleibt zu/);
  el.hass = mit({ faehrt: true, um: null, position: 20 });
  assert.match(text(el), /Schlummermodus: fährt nach der Pause wieder auf 20 %/);
  el.hass = mit({ faehrt: false, um: null, position: 0 });
  assert.match(text(el), /Schlummermodus: endet mit der Pause, fährt nicht mehr zu/);
  el.hass = mit({ faehrt: null, um: null, position: 0 });
  assert.match(text(el), /Schlummermodus: wird beim Ende der Pause neu geprüft/);
});

test("Gruppenkarte: Tasten, Automatik und eine Zeile je Rollladen", () => {
  const g = (rolle) => ({ shuttermind_gruppe: "dach", shuttermind_gruppe_name: "Dachfenster", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"] });
  const states = rollladenStates("buero", "Büro OG");
  states.push(z("button.dach_zu", "unknown", g("zu")), z("switch.dach_automatik", "on", g("automatik")));
  const aufrufe = [];
  const hass = neueHass({ rollladen: [states] });
  hass.callService = (...args) => aufrufe.push(args);
  const el = document.createElement("shuttermind-gruppe-karte");
  el.setConfig({ gruppe: "dach", einklappen: false, liste_offen: true });
  el.hass = hass;
  document.body.appendChild(el);
  assert.match(text(el), /Dachfenster/);
  assert.match(text(el), /Büro OG/);
  finde(el, '[data-rolle="zu"]').click();
  finde(el, '[data-aktion="automatik"]').click();
  assert.deepEqual(aufrufe.map((a) => [a[0], a[1], a[2].entity_id]), [["button", "press", "button.dach_zu"], ["switch", "turn_off", "switch.dach_automatik"]]);
});

test("Gruppenkarte: eigene Modi und Modus der Gruppe gleichen Namens sind getrennte, unterscheidbare Kacheln", () => {
  const g = (rolle, extra = {}) => ({ shuttermind_gruppe: "dach", shuttermind_gruppe_name: "Dachfenster", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"], shuttermind_modus_name: "Schlummermodus", shuttermind_gesamt: 2, ...extra });
  const states = rollladenStates("buero", "Büro OG");
  states.push(
    z("switch.dach_schlummermodus", "off", g("modus_schlummer_schlummermodus", { shuttermind_an: 1 })),
    z("switch.dach_schlummermodus_2", "on", g("modus_g_dach_nacht", { shuttermind_an: 2, shuttermind_aus_gruppe: "dach", shuttermind_aus_gruppe_name: "Dachfenster" })),
  );
  const hass = neueHass({ rollladen: [states] });
  const el = document.createElement("shuttermind-gruppe-karte");
  el.setConfig({ gruppe: "dach", einklappen: false });
  el.hass = hass;
  document.body.appendChild(el);
  const eigen = finde(el, '[data-entity="switch.dach_schlummermodus"]');
  const gruppe = finde(el, '[data-entity="switch.dach_schlummermodus_2"]');
  assert.ok(gruppe.classList.contains("aus-gruppe"));
  assert.match(gruppe.textContent, /👥 Dachfenster/);
  assert.match(gruppe.getAttribute("title"), /Modus der Gruppe/);
  assert.ok(!eigen.classList.contains("aus-gruppe"));
  assert.match(eigen.textContent, /1 von 2 ein/);
  assert.match(eigen.getAttribute("title"), /Eigene Modi/);
});

test("Gruppenkarte: alter Eintrag unter „Modus-Kacheln ausblenden“ blendet den Gruppenmodus weiter aus", () => {
  const g = (rolle, extra = {}) => ({ shuttermind_gruppe: "dach", shuttermind_gruppe_name: "Dachfenster", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"], shuttermind_modus_name: "Frost", shuttermind_gesamt: 1, ...extra });
  const aus = { shuttermind_aus_gruppe: "dach", shuttermind_aus_gruppe_name: "Dachfenster", shuttermind_alte_rolle: "modus_begrenzer_frost" };
  const neu = () => {
    const states = rollladenStates("buero", "Büro OG");
    states.push(z("switch.dach_frost", "on", g("modus_g_dach_frost", aus)));
    return states;
  };
  const el = document.createElement("shuttermind-gruppe-karte");
  el.setConfig({ gruppe: "dach", einklappen: false, modi_ausblenden: ["modus_begrenzer_frost"] });
  el.hass = neueHass({ rollladen: [neu()] });
  document.body.appendChild(el);
  assert.ok(!finde(el, '[data-entity="switch.dach_frost"]'), "alter Eintrag wirkt");
  // gibt es einen eigenen „Frost“ mit der alten Rolle, gilt der Eintrag nur für ihn
  const mitEigenem = neu();
  mitEigenem.push(z("switch.dach_frost_eigen", "on", g("modus_begrenzer_frost")));
  el.hass = neueHass({ rollladen: [mitEigenem] });
  assert.ok(finde(el, '[data-entity="switch.dach_frost"]'), "Gruppenmodus sichtbar");
  assert.ok(!finde(el, '[data-entity="switch.dach_frost_eigen"]'));
});

test("Modus auf Zeit: Kachel zeigt „Aus bis …“ (Rollladen- und Gruppenkarte)", () => {
  const bis = new Date(Date.now() + 2 * 3600 * 1000);
  const zeit = bis.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  const states = rollladenStates("buero", "Büro OG");
  states.find((s) => s[0] === "switch.buero_modus_schlummer")[1].attributes.shuttermind_bis = bis.toISOString();
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  assert.match(finde(el, '[data-entity="switch.buero_modus_schlummer"] .wert').textContent, new RegExp(`Aus bis .*${zeit}`));
  assert.ok(!/bis/.test(finde(el, '[data-entity="switch.buero_modus_zeit"] .wert').textContent));
  const g = { shuttermind_gruppe: "dach", shuttermind_gruppe_name: "Dach", shuttermind_rolle: "modus_g_dach_frost", shuttermind_mitglieder: ["buero"],
    shuttermind_modus_name: "Frost", shuttermind_gesamt: 1, shuttermind_bis: bis.toISOString() };
  const mitGruppe = rollladenStates("buero", "Büro OG");
  mitGruppe.push(z("switch.dach_frost", "on", g));
  const gk = document.createElement("shuttermind-gruppe-karte");
  gk.setConfig({ gruppe: "dach", einklappen: false });
  gk.hass = neueHass({ rollladen: [mitGruppe] });
  document.body.appendChild(gk);
  assert.match(finde(gk, '[data-entity="switch.dach_frost"] .wert').textContent, new RegExp(`Ein bis .*${zeit}`));
});

test("Kachelname: sehr lange Wörter bekommen kleinere Schrift statt Umbruch mitten im Wort", () => {
  const states = rollladenStates("buero", "Büro OG");
  const zeit = states.find((s) => s[0] === "switch.buero_modus_zeit")[1];
  zeit.attributes.shuttermind_modus_name = "Sonnenautomatik";
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [states] }));
  assert.ok(finde(el, '[data-entity="switch.buero_modus_zeit"] .name').classList.contains("lang"));
  assert.ok(finde(el, '[data-entity="switch.buero_modus_schlummer"] .name').classList.contains("lang")); // „Schlummermodus“ ist selbst ein langes Wort
  assert.ok(!finde(el, '[data-entity="switch.buero_automatik"] .name').classList.contains("lang"));
});

test("Anzeigename gilt in allen Karten; ein Titel in der Karte hat Vorrang, Modusnamen bleiben kurz", () => {
  const raum = rollladenStates("buero", "Büro OG", { latch: true });
  raum.find(([id]) => id === "sensor.buero_status")[1].attributes.shuttermind_anzeigename = "Arbeitszimmer";
  const g = (rolle) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"] });
  const hass = neueHass({ rollladen: [[...raum, z("button.og_latch_aufheben", "unknown", g("latch_aufheben"))]] });
  const einzel = karte({ rollladen: "buero" }, hass);
  assert.equal(finde(einzel, ".titel").textContent, "Arbeitszimmer");
  assert.doesNotMatch(text(einzel), /Büro OG Zeit/);
  assert.equal(finde(karte({ rollladen: "buero", titel: "Mein Büro" }, hass), ".titel").textContent, "Mein Büro");
  const gruppe = karte({ gruppe: "og" }, hass, "shuttermind-gruppe-karte");
  assert.match(text(gruppe), /Schlummermodus: Arbeitszimmer/);
  assert.doesNotMatch(text(gruppe), /Büro OG/);
  const admin = karte({}, hass, "shuttermind-admin-karte");
  assert.match(text(admin), /Arbeitszimmer/);
  assert.doesNotMatch(text(admin), /Büro OG/);
});

test("Gruppenkarte: Liste zugeklappt als Summe, aufgeklappt eine Zeile je Rollladen, Antippen zeigt den Status", () => {
  const ids = ["a", "b", "c"];
  const g = (rolle) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ids });
  const raeume = [["a", "Büro", 0, "Schlummermodus"], ["b", "Küche", 100, "Zeit"], ["c", "Bad", 40, "Hitzeschutz"]].map(([id, name, position, kurz]) => {
    const raum = rollladenStates(id, name, { position });
    raum.find(([e]) => e === `sensor.${id}_status`)[1].attributes.shuttermind_kurz = kurz;
    return raum;
  });
  const hass = neueHass({ rollladen: [...raeume, [z("button.og_auf", "unknown", g("auf"))]] });
  const el = karte({ gruppe: "og", liste_zuklappen_ab: 3 }, hass, "shuttermind-gruppe-karte");
  assert.equal(finde(el, ".summe").textContent.trim(), "1 zu · 1 offen · 1 teilweise");
  assert.equal(finde(el, ".rollo"), null);
  klick(el, '[data-aktion="liste"]');
  assert.deepEqual([...el.shadowRoot.querySelectorAll(".rollo")].map((r) => r.textContent), ["BüroSchlummermodus0 %", "KücheZeit100 %", "BadHitzeschutz40 %"]);
  assert.equal(finde(el, ".rollo-text"), null);
  klick(el, '.rollo[data-id="a"]');
  assert.match(finde(el, ".rollo-text").textContent, /Zeit: Zufahren seit/);
  klick(el, '.rollo[data-id="a"]');
  assert.equal(finde(el, ".rollo-text"), null);
  klick(el, '[data-aktion="liste"]');
  assert.equal(finde(el, ".rollo"), null);
  const offen = karte({ gruppe: "og", liste_offen: true }, hass, "shuttermind-gruppe-karte");
  assert.equal(finde(offen, ".summe"), null);
  assert.equal(offen.shadowRoot.querySelectorAll(".rollo").length, 3);
  assert.equal(finde(karte({ gruppe: "og", liste_anzeigen: false, liste_zuklappen_ab: 1 }, hass, "shuttermind-gruppe-karte"), ".rollo, .summe"), null);
  // Vorgabe 4: drei Rollläden stehen offen da
  const wenige = karte({ gruppe: "og" }, hass, "shuttermind-gruppe-karte");
  assert.equal(finde(wenige, ".summe"), null);
  assert.equal(wenige.shadowRoot.querySelectorAll(".rollo").length, 3);
  // Mischung: fest gewählte oben, der Rest zugeklappt
  const mix = karte({ gruppe: "og", liste_fest: ["c"], liste_zuklappen_ab: 2 }, hass, "shuttermind-gruppe-karte");
  const namen = () => [...mix.shadowRoot.querySelectorAll(".rollo b")].map((b) => b.textContent);
  assert.deepEqual(namen(), ["Bad"]);
  assert.equal(finde(mix, ".summe").textContent.trim(), "2 weitere: 1 zu · 1 offen");
  klick(mix, '[data-aktion="liste"]');
  assert.deepEqual(namen(), ["Bad", "Büro", "Küche"]);
  // unter der Zahl: alles offen, die festen trotzdem oben
  const oben = karte({ gruppe: "og", liste_fest: ["c"], liste_zuklappen_ab: 3 }, hass, "shuttermind-gruppe-karte");
  assert.equal(finde(oben, ".summe"), null);
  assert.deepEqual([...oben.shadowRoot.querySelectorAll(".rollo b")].map((b) => b.textContent), ["Bad", "Büro", "Küche"]);
});

test("Gruppenkarte: Position ohne Raum-Cover aus dem Status; ungültige Zahl zählt wie die Vorgabe", () => {
  const g = { shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: "auf", shuttermind_mitglieder: ["a"] };
  const raum = rollladenStates("a", "Bad", { raum: false });
  raum.find(([id]) => id === "sensor.a_status")[1].attributes.shuttermind_position = 0;
  const hass = neueHass({ rollladen: [[...raum, z("button.og_auf", "unknown", g)]] });
  const zu = karte({ gruppe: "og", liste_zuklappen_ab: 1, liste_offen: true }, hass, "shuttermind-gruppe-karte");
  assert.equal(finde(zu, ".summe").textContent.trim(), "1 zu", "die Zahl gilt vor dem alten „immer offen“");
  for (const wert of [-1, "abc"]) {
    const el = karte({ gruppe: "og", liste_zuklappen_ab: wert }, hass, "shuttermind-gruppe-karte");
    assert.equal(finde(el, ".summe"), null);
    assert.equal(finde(el, ".rollo .pos").textContent, "0 %");
  }
});

test("Gruppenkarte: neue Breite entscheidet die Namenskürzung neu; Auswahllisten nennen auch den Namen", () => {
  const beobachter = [];
  globalThis.ResizeObserver = class { constructor(f) { beobachter.push(f); } observe() {} disconnect() {} };
  try {
    const g = (rolle) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["a", "b"] });
    const raeume = ["a", "b"].map((id) => rollladenStates(id, `Raum ${id}`, { latch: true }));
    for (const r of raeume) r.find(([id]) => id.endsWith("_status"))[1].attributes.shuttermind_anzeigename = "Links";
    const hass = neueHass({ rollladen: [...raeume, [z("button.og_latch_aufheben", "unknown", g("latch_aufheben"))]] });
    const el = karte({ gruppe: "og" }, hass, "shuttermind-gruppe-karte");
    const zeile = finde(el, ".betroffen");
    Object.defineProperty(zeile, "offsetHeight", { configurable: true, get: () => 80 });
    beobachter.at(-1)([{ contentRect: { width: 300 } }]);
    assert.match(zeile.textContent, /2 Rollläden/);
    assert.deepEqual(findeRollladen(hass).map((r) => r.auswahl), ["Links (Raum a)", "Links (Raum b)"]);
  } finally {
    delete globalThis.ResizeObserver;
  }
});

test("Gruppenkarte: Aufhebungen nur, solange ein Rollladen betroffen ist", () => {
  const g = (rolle) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"] });
  const knoepfe = ["pause_beenden", "latch_aufheben", "sperre_aufheben"].map((r) => z(`button.og_${r}`, "unknown", g(r)));
  const el = document.createElement("shuttermind-gruppe-karte");
  el.setConfig({ gruppe: "og", einklappen: false });
  document.body.appendChild(el);
  el.hass = neueHass({ rollladen: [[...rollladenStates("buero", "Büro OG"), ...knoepfe]] });
  assert.doesNotMatch(text(el), /aufheben|Pause beenden/);
  el.hass = neueHass({ rollladen: [[...rollladenStates("buero", "Büro OG", { manuell: true, latch: true }), ...knoepfe]] });
  assert.match(text(el), /Pause beenden/);
  assert.match(text(el), /Schlummermodus: Büro OG/);
  assert.doesNotMatch(text(el), /Bedienung gesperrt/);
});

test("Gruppenkarte: Aufhebungen als Hinweiszeilen; mehr als zwei Zeilen werden zur Anzahl", () => {
  const ids = ["buero", "schlummer"];
  const g = (rolle) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ids });
  const hass = neueHass({ rollladen: [[...rollladenStates("buero", "Büro OG", { latch: true }), ...rollladenStates("schlummer", "Kinderzimmer", { latch: true }), z("button.og_latch_aufheben", "unknown", g("latch_aufheben"))]] });
  const el = karte({ gruppe: "og", einklappen: true }, hass, "shuttermind-gruppe-karte");
  const zeile = finde(el, ".hinweis .betroffen");
  assert.match(zeile.textContent, /Schlummermodus: Büro OG, Kinderzimmer/);
  assert.equal(finde(el, '.kachel[data-rolle="latch_aufheben"]'), null, "keine Kachel mehr");
  let hoehe = 70; // drei Zeilen
  Object.defineProperty(zeile, "offsetHeight", { configurable: true, get: () => hoehe });
  el._kuerzeNamen();
  assert.match(zeile.textContent, /Schlummermodus: 2 Rollläden/);
  assert.equal(zeile.getAttribute("title"), "Büro OG, Kinderzimmer");
  hoehe = 40; // wieder breit genug: volle Namen
  el._kuerzeNamen();
  assert.match(zeile.textContent, /Büro OG, Kinderzimmer/);
  klick(el, '.hinweis button[data-rolle="latch_aufheben"]');
  assert.deepEqual(hass.aufrufe.at(-1), ["button", "press", { entity_id: "button.og_latch_aufheben" }]);
});

test("Gruppenkarte: Modus-Kacheln mit Anzahl, ausblendbar; alte Schalter erscheinen nicht", () => {
  const g = (rolle, extra = {}) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"], ...extra });
  const modus = (rolle, name, state, an, gesamt) => z(`switch.og_${rolle}`, state, g(rolle, { shuttermind_modus_name: name, shuttermind_an: an, shuttermind_gesamt: gesamt }));
  const states = [...rollladenStates("buero", "Büro OG"), modus("modus_zeit_zeit", "Zeit", "off", 1, 2), modus("modus_alt", "Alt", "unavailable", 0, 1)];
  const aufrufe = [];
  const hass = neueHass({ rollladen: [states] });
  hass.callService = (...args) => aufrufe.push(args);
  const el = document.createElement("shuttermind-gruppe-karte");
  el.setConfig({ gruppe: "og", einklappen: false });
  document.body.appendChild(el);
  el.hass = hass;
  assert.match(text(el), /Zeit1 von 2 ein/);
  assert.doesNotMatch(text(el), /Alt/);
  finde(el, '[data-aktion="modus"]').click();
  assert.deepEqual(aufrufe[0].slice(0, 2), ["switch", "turn_on"]);
  el.setConfig({ gruppe: "og", einklappen: false, modi_ausblenden: ["modus_zeit_zeit"], liste_anzeigen: false });
  assert.doesNotMatch(text(el), /von 2 ein|Büro OG/);
});

test("Gruppenkarte: „immer sichtbar“ der Rollläden wirkt dort nicht, Modi liegen hinter dem Zahnrad", () => {
  const g = (rolle, extra = {}) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"], ...extra });
  const raum = rollladenStates("buero", "Büro OG");
  raum.find(([id]) => id === "switch.buero_modus_schlummer")[1].attributes.shuttermind_karte_immer = true;
  const modus = z("switch.og_modus_a", "on", g("modus_a", { shuttermind_modus_name: "Schlafen", shuttermind_an: 1, shuttermind_gesamt: 1 }));
  const el = karte({ gruppe: "og", einklappen: true }, neueHass({ rollladen: [[...raum, modus]] }), "shuttermind-gruppe-karte");
  assert.equal(finde(el, '[data-aktion="modus"]'), null);
  klick(el, '[data-aktion="einstellungen"]');
  assert.ok(finde(el, '[data-aktion="modus"]'));
});

test("Gruppenkarte: Hitzeschutz aussetzen nur, solange verfügbar", () => {
  const g = (rolle, extra = {}) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"], ...extra });
  const aufrufe = [];
  const el = document.createElement("shuttermind-gruppe-karte");
  el.setConfig({ gruppe: "og", einklappen: false });
  document.body.appendChild(el);
  const mit = (zustand) => {
    const hass = neueHass({ rollladen: [[...rollladenStates("buero", "Büro OG"), z("switch.og_hitze", zustand, g("hitze_aussetzen", { shuttermind_namen: ["Büro OG"] }))]] });
    hass.callService = (...args) => aufrufe.push(args);
    return hass;
  };
  el.hass = mit("unavailable");
  assert.doesNotMatch(text(el), /Hitzeschutz aussetzen/);
  el.hass = mit("off");
  assert.match(text(el), /Hitzeschutz aussetzen/);
  finde(el, '[data-aktion="hitze"]').click();
  assert.deepEqual(aufrufe.map((a) => [a[0], a[1], a[2].entity_id]), [["switch", "turn_on", "switch.og_hitze"]]);
});

test("Gruppenkarte eingeklappt: Aufhebungen und Liste sichtbar, Automatik erst nach dem Zahnrad", () => {
  const ids = (id) => ({ shuttermind_gruppe: "g1", shuttermind_gruppe_name: "Oben", shuttermind_mitglieder: ["buero"], shuttermind_rolle: id });
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Büro OG", { manuell: true })] });
  hass.states["switch.g1_automatik"] = { entity_id: "switch.g1_automatik", state: "on", attributes: ids("automatik") };
  hass.states["button.g1_pause"] = { entity_id: "button.g1_pause", state: "unknown", attributes: ids("pause_beenden") };
  const el = karte({ gruppe: "g1", einklappen: true }, hass, "shuttermind-gruppe-karte");
  assert.match(text(el), /Pause beenden/);
  assert.match(text(el), /Büro OG/);
  assert.equal(finde(el, '[data-aktion="automatik"]'), null);
  klick(el, '[data-aktion="einstellungen"]');
  assert.ok(finde(el, '[data-aktion="automatik"]'));
});

test("Jahreszeit: Symbol neben dem Namen, Antippen zeigt den Grund", () => {
  const jz = z("sensor.buero_jahreszeit", "Winter", { shuttermind_rollladen: "buero", shuttermind_rolle: "jahreszeit", grund: "Tageslänge 8,3 h" });
  const el = karte({ rollladen: "buero" }, neueHass({ rollladen: [rollladenStates(), [jz]] }));
  const knopf = () => finde(el, ".titel button.jahreszeit");
  assert.equal(knopf().querySelector("ha-icon").getAttribute("icon"), "mdi:snowflake");
  assert.equal(knopf().getAttribute("title"), "Winter-Plan: Tageslänge 8,3 h");
  assert.equal(finde(el, ".jahreszeit-grund"), null);
  knopf().click();
  assert.match(finde(el, ".jahreszeit-grund").textContent, /Winter-Plan: Tageslänge 8,3 h/);
  knopf().click();
  assert.equal(finde(el, ".jahreszeit-grund"), null);
});

test("Jahreszeit: ohne Sensor kein Symbol", () => {
  const el = karte({ rollladen: "buero" }, neueHass());
  assert.equal(finde(el, "button.jahreszeit"), null);
});

test("Jahreszeit in der Gruppenkarte: nur wenn alle Mitglieder gleich sind", () => {
  const jz = (id, wert) => z(`sensor.${id}_jahreszeit`, wert, { shuttermind_rollladen: id, shuttermind_rolle: "jahreszeit", grund: "x" });
  const g = z("switch.og_automatik", "on", { shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: "automatik", shuttermind_mitglieder: ["buero", "bad"] });
  const mit = (zweite) => karte({ gruppe: "og" }, neueHass({ rollladen: [rollladenStates(), rollladenStates("bad", "Bad"), [jz("buero", "sommer"), jz("bad", zweite), g]] }), "shuttermind-gruppe-karte");
  assert.equal(finde(mit("sommer"), "button.jahreszeit ha-icon").getAttribute("icon"), "mdi:white-balance-sunny");
  assert.equal(finde(mit("winter"), "button.jahreszeit"), null);
});

test("Zweimal tippen: erst das zweite Tippen innerhalb von 2 Sekunden schaltet, sonst verfällt es", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const hass = neueHass();
  hass.states["switch.buero_modus_zeit"].attributes.shuttermind_karte_bestaetigen = "aus";
  const el = karte({ rollladen: "buero" }, hass);
  const kachel = () => finde(el, '[data-entity="switch.buero_modus_zeit"]');
  const tippe = () => kachel().click();
  tippe();
  assert.equal(hass.aufrufe.length, 0);
  assert.match(kachel().textContent, /Nochmal tippen: ausschalten/);
  t.mock.timers.tick(2100);
  assert.doesNotMatch(kachel().textContent, /Nochmal tippen/);
  tippe();
  assert.equal(hass.aufrufe.length, 0, "nach Ablauf zählt es wieder als erstes Tippen");
  tippe();
  assert.deepEqual(hass.aufrufe, [["homeassistant", "toggle", { entity_id: "switch.buero_modus_zeit" }]]);
});

test("Zweimal tippen gilt nur für die eingestellte Richtung", () => {
  const hass = neueHass();
  hass.states["switch.buero_modus_schlummer"].attributes.shuttermind_karte_bestaetigen = "aus"; // ist aus: Einschalten sofort
  const el = karte({ rollladen: "buero" }, hass);
  finde(el, '[data-entity="switch.buero_modus_schlummer"]').click();
  assert.equal(hass.aufrufe.length, 1);
});

test("Zweimal tippen in der Gruppenkarte", () => {
  const g = (rolle, extra) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"], ...extra });
  const modus = z("switch.og_modus_schlaf", "on", g("modus_begrenzer_schlaf", { shuttermind_modus_name: "Schlafen", shuttermind_gesamt: 1, shuttermind_an: 1, shuttermind_karte_bestaetigen: "immer" }));
  const hass = neueHass({ rollladen: [rollladenStates(), [modus]] });
  const el = karte({ gruppe: "og" }, hass, "shuttermind-gruppe-karte");
  const kachel = () => finde(el, '[data-entity="switch.og_modus_schlaf"]');
  kachel().click();
  assert.equal(hass.aufrufe.length, 0);
  kachel().click();
  assert.deepEqual(hass.aufrufe, [["switch", "turn_off", { entity_id: "switch.og_modus_schlaf" }]]);
});

test("Zurücksetzen: Dialog (auch alte Karten), zweimal tippen, beides oder sofort", () => {
  for (const [wert, nachErstem, fragenGesamt] of [[undefined, 1, 1], [true, 1, 1], [false, 1, 0], ["nein", 1, 0], ["tippen", 0, 0], ["beides", 0, 1]]) {
    fragen.length = 0;
    frageAntwort = true;
    const hass = neueHass();
    const el = karte({ rollladen: "buero", ...(wert === undefined ? {} : { reset_bestaetigen: wert }) }, hass);
    const tippe = () => finde(el, '[data-aktion="reset"]').click();
    tippe();
    assert.equal(hass.aufrufe.length, nachErstem, `${wert}: nach dem ersten Tippen`);
    if (!nachErstem) {
      assert.match(finde(el, '[data-aktion="reset"]').textContent, /Nochmal tippen/);
      tippe();
    }
    assert.equal(hass.aufrufe.length, 1, `${wert}`);
    assert.equal(fragen.length, fragenGesamt, `${wert}: Dialoge`);
  }
});

test("Zurücksetzen in der Gruppenkarte fragt nach", () => {
  const g = (rolle) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "OG", shuttermind_rolle: rolle, shuttermind_mitglieder: ["buero"] });
  const hass = neueHass({ rollladen: [rollladenStates(), [z("button.og_reset", "unknown", g("reset"))]] });
  fragen.length = 0;
  frageAntwort = false;
  const el = karte({ gruppe: "og" }, hass, "shuttermind-gruppe-karte");
  finde(el, '[data-rolle="reset"]').click();
  assert.equal(fragen.length, 1);
  assert.equal(hass.aufrufe.length, 0);
  frageAntwort = true;
});

test("Modus bestätigen per Dialog oder beides", () => {
  for (const [art, nachErstem] of [["dialog", 1], ["beides", 0]]) {
    fragen.length = 0;
    const hass = neueHass();
    Object.assign(hass.states["switch.buero_modus_zeit"].attributes, { shuttermind_karte_bestaetigen: "aus", shuttermind_karte_bestaetigen_art: art });
    const el = karte({ rollladen: "buero" }, hass);
    const tippe = () => finde(el, '[data-entity="switch.buero_modus_zeit"]').click();
    frageAntwort = false;
    tippe();
    assert.equal(fragen.length, nachErstem, `${art}: Dialoge nach dem ersten Tippen`);
    if (art === "beides") tippe();
    assert.match(fragen.at(-1), /ausschalten\?/);
    assert.equal(hass.aufrufe.length, 0, "abgelehnt: nichts geschaltet");
    frageAntwort = true;
    tippe();
    if (art === "beides") tippe();
    assert.equal(hass.aufrufe.length, 1, art);
  }
});

test("Ohne Fensterkontakt steht keine Fenster-Zeile in der Karte", () => {
  const hass = neueHass();
  hass.states["sensor.buero_fensterzustand"].attributes.hat_kontakt = false;
  assert.doesNotMatch(text(karte({ rollladen: "buero" }, hass)), /Fenster:/);
});

test("Wetterschutz: Hinweis mit Aufheben-Knopf nur solange er wirkt, immer mit Rückfrage", () => {
  assert.doesNotMatch(text(karte({ rollladen: "buero" }, neueHass())), /Wetterschutz –/);
  const hass = neueHass();
  hass.states["sensor.buero_status"].attributes.wetterschutz = "Sturm: 0 % (Sensor nicht verfügbar)";
  hass.states["button.buero_wetterschutz_aufheben"] = z("button.buero_wetterschutz_aufheben", "unknown", { shuttermind_rollladen: "buero", shuttermind_rolle: "wetterschutz_aufheben" })[1];
  const el = karte({ rollladen: "buero" }, hass);
  assert.match(text(el), /Wetterschutz – Sturm: 0 % \(Sensor nicht verfügbar\)/);
  const fragen = [];
  window.confirm = (t) => { fragen.push(t); return fragen.length > 1; };
  klick(el, '[data-aktion="wetter-aufheben"]');
  assert.equal(hass.aufrufe.length, 0);
  klick(el, '[data-aktion="wetter-aufheben"]');
  assert.deepEqual(hass.aufrufe[0], ["button", "press", { entity_id: "button.buero_wetterschutz_aufheben" }]);
  assert.equal(fragen.length, 2);
  assert.doesNotMatch(text(karte({ rollladen: "buero", wetterschutz_anzeigen: false }, hass)), /Wetterschutz –/);
});

test("Hauptschalter aus: Statuszeile als Hinweis hervorgehoben", () => {
  assert.equal(karte({ rollladen: "buero" }, neueHass()).shadowRoot.querySelector(".hinweis.warn")?.textContent?.includes("⏻") ?? false, false);
  const hass = neueHass();
  hass.states["sensor.buero_status"].state = "Hauptschalter aus – fährt nicht automatisch (sonst 0 %: Schlafen)";
  hass.states["sensor.buero_status"].attributes.automatik_gesperrt = "Hauptschalter aus";
  const el = karte({ rollladen: "buero" }, hass);
  const hinweis = [...el.shadowRoot.querySelectorAll(".hinweis.warn")].find((h) => h.textContent.includes("⏻"));
  assert.match(hinweis.textContent, /Hauptschalter aus – fährt nicht automatisch \(sonst 0 %: Schlafen\)/);
});

test("Modus über Manuell hält die Position: Auf/Zu/Regler gesperrt, Stopp frei, Hinweis in der Karte", () => {
  const hass = neueHass();
  hass.states["sensor.buero_status"].attributes.hand_vorrang = "Schlafen geht vor – der Rollladen bleibt auf 0 %";
  const el = karte({ rollladen: "buero", position_regler: "darunter" }, hass);
  const knopf = (a) => el.shadowRoot.querySelector(`[data-aktion="${a}"]`);
  assert.equal(knopf("auf").disabled, true);
  assert.equal(knopf("zu").disabled, true);
  assert.equal(knopf("stopp").disabled, false);
  assert.equal(el.shadowRoot.querySelector("input.regler").disabled, true);
  assert.match(text(el), /🔒 Schlafen geht vor – der Rollladen bleibt auf 0 %\. Von Hand fährt der Rollladen erst wieder/);
  assert.doesNotMatch(text(karte({ rollladen: "buero" }, neueHass())), /geht vor/);
});

test("Abgelehnter Cover-Befehl: Meldung in der Karte statt Hinweis unten am Bildschirm", async () => {
  const hass = neueHass();
  const aufrufe = [];
  hass.callService = (...args) => { aufrufe.push(args); return Promise.reject(new Error("Schlafen geht vor – der Rollladen bleibt auf 0 %")); };
  hass.states["cover.buero"].state = "closed";
  hass.states["cover.buero"].attributes.current_position = 0;
  const el = karte({ rollladen: "buero" }, hass);
  klick(el, '[data-aktion="auf"]');
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(aufrufe[0][4], false); // HA soll selbst keinen Fehler-Hinweis zeigen
  assert.match(text(el), /Schlafen geht vor – der Rollladen bleibt auf 0 %/);
  hass.callService = (...args) => { aufrufe.push(args); return Promise.resolve(); };
  klick(el, '[data-aktion="stopp"]');
  await new Promise((r) => setTimeout(r, 0));
  assert.doesNotMatch(text(el), /geht vor/); // die nächste Bedienung räumt die Meldung weg
});

test("Motorschutz: „Fahrt wartet“ auch ohne Sperre eines Modus", () => {
  const hass = neueHass();
  Object.assign(hass.states["sensor.buero_status"].attributes, { sperre_blockiert: "Motor protection until 21:05", sperre_art: "motorschutz" });
  assert.match(text(karte({ rollladen: "buero" }, hass)), /Fahrt wartet – Motor protection until 21:05/);
});

test("Modus-Kachel lange drücken: zeitweise schalten, ohne dass das Loslassen umschaltet", async () => {
  const hass = neueHass();
  const el = karte({ rollladen: "buero" }, hass);
  const wurzel = el.shadowRoot;
  const kachel = (id) => wurzel.querySelector(`button.kachel[data-entity="${id}"]`);
  const zeiger = (ziel, art) => ziel.dispatchEvent(new window.Event(art, { bubbles: true }));
  const warte = () => new Promise((fertig) => setTimeout(fertig, 600));

  assert.ok(!kachel("switch.buero_automatik").hasAttribute("data-zeitweise")); // nur Modi
  zeiger(kachel("switch.buero_modus_schlummer"), "pointerdown");
  await warte();
  const menue = wurzel.querySelector(".zeitmenue");
  assert.match(menue.textContent, /„Schlummermodus“ zeitweise einschalten/);
  kachel("switch.buero_modus_schlummer").click(); // das Loslassen
  assert.equal(hass.aufrufe.length, 0);
  wurzel.querySelector('[data-aktion="zeit-dauer"][data-wert="2"]').click();
  assert.deepEqual(hass.aufrufe, [["shuttermind", "set_mode_temporarily", { entity_id: "switch.buero_modus_schlummer", enabled: true, duration: { hours: 2 } }]]);
  assert.equal(wurzel.querySelector(".zeitmenue"), null);

  // Rechtsklick, „bis“ mit Uhrzeit; ohne Uhrzeit passiert nichts
  zeiger(kachel("switch.buero_modus_zeit"), "contextmenu");
  wurzel.querySelector('[data-aktion="zeit-bis"]').click();
  assert.equal(hass.aufrufe.length, 1);
  wurzel.querySelector("[data-zeit]").value = "18:00";
  wurzel.querySelector('[data-aktion="zeit-bis"]').click();
  assert.deepEqual(hass.aufrufe[1][2], { entity_id: "switch.buero_modus_zeit", enabled: false, until: "18:00" });

  // kurzes Tippen schaltet wie bisher
  zeiger(kachel("switch.buero_modus_zeit"), "pointerdown");
  zeiger(kachel("switch.buero_modus_zeit"), "pointerup");
  kachel("switch.buero_modus_zeit").click();
  assert.deepEqual(hass.aufrufe[2].slice(0, 2), ["homeassistant", "toggle"]);
  el.remove();
});

test("Zeitweise schalten: eine laufende Frist wird verlängert, Abbrechen schaltet nichts", () => {
  const states = rollladenStates();
  states.find((s) => s[0] === "switch.buero_modus_schlummer")[1].attributes.shuttermind_bis = "2099-01-01T18:00:00+00:00";
  const hass = neueHass({ rollladen: [states] });
  const el = karte({ rollladen: "buero" }, hass);
  const oeffne = () => el.shadowRoot.querySelector('button.kachel[data-entity="switch.buero_modus_schlummer"]')
    .dispatchEvent(new window.Event("contextmenu", { bubbles: true }));
  oeffne();
  el.shadowRoot.querySelector('[data-aktion="zeit-abbrechen"]').click();
  assert.equal(hass.aufrufe.length, 0);
  oeffne();
  el.shadowRoot.querySelector('[data-aktion="zeit-dauer"][data-wert="1"]').click();
  assert.equal(hass.aufrufe[0][2].enabled, false); // steht auf „aus“ mit Frist: aus verlängern
  el.remove();
});

test("Markise: die Karte spricht von ein- und ausfahren und zeigt das Markisen-Symbol", () => {
  const hass = neueHass({ rollladen: [rollladenStates("buero", "Rollladen Süd", { position: 40, coverZustand: "open" })] });
  const status = hass.states["sensor.buero_status"];
  hass.states["sensor.buero_status"] = { ...status, attributes: { ...status.attributes, shuttermind_behang: "markise", shuttermind_anzeigename: "Rollladen Süd" } };
  const el = karte({ rollladen: "buero" }, hass);
  const t = text(el);
  assert.match(t, /Ausgefahren · 40 %/);
  assert.match(t, /Einfahren seit 27\.11\./);
  assert.doesNotMatch(t, /Zufahren/);
  assert.equal(finde(el, '[data-aktion="auf"]').title, "Ausfahren");
  assert.equal(finde(el, '[data-aktion="zu"]').title, "Einfahren");
  assert.equal(finde(el, ".kopf .symbol").title, "40 % ausgefahren");
});

test("Markise: Gruppen- und Admin-Karte sprechen von ein- und ausfahren", () => {
  const rollos = [rollladenStates("a", "Süd", { position: 0, coverZustand: "closed" }), rollladenStates("b", "West", { position: 100, coverZustand: "open" })];
  const g = (rolle) => ({ shuttermind_gruppe: "g", shuttermind_gruppe_name: "Terrasse", shuttermind_rolle: rolle, shuttermind_mitglieder: ["a", "b"] });
  const hass = neueHass({ rollladen: [...rollos, [z("switch.g_automatik", "on", g("automatik")), z("button.g_auf", "unknown", g("auf")), z("button.g_zu", "unknown", g("zu"))]] });
  for (const id of ["a", "b"]) {
    const z = hass.states[`sensor.${id}_status`];
    hass.states[`sensor.${id}_status`] = { ...z, attributes: { ...z.attributes, shuttermind_behang: "markise" } };
  }
  const gruppe = karte({ gruppe: "g" }, hass, "shuttermind-gruppe-karte");
  assert.equal(finde(gruppe, '[data-rolle="auf"]').title, "Alle ausfahren");
  assert.equal(finde(gruppe, '[data-rolle="zu"]').title, "Alle einfahren");
  assert.match(text(gruppe), /2 Markisen/);
  assert.doesNotMatch(text(gruppe), /Rollläden/);
  const admin = karte({}, hass, "shuttermind-admin-karte");
  assert.match(text(admin), /Markise/);
  assert.doesNotMatch(text(admin), /Rolll(a|ä)den/);
});

test("Gemischt: die Admin-Karte nennt Rollläden und Markisen, Zeilen bleiben bei ihrem Typ", () => {
  const rollos = [rollladenStates("a", "Süd"), rollladenStates("b", "West")];
  const hass = neueHass({ rollladen: rollos });
  const z2 = hass.states["sensor.a_status"];
  hass.states["sensor.a_status"] = { ...z2, attributes: { ...z2.attributes, shuttermind_behang: "markise" } };
  const admin = karte({}, hass, "shuttermind-admin-karte");
  assert.match(text(admin), /Rollladen \/ Markise/);
  assert.match(text(admin), /aller Rollläden und Markisen/);
  const fragen = [];
  window.confirm = (t) => { fragen.push(t); return false; };
  klick(admin, '[data-aktion="reset-alle"]');
  klick(admin, '[data-aktion="reset-alle"]');
  for (const f of fragen) assert.match(f, /Rollläden und Markisen/);
});

test("Jalousie: Lamellen in der Karte, mit eigenem Regler und Wort", () => {
  const states = rollladenStates("buero", "Büro");
  states.find(([id]) => id.startsWith("cover."))[1].attributes.current_tilt_position = 40;
  states.find(([, z]) => z.attributes.shuttermind_rolle === "status" || "shuttermind_anzeigename" in z.attributes)[1].attributes.shuttermind_behang = "jalousie";
  const hass = neueHass({ rollladen: [states] });
  const el = karte({ rollladen: "buero" }, hass);
  assert.match(el.shadowRoot.textContent, /Lamellen 40 %/);
  const regler = el.shadowRoot.querySelector('[data-regler="lamellen"]');
  assert.ok(regler);
});

// --- Englische Oberfläche -----------------------------------------------------------------------------------

const kartenCode = fs.readFileSync(quelle, "utf8");
const [codeOhneWoerter, rest] = kartenCode.split("export const EN = {");
const codeDanach = codeOhneWoerter + rest.slice(rest.indexOf("\n};"));

test("Sprache: jeder Text in t(…) und jede Beschriftungsliste hat eine englische Fassung", () => {
  const { EN } = modul;
  const texte = [...codeDanach.matchAll(/\bt\("((?:[^"\\]|\\.)*)"/g)].map((m) => JSON.parse(`"${m[1]}"`));
  for (const m of codeDanach.matchAll(/\bt\([^()"]*(?:\([^()]*\))?[^()"]*\? "([^"]*)" : "([^"]*)"/g)) texte.push(m[1], m[2]);
  for (const liste of [modul.REGLER_OPTIONEN.map((o) => o.label), ...[modul.EINZEL_BEREICHE, modul.ADMIN_BEREICHE, modul.GRUPPE_BEREICHE].map((l) => l.map(([, titel]) => titel))]) texte.push(...liste);
  assert.ok(texte.length > 150, `nur ${texte.length} Texte gefunden`);
  assert.deepEqual([...new Set(texte.filter((s) => !(s in EN)))], []);
});

test("Sprache: keine verwaisten Einträge, Platzhalter stimmen überein", () => {
  const ausHomeAssistant = ["Winter"]; // Zustand des Jahreszeit-Sensors, steht so nicht im Quelltext der Karten
  for (const [de, en] of Object.entries(modul.EN)) {
    assert.ok(ausHomeAssistant.includes(de) || codeDanach.includes(JSON.stringify(de).slice(1, -1)), `verwaist: ${de}`);
    assert.deepEqual((en.match(/\{\w+\}/g) || []).sort(), (de.match(/\{\w+\}/g) || []).sort(), de);
  }
});

test("Sprache: Deutsch für „de…“ und ohne Angabe, sonst Englisch", () => {
  const { spracheVon } = modul;
  assert.equal(spracheVon({ language: "de" }), "de");
  assert.equal(spracheVon({ language: "de-CH" }), "de");
  assert.equal(spracheVon(undefined), "de");
  assert.equal(spracheVon({ language: "en" }), "en");
  assert.equal(spracheVon({ language: "fr" }), "en");
  assert.equal(spracheVon({ locale: { language: "en-GB" }, language: "de" }), "en", "Einstellung des Benutzers gilt");
});

const DEUTSCH = /[äöüÄÖÜß]|\b(der|die|das|und|nicht|Rollladen|Ein|Aus|Uhr|bis|seit|Fahrt|Gruppe|Modus|Modi|Schlummer\w*|Automatik|Probebetrieb|Wetterschutz|Aufheben|Sperre|Pause beenden|Alle)\b/;

/** Alles, was man lesen kann: Text und Hinweise (title, aria-label, Rückfragen). */
const lesbar = (el) => {
  const teile = [];
  const lauf = (knoten) => {
    if (knoten.nodeName === "STYLE") return;
    if (knoten.nodeType === 3) teile.push(knoten.textContent.trim());
    for (const a of ["title", "aria-label", "data-dialog"]) if (knoten.getAttribute?.(a)) teile.push(knoten.getAttribute(a));
    for (const k of knoten.childNodes) lauf(k);
  };
  lauf(el.shadowRoot);
  return teile.filter(Boolean);
};
const keinDeutsch = (texte) => assert.deepEqual(texte.filter((s) => DEUTSCH.test(s)), []);

// Was aus Home Assistant kommt (Zustände, Namen), ist hier englisch: geprüft werden nur die Texte der Karten
function englischeStates(optionen) {
  const eintraege = rollladenStates("office", "Office", optionen);
  const werte = { status: "0 %: closed", fensterzustand: "closed", test_modus: "Time" };
  for (const [, s] of eintraege) {
    const a = s.attributes;
    if (werte[a.shuttermind_rolle]) s.state = werte[a.shuttermind_rolle];
    if (a.shuttermind_rolle === "naechste_aenderung") a.was = "Close (time)";
    if (a.shuttermind_rolle === "manuell_bis") a.ende_grund = "sunrise";
    if (a.shuttermind_rolle === "test_modus") a.options = ["Time"];
    if (a.shuttermind_modus) a.friendly_name = `Office ${a.shuttermind_modus === "zeit" ? "Time" : "Slumber"}`;
  }
  return eintraege;
}
const englisch = (optionen = {}) => {
  const hass = neueHass({ rollladen: [englischeStates(optionen)] });
  hass.language = "en";
  return hass;
};
const alles = { manuell: true, latch: true, test: true, testLaeuft: true, gesperrt: true };

test("Sprache: Rollladen-Karte vollständig englisch, auch Rückfrage und Kacheln", () => {
  const el = karte({ rollladen: "office", test_anzeigen: true, position_regler: "umschalten" }, englisch(alles));
  keinDeutsch(lesbar(el));
  assert.match(text(el), /Roller shutter stays closed/);
  assert.match(text(el), /Slumber mode/);
  const gefragt = []; // frühere Tests ersetzen window.confirm, darum hier eine eigene Rückfrage
  window.confirm = (t) => { gefragt.push(t); return false; };
  klick(el, '[data-aktion="reset"]');
  assert.equal(gefragt.length, 1);
  keinDeutsch(gefragt);
  el.remove();
});

test("Sprache: Verwaltungs- und Gruppenkarte englisch", () => {
  const admin = karte({ liste_test: true }, englisch(alles), "shuttermind-admin-karte");
  keinDeutsch(lesbar(admin));
  assert.match(text(admin), /Master switch/);
  admin.remove();

  const hass = englisch(alles);
  const g = (rolle, extra = {}) => ({ shuttermind_gruppe: "og", shuttermind_gruppe_name: "Upstairs", shuttermind_rolle: rolle, shuttermind_mitglieder: ["office"], ...extra });
  for (const rolle of ["auf", "zu", "stopp", "reset", "pause_beenden", "sperre_aufheben", "latch_aufheben", "wetterschutz_aufheben"]) hass.states[`button.og_${rolle}`] = z("", "unknown", g(rolle))[1];
  hass.states["switch.og_automatik"] = z("", "on", g("automatik"))[1];
  hass.states["switch.og_time"] = z("switch.og_time", "off", g("modus_time", { shuttermind_modus_name: "Time", shuttermind_an: 1, shuttermind_gesamt: 2 }))[1];
  const gruppe = karte({ gruppe: "og", liste_zuklappen_ab: 1 }, hass, "shuttermind-gruppe-karte");
  keinDeutsch(lesbar(gruppe));
  assert.match(text(gruppe), /1 roller shutters/);
  gruppe.remove();
});

test("Sprache: Editor-Beschriftungen englisch; Wechsel zurück auf Deutsch zeichnet neu", () => {
  const hass = englisch();
  for (const typ of ["shuttermind-card-editor", "shuttermind-admin-card-editor", "shuttermind-group-card-editor"]) {
    const el = document.createElement(typ);
    el.setConfig({ rollladen: "office" });
    el.hass = hass;
    const form = el.shadowRoot.querySelector("ha-form");
    const felder = form.schema.flatMap((f) => (f.schema ? [f, ...f.schema] : [f]));
    const texte = felder.flatMap((f) => [f.title || (f.name ? form.computeLabel(f) : ""), ...(f.selector?.select?.options || []).map((o) => (f.name === "reset_bestaetigen" || f.name === "position_regler" ? o.label : ""))]);
    keinDeutsch(texte.filter(Boolean));
  }
  const karteEl = karte({ rollladen: "office" }, englisch());
  assert.match(text(karteEl), /Next change/);
  karteEl.hass = { ...englisch(), language: "de" };
  assert.match(text(karteEl), /Nächste Änderung/);
  karteEl.remove();
});

test("Englische Attribute werden beim Einlesen auf die internen Namen zurückgeführt (shuttermind-karte)", () => {
  const beispiel = JSON.parse(fs.readFileSync(path.join(hier, "bezeichner_beispiel.json"), "utf8"));
  const el = document.createElement("shuttermind-karte");
  const states = { "sensor.a": { entity_id: "sensor.a", state: "x", attributes: beispiel.extern }, "sensor.fremd": { state: "1", attributes: { current: 1, mode: "heat" } } };
  try { el.setConfig?.({ rollladen: "buero" }); el.hass = { states, async callWS() { return {}; } }; } catch (e) { /* Zeichnen ist hier nicht Gegenstand */ }
  assert.deepEqual({ ...el._hass.states["sensor.a"].attributes }, beispiel.intern);
  assert.equal(el._hass.states["sensor.fremd"], states["sensor.fremd"], "fremde Zustände bleiben unberührt");
  assert.deepEqual(Object.keys(el._hass.states), Object.keys(states));
});

test("Leistung: fremde Entitäten werden je Meldung nur einmal angesehen, nicht je Karte und Rollladen", () => {
  let gelesen = 0;
  const fremd = { entity_id: "sensor.fremd", state: "1" };
  Object.defineProperty(fremd, "attributes", { enumerable: true, get: () => { gelesen += 1; return { friendly_name: "Fremd" }; } });
  const states = Object.fromEntries([...rollladenStates("buero", "Büro"), ...rollladenStates("bad", "Bad"), ...rollladenStates("kueche", "Küche")]);
  states["sensor.fremd"] = fremd;
  const karten = [["shuttermind-karte", { rollladen: "buero" }], ["shuttermind-karte", { rollladen: "bad" }], ["shuttermind-admin-karte", {}]].map(([tag, config]) => {
    const karte = document.createElement(tag);
    karte.setConfig(config);
    document.body.append(karte);
    return karte;
  });
  const hass = { states, user: { id: "u", is_admin: true }, language: "de", callService: async () => {} };
  for (const karte of karten) karte.hass = hass;
  assert.ok(gelesen <= 1, `fremde Entität ${gelesen}-mal gelesen`);
  for (const karte of karten) karte.remove();
});

test("Leistung: mit der Registry werden fremde Entitäten gar nicht angesehen", () => {
  let gelesen = 0;
  const fremd = { entity_id: "sensor.fremd", state: "1" };
  Object.defineProperty(fremd, "attributes", { enumerable: true, get: () => { gelesen += 1; return {}; } });
  const eigene = Object.fromEntries(rollladenStates("buero", "Büro"));
  const entities = Object.fromEntries([...Object.keys(eigene).map((id) => [id, { entity_id: id, platform: "shuttermind" }]), ["sensor.fremd", { entity_id: "sensor.fremd", platform: "mqtt" }]]);
  const karte = document.createElement("shuttermind-karte");
  karte.setConfig({ rollladen: "buero" });
  document.body.append(karte);
  karte.hass = { states: { ...eigene, "sensor.fremd": fremd }, entities, user: { id: "u", is_admin: true }, language: "de", callService: async () => {} };
  assert.equal(gelesen, 0);
  assert.match(karte.shadowRoot.querySelector("ha-card").textContent, /Büro/);
  karte.remove();
});

test("Antippen kennzeichnet die Taste sofort; örtliche Aktionen nicht", () => {
  const karte = document.createElement("shuttermind-karte");
  karte.setConfig({ rollladen: "buero" });
  document.body.append(karte);
  const rufe = [];
  karte.hass = { states: Object.fromEntries(rollladenStates("buero", "Büro", { position: 50 })), user: { id: "u", is_admin: true }, language: "de", callService: (...a) => { rufe.push(a); return new Promise(() => {}); } };
  const taste = karte.shadowRoot.querySelector('[data-aktion="zu"]');
  taste.click();
  assert.equal(rufe.length, 1);
  assert.ok(taste.classList.contains("wartet"));
  assert.equal(taste.getAttribute("aria-busy"), "true");
  let gekennzeichnet = 0;
  const original = karte._rueckmeldung.bind(karte);
  karte._rueckmeldung = () => { gekennzeichnet += 1; original(); };
  karte.shadowRoot.querySelector('[data-aktion="einstellungen"]').click();
  assert.equal(gekennzeichnet, 0);
  karte.remove();
});

test("Antippen mit „zweimal tippen“: nach dem zweiten Tipp ist die sichtbare Taste gekennzeichnet", () => {
  const karte = document.createElement("shuttermind-karte");
  karte.setConfig({ rollladen: "buero", reset_bestaetigen: "tippen", einklappen: false });
  document.body.append(karte);
  const rufe = [];
  karte.hass = { states: Object.fromEntries(rollladenStates("buero", "Büro")), user: { id: "u", is_admin: true }, language: "de", callService: (...a) => { rufe.push(a); return new Promise(() => {}); } };
  const taste = () => karte.shadowRoot.querySelector('[data-aktion="reset"]');
  taste().click();
  assert.equal(rufe.length, 0);
  taste().click();
  assert.equal(rufe.length, 1);
  assert.ok(taste().classList.contains("wartet"));
  karte.remove();
});

test("Zwischenspeicher: neue Zustände und eine neue Registry wirken sofort", () => {
  const eigene = Object.fromEntries(rollladenStates("buero", "Büro", { position: 50 }));
  const registry = (ids) => Object.fromEntries(ids.map((id) => [id, { entity_id: id, platform: "shuttermind" }]));
  const karte = document.createElement("shuttermind-karte");
  karte.setConfig({ rollladen: "buero" });
  document.body.append(karte);
  const hass = (states, entities) => ({ states, entities, user: { id: "u", is_admin: true }, language: "de", callService: async () => {} });
  const text = () => karte.shadowRoot.querySelector("ha-card").textContent;
  const ohneCover = Object.keys(eigene).filter((id) => id !== "cover.buero");
  const nur = registry(ohneCover);
  karte.hass = hass(eigene, nur);
  assert.doesNotMatch(text(), /50 %/);
  karte.hass = hass(eigene, registry(Object.keys(eigene))); // gleiche Zustände, neue Registry
  assert.match(text(), /50 %/);
  const neu = { ...eigene, "cover.buero": { ...eigene["cover.buero"], attributes: { ...eigene["cover.buero"].attributes, current_position: 20 } } };
  karte.hass = hass(neu, registry(Object.keys(eigene)));
  assert.match(text(), /20 %/);
  karte.hass = hass({ ...neu }, { "sensor.x": { entity_id: "sensor.x" } }); // Registry nennt nichts: alles durchsehen
  assert.match(text(), /20 %/);
  karte.remove();
});
