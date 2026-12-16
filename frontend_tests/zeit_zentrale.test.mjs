// Tests: Zeit-Modus-Formular und Zentrale-Einstellungen im Panel (jsdom).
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
for (const k of ["window", "document", "HTMLElement", "customElements", "Event"]) globalThis[k] = dom.window[k];
globalThis.window.confirm = () => true;

const quelle = path.join(hier, "..", "custom_components", "shuttermind", "frontend", "panel.js");
const tmp = path.join(os.tmpdir(), `shuttermind-panel-zeit-${process.pid}.mjs`);
fs.copyFileSync(quelle, tmp);
const modul = await import(pathToFileURL(tmp).href);
fs.unlinkSync(tmp);

const INFO = {
  ansicht: { beta: true, experte: true, experimentell_gewaehlt: false, experimentell: false }, // Tests sehen alle Felder; einfacher Modus eigene Tests
  modus_typen: ["manuell", "zeit", "sonderzeitraum", "schlummer"],
  sonnenereignisse: [
    { schluessel: "blueHourDuskStart", name: "Blaue Stunde Beginn (Abend)", winkel: -4, zeit: "16:26" },
    { schluessel: "goldenHourDawnEnd", name: "Goldene Stunde Ende (Morgen)", winkel: 6, zeit: "08:48" },
  ],
  bundeslaender: [
    { code: "NW", name: "Nordrhein-Westfalen" },
    { code: "BY", name: "Bayern" },
  ],
  land_vorgabe: "DE",
  termine: [
    { schluessel: "advent1", name: "1. Advent" },
    { schluessel: "dreikoenige", name: "Heilige Drei Könige" },
    { schluessel: "silvester", name: "Silvester" },
  ],
  feiertage: ["Neujahr", "Karfreitag", "Erster Weihnachtstag"],
  notify_dienste: ["mobile_app_handy", "pushover"],
  benachrichtigung_anlaesse: [
    { schluessel: "fahrt", name: "Fahrt fehlgeschlagen" }, { schluessel: "alarm", name: "Alarm beginnt oder endet" },
    { schluessel: "motorschutz", name: "Motorschutz hält eine Fahrt zurück" },
  ],
  benachrichtigung_standard: ["fahrt", "alarm"],
};

function neuesPanel({ liste = [], zentrale = {} } = {}) {
  const aufrufe = [];
  let aktuelleListe = liste;
  const hass = {
    states: { "cover.buero": { state: "open" }, "sensor.aussen": { state: "5" } },
    async callWS(msg) {
      aufrufe.push(msg);
      switch (msg.type) {
        case "shuttermind/info": return INFO;
        case "shuttermind/liste": return { rollladen: aktuelleListe };
        case "shuttermind/speichern":
          aktuelleListe = [...aktuelleListe, { id: "neu", daten: msg.daten }];
          return { ok: true, id: "neu" };
        case "shuttermind/zentrale": return { einstellungen: zentrale };
        case "shuttermind/zentrale_speichern": return { ok: true };
        case "shuttermind/benachrichtigung_test": return { ok: false, fehler: ["notify.pushover: kaputt"] };
        default: throw new Error("unbekannt " + msg.type);
      }
    },
  };
  const panel = document.createElement("shuttermind-panel");
  document.body.appendChild(panel);
  panel.hass = hass;
  return { panel, aufrufe };
}

const warte = () => new Promise((r) => setTimeout(r, 10));
const root = (p) => p.shadowRoot;
const finde = (p, sel) => root(p).querySelector(sel);
async function klick(p, sel) {
  const el = finde(p, sel);
  assert.ok(el, `Element fehlt: ${sel}`);
  el.click();
  await warte();
}
async function eingabe(p, pfad, wert) {
  const el = finde(p, `[data-pfad="${pfad}"]`);
  assert.ok(el, `Feld fehlt: ${pfad}`);
  if (el.type === "checkbox") el.checked = wert;
  else el.value = String(wert);
  el.dispatchEvent(new window.Event("change", { bubbles: true }));
  await warte();
}

test("tiefMischen ergänzt fehlende Felder und behält gespeicherte Werte", () => {
  const voll = modul.leereZeitEinstellungen();
  const teil = { jahreszeit_modus: "winter", plaene: { winter: { zufahren: { position: 30 } } } };
  const m = modul.tiefMischen(voll, teil);
  assert.equal(m.jahreszeit_modus, "winter");
  assert.equal(m.plaene.winter.zufahren.position, 30);
  assert.equal(m.plaene.winter.zufahren.zeitpunkt.wert, "blueHourDuskEnd");
  assert.equal(m.plaene.sommer.aktiv, false);
  assert.equal(voll.plaene.winter.zufahren.position, null, "Vorgabe darf nicht verändert werden");
});

test("Zeit-Modus per Formular einstellen und speichern", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);

  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');

  // Winter-Plan: Zufahren um 20:00 (Uhrzeit) mit 10 Minuten Zufall, Position 0, alternative 50
  const z = "modi.0.einstellungen.plaene.winter";
  await eingabe(panel, "modi.0.einstellungen.jahreszeit_modus", "winter");
  await eingabe(panel, `${z}.zufahren.zeitpunkt.art`, "uhrzeit");
  assert.equal(finde(panel, `[data-pfad="${z}.zufahren.zeitpunkt.wert"]`).value, "20:00", "Standardwert für Uhrzeit");
  await eingabe(panel, `${z}.zufahren.zeitpunkt.versatz_min`, 15);
  await eingabe(panel, `${z}.zufahren.zeitpunkt.zufall_min`, 10);
  await eingabe(panel, `${z}.zufahren.zeitpunkt.fruehestens`, "");
  await eingabe(panel, `${z}.zufahren.zeitpunkt.spaetestens`, "23:30");
  assert.equal(finde(panel, `[data-pfad="${z}.zufahren.position"]`).value, "", "neu: Position noch leer");
  await eingabe(panel, `${z}.zufahren.position`, 0);
  await eingabe(panel, `${z}.zufahren.alternative_position`, 50);

  // Bedingung für die alternative Position: Balkon-Melder 10 Minuten ruhig
  const g = "modi.0.einstellungen.alternative_bedingung";
  await klick(panel, `[data-aktion="kond-neu"][data-gruppe="${g}"]`);
  await eingabe(panel, `${g}.konditionen.0.entity_id`, "binary_sensor.balkon");
  await eingabe(panel, `${g}.konditionen.0.erwartet`, "off");
  await eingabe(panel, `${g}.konditionen.0.mindestdauer_min`, 10);

  // Aktiv auffahren um 07:00 auf 80 %, an freien Tagen später um 09:30
  await eingabe(panel, `${z}.auffahren.aktiv`, true);
  await eingabe(panel, `${z}.auffahren.zeitpunkt.art`, "uhrzeit");
  await eingabe(panel, `${z}.auffahren.zeitpunkt.wert`, "07:00");
  await eingabe(panel, `${z}.auffahren.position`, 80);
  await eingabe(panel, `${z}.auffahren.frei.art`, "spaeter");
  await eingabe(panel, `${z}.auffahren.frei.zeitpunkt.art`, "uhrzeit");
  await eingabe(panel, `${z}.auffahren.frei.zeitpunkt.wert`, "09:30");

  await klick(panel, '[data-aktion="speichern"]');
  const speichern = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.ok(speichern);
  const e = speichern.daten.modi[0].einstellungen;
  assert.equal(e.jahreszeit_modus, "winter");
  assert.equal(e.jahreszeit_entitaet, null);
  const w = e.plaene.winter;
  assert.deepEqual(w.zufahren.zeitpunkt, { art: "uhrzeit", wert: "20:00", versatz_min: 15, fruehestens: null, spaetestens: "23:30", zufall_min: 10 });
  assert.equal(w.zufahren.position, 0);
  assert.equal(w.zufahren.alternative_position, 50);
  assert.equal(w.auffahren.aktiv, true);
  assert.equal(w.auffahren.position, 80);
  assert.equal(w.auffahren.frei.art, "spaeter");
  assert.equal(w.auffahren.frei.zeitpunkt.wert, "09:30");
  assert.equal(e.plaene.sommer.aktiv, false);
  const bed = e.alternative_bedingung;
  assert.equal(bed.verknuepfung, "und");
  assert.equal(bed.konditionen.length, 1);
  assert.equal(bed.konditionen[0].entity_id, "binary_sensor.balkon");
  assert.equal(bed.konditionen[0].erwartet, "off");
  assert.equal(bed.konditionen[0].mindestdauer_min, 10);
  assert.equal(bed.konditionen[0].bei_ausfall, "nicht_erfuellt");

  fs.writeFileSync(path.join(hier, "payload_zeit.json"), JSON.stringify(speichern.daten, null, 2));
});

test("Sonnenereignis-Auswahl zeigt die heutige Uhrzeit", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  const wahl = finde(panel, '[data-pfad="modi.0.einstellungen.plaene.winter.zufahren.zeitpunkt.wert"]');
  const text = [...wahl.options].map((o) => o.textContent).join(" | ");
  assert.match(text, /Blaue Stunde Beginn \(Abend\) – heute 16:26/);
  assert.match(text, /Goldene Stunde Ende \(Morgen\) – heute 08:48/);
});

test("Zentrale-Einstellungen: öffnen, ändern, speichern", async () => {
  const { panel, aufrufe } = neuesPanel({ zentrale: { bundesland: "NW" } });
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  assert.equal(finde(panel, '[data-pfad="bundesland"]').value, "NW");
  assert.equal(finde(panel, '[data-pfad="land"]').value, "DE");
  await eingabe(panel, "bundesland", "NW");
  await eingabe(panel, "aussentemperatur_entity", "sensor.aussen");
  await eingabe(panel, "jahreszeit.sommer_ab_h", 14);
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const call = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern");
  assert.ok(call);
  assert.equal(call.einstellungen.bundesland, "NW");
  assert.equal(call.einstellungen.aussentemperatur_entity, "sensor.aussen");
  assert.equal(call.einstellungen.jahreszeit.sommer_ab_h, 14);
  assert.equal(call.einstellungen.jahreszeit.winter_bis_h, 9.5);
  assert.match(root(panel).textContent, /Einstellungen gespeichert/);
});

test("Zentrale: leeres Bundesland und leerer Sensor werden als null gesendet", async () => {
  const { panel, aufrufe } = neuesPanel({ zentrale: { bundesland: "NW", aussentemperatur_entity: "sensor.aussen" } });
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  await eingabe(panel, "bundesland", "");
  await eingabe(panel, "aussentemperatur_entity", "");
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const call = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern");
  assert.equal(call.einstellungen.bundesland, null);
  assert.equal(call.einstellungen.aussentemperatur_entity, null);
});

test("Bedingungsbaustein: Zahl mit Hysterese, Text-Liste, UND/ODER, Entfernen", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Test");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');

  const g = "modi.0.einstellungen.alternative_bedingung";
  await klick(panel, `[data-aktion="kond-neu"][data-gruppe="${g}"]`);
  await eingabe(panel, `${g}.konditionen.0.entity_id`, "sensor.prognose");
  await eingabe(panel, `${g}.konditionen.0.art`, "zahl");
  await eingabe(panel, `${g}.konditionen.0.schwelle`, 25);
  await eingabe(panel, `${g}.konditionen.0.freigabe`, 22);

  await klick(panel, `[data-aktion="kond-neu"][data-gruppe="${g}"]`);
  await eingabe(panel, `${g}.konditionen.1.entity_id`, "weather.zuhause");
  await eingabe(panel, `${g}.konditionen.1.art`, "text");
  await eingabe(panel, `${g}.konditionen.1.zustaende`, "sunny, partlycloudy");
  await eingabe(panel, `${g}.verknuepfung`, "oder");

  await eingabe(panel, "modi.0.einstellungen.plaene.winter.zufahren.alternative_position", 50);
  await klick(panel, '[data-aktion="speichern"]');
  const b = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen.alternative_bedingung;
  assert.equal(b.verknuepfung, "oder");
  assert.deepEqual([b.konditionen[0].art, b.konditionen[0].schwelle, b.konditionen[0].freigabe], ["zahl", 25, 22]);
  assert.deepEqual(b.konditionen[1].zustaende, ["sunny", "partlycloudy"]);
  assert.equal(b.konditionen[1].schwelle, null);
});

test("Bedingung entfernen: letzte Bedingung löscht die ganze Gruppe", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Test");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  const g = "modi.0.einstellungen.alternative_bedingung";
  await klick(panel, `[data-aktion="kond-neu"][data-gruppe="${g}"]`);
  await klick(panel, `[data-aktion="kond-weg"][data-gruppe="${g}"][data-i="0"]`);
  await klick(panel, '[data-aktion="speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen;
  assert.equal(e.alternative_bedingung, null);
});

test("Sonderzeitraum Weihnachten per Formular", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="sonderzeitraum"]');

  const b = "modi.0.einstellungen";
  // Voreinstellung ist Weihnachten: 1. Advent bis Heilige Drei Könige, 16:00-00:00, 100 %
  assert.equal(finde(panel, `[data-pfad="${b}.start.wert"]`).value, "advent1");
  assert.equal(finde(panel, `[data-pfad="${b}.ende.wert"]`).value, "dreikoenige");

  // Ende auf Datum umstellen, dann wieder auf Feiertag
  await eingabe(panel, `${b}.ende.art`, "datum");
  assert.equal(finde(panel, `[data-pfad="${b}.ende.wert"]`).value, "12-24", "Standardwert für Datum");
  await eingabe(panel, `${b}.ende.art`, "feiertag");
  assert.equal(finde(panel, `[data-pfad="${b}.ende.wert"]`).value, "Neujahr", "erster Feiertag der Liste");
  await eingabe(panel, `${b}.ende.wert`, "Karfreitag");
  await eingabe(panel, `${b}.ende.versatz_tage`, -1);

  assert.equal(finde(panel, `[data-pfad="${b}.von.wert"]`).value, "", "neu: Uhrzeit noch leer");
  assert.equal(finde(panel, `[data-pfad="${b}.position"]`).value, "");
  // Zeitfenster: von auf Sonnenereignis wechseln und wieder zurück auf Uhrzeit
  await eingabe(panel, `${b}.von.art`, "sonne");
  assert.equal(finde(panel, `[data-pfad="${b}.von.wert"]`).value, "blueHourDuskStart");
  await eingabe(panel, `${b}.von.art`, "uhrzeit");
  await eingabe(panel, `${b}.von.wert`, "17:00");
  await eingabe(panel, `${b}.bis.wert`, "00:00");
  await eingabe(panel, `${b}.jaehrlich`, false);
  await eingabe(panel, `${b}.position`, 100);

  await klick(panel, '[data-aktion="speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen;
  assert.deepEqual(e.start, { art: "termin", wert: "advent1", versatz_tage: 0 });
  assert.deepEqual(e.ende, { art: "feiertag", wert: "Karfreitag", versatz_tage: -1 });
  assert.equal(e.jaehrlich, false);
  assert.equal(e.von.wert, "17:00");
  assert.equal(e.bis.wert, "00:00");
  assert.equal(e.position, 100);

  // Für den Python-Test: Weihnachten wie voreingestellt (jährlich, 16:00 bis 00:00)
  const weihnachten = JSON.parse(JSON.stringify(aufrufe.find((a) => a.type === "shuttermind/speichern").daten));
  Object.assign(weihnachten.modi[0].einstellungen, {
    ende: { art: "termin", wert: "dreikoenige", versatz_tage: 0 }, jaehrlich: true,
    von: { art: "uhrzeit", wert: "16:00", versatz_min: 0, fruehestens: null, spaetestens: null, zufall_min: 0 },
  });
  fs.writeFileSync(path.join(hier, "payload_sonderzeitraum.json"), JSON.stringify(weihnachten, null, 2));
});

test("Zentrale: Fahrbefehl-Einstellungen mit Vorgaben und Änderung", async () => {
  const { panel, aufrufe } = neuesPanel({ zentrale: {} });
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  assert.equal(finde(panel, '[data-pfad="mindestabstand_global_s"]').value, "1");
  assert.equal(finde(panel, '[data-pfad="verifikation_s"]').value, "90");
  assert.equal(finde(panel, '[data-pfad="verifikation_versuche"]').value, "2");
  await eingabe(panel, "mindestabstand_global_s", 2.5);
  await eingabe(panel, "verifikation_s", 0);
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const call = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern");
  assert.equal(call.einstellungen.mindestabstand_global_s, 2.5);
  assert.equal(call.einstellungen.verifikation_s, 0);
  assert.equal(call.einstellungen.verifikation_versuche, 2);
});

test("Sperr-Entität: leer wird null, sonst die Entität", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Test");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="speichern"]');
  assert.equal(aufrufe.find((a) => a.type === "shuttermind/speichern").daten.sperr_entity, null);

  await klick(panel, '[data-aktion="bearbeiten"][data-id="neu"]');
  await eingabe(panel, "sperr_entity", "input_boolean.putzen");
  await klick(panel, '[data-aktion="speichern"]');
  const aufrufeSpeichern = aufrufe.filter((a) => a.type === "shuttermind/speichern");
  assert.equal(aufrufeSpeichern.at(-1).daten.sperr_entity, "input_boolean.putzen");
});

test("Eigenes Fenster-Verhalten je Plan: anlegen, ändern, speichern, entfernen", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');

  const w = "modi.0.einstellungen.plaene.winter.fenster_verhalten";
  assert.equal(finde(panel, `[data-pfad="${w}.standard.aktion"]`), null, "zunächst kein eigenes Verhalten");

  await klick(panel, '[data-aktion="plan-fv-an"][data-plan="winter"]');
  assert.ok(finde(panel, `[data-pfad="${w}.standard.aktion"]`), "Felder erscheinen");
  await klick(panel, '[data-aktion="plan-fv-an"][data-plan="winter"]');
  assert.equal(finde(panel, `[data-pfad="${w}.standard.aktion"]`), null, "wieder entfernt");
  await klick(panel, '[data-aktion="plan-fv-an"][data-plan="winter"]');
  await eingabe(panel, `${w}.standard.aktion`, "pausieren");
  await klick(panel, '[data-aktion="speichern"]');

  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const plaene = d.modi[0].einstellungen.plaene;
  assert.equal(plaene.winter.fenster_verhalten.standard.aktion, "pausieren");
  assert.equal(plaene.sommer.fenster_verhalten, null, "Sommer bleibt beim allgemeinen Verhalten");
  assert.equal(d.modi[0].fenster_verhalten.standard.aktion, "standard", "neue Modi folgen dem Reiter Fenster");
});

test("Fenster-Verhalten der Alternativen Position: nur mit Alternative, eigenes Verhalten speicherbar", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');

  const z = "modi.0.einstellungen.plaene.winter";
  assert.equal(finde(panel, '[data-aktion="plan-fv-an"][data-plan="winter_alt"]'), null, "ohne Alternative kein Block");
  await eingabe(panel, `${z}.zufahren.alternative_position`, 50);
  await klick(panel, '[data-aktion="plan-fv-an"][data-plan="winter_alt"]');
  await eingabe(panel, `${z}.fenster_verhalten_alternativ.standard.aktion`, "ignorieren");

  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const w = d.modi[0].einstellungen.plaene.winter;
  assert.equal(w.fenster_verhalten, null);
  assert.equal(w.fenster_verhalten_alternativ.standard.aktion, "ignorieren");
});

test("Jeder Modus hat den Reiter „Allgemein“ mit Name, aktiv, Automatik und Fenster-Verhalten", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  for (const typ of ["zeit", "sonderzeitraum"]) await klick(panel, `[data-aktion="modus-neu"][data-typ="${typ}"]`);
  for (const i of [0, 1]) {
    const bereich = panel.shadowRoot.querySelector(`[data-modus-panel="${i}"]`);
    const allgemein = bereich.querySelector('[data-unter-panel="allgemein"]');
    assert.ok(allgemein, "Reiter vorhanden");
    assert.equal(allgemein.hidden, false, "zuerst sichtbar");
    for (const f of ["name", "aktiv", "automatik_gesteuert", "fenster_verhalten.standard.aktion"]) {
      assert.ok(allgemein.querySelector(`[data-pfad="modi.${i}.${f}"]`), `${f} im Allgemein-Reiter`);
    }
  }
});

test("Manueller Modus: Pause-Einstellungen per Formular, Payload für die Server-Prüfung", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="manuell"]');

  const b = "modi.0.einstellungen";
  assert.ok(finde(panel, `[data-pfad="${b}.ende_ereignisse.1"]`), "zwei Standard-Ereignisse");
  await klick(panel, '[data-aktion="ende-weg"][data-i="0"][data-j="1"]');
  assert.equal(finde(panel, `[data-pfad="${b}.ende_ereignisse.1"]`), null);
  await klick(panel, '[data-aktion="ende-neu"][data-i="0"]');
  await eingabe(panel, `${b}.ende_ereignisse.1`, "goldenHourDawnEnd");
  await eingabe(panel, `${b}.max_stunden`, 6);
  await eingabe(panel, `${b}.ende_bei_automatik`, false);

  await klick(panel, '[data-aktion="speichern"]');
  const daten = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(daten.modi[0].einstellungen, { ende_art: "sonne", ende_ereignisse: ["sunriseStart", "goldenHourDawnEnd"], max_stunden: 6, ende_bei_automatik: false, wandschalter: [], wandschalter_fahren: true, nach_latch_s: 60, spielschutz: { aktiv: false, anzahl: 5, zeitraum_s: 30, sperre_min: 10 } });
  assert.equal(daten.modi[0].automatik_gesteuert, false, "manuell ist standardmäßig nicht an die Automatik gebunden");
  fs.writeFileSync(path.join(hier, "payload_manuell.json"), JSON.stringify(daten, null, 2));
});

test("Gespeicherter Manuell-Modus ohne Einstellungen bekommt die Vorgaben beim Öffnen", async () => {
  const eintrag = {
    id: "alt",
    daten: {
      ...modul.leererRollladen(), name: "Alt", cover: { entity_id: "cover.buero", position: "auto", invertiert: false },
      modi: [{ id: "manuell", typ: "manuell", name: "Manuell", aktiv: true, automatik_gesteuert: false,
        fenster_verhalten: { standard: { aktion: "ignorieren", wert: null }, pro_zustand: {} }, einstellungen: {} }],
    },
  };
  const { panel } = neuesPanel({ liste: [eintrag] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  assert.ok(finde(panel, '[data-pfad="modi.0.einstellungen.ende_ereignisse.0"]'));
  assert.equal(finde(panel, '[data-pfad="modi.0.einstellungen.max_stunden"]').value, "12");
});

test("Manueller Modus: Wandschalter anlegen, Typ wird erkannt, Payload", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="manuell"]');

  const w = "modi.0.einstellungen.wandschalter";
  await klick(panel, '[data-aktion="wand-neu"][data-i="0"]');
  await klick(panel, '[data-aktion="wand-neu"][data-i="0"]');
  assert.ok(finde(panel, `[data-pfad="${w}.1.auf_entity"]`), "zwei Wandschalter");
  await eingabe(panel, `${w}.0.name`, "Schalter Flur");
  await eingabe(panel, `${w}.0.auf_entity`, "event.flur_auf");
  assert.match(root(panel).textContent, /Erkannt: Ereignis-Entität/);
  await eingabe(panel, `${w}.0.zu_entity`, "binary_sensor.flur_zu");
  await eingabe(panel, `${w}.1.auf_entity`, "light.nichts");
  assert.match(root(panel).textContent, /nicht unterstützt/);
  await klick(panel, '[data-aktion="wand-weg"][data-i="0"][data-j="1"]');
  assert.equal(finde(panel, '[data-pfad="modi.0.einstellungen.wandschalter_fahren"]').checked, true, "Standard: Shuttermind fährt");
  assert.equal(finde(panel, '[data-pfad="modi.0.einstellungen.nach_latch_s"]'), null, "ohne Schlummermodus gibt es nichts aufzuheben");

  await klick(panel, '[data-aktion="speichern"]');
  const daten = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(daten.modi[0].einstellungen.wandschalter, [
    { id: "wandschalter", name: "Schalter Flur", auf_entity: "event.flur_auf", zu_entity: "binary_sensor.flur_zu" },
  ]);
  fs.writeFileSync(path.join(hier, "payload_wandschalter.json"), JSON.stringify(daten, null, 2));
});

test("Mindestabstand je Modus: Feld im Reiter Allgemein, leer = Standard (bei Manuell: kein Abstand)", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  await klick(panel, '[data-aktion="modus-neu"][data-typ="manuell"]');

  assert.ok(finde(panel, '[data-pfad="modi.0.mindest_abstand_s"]'), "Zeit hat das Feld");
  assert.ok(finde(panel, '[data-pfad="modi.1.mindest_abstand_s"]'), "Manuell hat es auch");
  assert.equal(finde(panel, '[data-pfad="modi.1.mindest_abstand_s"]').placeholder, "kein Abstand");
  await eingabe(panel, "modi.0.mindest_abstand_s", 300);
  await eingabe(panel, "modi.1.mindest_abstand_s", 5);
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(d.modi[0].mindest_abstand_s, 300);
  assert.equal(d.modi[1].mindest_abstand_s, 5);
});

test("Spielschutz: einschalten, Werte setzen, Payload", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Kinderzimmer");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="manuell"]');
  const b = "modi.0.einstellungen.spielschutz";
  assert.equal(finde(panel, `[data-pfad="${b}.anzahl"]`), null, "Felder erst nach dem Einschalten");
  await eingabe(panel, `${b}.aktiv`, true);
  await eingabe(panel, `${b}.anzahl`, 4);
  await eingabe(panel, `${b}.zeitraum_s`, 20);
  await eingabe(panel, `${b}.sperre_min`, 15);
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(d.modi[0].einstellungen.spielschutz, { aktiv: true, anzahl: 4, zeitraum_s: 20, sperre_min: 15 });
  fs.writeFileSync(path.join(hier, "payload_spielschutz.json"), JSON.stringify(d, null, 2));
});

test("Fähigkeiten des Covers: Anzeige des Erkannten und Warnung ohne Fahrstatus und Fahrzeit", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  assert.match(root(panel).textContent, /Home Assistant meldet für „cover\.buero“/);
  assert.doesNotMatch(root(panel).textContent, /Ohne Fahrstatus und ohne Fahrzeit/);
  await eingabe(panel, "cover.fahrstatus", "nein");
  assert.match(root(panel).textContent, /Ohne Fahrstatus und ohne Fahrzeit/);
  await eingabe(panel, "cover.fahrzeit_zu_s", 30);
  assert.doesNotMatch(root(panel).textContent, /Ohne Fahrstatus und ohne Fahrzeit/);
});

test("Fähigkeiten des Covers: gelernte Fahrmeldung wird je Zeile angezeigt, nur für das gespeicherte Cover", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  for (const gesehen of [true, false]) {
    const { panel } = neuesPanel({ liste: [{ id: "r1", daten, fahrstatus_gesehen: gesehen }] });
    await warte();
    await klick(panel, '[data-aktion="bearbeiten"]');
    const kasten = () => finde(panel, "[data-faehigkeiten]").textContent.replace(/\s+/g, " ");
    assert.match(kasten(), gesehen ? /öffnet\/schließt“✓ ja, bei einer Fahrt gesehen/ : /öffnet\/schließt“⏳ noch nicht gesehen/);
    await eingabe(panel, "cover.fahrstatus", "nein");
    assert.match(kasten(), /von dir festgelegt: nein/);
    await eingabe(panel, "cover.entity_id", "cover.anderes");
    assert.doesNotMatch(kasten(), /bei einer Fahrt gesehen/);
    panel.remove();
  }
});

test("Schlummermodus: Zufahr-Zeitpunkte je Jahreszeit, Latch-Optionen, Payload für die Server-Prüfung", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Kinderzimmer OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="schlummer"]');

  const b = "modi.0.einstellungen";
  // Voreinstellung: Sommer morgens, Winter abends
  assert.equal(finde(panel, `[data-pfad="${b}.plaene.sommer.zeitpunkte.0.wert"]`).value, "nauticalDawn");
  assert.equal(finde(panel, `[data-pfad="${b}.plaene.winter.zeitpunkte.0.wert"]`).value, "blueHourDuskEnd");
  await eingabe(panel, `${b}.plaene.sommer.position`, 0);
  // zusätzlicher Abend-Zeitpunkt im Sommer = zweiter Eintrag
  await klick(panel, '[data-aktion="kz-neu"][data-i="0"][data-plan="sommer"]');
  assert.ok(finde(panel, `[data-pfad="${b}.plaene.sommer.zeitpunkte.1.art"]`));
  await eingabe(panel, `${b}.plaene.sommer.zeitpunkte.1.wert`, "21:15");
  await eingabe(panel, `${b}.plaene.winter.position`, 10);
  // optionales automatisches Ende
  await klick(panel, '[data-aktion="latch-ende"][data-i="0"]');
  assert.ok(finde(panel, `[data-pfad="${b}.ende.wert"]`));
  await eingabe(panel, `${b}.ende.wert`, "07:30");
  await eingabe(panel, `${b}.aufheben_bei_manuell`, false);

  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const e = d.modi[0].einstellungen;
  assert.equal(e.plaene.sommer.zeitpunkte.length, 2);
  assert.equal(e.plaene.sommer.zeitpunkte[1].wert, "21:15");
  assert.equal(e.plaene.winter.position, 10);
  assert.equal(e.ende.wert, "07:30");
  assert.equal(e.aufheben_bei_manuell, false);
  assert.equal(e.gueltig_bis, "goldenHourDawnEnd");
  fs.writeFileSync(path.join(hier, "payload_schlummer.json"), JSON.stringify(d, null, 2));

  // zweiter Zeitpunkt wieder entfernen, Ende wieder entfernen
});

test("Schlummermodus: Zeitpunkt entfernen und Ende entfernen; gespeicherter Modus ohne Einstellungen bekommt Vorgaben", async () => {
  const eintrag = {
    id: "alt",
    daten: {
      ...modul.leererRollladen(), name: "Alt", cover: { entity_id: "cover.buero", position: "auto", invertiert: false },
      modi: [{ id: "schlummer", typ: "schlummer", name: "Schlummermodus", aktiv: true, automatik_gesteuert: true,
        fenster_verhalten: { standard: { aktion: "ignorieren", wert: null }, pro_zustand: {} }, einstellungen: {} }],
    },
  };
  const { panel, aufrufe } = neuesPanel({ liste: [eintrag] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  const b = "modi.0.einstellungen";
  assert.ok(finde(panel, `[data-pfad="${b}.plaene.winter.zeitpunkte.0.wert"]`), "Vorgaben ergänzt");
  await klick(panel, '[data-aktion="kz-weg"][data-i="0"][data-j="0"][data-plan="winter"]');
  assert.equal(finde(panel, `[data-pfad="${b}.plaene.winter.zeitpunkte.0.wert"]`), null);
  await klick(panel, '[data-aktion="latch-ende"][data-i="0"]');
  await klick(panel, '[data-aktion="latch-ende"][data-i="0"]');
  assert.equal(finde(panel, `[data-pfad="${b}.ende.wert"]`), null);
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(d.modi[0].einstellungen.plaene.winter.zeitpunkte, []);
  assert.equal(d.modi[0].einstellungen.ende, null);
});

test("Begrenzer: Mindest-, Höchst- und feste Position, Bedingung, Payload für die Server-Prüfung", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Schlafzimmer");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  assert.equal(finde(panel, '[data-aktion="modus-neu"][data-typ="schlaf"]'), null, "Schlafmodus wird nicht mehr angeboten");
  await klick(panel, '[data-aktion="modus-neu"][data-typ="begrenzer"]');

  const b = "modi.0.einstellungen";
  // Standard: Grenzen – die feste Position gibt es dann nicht
  assert.equal(finde(panel, `[data-pfad="${b}.art"]`).value, "grenzen");
  for (const f of ["min_position", "max_position"]) assert.equal(finde(panel, `[data-pfad="${b}.${f}"]`).value, "", `${f} leer`);
  assert.equal(finde(panel, `[data-pfad="${b}.fest_position"]`), null, "feste Position nur bei Art fest");
  assert.match(root(panel).textContent, /Noch keine Position eingestellt/);
  // Art „fest“: nur die feste Position
  await eingabe(panel, `${b}.art`, "fest");
  assert.equal(finde(panel, `[data-pfad="${b}.min_position"]`), null);
  assert.ok(finde(panel, `[data-pfad="${b}.fest_position"]`));
  await eingabe(panel, `${b}.fest_position`, 20);
  assert.match(root(panel).textContent, /Fährt auf 20 % und hält diese Position/);
  // zurück zu Grenzen: Mindest- und Höchstposition
  await eingabe(panel, `${b}.art`, "grenzen");
  await eingabe(panel, `${b}.min_position`, 10);
  await eingabe(panel, `${b}.max_position`, 60);
  assert.match(root(panel).textContent, /darf nicht unter 10 % zufahren/);
  assert.match(root(panel).textContent, /darf nicht über 60 % auffahren/);
  assert.doesNotMatch(root(panel).textContent, /fährt auf 20 %/);

  const g = `${b}.bedingung`;
  await klick(panel, `[data-aktion="kond-neu"][data-gruppe="${g}"]`);
  await eingabe(panel, `${g}.konditionen.0.entity_id`, "binary_sensor.katze");
  await eingabe(panel, `${g}.konditionen.0.erwartet`, "on");

  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const e = d.modi[0].einstellungen;
  assert.equal(e.art, "grenzen");
  assert.equal(e.fest_position, null, "die feste Position der nicht gewählten Art wird verworfen");
  assert.equal(e.min_position, 10);
  assert.equal(e.max_position, 60);
  assert.equal(e.bedingung.konditionen[0].entity_id, "binary_sensor.katze");
  fs.writeFileSync(path.join(hier, "payload_begrenzer.json"), JSON.stringify(d, null, 2));
});

test("Begrenzer: leere Felder werden null; alter Schlafmodus wird beim Öffnen zum Begrenzer", async () => {
  const eintrag = {
    id: "alt",
    daten: {
      ...modul.leererRollladen(), name: "Alt", cover: { entity_id: "cover.buero", position: "auto", invertiert: false },
      modi: [{ id: "schlaf", typ: "schlaf", name: "Schlafmodus", aktiv: true, automatik_gesteuert: true,
        fenster_verhalten: { standard: { aktion: "ignorieren", wert: null }, pro_zustand: {} }, einstellungen: { fest_position: 30 } }],
    },
  };
  const { panel, aufrufe } = neuesPanel({ liste: [eintrag] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  assert.equal(finde(panel, '[data-pfad="modi.0.einstellungen.art"]').value, "fest", "feste Position gesetzt: Art fest");
  assert.equal(finde(panel, '[data-pfad="modi.0.einstellungen.fest_position"]').value, "30");
  await eingabe(panel, "modi.0.einstellungen.fest_position", "");
  await klick(panel, '[data-aktion="speichern"]');
  const m = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0];
  assert.equal(m.typ, "begrenzer");
  assert.equal(m.name, "Schlafmodus", "Name bleibt");
  assert.deepEqual(m.einstellungen, { art: "fest", min_position: null, max_position: null, fest_position: null, bedingung: null, sperr_richtung: "alle", sperr_wetter: false, ignorieren_s: 0, min_vorrang: false });
});

test("Begrenzer als Sperre: Richtung und Wetterschutz-Haken statt Positionen", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Dachfenster");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="begrenzer"]');
  const b = "modi.0.einstellungen";
  await eingabe(panel, `${b}.min_position`, 30);
  await eingabe(panel, `${b}.art`, "sperre");
  for (const f of ["min_position", "max_position", "fest_position"]) assert.equal(finde(panel, `[data-pfad="${b}.${f}"]`), null);
  assert.match(root(panel).textContent, /Sperre: nicht automatisch fahren/);
  await eingabe(panel, `${b}.sperr_richtung`, "auf");
  assert.match(root(panel).textContent, /nicht automatisch auffahren/);
  assert.ok(finde(panel, `[data-pfad="${b}.sperr_wetter"]`));
  await klick(panel, '[data-aktion="speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen;
  assert.deepEqual([e.art, e.sperr_richtung, e.sperr_wetter, e.min_position], ["sperre", "auf", false, null]);
});

test("Hitzeschutz: Klarheit statt Regelliste – Helligkeit, Sonnenhöhe morgens/abends, Zeitfenster, Payload für die Server-Prüfung", async () => {
  const { panel, aufrufe } = neuesPanel();
  panel._hass.states["sensor.buro_og_hitzeschutz"] = {
    state: "Wartet auf Verzögerung",
    attributes: { lux: 62000, klarheit: 71.4, lux_klar: 86800, schwelle_zu_lux: 56420, schwelle_auf_lux: 39060, grund: "Hitzeschutz wartet auf Ablauf der Verzögerung" },
  };
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloesen"]');

  const b = "modi.0.einstellungen";
  assert.equal(finde(panel, `[data-pfad="${b}.zu_klarheit"]`).value, "65");
  assert.equal(finde(panel, `[data-pfad="${b}.auf_klarheit"]`).value, "45");
  assert.equal(finde(panel, `[data-pfad="${b}.sensor_faktor"]`).value, "", "leer = zentral");
  assert.equal(finde(panel, `[data-pfad="${b}.min_hoehe_morgens"]`).value, "5");
  assert.equal(finde(panel, `[data-pfad="${b}.min_hoehe_abends"]`).value, "5");
  assert.equal(finde(panel, `[data-pfad="${b}.regeln.0.zu_lux"]`), null, "keine Regelliste mehr");
  assert.equal(finde(panel, '[data-aktion="regel-neu"]'), null);
  assert.match(root(panel).textContent, /72 % Klarheit|71 % Klarheit/, "Live-Zeile aus dem Sensor");
  assert.match(root(panel).textContent, /klarer Himmel wäre 86\.800 lx/);

  assert.equal(finde(panel, `[data-pfad="${b}.position"]`).value, "");
  assert.equal(finde(panel, `[data-pfad="${b}.nie_auffahren"]`).checked, true);
  await eingabe(panel, `${b}.position`, 8);
  await eingabe(panel, `${b}.zu_klarheit`, 70);
  await eingabe(panel, `${b}.min_hoehe_morgens`, 15);
  await eingabe(panel, `${b}.min_hoehe_abends`, 8);
  await eingabe(panel, `${b}.schwelle_innen`, 23);
  await eingabe(panel, `${b}.innen_temp_entity`, "sensor.innen");
  // optionales Zeitfenster: Startzeit festlegen, Uhrzeit ändern; Endzeit bleibt aus
  assert.equal(finde(panel, `[data-pfad="${b}.aktiv_von.wert"]`), null);
  await klick(panel, '[data-aktion="hz-zeit"][data-i="0"][data-wert="aktiv_von"]');
  assert.equal(finde(panel, `[data-pfad="${b}.aktiv_von.wert"]`).value, "09:00");
  await eingabe(panel, `${b}.aktiv_von.wert`, "09:30");
  await eingabe(panel, `${b}.aktiv_von.art`, "sonne");
  assert.equal(finde(panel, `[data-pfad="${b}.aktiv_von.wert"]`).value, "goldenHourDawnEnd", "Art gewechselt: eine Startzeit am Morgen bleibt am Morgen");

  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const e = d.modi[0].einstellungen;
  assert.equal(e.position, 8);
  assert.equal(e.schwelle_innen, 23);
  assert.equal(e.innen_temp_entity, "sensor.innen");
  assert.deepEqual([e.zu_klarheit, e.auf_klarheit, e.min_hoehe_morgens, e.min_hoehe_abends], [70, 45, 15, 8]);
  assert.ok(!("sensor_faktor" in e), "leer = zentral");
  assert.equal(e.aktiv_von.art, "sonne");
  assert.equal(e.aktiv_bis, null);
  assert.ok(!("regeln" in e) && !("bewoelkung_entity" in e), "alte Angaben werden nicht mehr gesendet");
  assert.equal(e.lux_entity, null);
  fs.writeFileSync(path.join(hier, "payload_hitzeschutz.json"), JSON.stringify(d, null, 2));
});

test("Hitzeschutz: Temperatur-Hysterese ist optional, wird gesendet und in der Zusammenfassung genannt", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  const b = "modi.0.einstellungen";
  await eingabe(panel, `${b}.position`, 5);
  assert.equal(finde(panel, `[data-pfad="${b}.halten_innen"]`).value, "", "Standard: aus");
  assert.ok(!/bleibt zu, solange/.test(root(panel).textContent.replace(/Bleibt zu, solange Innen über|Bleibt zu, solange Außen über/g, "")));
  await eingabe(panel, `${b}.halten_innen`, 20);
  assert.match(root(panel).textContent, /bleibt zu, solange innen über 20 °C/);
  await klick(panel, '[data-aktion="speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen;
  assert.equal(e.halten_innen, 20);
  assert.equal(e.halten_aussen, null);
});

test("Hitzeschutz: gespeicherter Modus mit alten Regeln wird beim Öffnen bereinigt und bekommt die Vorgaben", async () => {
  const eintrag = {
    id: "alt",
    daten: {
      ...modul.leererRollladen(), name: "Alt", cover: { entity_id: "cover.buero", position: "auto", invertiert: false },
      modi: [{ id: "hitze", typ: "hitzeschutz", name: "Hitzeschutz", aktiv: true, automatik_gesteuert: true,
        fenster_verhalten: { standard: { aktion: "ignorieren", wert: null }, pro_zustand: {} },
        einstellungen: { regeln: [{ zu_lux: 12345, auf_lux: 1 }], bewoelkung_entity: "weather.alt", position: 9 } }],
    },
  };
  const { panel, aufrufe } = neuesPanel({ liste: [eintrag] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloesen"]');
  const b = "modi.0.einstellungen";
  assert.equal(finde(panel, `[data-pfad="${b}.zu_klarheit"]`).value, "65", "Vorgaben ergänzt");
  assert.equal(finde(panel, `[data-pfad="${b}.position"]`).value, "9", "vorhandene Werte bleiben");
  await klick(panel, '[data-aktion="speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen;
  assert.ok(!("regeln" in e) && !("bewoelkung_entity" in e));
  assert.equal(e.zu_klarheit, 65);
  assert.equal(e.position, 9);
  assert.equal(e.nie_auffahren, false, "ältere Einstellung ohne Angabe behält ihr Verhalten");
});

test("Zentrale: Wetterstation (Lux) wird gespeichert, die Bewölkung gibt es nicht mehr", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  assert.equal(finde(panel, '[data-pfad="bewoelkung_entity"]'), null);
  assert.equal(finde(panel, '[data-pfad="bewoelkung_max_alter_min"]'), null);
  await eingabe(panel, "lux_entity", "sensor.wetterstation_lux");
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const call = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern");
  assert.ok(call);
  assert.equal(call.einstellungen.lux_entity, "sensor.wetterstation_lux");
  assert.ok(!("bewoelkung_entity" in call.einstellungen) && !("bewoelkung_max_alter_min" in call.einstellungen));
});

test("Zentrale: Alarm-Eingänge anlegen, ordnen, Rollläden wählen, Begrenzer-Überstimmung und Speichern", async () => {
  const liste = [
    { id: "buero", daten: { ...modul.leererRollladen(), name: "Büro", cover: { entity_id: "cover.buero", position: "auto", invertiert: false } } },
    { id: "kueche", daten: { ...modul.leererRollladen(), name: "Küche", cover: { entity_id: "cover.kueche", position: "auto", invertiert: false } } },
  ];
  const { panel, aufrufe } = neuesPanel({ liste });
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  assert.match(root(panel).textContent, /Alarm-Eingänge/);
  assert.match(root(panel).textContent, /Noch kein Alarm-Eingang/);
  await klick(panel, '[data-aktion="alarm-neu"]');
  await klick(panel, '[data-aktion="alarm-neu"]');
  await eingabe(panel, "alarme.0.name", "Sturm");
  await eingabe(panel, "alarme.0.entity_id", "binary_sensor.wind");
  await eingabe(panel, "alarme.0.position", 30);
  await eingabe(panel, "alarme.1.name", "Rauchmelder");
  await eingabe(panel, "alarme.1.entity_id", "binary_sensor.rauch");
  await eingabe(panel, "alarme.1.ueberstimmt_max", true);
  assert.ok(finde(panel, '[data-pfad="alarme.0.ueberstimmt_fenster"]').checked, "Standard: überstimmt das Fenster");
  await eingabe(panel, "alarme.0.ueberstimmt_fenster", false);
  assert.equal(finde(panel, '[data-pfad="alarme.1.position"]').value, "100", "Standard: ganz auf");
  assert.equal(finde(panel, '[data-pfad="alarme.1.zustand"]').value, "on");
  await klick(panel, '[data-aktion="alarm-rollladen"][data-i="0"][data-wert="kueche"]');
  assert.ok(finde(panel, '[data-aktion="alarm-rollladen"][data-i="0"][data-wert="kueche"]').checked);
  assert.ok(!finde(panel, '[data-aktion="alarm-rollladen"][data-i="0"][data-wert="buero"]').checked);
  // Reihenfolge ändern: Rauchmelder nach oben
  assert.ok(finde(panel, '[data-aktion="alarm-hoch"][data-i="0"]').disabled);
  await klick(panel, '[data-aktion="alarm-hoch"][data-i="1"]');
  assert.equal(finde(panel, '[data-pfad="alarme.0.name"]').value, "Rauchmelder");
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const alarme = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern").einstellungen.alarme;
  assert.deepEqual(alarme.map((a) => [a.name, a.entity_id, a.position, a.zustand, a.rollladen, a.ueberstimmt_min, a.ueberstimmt_max, a.ueberstimmt_fenster]), [
    ["Rauchmelder", "binary_sensor.rauch", 100, "on", [], false, true, true],
    ["Sturm", "binary_sensor.wind", 30, "on", ["kueche"], false, false, false],
  ]);
  assert.ok(alarme[0].id && alarme[1].id && alarme[0].id !== alarme[1].id, "stabile, verschiedene Kennungen");
});

test("Zentrale: gespeicherte Alarm-Eingänge werden angezeigt und lassen sich entfernen", async () => {
  const { panel, aufrufe } = neuesPanel({ zentrale: { alarme: [{ id: "a", name: "Wind", entity_id: "binary_sensor.wind", zustand: "on", position: 0, rollladen: [], ueberstimmt_min: true, ueberstimmt_max: false }] } });
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  assert.equal(finde(panel, '[data-pfad="alarme.0.name"]').value, "Wind");
  assert.equal(finde(panel, '[data-pfad="alarme.0.position"]').value, "0");
  assert.ok(finde(panel, '[data-pfad="alarme.0.ueberstimmt_min"]').checked);
  await klick(panel, '[data-aktion="alarm-weg"][data-i="0"]');
  assert.match(root(panel).textContent, /Noch kein Alarm-Eingang/);
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  assert.deepEqual(aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern").einstellungen.alarme, []);
});

test("Wetterschutz: Auslöser einstellen und ordnen, Sensoren, Payload für die Server-Prüfung", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="wetterschutz"]');
  assert.match(root(panel).textContent, /Noch kein Auslöser eingeschaltet/);
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloeser"]');
  const b = "modi.0.einstellungen";
  assert.equal(finde(panel, `[data-pfad="${b}.ausloeser.1.ausloesen"]`).value, "", "leer = zentral");
  assert.equal(finde(panel, `[data-pfad="${b}.ausloeser.0.ausloesen"]`), null, "Hagel hat keine Schwellen");
  await eingabe(panel, `${b}.ausloeser.1.aktiv`, true);
  await eingabe(panel, `${b}.ausloeser.1.position`, 0);
  assert.match(root(panel).textContent, /Sturm \(Böen über 50 km\/h\): 0 %/);
  assert.ok(finde(panel, '[data-aktion="ws-hoch"][data-j="0"]').disabled);
  await klick(panel, '[data-aktion="ws-hoch"][data-j="1"]'); // Sturm vor Hagel
  await eingabe(panel, `${b}.ausloeser.0.freigeben_nach_min`, 20);
  await eingabe(panel, `${b}.ausloeser.0.bei_warnung`, true);
  assert.match(root(panel).textContent, /Böen über 50 km\/h oder Warnung/);
  assert.equal(finde(panel, `[data-pfad="${b}.ausloeser.1.bei_warnung"]`), null, "Hagel hört ohnehin auf Warnungen");
  await klick(panel, '[data-aktion="unter-tab"][data-wert="sensoren"]');
  await eingabe(panel, `${b}.boeen_entity`, "sensor.boeen");
  assert.match(root(panel).textContent, /Es gelten die zentralen Warnsensoren/);
  const liste = `[data-liste="${b}.warn_entities"]`;
  await klick(panel, `[data-aktion="warn-neu"]${liste}`);
  await klick(panel, `[data-aktion="warn-neu"]${liste}`);
  await klick(panel, `[data-aktion="warn-neu"]${liste}`); // leere Zeile bleibt ungespeichert
  await eingabe(panel, `${b}.warn_entities.0`, "binary_sensor.w1");
  await eingabe(panel, `${b}.warn_entities.1`, "binary_sensor.w2");
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const m = d.modi[0];
  assert.equal(m.typ, "wetterschutz");
  assert.equal(m.automatik_gesteuert, false, "Sicherheit wirkt auch bei Automatik aus");
  assert.equal(m.mindest_abstand_s, 0);
  assert.deepEqual(m.einstellungen.ausloeser.map((a) => [a.art, a.aktiv, a.position]), [["sturm", true, 0], ["hagel", false, null], ["gewitter", false, null], ["regen", false, null]]);
  assert.deepEqual(m.einstellungen.warn_entities, ["binary_sensor.w1", "binary_sensor.w2"]);
  assert.equal(m.einstellungen.boeen_entity, "sensor.boeen");
  assert.equal(m.einstellungen.ausloeser[0].freigeben_nach_min, 20);
  assert.deepEqual(m.einstellungen.ausloeser.map((a) => a.bei_warnung), [true, undefined, undefined, undefined]);
  assert.ok(!("ausloesen" in m.einstellungen.ausloeser[0]) && !("stichwort" in m.einstellungen), "leere zentrale Werte werden nicht gespeichert");
  fs.writeFileSync(path.join(hier, "payload_wetterschutz.json"), JSON.stringify(d, null, 2));
});

test("Assistent: mit „auch bei Warnung“ und Warnsensoren wird kein Messsensor vermisst", async () => {
  const { panel } = neuesPanel();
  await warte();
  const ausloeser = [{ art: "sturm", aktiv: true, bei_warnung: true }, { art: "regen", aktiv: true }];
  panel._entwurf = { modi: [{ typ: "wetterschutz", einstellungen: { ausloeser, warn_entities: [] } }] };
  panel._asZentrale = { wetter_warn_entities: ["binary_sensor.w1"] };
  assert.deepEqual(panel._asWetterSensoren().map((f) => f[0]), ["wetter_regen_entity"]);
  panel._asZentrale = {};
  assert.deepEqual(panel._asWetterSensoren().map((f) => f[0]), ["wetter_boeen_entity", "wetter_regen_entity"]);
});

test("Warnsensor-Liste: zeigt die zugeordnete NINA-Überschrift oder dass sie deaktiviert ist", async () => {
  const { panel } = neuesPanel();
  await warte();
  const zeile = (zustand, kopf, deaktiviert = false) => {
    panel._info = { nina_ueberschriften: { "binary_sensor.w": { ueberschrift: "sensor.kopf", deaktiviert } } };
    panel._hass = { states: { "binary_sensor.w": { state: zustand, attributes: {} }, ...(kopf ? { "sensor.kopf": { state: kopf, attributes: {} } } : {}) } };
    return panel._ueberschriftZeile("binary_sensor.w");
  };
  assert.match(zeile("off", "unavailable"), /Überschrift zugeordnet/);
  assert.match(zeile("on", "Warnung vor FROST"), /Überschrift: „Warnung vor FROST“/);
  assert.match(zeile("on", "unavailable"), /aktiv, aber ohne Überschrift: sensor\.kopf/);
  assert.match(zeile("off", null, true), /deaktiviert.*sensor\.kopf/);
  assert.equal(panel._ueberschriftZeile("binary_sensor.anderer"), "");
});

test("Gliederung: Folgen des Latch beim Schlummermodus, Lux und Karten-Haken unter Allgemein, Winter zuerst", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  for (const typ of ["zeit", "manuell", "schlummer", "sonderzeitraum"]) await klick(panel, `[data-aktion="modus-neu"][data-typ="${typ}"]`);
  const modi = panel._entwurf.modi;
  const index = (typ) => modi.findIndex((m) => m.typ === typ);
  panel._waehleModus(index("schlummer"));
  const karte = [...root(panel).querySelectorAll("section.karte")].find((k) => k.querySelector("h3")?.textContent.includes("Nach dem Aufheben"));
  for (const pfad of [`modi.${index("schlummer")}.einstellungen.aufheben_bei_manuell`, `modi.${index("zeit")}.einstellungen.pause_nach_schlummer_latch`, `modi.${index("manuell")}.einstellungen.nach_latch_s`]) {
    assert.ok(karte.querySelector(`[data-pfad="${pfad}"]`), pfad);
    assert.equal(root(panel).querySelectorAll(`[data-pfad="${pfad}"]`).length, 1, `nur einmal: ${pfad}`);
  }
  assert.deepEqual([...root(panel).querySelectorAll(`.unter-tab[data-modus="${modi[index("schlummer")].id}"]`)].map((b) => b.getAttribute("data-wert")), ["allgemein", "winter", "sommer", "latch"]);
  panel._waehleModus(index("sonderzeitraum"));
  const haken = finde(panel, `[data-pfad="modi.${index("sonderzeitraum")}.einstellungen.karte_nur_im_zeitraum"]`);
  assert.equal(haken.closest("[data-unter-panel]").getAttribute("data-unter-panel"), "allgemein");
  panel._waehleModus(index("zeit"));
  await eingabe(panel, `modi.${index("zeit")}.einstellungen.plaene.winter.zufahren.zeitpunkt.art`, "helligkeit");
  const lux = root(panel).querySelectorAll(`[data-pfad="modi.${index("zeit")}.einstellungen.lux_entity"]`);
  assert.equal(lux.length, 1, "der Lux-Sensor steht nur einmal da");
  assert.equal(lux[0].closest("[data-unter-panel]").getAttribute("data-unter-panel"), "allgemein");
  panel._info.zentrale_sensoren = { lux_entity: "sensor.station_lux" };
  panel._zeichne();
  assert.equal(finde(panel, `[data-pfad="modi.${index("zeit")}.einstellungen.lux_entity"]`).placeholder, "zentral: sensor.station_lux");
});

test("Gliederung: Stichwort bei Hagel, Blitz-Alter bei Gewitter, zentral bei den Schwellen", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await klick(panel, '[data-aktion="modus-neu"][data-typ="wetterschutz"]');
  const ort = (pfad) => finde(panel, `[data-pfad="modi.0.einstellungen.${pfad}"]`).closest("section.karte").querySelector("h3").textContent;
  assert.match(ort("stichwort"), /Hagel/);
  assert.match(ort("blitz_max_alter_min"), /Gewitter/);
  await klick(panel, '[data-aktion="abbrechen"]');
  await klick(panel, '[data-aktion="zentrale"]');
  assert.match(finde(panel, '[data-pfad="wetter_blitz_max_alter_min"]').closest("section.karte").querySelector("h3").textContent, /Wetterschutz-Schwellen/);
  assert.match(finde(panel, '[data-pfad="helligkeit_halten_min"]').closest("section.karte").querySelector("h3").textContent, /Wetterstation/);
});

test("Zentrale: Wetterschutz-Sensoren werden gespeichert", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  await eingabe(panel, "wetter_boeen_entity", "sensor.garten_boeen");
  assert.match(root(panel).textContent, /Noch kein Warnsensor/);
  const neu = '[data-aktion="warn-neu"][data-liste="wetter_warn_entities"]';
  for (const id of ["binary_sensor.warn_1", "binary_sensor.falsch", "binary_sensor.warn_2"]) {
    await klick(panel, neu);
    const zeilen = root(panel).querySelectorAll(".warn-zeile").length;
    await eingabe(panel, `wetter_warn_entities.${zeilen - 1}`, id);
  }
  await klick(panel, '[data-aktion="warn-weg"][data-j="1"]');
  assert.equal(finde(panel, '[data-pfad="wetter_warn_entities.1"]').value, "binary_sensor.warn_2");
  await klick(panel, neu); // leere Zeile wird nicht gespeichert
  await eingabe(panel, "hitze_sensor_faktor", 70);
  await eingabe(panel, "wetter_schwellen.sturm.ausloesen", 60);
  await eingabe(panel, "wetter_stichwoerter.sturm", " Sturm, Windböen ");
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern").einstellungen;
  assert.equal(e.wetter_boeen_entity, "sensor.garten_boeen");
  assert.equal(e.wetter_regen_entity, null);
  assert.deepEqual(e.wetter_warn_entities, ["binary_sensor.warn_1", "binary_sensor.warn_2"]);
  assert.equal(e.hitze_sensor_faktor, 70);
  assert.deepEqual(e.wetter_schwellen, { sturm: { ausloesen: 60 } });
  assert.ok(!("wetter_stichwort" in e));
  assert.deepEqual(e.wetter_stichwoerter, { sturm: "Sturm, Windböen" });
});

test("Manuell: Pause endet beim Sonnenereignis oder bei der nächsten Fahrt, wird gesendet", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="manuell"]');
  const b = "modi.0.einstellungen";
  assert.equal(finde(panel, `[data-pfad="${b}.ende_art"]`).value, "sonne");
  assert.ok(finde(panel, '[data-aktion="ende-neu"]'));
  await eingabe(panel, `${b}.ende_art`, "naechste_fahrt");
  assert.equal(finde(panel, '[data-aktion="ende-neu"]'), null, "Sonnenereignisse ausgeblendet");
  assert.match(root(panel).textContent, /bis zur nächsten Fahrt der Automatik/);
  await klick(panel, '[data-aktion="speichern"]');
  assert.equal(aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0].einstellungen.ende_art, "naechste_fahrt");
});

test("Zeit-Modus: Option „Nach Aufheben des Schlummermodus pausieren“ erscheint nur mit Schlummermodus, Standard an", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Kinderzimmer");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  const pfad = "modi.0.einstellungen.pause_nach_schlummer_latch";
  assert.equal(finde(panel, `[data-pfad="${pfad}"]`), null, "ohne Schlummermodus keine Option");
  await klick(panel, '[data-aktion="modus-neu"][data-typ="schlummer"]');
  const haken = finde(panel, `[data-pfad="${pfad}"]`);
  assert.ok(haken, "mit Schlummermodus erscheint die Option");
  assert.equal(haken.checked, true, "Standard: an");
  await eingabe(panel, pfad, false);
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(d.modi[0].einstellungen.pause_nach_schlummer_latch, false);
});

test("Hitzeschutz Fenster & Schatten: mehrere Verschattungen und Horizont-Bereiche, Payload, Sonne-jetzt-Zeile", async () => {
  const { panel, aufrufe } = neuesPanel();
  panel._hass.states["sensor.buro_og_hitzeschutz"] = {
    state: "Sonne verschattet",
    attributes: { sonnenhoehe: 31.5, sonnenrichtung: 135, einstrahlung: true, einstrahlung_kosinus: 0.8, verschattet: true, verschatter: "Nachbarhaus" },
  };
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="fenster"]');

  const b = "modi.0.einstellungen.geometrie";
  await eingabe(panel, "modi.0.einstellungen.position", 5);
  assert.equal(finde(panel, `[data-pfad="${b}.neigung"]`).value, "90");
  assert.match(root(panel).textContent, /Sonne jetzt: Höhe 31.5°, Richtung 135° \(SO\) – scheint aufs Fenster, ist aber verschattet durch „Nachbarhaus“/);
  await eingabe(panel, `${b}.ausrichtung`, 212);
  assert.match(root(panel).textContent, /Ausrichtung = SW/);

  // Dach und Horizont zugleich, der Horizont mit mehreren Bereichen
  await klick(panel, '[data-aktion="verschattung-neu"][data-wert="dach"]');
  await klick(panel, '[data-aktion="verschattung-neu"][data-wert="horizont"]');
  await eingabe(panel, `${b}.verschattungen.1.name`, "Nachbarhaus");
  await eingabe(panel, `${b}.verschattungen.1.bereiche.0.von`, 100);
  await eingabe(panel, `${b}.verschattungen.1.bereiche.0.bis`, 130);
  await eingabe(panel, `${b}.verschattungen.1.bereiche.0.hoehe`, 25);
  await klick(panel, '[data-aktion="bereich-neu"][data-i="0"][data-j="1"]');
  await klick(panel, '[data-aktion="bereich-neu"][data-i="0"][data-j="1"]');
  assert.equal(finde(panel, `[data-pfad="${b}.verschattungen.1.bereiche.1.von"]`).value, "130", "neuer Bereich schließt an");
  assert.equal(finde(panel, `[data-pfad="${b}.verschattungen.1.bereiche.2.hoehe"]`).value, "25");
  await klick(panel, '[data-aktion="bereich-weg"][data-i="0"][data-j="1"][data-k="2"]');
  assert.equal(finde(panel, `[data-pfad="${b}.verschattungen.1.bereiche.2.von"]`), null);
  // Art wechseln: Felder passen sich an
  await eingabe(panel, `${b}.verschattungen.0.typ`, "einfach");
  assert.ok(finde(panel, `[data-pfad="${b}.verschattungen.0.hoehe"]`));
  assert.equal(finde(panel, `[data-pfad="${b}.verschattungen.0.first_hoehe"]`), null);

  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  const g = d.modi[0].einstellungen.geometrie;
  assert.equal(g.ausrichtung, 212);
  assert.equal(g.verschattungen.length, 2);
  assert.deepEqual(g.verschattungen[0], { typ: "einfach", name: "", hoehe: 1, tiefe: 0.5 });
  assert.equal(g.verschattungen[1].name, "Nachbarhaus");
  assert.deepEqual(g.verschattungen[1].bereiche, [{ von: 100, bis: 130, hoehe: 25 }, { von: 130, bis: 160, hoehe: 25 }]);
  fs.writeFileSync(path.join(hier, "payload_hitzeschutz_geometrie.json"), JSON.stringify(d, null, 2));
});

test("Hitzeschutz-Geometrie: Himmelsrichtung und Kurztext", () => {
  assert.equal(modul.himmelsrichtung(0), "N");
  assert.equal(modul.himmelsrichtung(212), "SW");
  assert.equal(modul.himmelsrichtung(350), "N");
  assert.equal(modul.geometrieText({ ausrichtung: 180, verschattungen: [{}, {}] }), "Fenster nach S (180°), 2 Verschattungen");
  assert.equal(modul.geometrieText({ ausrichtung: null, verschattungen: [] }), "");
});

test("Sonderzeitraum: Option „in den Karten nur im Zeitraum anzeigen“ (Standard an) wird gespeichert", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="sonderzeitraum"]');
  const pfad = "modi.0.einstellungen.karte_nur_im_zeitraum";
  assert.equal(finde(panel, `[data-pfad="${pfad}"]`).checked, true, "Standard: nur im Zeitraum");
  await eingabe(panel, pfad, false);
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(d.modi[0].einstellungen.karte_nur_im_zeitraum, false);
});

const SV_DATEN = {
  schritt: 3, ausrichtung: 180,
  gitter: Array.from({ length: 30 }, (_, z) => (z < 10 ? "0".repeat(40) + "1".repeat(20) + "2".repeat(40) + "0".repeat(20) : "0".repeat(120))),
  bahnen: [
    { name: "Heute", datum: "2026-12-01", punkte: [[130, 3, "08:30"], [180, 16, "12:00"], [230, 3, "15:30"]], scheint: [["08:40", "15:20"]], frei: [["09:00", "15:00"]] },
    { name: "Sonnenwende Sommer", datum: "2026-06-21", punkte: [[60, 5, "06:00"], [180, 63, "13:30"], [300, 5, "21:00"]], scheint: [["07:00", "20:00"]], frei: [] },
    { name: "Tag-und-Nachtgleiche", datum: "2026-03-20", punkte: [[90, 2, "06:00"], [180, 40, "12:00"], [270, 2, "18:00"]], scheint: [], frei: [] },
    { name: "Sonnenwende Winter", datum: "2026-12-21", punkte: [[130, 3, "08:30"], [180, 16, "12:00"]], scheint: [["08:40", "15:20"]], frei: [["08:40", "15:20"]] },
  ],
  jetzt: { richtung: 170, hoehe: 12 },
};

test("Sonnenverlauf: SVG zeigt Himmelsfelder, vier Bahnen und die Sonne jetzt", () => {
  const svg = modul.sonnenverlaufSvg(SV_DATEN);
  assert.equal((svg.match(/<polyline/g) || []).length, 4);
  assert.match(svg, /class="sv-schatten"/);
  assert.match(svg, /class="sv-frei"/);
  assert.match(svg, /class="sv-ausrichtung"/);
  assert.match(svg, /<circle/, "Sonne jetzt");
  const ohne = modul.sonnenverlaufSvg({ ...SV_DATEN, ausrichtung: null, jetzt: { richtung: 0, hoehe: -10 } });
  assert.ok(!/sv-ausrichtung"/.test(ohne.replace("sv-ausrichtung {", "")) || !/class="sv-ausrichtung"/.test(ohne));
  assert.ok(!/<circle/.test(ohne), "Sonne unter dem Horizont: kein Punkt");
});

test("Sonnenverlauf: Karte holt die Daten zum Entwurf und zeigt die Zeitspannen", async () => {
  const { panel, aufrufe } = neuesPanel();
  const ursprung = panel._hass.callWS;
  panel._hass.callWS = async (msg) => (msg.type === "shuttermind/sonnenverlauf" ? (aufrufe.push(msg), SV_DATEN) : ursprung(msg));
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="fenster"]');
  assert.match(root(panel).textContent, /Wird berechnet/);
  await new Promise((r) => setTimeout(r, 450));
  const anfrage = aufrufe.find((a) => a.type === "shuttermind/sonnenverlauf");
  assert.ok(anfrage && anfrage.geometrie.neigung === 90, "Entwurf wird mitgeschickt");
  assert.ok(finde(panel, "svg.sv"));
  assert.match(root(panel).textContent, /08:40–15:20/);
  assert.match(root(panel).textContent, /Sonnenwende Sommer/);
  const anzahl = aufrufe.filter((a) => a.type === "shuttermind/sonnenverlauf").length;
  await eingabe(panel, "modi.0.einstellungen.geometrie.ausrichtung", 200);
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/sonnenverlauf").length, anzahl + 1, "neue Eingabe, neue Rechnung");

  // Ein Feld, das das Formular nicht neu zeichnet (z. B. Tiefe des Vordachs): die Grafik rechnet trotzdem neu
  await klick(panel, '[data-aktion="verschattung-neu"][data-wert="einfach"]');
  await new Promise((r) => setTimeout(r, 450));
  const davor = aufrufe.filter((a) => a.type === "shuttermind/sonnenverlauf").length;
  const feld = finde(panel, '[data-pfad="modi.0.einstellungen.geometrie.verschattungen.0.tiefe"]');
  await eingabe(panel, "modi.0.einstellungen.geometrie.verschattungen.0.tiefe", 1.5);
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/sonnenverlauf").length, davor + 1, "Tiefe geändert: neue Rechnung");
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/sonnenverlauf").at(-1).geometrie.verschattungen[0].tiefe, 1.5);
  assert.ok(finde(panel, '[data-pfad="modi.0.einstellungen.geometrie.verschattungen.0.tiefe"]') === feld, "Formular wurde nicht neu gezeichnet");
});

const HV_DATEN = {
  schritt: 10, jetzt: 700, lux_entity: "sensor.lux",
  punkte: [[360, 2000, 0, 5], [420, 20000, 0, 15], [600, 60000, 1, 40], [660, 80000, 1, 50], [720, 90000, 1, 55], [900, 60000, 1, 35], [1080, 8000, 0, 8]],
  aktiv: [["10:00", "15:10"]],
  gemessen: [[600, 50000], [660, 70000], [720, 30000]],
};

test("Helligkeitsverlauf: SVG zeigt Klar-Kurve, Schwellen nur in den aktiven Zeiten, Messung und jetzt", () => {
  const svg = modul.helligkeitsverlaufSvg(HV_DATEN, 65, 45);
  assert.match(svg, /class="hv-klar"/);
  assert.equal((svg.match(/class="hv-zu"/g) || []).length, 1, "ein aktiver Lauf = eine kräftige Schwellenlinie");
  assert.equal((svg.match(/class="hv-auf"/g) || []).length, 1);
  assert.equal((svg.match(/class="hv-zu hv-blass"/g) || []).length, 1, "dazu eine blasse über den ganzen Tag");
  const nie = modul.helligkeitsverlaufSvg({ ...HV_DATEN, punkte: HV_DATEN.punkte.map((p) => [p[0], p[1], 0, p[3]]), aktiv: [] }, 65, 45);
  assert.match(nie, /class="hv-zu hv-blass"/, "auch wenn heute nie aktiv: Schwellen sichtbar");
  assert.match(svg, /class="hv-aktiv"/);
  assert.match(svg, /class="hv-gemessen"/);
  assert.equal((svg.match(/class="hv-messpunkt"/g) || []).length, 3);
  assert.match(svg, /class="hv-jetzt"/);
  const ohne = modul.helligkeitsverlaufSvg({ ...HV_DATEN, gemessen: null, jetzt: 100 }, "", 45);
  assert.ok(!/hv-gemessen|hv-jetzt|class="hv-zu/.test(ohne), "ohne Messung, jetzt außerhalb, ungültige Schwelle: keine Linie");
  assert.match(modul.helligkeitsverlaufSvg({ ...HV_DATEN, punkte: [], aktiv: [] }, 65, 45), /nicht über dem Horizont/);
});

test("Helligkeitsverlauf: Karte holt Daten zum Entwurf, Schwellen bewegen sich ohne neue Rechnung", async () => {
  const { panel, aufrufe } = neuesPanel();
  const ursprung = panel._hass.callWS;
  panel._hass.callWS = async (msg) => (msg.type === "shuttermind/helligkeitsverlauf" ? (aufrufe.push(msg), HV_DATEN) : ursprung(msg));
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloesen"]');
  assert.match(root(panel).textContent, /Wird berechnet/);
  await new Promise((r) => setTimeout(r, 450));
  const hv = () => aufrufe.filter((a) => a.type === "shuttermind/helligkeitsverlauf");
  assert.equal(hv().length, 1);
  assert.equal(hv()[0].einstellungen.sensor_faktor, undefined);
  assert.ok(!("zu_klarheit" in hv()[0].einstellungen), "die Schwellen zeichnet das Panel selbst");
  assert.ok(finde(panel, "[data-hv] svg.sv"));
  assert.match(root(panel).textContent, /Sonne passt heute .*: 10:00–15:10/);
  assert.match(root(panel).textContent, /zufahren ab 65 %/);

  await eingabe(panel, "modi.0.einstellungen.zu_klarheit", 80);
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(hv().length, 1, "Schwelle geändert: keine neue Rechnung");
  assert.match(root(panel).textContent, /zufahren ab 80 %/, "…aber die Grafik folgt sofort");

  await eingabe(panel, "modi.0.einstellungen.sensor_faktor", 70);
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(hv().length, 2, "Sensor-Faktor geändert: neue Rechnung");
  assert.equal(hv()[1].einstellungen.sensor_faktor, 70);
});

test("Helligkeitsverlauf: Nachtwerte liegen nicht außerhalb der Zeichenfläche, riesige Werte erzeugen wenige Gitterlinien", () => {
  const svg = modul.helligkeitsverlaufSvg({ ...HV_DATEN, gemessen: [[0, 0], [10, 0], ...HV_DATEN.gemessen, [1200, 0], [1430, 0]] }, 65, 45);
  assert.equal((svg.match(/class="hv-messpunkt"/g) || []).length, 3, "nur Messwerte im sichtbaren Zeitraum");
  assert.ok(!/cx="-/.test(svg) && !/cx="7[3-9]\d/.test(svg));
  const riesig = modul.helligkeitsverlaufSvg({ ...HV_DATEN, punkte: HV_DATEN.punkte.map((p) => [p[0], p[1] * 1000, p[2], p[3]]) }, 65, 45);
  assert.ok((riesig.match(/class="sv-gitter"/g) || []).length < 30);
});

test("Helligkeitsverlauf: Fehler wird beim nächsten Zeichnen erneut versucht, alte Antworten überschreiben nichts", async () => {
  const { panel, aufrufe } = neuesPanel();
  const ursprung = panel._hass.callWS;
  let versuch = 0;
  panel._hass.callWS = async (msg) => {
    if (msg.type !== "shuttermind/helligkeitsverlauf") return ursprung(msg);
    aufrufe.push(msg);
    versuch += 1;
    if (versuch === 1) throw new Error("kaputt");
    return HV_DATEN;
  };
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloesen"]');
  await new Promise((r) => setTimeout(r, 450));
  assert.match(root(panel).textContent, /konnte nicht berechnet werden: kaputt/);
  await klick(panel, '[data-aktion="unter-tab"][data-wert="zufahren"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloesen"]');
  await new Promise((r) => setTimeout(r, 450));
  assert.ok(finde(panel, "[data-hv] svg.sv"), "zweiter Versuch gelingt");
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/helligkeitsverlauf").length, 2);

  // Fehler beim Blättern: Tagesauswahl bleibt, man kommt zurück
  panel._hvFehler = "kaputt";
  panel._hvZeichnen(0);
  assert.ok(finde(panel, '[data-aktion="hv-tag"][data-wert="1"]'), "Tagesauswahl auch im Fehlerfall");

  // Hinweis des Servers bei unvollständigen Eingaben
  panel._hvFehler = "";
  panel._hv = { ...HV_DATEN, hinweis: "Die Eingaben sind noch unvollständig" };
  panel._hvZeichnen(0);
  assert.match(root(panel).textContent, /noch unvollständig/);
});

test("Helligkeitsverlauf: Leiste zeigt berechnete Zeiten und tatsächliche Position", () => {
  const d = { ...HV_DATEN, sim: [["10:30", "12:00"]], fahrten: [[0, 100], [630, 5], [725, 100]], jetzt: null };
  const leiste = modul.helligkeitsLeisteSvg(d);
  assert.match(leiste, /class="hv-sim"/);
  assert.match(leiste, /class="hv-ist"/);
  assert.match(leiste, /berechnet/);
  assert.match(leiste, />Ist</);
  assert.equal(modul.helligkeitsLeisteSvg({ ...HV_DATEN, sim: null, fahrten: null }), "", "ohne Daten keine Leiste");
  assert.ok(!/class="hv-jetzt"/.test(modul.helligkeitsverlaufSvg({ ...HV_DATEN, jetzt: null }, 65, 45)), "vergangener Tag: keine jetzt-Linie");
});

test("Helligkeitsverlauf: Tage zurückblättern holt neue Daten, zeigt Datum und deckelt bei 10 Tagen", async () => {
  const { panel, aufrufe } = neuesPanel();
  const ursprung = panel._hass.callWS;
  panel._hass.callWS = async (msg) => {
    if (msg.type !== "shuttermind/helligkeitsverlauf") return ursprung(msg);
    aufrufe.push(msg);
    return { ...HV_DATEN, tage_zurueck: msg.tage_zurueck, datum: "2026-06-20", jetzt: msg.tage_zurueck ? null : 700, sim: [["10:30", "12:00"]], fahrten: [[0, 100], [630, 5]] };
  };
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="hitzeschutz"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="ausloesen"]');
  await new Promise((r) => setTimeout(r, 450));
  const hv = () => aufrufe.filter((a) => a.type === "shuttermind/helligkeitsverlauf");
  assert.equal(hv()[0].tage_zurueck, 0);
  assert.equal(hv()[0].cover_entity, "cover.buero", "Rollladen für die tatsächlichen Fahrten");
  assert.ok(finde(panel, '[data-aktion="hv-tag"][data-wert="-1"]').disabled, "heute: nicht weiter nach vorn");
  assert.match(root(panel).textContent, /Nach den Messwerten wäre der Hitzeschutz zugefahren gewesen: 10:30–12:00/);
  assert.ok(finde(panel, "svg.hv-leiste"));
  await klick(panel, '[data-aktion="hv-tag"][data-wert="1"]');
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(hv().at(-1).tage_zurueck, 1);
  assert.match(root(panel).textContent, /Gestern/);
  assert.ok(!finde(panel, '[data-aktion="hv-tag"][data-wert="-1"]').disabled);
  await klick(panel, '[data-aktion="hv-tag"][data-wert="heute"]');
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(hv().at(-1).tage_zurueck, 0);
  for (let k = 0; k < 12; k += 1) await klick(panel, '[data-aktion="hv-tag"][data-wert="1"]');
  await new Promise((r) => setTimeout(r, 450));
  assert.equal(hv().at(-1).tage_zurueck, 9, "höchstens 9 Tage zurück (der Recorder hält 10 Tage, der älteste ist unvollständig)");
  assert.equal(hv().at(-1).rollladen_id === null || typeof hv().at(-1).rollladen_id === "string", true);
  assert.ok(hv().at(-1).modus_id, "Modus-ID für den gleichen Zufallsversatz");
});

test("Diagnose: Karte im Reiter Testen zeigt Ziel, Randbedingungen und je Modus eine Zeile, live aktualisiert", async () => {
  const eintrag = {
    id: "dia", daten: { ...modul.leererRollladen(), name: "Büro", cover: { entity_id: "cover.buero", position: "auto", invertiert: false }, modi: [] },
    entitaeten: { status: "sensor.buero_status", fensterzustand: "sensor.buero_fensterzustand" },
  };
  const { panel } = neuesPanel({ liste: [eintrag] });
  const attr = (diagnose, extra = {}) => ({
    ziel_position: 0, grund: "Zeit: abends zu", automatik: true, testbetrieb: false, manuell_bis: null, gesperrt_bis: null,
    schlummer_latch: null, min_position: null, max_position: 40, fahrplan: null, diagnose, ...extra,
  });
  panel._hass.states["sensor.buero_status"] = { state: "Zeit", attributes: attr([
    { id: "schlummer", name: "Schlummermodus", status: "inaktiv", text: "meldet nichts", position: null, grund: "Schlummermodus: nicht in der Zeit" },
    { id: "zeit", name: "Zeit", status: "gewinner", text: "Gewinner: 0 %", position: 0, grund: "Zeit: abends zu" },
    { id: "hitze", name: "Hitzeschutz", status: "ueberstimmt", text: "will 5 %, überstimmt von „Zeit“", position: 5, grund: "" },
  ]) };
  panel._hass.states["sensor.buero_fensterzustand"] = { state: "gekippt", attributes: {} };
  panel._hass.states["cover.buero"] = { state: "closed", attributes: { current_position: 0 } };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  const text = () => root(panel).textContent;
  assert.match(text(), /Diagnose – warum steht der Rollladen so\?/);
  assert.match(text(), /Ziel: 0 % · jetzt 0 % – Zeit: abends zu/);
  assert.match(text(), /Fenster: gekippt/);
  assert.match(text(), /nicht über 40 %/);
  assert.match(text(), /Schlummermodus.*inaktiv.*meldet nichts/s);
  assert.match(text(), /gewinnt.*Gewinner: 0 %/s);
  assert.match(text(), /überstimmt.*will 5 %, überstimmt von „Zeit“/s);
  assert.ok(finde(panel, "tr.diag-gewinner"));
  // live: neuer Stand ersetzt nur den Diagnose-Bereich (Eingabefelder bleiben)
  panel.hass = panel._hass; // erste Meldung nach dem Öffnen darf komplett neu zeichnen
  const feld = finde(panel, '[data-test="position"]');
  panel._hass = { ...panel._hass, states: { ...panel._hass.states, "sensor.buero_status": { state: "Hitzeschutz", attributes: attr([
    { id: "hitze", name: "Hitzeschutz", status: "gewinner", text: "Gewinner: 5 %", position: 5, grund: "" },
  ], { ziel_position: 5, grund: "Hitzeschutz: zugefahren", automatik: false, manuell_bis: "2026-12-02T14:30:00+01:00" }) } } };
  panel.hass = panel._hass;
  assert.match(text(), /Ziel: 5 %/);
  assert.match(text(), /Automatik aus/);
  assert.match(text(), /Handbedienung bis/);
  assert.ok(finde(panel, '[data-test="position"]') === feld, "Eingabefeld wurde nicht neu gezeichnet");
});

test("Positionskorrektur nach Neustart: Feld unter Fahrverhalten, Standard 8 %, wird gesendet", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  assert.equal(finde(panel, '[data-pfad="neustart_korrektur_prozent"]').value, "8");
  assert.match(root(panel).textContent, /Positionskorrektur nach Neustart ab/);
  await eingabe(panel, "neustart_korrektur_prozent", 100);
  await klick(panel, '[data-aktion="speichern"]');
  assert.equal(aufrufe.find((a) => a.type === "shuttermind/speichern").daten.neustart_korrektur_prozent, 100);
});

test("Experimentelles: nur mit Expertenmodus wählbar; die alte Entwicklerfunktion fällt weg", async () => {
  const { panel, } = neuesPanel();
  const hass = panel._hass;
  const ursprung = hass.callWS;
  let gespeichert = {};
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/info") {
      const experte = !!gespeichert.expertenmodus;
      const gewaehlt = !!gespeichert.experimentell;
      return { ...(await ursprung(msg)), ansicht: { beta: true, experte, experimentell_gewaehlt: gewaehlt, experimentell: experte && gewaehlt } };
    }
    if (msg.type === "shuttermind/zentrale_speichern") { gespeichert = msg.einstellungen; return { ok: true }; }
    return ursprung(msg);
  };
  await panel._laden(); // mit dem Server-Stand dieses Tests (einfacher Modus)
  await warte();

  await klick(panel, '[data-aktion="zentrale"]');
  assert.ok(!finde(panel, '[data-feld="experimentell"]'), "Experimentelles erst mit Expertenmodus");
  assert.ok(!finde(panel, '[data-feld="frost_versuche"]'), "Feineinstellungen im einfachen Modus ausgeblendet");
  await eingabe(panel, "expertenmodus", true);
  assert.ok(finde(panel, '[data-feld="frost_versuche"]'), "mit Expertenmodus sofort sichtbar");
  await eingabe(panel, "experimentell", true);
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  assert.equal(gespeichert.entwicklerfunktionen, undefined, "alte Einstellung fällt weg");
  await warte();
  await warte();
});

test("Wiederherstellen: Vorschau, Zuordnung auf anderem System, Auswahl, Ausführen", async () => {
  const { panel } = neuesPanel();
  await warte();
  const gesendet = [];
  const alt = panel._hass.callWS.bind(panel._hass);
  panel._hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/sicherung_stand") return { rueckgaengig: null };
    if (msg.type !== "shuttermind/wiederherstellen") return alt(msg);
    gesendet.push(JSON.parse(JSON.stringify(msg)));
    const offen = "cover.alt" in msg.zuordnung ? [] : ["cover.alt"];
    return {
      ok: !offen.length, lesbar: true, fehler: [], offen, anderes_system: true, version: "0.39.0", erstellt: null, zentral: "ueberschrieben",
      rollladen: [{ id: "a", name: "Büro", aktion: "neu" }], alle_rollladen: [{ id: "a", name: "Büro" }],
      entitaeten: [
        { entity_id: "cover.alt", verwendung: ["Büro: Rollladen"], fehlt: true, domains: ["cover"] },
        { entity_id: "sensor.aussen", verwendung: ["Zentral: Außentemperatur"], fehlt: false, domains: ["sensor"] },
      ],
      ausgefuehrt: msg.ausfuehren,
    };
  };
  await klick(panel, '[data-aktion="zentrale"]');
  await panel._whDatei({ text: async () => JSON.stringify({ art: "shuttermind_sicherung" }) });
  await warte();
  assert.equal(gesendet.at(-1).zuordnung["sensor.aussen"], "sensor.aussen", "gleichnamige Entität vorausgewählt");
  assert.ok(finde(panel, '[data-aktion="wh-ausfuehren"]').disabled, "solange etwas offen ist");
  const auswahl = finde(panel, '[data-wh="e:cover.alt"]');
  assert.deepEqual([...auswahl.options].map((o) => o.value), ["", "-", "cover.buero"], "nur cover zur Auswahl");
  auswahl.value = "cover.buero";
  auswahl.dispatchEvent(new window.Event("change"));
  await warte();
  const zentral = finde(panel, '[data-wh="zentral"]');
  zentral.checked = false;
  zentral.dispatchEvent(new window.Event("change"));
  await warte();
  await klick(panel, '[data-aktion="wh-ausfuehren"]');
  await warte();
  assert.equal(gesendet.filter((m) => m.ausfuehren).length, 1);
  const letzte = gesendet.at(-1);
  assert.equal(letzte.ausfuehren, true);
  assert.equal(letzte.zuordnung["cover.alt"], "cover.buero");
  assert.deepEqual(letzte.auswahl, { zentral: false, rollladen: ["a"] });
  assert.match(root(panel).textContent, /Wiederhergestellt\./);
});

test("Wiederherstellen: unlesbare Datei wird gemeldet", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  await panel._whDatei({ text: async () => "kein json" });
  await warte();
  assert.match(root(panel).textContent, /keine lesbare Sicherung/);
});

test("Wiederherstellen: während des Schreibens wird nichts mehr geändert", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  panel._wh = { datei: {}, zuordnung: {}, auswahl: { zentral: true, rollladen: [] }, laeuft: true,
    plan: { ok: true, lesbar: true, fehler: [], offen: [], anderes_system: false, version: "1", zentral: "ueberschrieben", rollladen: [], alle_rollladen: [], entitaeten: [] } };
  panel._zeichne();
  assert.ok(finde(panel, '[data-wh="zentral"]').disabled);
  panel._whGeaendert({ getAttribute: () => "zentral", checked: false });
  assert.equal(panel._wh.auswahl.zentral, true);
  await klick(panel, '[data-aktion="wh-abbrechen"]');
  await klick(panel, '[data-aktion="abbrechen"]');
  assert.ok(panel._wh?.laeuft && finde(panel, '[data-wh="zentral"]'), "Abbrechen und Zurück sind solange wirkungslos");
});

test("Zeit-Modus: Zeitpunkt nach der Helligkeit mit Warnung, eigenem Sensor und Hinweis beim Speichern", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Test");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  const pfad = (p) => finde(panel, `[data-pfad$="${p}"]`)?.getAttribute("data-pfad");
  await eingabe(panel, pfad("winter.auffahren.zeitpunkt.art"), "helligkeit");
  await eingabe(panel, pfad("winter.zufahren.zeitpunkt.art"), "helligkeit");
  assert.equal(finde(panel, `[data-pfad$="winter.auffahren.zeitpunkt.wert"]`).value, "40");
  assert.equal(finde(panel, `[data-pfad$="winter.zufahren.zeitpunkt.wert"]`).value, "20");
  assert.match(panel.shadowRoot.textContent, /an sehr trüben Tagen/);
  assert.ok(finde(panel, `[data-pfad$="einstellungen.lux_entity"]`));
  await klick(panel, '[data-aktion="speichern"]');
  const plan = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi.find((m) => m.typ === "zeit").einstellungen.plaene.winter;
  assert.equal(plan.auffahren.zeitpunkt.art, "helligkeit");
  assert.match(panel.shadowRoot.textContent, /Gespeichert\. Hinweis: Auffahren nach Helligkeit/);
});

test("Zentrale: Benachrichtigungen – Dienste und Anlässe wählen, Probenachricht, Ruhezeit", async () => {
  const { panel, aufrufe } = neuesPanel({ zentrale: { benachrichtigung_dienste: ["alt_weg"] } });
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  const haken = (liste, wert) => finde(panel, `[data-aktion="bn-liste"][data-liste="${liste}"][data-wert="${wert}"]`);
  assert.ok(haken("benachrichtigung_dienste", "mobile_app_handy") && haken("benachrichtigung_dienste", "pushover"));
  assert.match(root(panel).textContent, /gibt es in Home Assistant gerade nicht/, "gespeicherter, aber verschwundener Dienst");
  assert.equal(haken("benachrichtigung_anlaesse", "fahrt").checked, true);
  assert.equal(haken("benachrichtigung_anlaesse", "motorschutz").checked, false, "Motorschutz ist standardmäßig aus");
  assert.equal(finde(panel, '[data-pfad="benachrichtigung_ruhe_von"]').value, "22:00");
  assert.equal(finde(panel, '[data-pfad="benachrichtigung_ruhe_bis"]').value, "07:00");

  haken("benachrichtigung_dienste", "alt_weg").click();
  haken("benachrichtigung_dienste", "pushover").click();
  await warte();
  haken("benachrichtigung_anlaesse", "motorschutz").click();
  await warte();
  await klick(panel, '[data-aktion="bn-test"]');
  const test = aufrufe.find((a) => a.type === "shuttermind/benachrichtigung_test");
  assert.deepEqual(test.dienste, ["pushover"]);
  assert.match(root(panel).textContent, /notify.pushover: kaputt/);

  await eingabe(panel, "benachrichtigung_ruhe_von", "");
  await eingabe(panel, "benachrichtigung_ruhe_bis", "");
  await klick(panel, '[data-aktion="zentrale-speichern"]');
  const e = aufrufe.find((a) => a.type === "shuttermind/zentrale_speichern").einstellungen;
  assert.deepEqual(e.benachrichtigung_dienste, ["pushover"]);
  assert.deepEqual(e.benachrichtigung_anlaesse, ["fahrt", "alarm", "motorschutz"]);
  assert.equal(e.benachrichtigung_ruhe_von, null);
  assert.equal(e.benachrichtigung_abstand_min, 60);
});

test("Zentrale: Benachrichtigungen zeichnen auch ohne Dienst-Liste", async () => {
  const { panel } = neuesPanel({});
  await warte();
  const html = panel._htmlBenachrichtigung({ benachrichtigung_anlaesse: ["fahrt"] });
  assert.match(html, /notify\./);
  assert.doesNotMatch(html, /data-liste="benachrichtigung_dienste"[^>]*checked/);
});
