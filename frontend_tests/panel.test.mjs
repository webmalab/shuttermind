// Tests des Verwaltungs-Panels in einer simulierten Browserumgebung (jsdom).
// Start: node --test, mit SHUTTERMIND_JS_MODULES als Ordner der Node-Module.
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
for (const k of ["window", "document", "HTMLElement", "customElements", "Event"]) {
  globalThis[k] = dom.window[k];
}
globalThis.window.confirm = () => true;

// panel.js ist ein ES-Modul, liegt aber als .js neben der Integration: als .mjs kopiert laden
const quelle = path.join(hier, "..", "custom_components", "shuttermind", "frontend", "panel.js");
const tmp = path.join(os.tmpdir(), `shuttermind-panel-${process.pid}.mjs`);
fs.copyFileSync(quelle, tmp);
const modul = await import(pathToFileURL(tmp).href);
fs.unlinkSync(tmp);

const INFO = {
  ansicht: { beta: true, experte: true, experimentell_gewaehlt: false, experimentell: false }, // Tests sehen alle Felder; einfacher Modus eigene Tests
  modus_typen: ["manuell", "zeit", "schlummer", "schlaf", "hitzeschutz", "begrenzer", "sonderzeitraum"],
  sonnenereignisse: [],
};

function neuesPanel({ liste = [], speichernAntwort = { ok: true, id: "neu" }, abweichung = null } = {}) {
  const aufrufe = [];
  let aktuelleListe = liste;
  const hass = {
    states: {
      "cover.buero": { state: "open" },
      "binary_sensor.buero_fenster": { state: "off" },
    },
    async callWS(msg) {
      aufrufe.push(msg);
      if (msg.type === "shuttermind/info") return INFO;
      if (msg.type === "shuttermind/liste") return { rollladen: aktuelleListe };
      if (msg.type === "shuttermind/speichern") {
        if (speichernAntwort.ok) aktuelleListe = [...aktuelleListe, { id: "neu", daten: msg.daten }];
        return speichernAntwort;
      }
      if (msg.type === "shuttermind/loeschen") {
        aktuelleListe = aktuelleListe.filter((r) => r.id !== msg.rollladen_id);
        return { ok: true };
      }
      if (msg.type === "shuttermind/abweichung") return { warten: false, abweichung };
      if (msg.type === "shuttermind/anfahren") return { ok: true };
      throw new Error("unbekannt " + msg.type);
    },
  };
  const panel = document.createElement("shuttermind-panel");
  panel._anfahrtWarten = 0;
  document.body.appendChild(panel);
  panel.hass = hass;
  return { panel, aufrufe, hass };
}

const d0 = (p) => p._entwurf.fensterzustaende[0].id;
const warte = () => new Promise((r) => setTimeout(r, 10));
const root = (p) => p.shadowRoot;
const finde = (p, sel) => root(p).querySelector(sel);
const alle = (p, sel) => [...root(p).querySelectorAll(sel)];
const klick = async (p, sel) => {
  const el = finde(p, sel);
  assert.ok(el, `Element fehlt: ${sel}`);
  el.click();
  await warte();
};
async function eingabe(p, pfad, wert) {
  const el = finde(p, `[data-pfad="${pfad}"]`);
  assert.ok(el, `Feld fehlt: ${pfad}`);
  if (el.type === "checkbox") el.checked = wert;
  else el.value = String(wert);
  el.dispatchEvent(new window.Event("change", { bubbles: true }));
  await warte();
}

test("Hilfsfunktionen: slug und eindeutige IDs", () => {
  assert.equal(modul.slug("Büro OG"), "buero_og");
  assert.equal(modul.slug("  "), "x");
  assert.equal(modul.eindeutigeId("zustand", ["zustand", "zustand_2"]), "zustand_3");
});

test("leere Liste wird angezeigt", async () => {
  const { panel } = neuesPanel();
  await warte();
  assert.match(root(panel).textContent, /Noch kein Rollladen angelegt/);
});

test("Rollladen anlegen: Formular -> Speichern sendet das richtige Datenmodell", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');

  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await eingabe(panel, "standardposition", 80);

  await klick(panel, '[data-aktion="kontakt-neu"]');
  await eingabe(panel, "kontakte.0.name", "Fenster");
  await eingabe(panel, "kontakte.0.entity_id", "binary_sensor.buero_fenster");

  await klick(panel, '[data-aktion="zustand-neu"]');
  await eingabe(panel, "fensterzustaende.0.name", "Offen");
  await klick(panel, '[data-aktion="bedingung-neu"][data-i="0"]');

  await eingabe(panel, "fenster_entprellung_offen_s", 5);
  await eingabe(panel, "fenster_entprellung_zu_s", 10);

  // Was bei diesem Zustand gilt (steht direkt im Zustand, es gibt keinen Fenster-Modus mehr)
  await eingabe(panel, "fensterzustaende.0.verhalten.aktion", "min_position");
  await eingabe(panel, "fensterzustaende.0.verhalten.wert", 40);

  // Modus hinzufügen: neue Modi übernehmen „Standard“; hier für den Zustand etwas Eigenes einstellen
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  const zid = d0(panel);
  await eingabe(panel, `modi.0.fenster_verhalten.pro_zustand.${zid}.aktion`, "position");
  await eingabe(panel, `modi.0.fenster_verhalten.pro_zustand.${zid}.wert`, 100);
  await eingabe(panel, "modi.0.einstellungen.plaene.winter.zufahren.position", 0);

  await klick(panel, '[data-aktion="speichern"]');

  const speichern = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.ok(speichern, "speichern wurde nicht aufgerufen");
  assert.equal(speichern.rollladen_id, undefined);
  const d = speichern.daten;
  // Fixture für den Python-Test: Das Panel-Ergebnis muss von der Server-Prüfung akzeptiert werden
  fs.writeFileSync(path.join(hier, "payload_neu.json"), JSON.stringify(d, null, 2));
  assert.equal(d.name, "Büro OG");
  assert.equal(d.cover.entity_id, "cover.buero");
  assert.equal(d.standardposition, 80);
  assert.equal(d.fenster_entprellung_offen_s, 5);
  assert.equal(d.fenster_entprellung_zu_s, 10);
  assert.equal(d.kontakte[0].entity_id, "binary_sensor.buero_fenster");
  assert.equal(d.fensterzustaende[0].name, "Offen");
  assert.deepEqual(d.fensterzustaende[0].bedingungen, [{ kontakt_id: d.kontakte[0].id, ist: "offen" }]);
  assert.equal(d.fenster_modus, undefined);
  assert.deepEqual(d.fensterzustaende[0].verhalten, { aktion: "min_position", wert: 40 });
  assert.deepEqual(d.fenster_standard, { aktion: "position", wert: null }, "wirkt mit eigenen Zuständen nicht und bleibt leer");
  assert.equal(d.fenster_bei_automatik_aus, true);
  assert.equal(d.modi[0].typ, "zeit");
  assert.deepEqual(d.modi[0].fenster_verhalten.standard, { aktion: "standard", wert: null }, "neue Modi folgen dem Reiter Fenster");
  assert.deepEqual(d.modi[0].fenster_verhalten.pro_zustand[d.fensterzustaende[0].id], { aktion: "position", wert: 100 });
  assert.equal(d.cover.fahrzeit_auf_s, null);

  // danach wieder die Liste mit dem neuen Rollladen
  assert.match(root(panel).textContent, /Büro OG/);
  assert.match(root(panel).textContent, /Gespeichert/);
});

test("Serverfehler werden angezeigt und der Editor bleibt offen", async () => {
  const { panel } = neuesPanel({ speichernAntwort: { ok: false, fehler: ["Standardposition: muss zwischen 0 und 100 liegen"] } });
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "X");
  await klick(panel, '[data-aktion="speichern"]');
  assert.match(root(panel).textContent, /Standardposition: muss zwischen 0 und 100 liegen/);
  assert.ok(finde(panel, '[data-aktion="speichern"]'), "Editor sollte offen bleiben");
});

const BESTEHEND = {
  id: "buero_og",
  daten: {
    name: "Büro OG",
    cover: { entity_id: "cover.buero" },
    standardposition: 100,
    kontakte: [],
    fensterzustaende: [],
    fenster_modus: {},
    modi: [
      { id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, automatik_gesteuert: true,
        fenster_verhalten: { standard: { aktion: "ignorieren", wert: null }, pro_zustand: {} }, einstellungen: { plaene: { winter: { zufahren: { position: 0 } } } } },
      { id: "schlummer", typ: "schlummer", name: "Schlummermodus", aktiv: true, automatik_gesteuert: true,
        fenster_verhalten: { standard: { aktion: "ignorieren", wert: null }, pro_zustand: {} }, einstellungen: { plaene: { winter: { position: 0 }, sommer: { position: 0 } } } },
    ],
  },
};

test("Bearbeiten: Priorität ändern und mit rollladen_id speichern", async () => {
  const { panel, aufrufe } = neuesPanel({ liste: [JSON.parse(JSON.stringify(BESTEHEND))] });
  await warte();
  assert.match(root(panel).textContent, /Büro OG/);
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="modus-hoch"][data-i="1"]');
  await klick(panel, '[data-aktion="speichern"]');
  const speichern = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.equal(speichern.rollladen_id, "buero_og");
  assert.deepEqual(speichern.daten.modi.map((m) => m.id), ["schlummer", "zeit"]);
});

test("Fensterzustand entfernen räumt Verweise in den Modi auf", async () => {
  const daten = JSON.parse(JSON.stringify(BESTEHEND));
  daten.daten.kontakte = [{ id: "f", name: "F", entity_id: "binary_sensor.buero_fenster", typ: "kontakt" }];
  daten.daten.fensterzustaende = [{ id: "offen", name: "Offen", verknuepfung: "und", bedingungen: [{ kontakt_id: "f", ist: "offen" }] }];
  daten.daten.modi[0].fenster_verhalten.pro_zustand = { offen: { aktion: "pausieren", wert: null } };
  const { panel, aufrufe } = neuesPanel({ liste: [daten] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="zustand-weg"][data-i="0"]');
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(d.fensterzustaende, []);
  assert.equal(d.fenster_modus, undefined);
  assert.deepEqual(d.modi[0].fenster_verhalten.pro_zustand, {});
});

test("Kontakt entfernen entfernt ihn auch aus den Bedingungen", async () => {
  const daten = JSON.parse(JSON.stringify(BESTEHEND));
  daten.daten.kontakte = [{ id: "f", name: "F", entity_id: "binary_sensor.buero_fenster", typ: "kontakt" }];
  daten.daten.fensterzustaende = [{ id: "offen", name: "Offen", verknuepfung: "und", bedingungen: [{ kontakt_id: "f", ist: "offen" }] }];
  const { panel, aufrufe } = neuesPanel({ liste: [daten] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="kontakt-weg"][data-i="0"]');
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(d.kontakte, []);
  assert.deepEqual(d.fensterzustaende[0].bedingungen, []);
});

test("Löschen ruft den Server auf und aktualisiert die Liste", async () => {
  const { panel, aufrufe } = neuesPanel({ liste: [JSON.parse(JSON.stringify(BESTEHEND))] });
  await warte();
  await klick(panel, '[data-aktion="loeschen"][data-id="buero_og"]');
  assert.ok(aufrufe.some((a) => a.type === "shuttermind/loeschen" && a.rollladen_id === "buero_og"));
  assert.match(root(panel).textContent, /Noch kein Rollladen angelegt/);
});

test("Im Modus stehen alle Fensterzustände automatisch, je mit eigener Aktion", async () => {
  const daten = JSON.parse(JSON.stringify(BESTEHEND));
  daten.daten.kontakte = [{ id: "g", name: "Griff", entity_id: "sensor.griff", typ: "griff" }];
  daten.daten.fensterzustaende = [
    { id: "offen", name: "Offen", verknuepfung: "und", bedingungen: [{ kontakt_id: "g", ist: "offen" }], verhalten: { aktion: "position", wert: 100 } },
    { id: "gekippt", name: "Gekippt", verknuepfung: "und", bedingungen: [{ kontakt_id: "g", ist: "gekippt" }], verhalten: { aktion: "min_position", wert: 40 } },
  ];
  const { panel, aufrufe } = neuesPanel({ liste: [daten] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  // beide Zustände stehen da, ohne dass man sie anlegen muss; vorher galt der Standard des Modus („ignorieren“)
  assert.equal(finde(panel, '[data-pfad="modi.0.fenster_verhalten.pro_zustand.offen.aktion"]').value, "ignorieren");
  assert.equal(finde(panel, '[data-pfad="modi.0.fenster_verhalten.pro_zustand.gekippt.aktion"]').value, "ignorieren");
  assert.equal(finde(panel, '[data-pfad="modi.0.fenster_verhalten.standard.aktion"]'), null, "mit Zuständen gibt es keine allgemeine Zeile");
  const optionen = [...finde(panel, '[data-pfad="modi.0.fenster_verhalten.pro_zustand.offen.aktion"]').options].map((o) => o.value);
  assert.deepEqual(optionen, ["standard", "ignorieren", "position", "min_position", "pausieren"]);

  await eingabe(panel, "modi.0.fenster_verhalten.pro_zustand.gekippt.aktion", "min_position");
  assert.equal(finde(panel, '[data-pfad="modi.0.fenster_verhalten.pro_zustand.gekippt.wert"]').value, "50", "Position vorbelegt");
  await eingabe(panel, "modi.0.fenster_verhalten.pro_zustand.gekippt.wert", 45);
  await eingabe(panel, "modi.0.fenster_verhalten.pro_zustand.offen.aktion", "standard");
  assert.match(root(panel).textContent, /Bei „Gekippt“: fährt höchstens bis 45 % zu\. Bei „Offen“: folgt dem Reiter „Fenster“|Bei „Offen“: folgt dem Reiter „Fenster“\. Bei „Gekippt“: fährt höchstens bis 45 % zu/);
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(d.modi[0].fenster_verhalten.pro_zustand.gekippt, { aktion: "min_position", wert: 45 });
  assert.deepEqual(d.modi[0].fenster_verhalten.pro_zustand.offen, { aktion: "standard", wert: null });
});

test("Reiter Fenster: ohne Zustände nur eine Einstellung (3 Möglichkeiten), mit Zuständen je Zustand; Automatik-aus-Haken", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await klick(panel, '[data-aktion="tab"][data-tab="fenster"]');
  assert.equal(finde(panel, '[data-pfad="fenster_standard.aktion"]'), null, "ohne Sensor noch nichts einzustellen");
  assert.match(root(panel).textContent, /Füge zuerst einen Sensor hinzu/);
  assert.match(root(panel).textContent, /gilt, wenn kein Sensor offen oder gekippt meldet/);
  await klick(panel, '[data-aktion="kontakt-neu"]');
  const standard = finde(panel, '[data-pfad="fenster_standard.aktion"]');
  assert.ok(standard, "ohne Zustände: eine allgemeine Einstellung");
  assert.deepEqual([...standard.options].map((o) => o.value), ["position", "min_position", "ignorieren"]);
  assert.equal(finde(panel, '[data-pfad="fenster_bei_automatik_aus"]').checked, true, "Standard: an");
  await eingabe(panel, "fenster_standard.aktion", "min_position");
  await eingabe(panel, "fenster_standard.aktion", "ignorieren");
  assert.match(root(panel).textContent, /Hier passiert bei offenem Fenster nichts/);
  await eingabe(panel, "fenster_standard.aktion", "min_position");
  await eingabe(panel, "fenster_standard.wert", 60);
  await eingabe(panel, "fenster_bei_automatik_aus", false);

  await klick(panel, '[data-aktion="zustand-neu"]');
  assert.equal(finde(panel, '[data-pfad="fenster_standard.aktion"]'), null, "die Zustände ersetzen die allgemeine Einstellung");
  assert.equal(finde(panel, '[data-pfad="fensterzustaende.0.verhalten.aktion"]').value, "position");
  assert.equal(finde(panel, '[data-pfad="fensterzustaende.0.verhalten.wert"]').value, "", "neuer Zustand: Position noch leer");
  assert.ok(!root(panel).textContent.includes("Fenster-Modus"), "den Fenster-Modus gibt es nicht mehr");

  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.deepEqual(d.fenster_standard, { aktion: "min_position", wert: 60 });
  assert.equal(d.fenster_bei_automatik_aus, false);
});

test("Fensterzustand kann „Nichts ändern“: kein Positionsfeld, wird so gespeichert", async () => {
  const daten = JSON.parse(JSON.stringify(BESTEHEND));
  daten.daten.kontakte = [{ id: "f", name: "F", entity_id: "binary_sensor.buero_fenster", typ: "kontakt" }];
  daten.daten.fensterzustaende = [{ id: "offen", name: "Offen", verknuepfung: "und", bedingungen: [{ kontakt_id: "f", ist: "offen" }], verhalten: { aktion: "position", wert: 100 } }];
  const { panel, aufrufe } = neuesPanel({ liste: [daten] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="tab"][data-tab="fenster"]');
  assert.equal(finde(panel, "[data-aussperr-warnung]"), null, "nur bei „Nichts ändern“");
  await eingabe(panel, "fensterzustaende.0.verhalten.aktion", "ignorieren");
  assert.equal(finde(panel, '[data-pfad="fensterzustaende.0.verhalten.wert"]'), null);
  assert.match(root(panel).textContent, /Ein einzelner Modus kann trotzdem/);
  const warnung = finde(panel, "[data-aussperr-warnung]");
  assert.match(warnung.textContent, /Bei Türen kannst du dich aussperren/);
  assert.equal(warnung.parentElement.className, "fv-block", "steht unter den Feldern, nicht daneben");
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(d.fensterzustaende[0].verhalten.aktion, "ignorieren");
  fs.writeFileSync(path.join(hier, "payload_fenster_nichts.json"), JSON.stringify(d, null, 2));
});

test("Alter Fenster-Modus wandert beim Öffnen in den Fensterzustand und wird nicht mehr gespeichert", async () => {
  const daten = JSON.parse(JSON.stringify(BESTEHEND));
  daten.daten.kontakte = [{ id: "f", name: "F", entity_id: "binary_sensor.buero_fenster", typ: "kontakt" }];
  daten.daten.fensterzustaende = [{ id: "offen", name: "Offen", verknuepfung: "und", bedingungen: [{ kontakt_id: "f", ist: "offen" }] }];
  daten.daten.fenster_modus = { offen: 70 };
  const { panel, aufrufe } = neuesPanel({ liste: [daten] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="tab"][data-tab="fenster"]');
  assert.equal(finde(panel, '[data-pfad="fensterzustaende.0.verhalten.wert"]').value, "70");
  await klick(panel, '[data-aktion="speichern"]');
  const d = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(d.fenster_modus, undefined);
  assert.deepEqual(d.fensterzustaende[0].verhalten, { aktion: "position", wert: 70 });
});

test("Reiter Testen: nur bei gespeicherten Rollläden, Aktionen rufen das Testwerkzeug", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [],
    fenster_modus: {},
    modi: [{ id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, einstellungen: {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } }],
  };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/test") {
      aufrufe.push(msg);
      return { ok: true, test_bis: new Date().toISOString(), modus: "Zeit" };
    }
    return ursprung(msg);
  };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  assert.match(root(panel).textContent, /fährt wirklich/);
  assert.match(root(panel).textContent, /30 Minuten/);
  assert.ok(!finde(panel, '[data-aktion="test-latch"]'), "ohne Schlummermodus kein Latch-Knopf");

  finde(panel, '[data-test="position"]').value = "40";
  await klick(panel, '[data-aktion="test-modus"]');
  const aufruf = aufrufe.find((a) => a.type === "shuttermind/test");
  assert.deepEqual(
    { aktion: aufruf.aktion, modus_id: aufruf.modus_id, position: aufruf.position, rollladen_id: aufruf.rollladen_id },
    { aktion: "modus", modus_id: "zeit", position: 40, rollladen_id: "r1" },
  );
  assert.match(root(panel).textContent, /festgehalten bis/);
  await klick(panel, '[data-aktion="test-ende"]');
  assert.match(root(panel).textContent, /Test beendet/);
});

test("Reiter Testen fehlt beim neuen Rollladen", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  assert.ok(!finde(panel, '[data-aktion="tab"][data-tab="testen"]'));
});

test("Reiter Testen: Vorschau berechnet Datum/Uhrzeit und zeigt Ergebnis und Verlauf", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [],
    fenster_modus: {}, modi: [],
  };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/vorschau") {
      aufrufe.push(msg);
      return {
        ok: true, zeitpunkt: "28.11.2026 21:30", tagesart: "werktag",
        ergebnis: { zeit: "21:30", gewinner: "zeit", modus: "Zeit", position: 0, grund: "Zeit: zu seit 21:00", min_position: null, max_position: null, spur: [{ modus: "Zeit", status: "gewinnt" }] },
        verlauf: [{ zeit: "00:00", gewinner: "zeit", modus: "Zeit", position: 0, grund: "zu" }, { zeit: "07:00", gewinner: "zeit", modus: "Zeit", position: 100, grund: "auf" }],
      };
    }
    return ursprung(msg);
  };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  finde(panel, '[data-test="datum"]').value = "2026-11-28";
  finde(panel, '[data-test="uhrzeit"]').value = "21:30";
  await klick(panel, '[data-aktion="vorschau"]');
  const a = aufrufe.find((x) => x.type === "shuttermind/vorschau");
  assert.deepEqual({ d: a.datum, z: a.zeit, id: a.rollladen_id }, { d: "2026-11-28", z: "21:30", id: "r1" });
  assert.match(root(panel).textContent, /28\.11\.2026 21:30/);
  assert.match(root(panel).textContent, /07:00/);
  assert.match(root(panel).textContent, /nichts gefahren/);
});

test("Symbol und Farbe: bei Grenze/Sperre wählbar (Auswahl und Symbolraster), bei Standard-Modi fest", async () => {
  const INFO_SYMBOLE = {
    ...INFO,
    symbole: [{ schluessel: "katze", name: "Katze", icon: "mdi:cat" }, { schluessel: "weihnachten", name: "Weihnachten", icon: "mdi:pine-tree" }],
    farben: [{ schluessel: "gruen", name: "Grün", hex: "#4caf50" }, { schluessel: "rot", name: "Rot", hex: "#e53935" }],
    symbol_waehlbar: ["begrenzer", "sonderzeitraum"],
    modus_symbole: { zeit: { icon: "mdi:sun-clock", farbe: "#4caf50" }, begrenzer: { icon: "mdi:arrow-collapse-vertical", farbe: "#9e9e9e" } },
  };
  const modus = (typ, id) => ({ id, typ, name: id, aktiv: true, einstellungen: typ === "begrenzer" ? { max_position: 50 } : {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } });
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], fenster_modus: {}, modi: [modus("begrenzer", "katze"), modus("zeit", "zeit")] };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => (msg.type === "shuttermind/info" ? INFO_SYMBOLE : ursprung(msg));
  await warte();
  panel._info = INFO_SYMBOLE; // das Panel hat die Info schon vor dem Überschreiben geladen
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="modi"]');
  await klick(panel, '[data-aktion="modus-tab"][data-i="0"]');
  assert.ok(finde(panel, '[data-pfad="modi.0.symbol"]'), "Grenze/Sperre: Symbol wählbar");
  assert.ok(finde(panel, '[data-pfad="modi.0.farbe"]'));
  await klick(panel, '[data-aktion="symbol-waehlen"][data-wert="katze"]');
  await eingabe(panel, "modi.0.farbe", "gruen");
  await klick(panel, '[data-aktion="modus-tab"][data-i="1"]');
  assert.equal(finde(panel, '[data-pfad="modi.1.symbol"]'), null, "Zeit-Modus: fest");
  assert.match(text2(panel), /fest/);
  await klick(panel, '[data-aktion="speichern"]');
  const gespeichert = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.equal(gespeichert.daten.modi[0].symbol, "katze");
  assert.equal(gespeichert.daten.modi[0].farbe, "gruen");
  assert.equal(gespeichert.daten.modi[1].symbol, null);
});
function text2(p) { return p.shadowRoot.textContent.replace(/\s+/g, " "); }

test("Messfahrt „Nur Fahrzeiten“: Auswahl, Stoppuhr, Durchläufe, Angekommen, Vorschläge mit Messwerten", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "nein", fahrzeit_auf_s: null, fahrzeit_zu_s: null },
    standardposition: 100, kontakte: [], fensterzustaende: [], modi: [],
  };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/antriebstest") { aufrufe.push(msg); return { ok: true }; }
    return ursprung(msg);
  };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  assert.doesNotMatch(root(panel).textContent, /Fahrzeit messen/, "keine eigene Karte mehr");
  assert.equal(finde(panel, '[data-at="umfang"]').value, "komplett");
  assert.equal(finde(panel, '[data-at="durchlaeufe"]').value, "1", "Komplett: ein Durchlauf");
  assert.ok(!finde(panel, '[data-at="pause"]'), "ohne weitere Durchläufe keine Pause");
  assert.ok(!finde(panel, '[data-at="ankunft"]'), "Stoppuhr nur bei „Nur Fahrzeiten“");

  const umfang = finde(panel, '[data-at="umfang"]');
  umfang.value = "fahrzeit";
  umfang.dispatchEvent(new window.Event("change"));
  await warte();
  assert.equal(finde(panel, '[data-at="ankunft"]').value, "stoppuhr", "ohne Fahrstatus: Stoppuhr vorgewählt");
  assert.equal(finde(panel, '[data-at="durchlaeufe"]').value, "3");
  assert.equal(finde(panel, '[data-at="pause"]').value, "120", "Standard: 2 Minuten");
  assert.ok(!finde(panel, '[data-at="hand"]') && !finde(panel, '[data-aktion="at-fremd-an"]'), "nur, was dieser Umfang braucht");
  const pause = finde(panel, '[data-at="pause"]');
  pause.value = "60";
  pause.dispatchEvent(new window.Event("change"));
  await warte();
  assert.match(root(panel).textContent, /Dauer etwa 6 Minuten/);  // 3 × 2 × 40 s + 2 × 60 s
  await klick(panel, '[data-aktion="at-start"]');
  const start = aufrufe.find((a) => a.aktion === "start");
  assert.deepEqual({ umfang: start.umfang, stoppuhr: start.stoppuhr, pause_s: start.pause_s, durchlaeufe: start.durchlaeufe, id: start.rollladen_id },
    { umfang: "fahrzeit", stoppuhr: true, pause_s: 60, durchlaeufe: 3, id: "r1" });

  const setzeSensor = (zustand, attribute) => {
    panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_antriebstest": { state: zustand, attributes: attribute } } };
  };
  setzeSensor("Wartet auf „Angekommen“", { status: "laeuft", umfang: "fahrzeit", stoppuhr: true, durchlaeufe: 3, phase: "zu", erledigt: [], schritte: ["zu", "auf", "pause2", "zu2", "auf2"],
    text: "Durchlauf 1 von 3: Der Rollladen fährt ganz zu – „Angekommen“ drücken, sobald er steht.", wartet_auf_ankunft: true, messwerte: { zu: [], auf: [] } });
  await warte();
  assert.match(root(panel).textContent, /Durchlauf 1 von 3/);
  assert.ok(!finde(panel, '[data-at="umfang"]'), "während des Tests keine Startfelder");
  assert.ok(!finde(panel, "[data-letzte]"), "mit Stoppuhr keine „letzte Meldung“");
  await klick(panel, '[data-aktion="at-angekommen"]');
  assert.ok(aufrufe.some((a) => a.aktion === "angekommen"));
  setzeSensor("Läuft", { status: "laeuft", umfang: "fahrzeit", stoppuhr: true, durchlaeufe: 3, phase: "pause2", erledigt: ["zu", "auf"], schritte: ["pause2", "zu2", "auf2"],
    text: "Pause …", phase_seit: new Date().toISOString(), phase_dauer_s: 60, wartet_auf_ankunft: false, messwerte: { zu: [26.4], auf: [24] } });
  await warte();
  assert.ok(!finde(panel, '[data-aktion="at-angekommen"]'), "in der Pause nichts zu bestätigen");
  assert.match(finde(panel, "[data-at-gemessen]").textContent, /zu 26,4 s · auf 24,0 s/);
  assert.deepEqual([...root(panel).querySelectorAll("[data-at-laeuft] .stepper li .name")].map((x) => x.textContent), ["1. ganz zu", "1. ganz auf", "Pause", "2. ganz zu", "2. ganz auf"]);

  setzeSensor("Fertig", { status: "fertig", text: "Fertig: 2 Vorschläge.", zeit: new Date().toISOString(), ergebnis: {
    umfang: "fahrzeit", stoppuhr: true, fahrzeit_zu_s: 26.4, fahrzeit_auf_s: 24, messwerte: { zu: [26.4, 25], auf: [24, 23] }, hinweise: [],
    vorschlaege: [{ feld: "fahrzeit_zu_s", wert: 30, aktuell: null, grund: "Zufahren: längste von 2 Fahrten 26,4 s" }, { feld: "fahrzeit_auf_s", wert: 27, aktuell: null, grund: "…" }] } });
  await warte();
  const tabelle = finde(panel, ".as-liste").textContent;
  assert.match(tabelle, /Fahrzeit zu \/ auf.*26,4 s \/ 24 s \(längste\)/);
  assert.match(tabelle, /Gemessen.*zu 26,4 s, 25,0 s · auf 24,0 s, 23,0 s/);
  assert.ok(finde(panel, "[data-at-vorschlaege-titel]"), "Überschrift über den Vorschlägen");
  assert.doesNotMatch(tabelle, /Stopp|Handbedienung|Endlagen/, "nur, was gemessen wurde");
  await klick(panel, '[data-aktion="at-uebernehmen"]');
  await klick(panel, '[data-aktion="speichern"]');
  const gespeichert = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(gespeichert.cover.fahrzeit_zu_s, 30);
  assert.equal(gespeichert.cover.fahrzeit_auf_s, 27);
});

test("Messfahrt: nach einem Neustart zählt der gespeicherte Stand, nicht der von der Messung", async () => {
  // Das gespeicherte Ergebnis bot schon Übernommenes wieder als „offen → ja“ an.
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "ja", position: "ja", stopp: null }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await panel._laden();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  const ergebnis = { umfang: "faehigkeiten", hinweise: [], vorschlaege: ["fahrstatus", "position", "stopp"].map((feld) => ({ feld, wert: "ja", aktuell: null, grund: "gemessen" })) };
  panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_antriebstest": { state: "Fertig", attributes: { status: "fertig", text: "Fertig: 3 Vorschläge.", zeit: "2026-12-10T10:37:42+00:00", ergebnis } } } };
  await warte();
  const haken = () => [...root(panel).querySelectorAll("[data-at-vorschlag]")].map((x) => x.getAttribute("data-at-vorschlag"));
  assert.deepEqual(haken(), ["2"], "nur das wirklich Offene wird angeboten");
  assert.ok(finde(panel, "details.at-ergebnis").open, "mit offenem Vorschlag aufgeklappt");
  assert.equal(root(panel).querySelectorAll("[data-at-erledigt]").length, 2);
  await klick(panel, '[data-aktion="at-uebernehmen"]');
  assert.equal(panel._entwurf.cover.stopp, "ja");
  assert.ok(!finde(panel, '[data-aktion="at-uebernehmen"]'), "alles übernommen: kein Knopf mehr");
  assert.match(finde(panel, "[data-at-vorschlaege-titel]").textContent, /alles übernommen/);
  assert.match(finde(panel, "details.at-ergebnis > summary").textContent, /Fertig.*alles übernommen/);
  panel._offen = {};
  panel._ungespeichert = false;
  panel._zeichne();
  assert.ok(!finde(panel, "details.at-ergebnis").open, "alles übernommen und gespeichert: zugeklappt");
});

test("Messfahrt: Umfang „Nur Handbedienung“ und „Nur Sprünge“ schicken nur, was sie brauchen", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "ja" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/antriebstest") { aufrufe.push(msg); return { ok: true }; }
    return ursprung(msg);
  };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  const waehle = async (sel, wert) => {
    const el = finde(panel, sel);
    el.value = wert;
    el.dispatchEvent(new window.Event("change"));
    await warte();
  };
  await waehle('[data-at="hand"]', "aus");
  await waehle('[data-at="umfang"]', "hand");
  assert.deepEqual([...finde(panel, '[data-at="hand"]').options].map((o) => o.value), ["hand", "keine"], "„Nicht testen“ ergibt hier keinen Sinn");
  assert.ok(!finde(panel, '[data-at="durchlaeufe"]'));
  await klick(panel, '[data-aktion="at-start"]');
  let start = aufrufe.filter((a) => a.aktion === "start").pop();
  assert.deepEqual({ umfang: start.umfang, hand: start.hand, stoppuhr: start.stoppuhr, durchlaeufe: start.durchlaeufe }, { umfang: "hand", hand: true, stoppuhr: false, durchlaeufe: undefined });
  await waehle('[data-at="umfang"]', "spruenge");
  assert.ok(!finde(panel, '[data-at="hand"]'));
  assert.ok(finde(panel, '[data-aktion="at-fremd-an"]'), "anderes Cover gehört zu den Sprüngen");
  await klick(panel, '[data-aktion="at-start"]');
  start = aufrufe.filter((a) => a.aktion === "start").pop();
  assert.equal(start.umfang, "spruenge");
});

test("Fahrzeiten zurücksetzen: in der Messfahrt, fragt nach, leert auch das offene Formular", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "nein", fahrzeit_auf_s: 40, fahrzeit_zu_s: 38 },
    standardposition: 100, kontakte: [], fensterzustaende: [], modi: [],
  };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/antriebstest") { aufrufe.push(msg); return { ok: true }; }
    return ursprung(msg);
  };
  const fragen = [];
  let antwort = false;
  window.confirm = (text) => { fragen.push(text); return antwort; };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  await klick(panel, '[data-aktion="at-fahrzeiten-leeren"]');
  assert.equal(fragen.length, 1);
  const leeren = () => aufrufe.filter((a) => a.type === "shuttermind/antriebstest");
  assert.ok(!leeren().length, "abgelehnt: nichts passiert");
  antwort = true;
  await klick(panel, '[data-aktion="at-fahrzeiten-leeren"]');
  assert.equal(leeren()[0].aktion, "fahrzeiten_leeren");
  assert.equal(panel._entwurf.cover.fahrzeit_auf_s, null);
  assert.equal(panel._entwurf.cover.fahrstatus, null, "ohne Fahrstatus wieder offen (Pflicht)");
  assert.equal(finde(panel, '[data-aktion="at-fahrzeiten-leeren"]'), null, "nichts mehr zurückzusetzen");
  window.confirm = () => true;
});

test("Protokoll im Reiter Testen zeigt die Einträge des Sensors, neueste zuerst", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "ja" },
    standardposition: 100, kontakte: [], fensterzustaende: [], modi: [],
  };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  assert.match(root(panel).textContent, /nicht gespeichert oder geladen/);
  panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_protokoll": { state: "x", attributes: { anzahl: 2, eintraege: [
    { zeit: "2026-11-27T14:02:00+00:00", text: "Handbedienung erkannt: closed (0 %)", stufe: "info" },
    { zeit: "2026-11-27T14:01:00+00:00", text: "Cover: open (100 %) -> closed (0 %)", stufe: "warning" },
  ] } } } };
  await warte();
  const text = root(panel).textContent;
  assert.ok(text.indexOf("Handbedienung erkannt") < text.indexOf("Cover: open"), "neueste zuerst");
  assert.ok(finde(panel, ".protokoll-zeile.warn-text"));
});

test("Übersicht: Etikett Probebetrieb/Aktiv folgt dem echten Schalter, nicht dem Startwert", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, testbetrieb: true, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  const etikett = () => finde(panel, ".rk-kopf .etikett").textContent.trim();
  assert.equal(etikett(), "Probebetrieb", "ohne Schalter: der Startwert");
  panel.hass = { ...hass, states: { ...hass.states, "switch.buro_og_testbetrieb": { state: "off", attributes: {} } } };
  await warte();
  assert.equal(etikett(), "Aktiv", "Schalter aus: aktiv, obwohl der Startwert „Probebetrieb“ sagt");
  panel.hass = { ...hass, states: { ...hass.states, "switch.buro_og_testbetrieb": { state: "on", attributes: {} } } };
  await warte();
  assert.equal(etikett(), "Probebetrieb");
});

test("Übersicht: Entitäten kommen aus der Registry und stimmen auch nach einer Umbenennung", async () => {
  // Der Rollladen heißt jetzt „Arbeitszimmer“, seine Entitäten tragen aber noch die alte ID „buero“
  const daten = { name: "Arbeitszimmer", cover: { entity_id: "cover.buero" }, standardposition: 100, testbetrieb: true, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten, entitaeten: { testbetrieb: "switch.buero_testbetrieb", status: "sensor.buero_status" } }] });
  await warte();
  panel.hass = { ...hass, states: { ...hass.states,
    "switch.buero_testbetrieb": { state: "off", attributes: {} },
    "sensor.buero_status": { state: "0 %: Zeit: Zufahren", attributes: {} } } };
  await warte();
  assert.equal(finde(panel, ".rk-kopf .etikett").textContent.trim(), "Aktiv", "Schalter aus der Registry, nicht aus dem Namen geraten");
  assert.match(root(panel).textContent, /0 %: Zeit: Zufahren/);
});

test("Cover wechseln: Prüfliste zum alten Antrieb, Antriebswerte leeren, Probebetrieb vorausgewählt", async () => {
  const daten = JSON.parse(fs.readFileSync(path.join(hier, "payload_neu.json"), "utf8"));
  daten.cover = { ...daten.cover, entity_id: "cover.alt", fahrzeit_auf_s: 31, invertiert: true, stopp: "ja", meldeverzoegerung_s: 2 };
  const { panel, aufrufe } = neuesPanel({ liste: [{ id: "a", daten }], speichernAntwort: { ok: true, id: "a" } });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  assert.equal(finde(panel, ".cover-wechsel"), null, "ohne Wechsel kein Hinweis");
  await eingabe(panel, "cover.entity_id", "cover.neu");
  const text = finde(panel, ".cover-wechsel").textContent;
  assert.match(text, /cover\.alt/);
  assert.match(text, /Fahrzeit auf: 31 Sek/);
  assert.match(text, /Richtung invertiert/);
  assert.match(text, /Stopp möglich: Ja/);
  await klick(panel, '[data-aktion="fahrzeiten-leeren"]');
  const danach = finde(panel, ".cover-wechsel").textContent;
  assert.doesNotMatch(danach, /Fahrzeit auf|Stopp möglich|Verzögerung/);
  assert.match(danach, /Richtung invertiert/, "die Richtung gehört zur Montage, nicht zu den Antriebswerten");
  assert.ok(!finde(panel, '[data-aktion="fahrzeiten-leeren"]'), "nichts mehr zu leeren");
  assert.ok(finde(panel, '[data-aktion="test-nach-wechsel"]').checked);
  await klick(panel, '[data-aktion="speichern"]');
  const s = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.equal(s.testbetrieb_ein, true);
  assert.equal(s.daten.cover.fahrzeit_auf_s, null);
  assert.equal(s.daten.cover.stopp, null);
  assert.equal(s.daten.cover.meldeverzoegerung_s, null);
  assert.equal(s.daten.cover.invertiert, true);
});

function mitGruppen(gruppen) {
  const daten = { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "a", daten, entitaeten: {} }] });
  const original = hass.callWS;
  const dienste = [];
  hass.callService = (...args) => dienste.push(args);
  hass.states["button.dach_zu"] = { state: "unknown", attributes: { shuttermind_gruppe: "dach", shuttermind_rolle: "zu" } };
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/zentrale") return { einstellungen: { gruppen } };
    if (msg.type.startsWith("shuttermind/gruppe_")) {
      aufrufe.push(msg);
      return { ok: true, id: "x" };
    }
    return original(msg);
  };
  return { panel, aufrufe, dienste };
}

test("Gruppen: anlegen mit Mitglied und Sperr-Regel", async () => {
  const { panel, aufrufe } = mitGruppen([]);
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"]');
  panel._entwurf.name = "Dach";
  await klick(panel, '[data-aktion="gruppe-mitglied"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  await klick(panel, '[data-aktion="regel-neu"]');
  panel._entwurf.modi[0].einstellungen.art = "sperre";
  await klick(panel, '[data-aktion="gruppe-speichern"]');
  const gesendet = aufrufe.find((m) => m.type === "shuttermind/gruppe_speichern").gruppe;
  assert.equal(gesendet.name, "Dach");
  assert.deepEqual(gesendet.rollladen, ["a"]);
  assert.equal(gesendet.regeln[0].einstellungen.art, "sperre");
  panel.remove();
});

test("Gruppen: Karte auf der Übersicht mit Mitgliedern, Löschen und Abschalten einer Regel am Rollladen", async () => {
  const regel = { id: "r1", typ: "begrenzer", name: "Frost", einstellungen: { art: "sperre" } };
  const { panel, aufrufe } = mitGruppen([
    { id: "dach", name: "Dach", rollladen: ["a"], regeln: [regel] },
    { id: "alle", name: "Alle", rollladen: [], regeln: [] },
  ]);
  await warte();
  const karten = [...root(panel).querySelectorAll(".gruppen-karte")];
  assert.deepEqual(karten.map((k) => k.querySelector("h3").textContent), ["👥 Alle", "👥 Dach"], "nach ABC");
  assert.match(karten[1].textContent, /Büro/, "enthaltene Rollläden statt Bedienung");
  const badges = [...karten[1].querySelectorAll(".gruppen-modi .chip.chip-gruppe")];
  assert.deepEqual(badges.map((b) => b.textContent), ["🚧 Frost"], "Modi als violette Badges");
  assert.ok(!karten[0].querySelector(".gruppen-modi"), "ohne Modi keine leere Zeile");
  assert.ok(!/gemeinsamer Modus/.test(karten[1].textContent), "statt Text");
  assert.match(karten[0].textContent, /Noch keine Rollläden/);
  assert.ok(!finde(panel, '[data-aktion="gruppe-bedienen"]'), "keine Bedientasten mehr");
  assert.ok(karten[1].querySelector('[data-aktion="gruppe-bearbeiten"][data-id="dach"]'));
  const block = finde(panel, ".gruppen-karte").closest(".karte.block");
  assert.ok(block.querySelector('.block-kopf [data-aktion="gruppe-bearbeiten"]:not([data-id])'), "+ Gruppe oben im Block");

  const bestaetigen = window.confirm;
  let frage = "";
  window.confirm = (t) => { frage = t; return true; };
  await klick(panel, '[data-aktion="gruppe-loeschen-liste"][data-id="alle"]');
  window.confirm = bestaetigen;
  assert.match(frage, /Alle/);
  assert.deepEqual(aufrufe.filter((a) => a.type === "shuttermind/gruppe_loeschen").map((a) => a.gruppe_id), ["alle"]);

  await klick(panel, '[data-aktion="bearbeiten"]');
  const haken = finde(panel, '[data-gr="aus"]');
  haken.checked = false;
  haken.dispatchEvent(new Event("change"));
  assert.deepEqual(panel._entwurf.gruppen_regeln, { g_dach_r1: { aus: true } });
  panel.remove();
});

test("Übersicht: Rollläden im Block mit „+ Rollladen“ oben, Karten nach ABC", async () => {
  const roh = (id, name) => ({ id, daten: { name, cover: { entity_id: `cover.${id}` }, kontakte: [], fensterzustaende: [], modi: [] }, entitaeten: {} });
  const { panel } = neuesPanel({ liste: [roh("z", "Zimmer 10"), roh("b", "Bad"), roh("k", "Zimmer 2")] });
  await warte();
  const block = finde(panel, ".rollladen-karte:not(.gruppen-karte)").closest(".karte.block");
  assert.ok(block.querySelector('.block-kopf [data-aktion="assistent"]'), "+ Rollladen oben im Block");
  assert.equal(root(panel).querySelectorAll('[data-aktion="assistent"]').length, 1, "nicht zusätzlich in der Kopfzeile");
  const namen = [...block.querySelectorAll(".rollladen-karte h3")].map((h) => h.textContent.trim());
  assert.equal(namen.length, 3);
  assert.ok(namen.findIndex((n) => n.includes("Bad")) < namen.findIndex((n) => n.includes("Zimmer 2")));
  assert.ok(namen.findIndex((n) => n.includes("Zimmer 2")) < namen.findIndex((n) => n.includes("Zimmer 10")), "Zahlen natürlich sortiert");
  panel.remove();
});

test("Gruppen: Mitglieder auf der Karte nach ABC", async () => {
  const roh = (id, name) => ({ id, daten: { name, cover: { entity_id: `cover.${id}` }, kontakte: [], fensterzustaende: [], modi: [] }, entitaeten: {} });
  const { panel, hass } = neuesPanel({ liste: [roh("z", "Zimmer"), roh("b", "Bad")] });
  const original = hass.callWS;
  hass.callWS = async (msg) => (msg.type === "shuttermind/zentrale" ? { einstellungen: { gruppen: [{ id: "g", name: "G", rollladen: ["z", "b"], regeln: [] }] } } : original(msg));
  await panel._laden();
  await warte();
  const chips = [...finde(panel, ".gruppen-karte").querySelectorAll(".chip")].map((c) => c.textContent);
  assert.deepEqual(chips, ["Bad", "Zimmer"]);
  panel.remove();
});

test("Helligkeitsverlauf: schiebt zu „jetzt“ und behält die vom Nutzer gewählte Stelle", async () => {
  const { panel } = neuesPanel();
  await warte();
  const ereignisse = {};
  const linie = { getAttribute: () => "360", closest: () => ({ viewBox: { baseVal: { width: 720 } }, getBoundingClientRect: () => ({ width: 600 }) }) };
  const kasten = { clientWidth: 300, scrollLeft: 0, querySelector: () => linie, addEventListener: (name, fn) => { ereignisse[name] = fn; } };
  const wurzel = panel._root;
  panel._root = { querySelector: () => kasten };
  panel._hvSchieben();
  assert.equal(kasten.scrollLeft, 150, "jetzt (Mitte von 600 px) steht in der Mitte der 300 px");
  kasten.scrollLeft = 40;
  ereignisse.scroll();
  kasten.scrollLeft = 0; // neu gezeichnet
  panel._hvSchieben();
  assert.equal(kasten.scrollLeft, 40);
  panel._hvTag = 1; // anderer Tag: wieder zu „jetzt“ bzw. an den Anfang
  kasten.scrollLeft = 0;
  panel._hvSchieben();
  assert.equal(kasten.scrollLeft, 150);
  panel._root = wurzel;
  panel.remove();
});

// --- Einrichtungsassistent --------------------------------------------------------------------------------------

const modusArten = (p) => p._entwurf.modi.map((m) => m.typ);
const gespeichert = (aufrufe) => aufrufe.find((m) => m.type === "shuttermind/speichern").daten;

async function asAntrieb(panel, name = "Wohnen") {
  await eingabe(panel, "cover.entity_id", "cover.buero");
  await eingabe(panel, "standardposition", 100);
  await eingabe(panel, "name", name);
  await klick(panel, '[data-aktion="as-weiter"]');
}

test("Assistent: neue Modi reihen sich an ihrem üblichen Platz ein", () => {
  const modi = [];
  for (const typ of ["zeit", "schlummer", "sonderzeitraum", "wetterschutz", "manuell", "hitzeschutz", "begrenzer"]) {
    modul.modusEinreihen(modi, { typ });
  }
  assert.deepEqual(modi.map((m) => m.typ), ["begrenzer", "wetterschutz", "manuell", "sonderzeitraum", "schlummer", "zeit", "hitzeschutz"]);
});

test("Warnung: ein aktiv auffahrender Zeit-Modus über dem Hitzeschutz verdeckt ihn", () => {
  const zeit = (aktiv) => ({ typ: "zeit", einstellungen: { plaene: { winter: { aktiv: true, auffahren: { aktiv } } } } });
  const hitze = { typ: "hitzeschutz" };
  assert.equal(modul.hitzeVerdeckt([zeit(true), hitze]), true);
  assert.equal(modul.hitzeVerdeckt([zeit(false), hitze]), false);
  assert.equal(modul.hitzeVerdeckt([hitze, zeit(true)]), false);
  assert.equal(modul.hitzeVerdeckt([zeit(true)]), false);
});

test("Assistent: Weiter verlangt Cover und Name; ohne Assistent geht es zum leeren Formular", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  assert.doesNotMatch(text2(panel), /Wie „/, "ohne vorhandene Rollläden keine Vorlage");
  await klick(panel, '[data-aktion="as-start"]');
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte einen Namen eintragen/);
  assert.equal(panel._as.schritt, "antrieb");
  await klick(panel, '[data-aktion="as-zurueck"]');
  await klick(panel, '[data-aktion="neu"]');
  assert.equal(panel._ansicht, "bearbeiten");
  panel.remove();
});

test("Assistent: geführte Fragen legen Kontakt und Modi an und speichern erst am Ende", async () => {
  const { panel, aufrufe } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  await klick(panel, '[data-aktion="as-start"]');
  await asAntrieb(panel);
  await klick(panel, '[data-aktion="as-ja"]'); // Fenster
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte den Sensor wählen/);
  await eingabe(panel, "kontakte.0.entity_id", "binary_sensor.buero_fenster");
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte noch ausfüllen: Position bei „Offen“/);
  await eingabe(panel, "fensterzustaende.0.verhalten.wert", 100);
  await klick(panel, '[data-aktion="as-weiter"]');
  await klick(panel, '[data-aktion="as-ja"]'); // Zeit
  assert.equal(panel._entwurf.modi[0].einstellungen.plaene.winter.auffahren.aktiv, false, "wie im Editor: „Selbst auffahren (statt Standardposition)“ ist aus");
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte noch ausfüllen: Winter: Position beim Zufahren/);
  await eingabe(panel, "modi.0.einstellungen.plaene.winter.zufahren.position", 0);
  await klick(panel, '[data-aktion="as-weiter"]');
  await klick(panel, '[data-aktion="as-ja"]'); // Manuell
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /in der Früh zubleiben/);
  await klick(panel, '[data-aktion="as-ja"]'); // Schlummermodus
  await klick(panel, '[data-aktion="as-nein"]');
  assert.deepEqual(modusArten(panel), ["manuell", "zeit"], "Nein nimmt den Modus wieder heraus");
  await klick(panel, '[data-aktion="as-ja"]');
  const k = modusArten(panel).indexOf("schlummer");
  for (const plan of ["winter", "sommer"]) await eingabe(panel, `modi.${k}.einstellungen.plaene.${plan}.position`, 0);
  await klick(panel, '[data-aktion="as-weiter"]');
  await klick(panel, '[data-aktion="as-ja"]'); // Hitze
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte noch ausfüllen: Position beim Zufahren/);
  await eingabe(panel, `modi.${modusArten(panel).indexOf("hitzeschutz")}.einstellungen.position`, 5);
  await klick(panel, '[data-aktion="as-weiter"]');
  await klick(panel, '[data-aktion="as-ja"]'); // Wetter
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /mindestens einen Auslöser/);
  await eingabe(panel, `modi.${modusArten(panel).indexOf("wetterschutz")}.einstellungen.ausloeser.1.aktiv`, true);
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte noch ausfüllen: Sturm: Position/);
  await eingabe(panel, `modi.${modusArten(panel).indexOf("wetterschutz")}.einstellungen.ausloeser.1.position`, 100);
  await klick(panel, '[data-aktion="as-weiter"]');
  await klick(panel, '[data-aktion="as-begrenzer"][data-wert="grenzen"]');
  await klick(panel, '[data-aktion="as-begrenzer"][data-wert="sperre"]');
  await klick(panel, '[data-aktion="as-begrenzer"][data-wert="fest"]');
  assert.match(text2(panel), /nach dem Anlegen ein- oder ausgeschaltet/);
  const startwerte = () => panel._entwurf.modi.filter((m) => m.typ === "begrenzer").map((m) => m.start_an);
  assert.deepEqual(startwerte(), [true, true, false], "Haustier und Frost ein, Schlafen aus");
  const haustier = panel._entwurf.modi.findIndex((m) => m.name === "Haustierschutz");
  await klick(panel, `[data-aktion="as-start-an"][data-i="${haustier}"][data-wert="aus"]`);
  assert.deepEqual(startwerte(), [false, true, false]);
  await klick(panel, '[data-aktion="as-weiter"]');
  await klick(panel, '[data-aktion="as-sonder"]');
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Bitte noch ausfüllen: Uhrzeit „von“, Uhrzeit „bis“, Position im Zeitfenster/);
  const so = modusArten(panel).indexOf("sonderzeitraum");
  await eingabe(panel, `modi.${so}.einstellungen.von.wert`, "16:00");
  await eingabe(panel, `modi.${so}.einstellungen.bis.wert`, "00:00");
  await eingabe(panel, `modi.${so}.einstellungen.position`, 100);
  await klick(panel, '[data-aktion="as-weiter"]');
  const reihe = ["begrenzer", "begrenzer", "begrenzer", "wetterschutz", "manuell", "sonderzeitraum", "schlummer", "zeit", "hitzeschutz"];
  assert.deepEqual(modusArten(panel), reihe);
  await klick(panel, '[data-aktion="as-tausch"][data-i="4"][title="Nach oben"]');
  assert.deepEqual(modusArten(panel).slice(3, 5), ["manuell", "wetterschutz"]);
  // ziehen: oberster Modus am Griff packen und ganz nach unten ziehen
  const erster = modusArten(panel)[0];
  finde(panel, '[data-rf-griff="0"][data-rf-art="modi"]').dispatchEvent(new window.MouseEvent("pointerdown", { bubbles: true, cancelable: true }));
  window.dispatchEvent(new window.MouseEvent("pointermove", { clientY: 5000 }));
  window.dispatchEvent(new window.MouseEvent("pointerup", {}));
  await warte();
  assert.equal(modusArten(panel).at(-1), erster, "der erste Modus steht nach dem Ziehen ganz unten");
  // und wieder zurück nach oben
  const letzter = modusArten(panel).length - 1;
  finde(panel, `[data-rf-griff="${letzter}"][data-rf-art="modi"]`).dispatchEvent(new window.MouseEvent("pointerdown", { bubbles: true, cancelable: true }));
  window.dispatchEvent(new window.MouseEvent("pointermove", { clientY: -5000 }));
  window.dispatchEvent(new window.MouseEvent("pointerup", {}));
  await warte();
  assert.equal(modusArten(panel)[0], erster);
  await klick(panel, '[data-aktion="as-weiter"]');
  assert.match(text2(panel), /Passt alles\?/);
  assert.ok(!aufrufe.some((m) => m.type === "shuttermind/speichern"), "vorher wird nichts gespeichert");
  await klick(panel, '[data-aktion="as-anlegen"]');
  const d = gespeichert(aufrufe);
  assert.equal(d.name, "Wohnen");
  assert.equal(d.testbetrieb, true);
  assert.deepEqual(d.kontakte.map((k) => k.entity_id), ["binary_sensor.buero_fenster"]);
  assert.deepEqual(d.modi.map((m) => m.typ), [...reihe.slice(0, 3), "manuell", "wetterschutz", ...reihe.slice(5)]);
  assert.deepEqual(d.modi.filter((m) => m.typ === "begrenzer").map((m) => m.start_an), [false, true, false]);
  fs.writeFileSync(path.join(hier, "payload_assistent_leer.json"), JSON.stringify(d, null, 2));
  assert.match(text2(panel), /ist angelegt/);
  panel.remove();
});

function vorlage() {
  const zeit = modul.leererModus("zeit", []);
  zeit.einstellungen.plaene.winter.zufahren.position = 0;
  const manuell = modul.leererModus("manuell", ["zeit"]);
  manuell.einstellungen.wandschalter = [{ id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: "event.zu" }];
  const hitze = modul.leererModus("hitzeschutz", ["zeit", "manuell"]);
  hitze.einstellungen.position = 5;
  hitze.einstellungen.innen_temp_entity = "sensor.buero_temp";
  hitze.einstellungen.geometrie.ausrichtung = 212;
  const begrenzer = modul.leererModus("begrenzer", []);
  begrenzer.einstellungen.min_position = 15;
  begrenzer.einstellungen.bedingung = { verknuepfung: "und", konditionen: [{ ...modul.neueKondition([]), entity_id: "binary_sensor.katze" }] };
  hitze.fenster_verhalten.pro_zustand.offen = { aktion: "ignorieren", wert: null };
  return {
    ...modul.leererRollladen(),
    name: "Büro",
    cover: { ...modul.leererRollladen().cover, entity_id: "cover.alt", fahrzeit_auf_s: 33 },
    kontakte: [{ id: "f", name: "Fenster", entity_id: "binary_sensor.buero_fenster", typ: "kontakt" }],
    fensterzustaende: [{ id: "offen", name: "Offen", verknuepfung: "und", bedingungen: [{ kontakt_id: "f", ist: "offen" }], verhalten: { aktion: "position", wert: 100 } }],
    modi: [manuell, begrenzer, hitze, zeit],
    gruppen_regeln: { g_x: { aus: true } },
  };
}

test("Assistent: Kopie ersetzt Raum-Entitäten, Weglassen räumt vollständig auf", () => {
  const alle = modul.raumEntitaeten(vorlage()).map((x) => x.entity_id).sort();
  assert.deepEqual(alle, ["binary_sensor.buero_fenster", "binary_sensor.katze", "event.auf", "event.zu", "sensor.buero_temp"]);
  const original = vorlage();
  const d = modul.kopieAnwenden(original, [], {
    "binary_sensor.buero_fenster": null, "binary_sensor.katze": null, "event.auf": null, "event.zu": null, "sensor.buero_temp": "sensor.wohnen_temp",
  });
  assert.deepEqual(d.kontakte, []);
  assert.deepEqual(d.fensterzustaende, []);
  assert.deepEqual(d.modi.find((m) => m.typ === "hitzeschutz").fenster_verhalten.pro_zustand, {});
  assert.equal(d.modi.find((m) => m.typ === "hitzeschutz").einstellungen.innen_temp_entity, "sensor.wohnen_temp");
  assert.deepEqual(d.modi.find((m) => m.typ === "manuell").einstellungen.wandschalter, []);
  assert.equal(d.modi.find((m) => m.typ === "begrenzer").einstellungen.bedingung, null);
  assert.equal(d.gruppen_regeln, undefined);
  assert.equal(original.kontakte.length, 1, "die Vorlage bleibt unverändert");
});

test("Assistent: Kopie eines Rollladens übernimmt gewählte Modi, aber weder Antrieb noch Sensoren ungefragt", async () => {
  const { panel, aufrufe } = neuesPanel({ liste: [{ id: "a", daten: vorlage() }] });
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  await klick(panel, '[data-aktion="as-start"][data-wert="a"]');
  assert.equal(panel._entwurf.cover.entity_id, "");
  assert.equal(panel._entwurf.cover.fahrzeit_auf_s, null);
  await asAntrieb(panel);
  const weiter = () => klick(panel, '[data-aktion="as-weiter"]');
  const wahl = (art, id) => klick(panel, `[data-aktion="${art}"][data-id="${id}"]`);
  const gedrueckt = (art) => finde(panel, `[data-aktion="${art}"]`).getAttribute("aria-pressed");

  assert.equal(panel._as.schritt, "fenster", "dieselben Schritte wie bei den geführten Fragen");
  assert.equal(gedrueckt("as-ja"), "true");
  const sensorFeld = () => finde(panel, 'input[data-pfad="kontakte.0.entity_id"]').value;
  assert.equal(sensorFeld(), "", "ohne Entscheidung oben bleibt das Feld unten leer");
  await weiter();
  assert.match(text2(panel), /Noch 1 aus der Vorlage ohne Angabe/);
  await wahl("as-vorlage", "binary_sensor.buero_fenster");
  assert.equal(sensorFeld(), "binary_sensor.buero_fenster");
  await weiter();
  assert.equal(panel._as.schritt, "zeit");
  assert.equal(gedrueckt("as-ja"), "true");
  await weiter();

  // Manuell: Wahl oben wird auch im Feld der Karte gezeigt
  await wahl("as-weglassen", "event.auf");
  const feld = finde(panel, '[data-as="zuordnung"][data-id="event.zu"]');
  feld.value = "event.wohnen_zu";
  feld.dispatchEvent(new Event("change"));
  const felder = [...root(panel).querySelectorAll("input[data-pfad$='_entity']")].map((x) => x.value);
  assert.ok(felder.includes("event.wohnen_zu") && !felder.includes("event.zu") && !felder.includes("event.auf"), felder.join());
  await weiter();

  // Schlummermodus fehlt in der Vorlage: „Nein“ steht schon
  assert.equal(panel._as.schritt, "schlummer");
  assert.equal(gedrueckt("as-nein"), "true");
  await weiter();

  // Hitzeschutz: Nein und wieder Ja holt den Stand der Vorlage zurück
  const vorher = JSON.stringify(panel._entwurf.modi);
  await klick(panel, '[data-aktion="as-nein"]');
  await klick(panel, '[data-aktion="as-ja"]');
  assert.equal(JSON.stringify(panel._entwurf.modi), vorher);
  assert.equal(panel._entwurf.modi.find((m) => m.typ === "hitzeschutz").einstellungen.geometrie.ausrichtung, null);
  assert.match(text2(panel), /Fensterbreite/);
  await wahl("as-vorlage", "sensor.buero_temp");
  await weiter();
  await weiter(); // Wetter: nicht in der Vorlage

  assert.equal(panel._as.schritt, "begrenzer");
  await klick(panel, '[data-aktion="as-modus-weg"]');
  await weiter();
  await weiter(); // Sonderzeiträume
  await weiter(); // Reihenfolge
  await klick(panel, '[data-aktion="as-anlegen"]');
  const d = gespeichert(aufrufe);
  assert.deepEqual(d.modi.map((m) => m.typ), ["manuell", "hitzeschutz", "zeit"]);
  assert.equal(d.cover.entity_id, "cover.buero");
  const w = d.modi[0].einstellungen.wandschalter[0];
  assert.deepEqual([w.auf_entity, w.zu_entity], [null, "event.wohnen_zu"]);
  fs.writeFileSync(path.join(hier, "payload_assistent_kopie.json"), JSON.stringify(d, null, 2));
  panel.remove();
});

test("Zeit-Modus: freie Tage sind nach dem Sonnenstand vorbelegt, morgens passen die Werte beim Umschalten", async () => {
  const plan = modul.leereZeitEinstellungen().plaene.winter;
  assert.deepEqual([plan.auffahren.frei.zeitpunkt.art, plan.auffahren.frei.zeitpunkt.wert], ["sonne", "goldenHourDawnStart"]);
  assert.deepEqual([plan.zufahren.zeitpunkt.wert, plan.zufahren.position, plan.auffahren.position], ["blueHourDuskEnd", null, null]);
  const zeit = modul.leererModus("zeit", []);
  zeit.einstellungen.plaene.winter.auffahren.frei.art = "spaeter";
  const { panel } = neuesPanel({ liste: [{ id: "a", daten: { ...modul.leererRollladen(), name: "Z", modi: [zeit] } }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  panel._waehleModus(0);
  const pfad = "modi.0.einstellungen.plaene.winter.auffahren.zeitpunkt";
  await eingabe(panel, `${pfad}.art`, "uhrzeit");
  assert.equal(panel._entwurf.modi[0].einstellungen.plaene.winter.auffahren.zeitpunkt.wert, "09:00");
  await eingabe(panel, `${pfad}.art`, "sonne");
  assert.equal(panel._entwurf.modi[0].einstellungen.plaene.winter.auffahren.zeitpunkt.wert, "goldenHourDawnEnd");
  panel.remove();
});

test("Hitzeschutz: Eingaben stehen je Thema in einer Zeile", async () => {
  const hitze = modul.leererModus("hitzeschutz", []);
  const { panel } = neuesPanel({ liste: [{ id: "a", daten: { ...modul.leererRollladen(), name: "H", modi: [hitze] } }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  panel._waehleModus(0);
  const zeile = (feld) => finde(panel, `[data-pfad="modi.0.einstellungen.${feld}"]`).closest(".raster");
  const reihen = [["zu_klarheit", "verzoegerung_zu_min"], ["auf_klarheit", "verzoegerung_auf_min"], ["innen_temp_entity"], ["schwelle_innen", "halten_innen"], ["schwelle_aussen", "halten_aussen"]];
  for (const [erstes, ...rest] of reihen) for (const feld of rest) assert.equal(zeile(feld), zeile(erstes), feld);
  assert.equal(new Set(reihen.map(([f]) => zeile(f))).size, reihen.length, "jedes Thema hat seine eigene Zeile");
  panel.remove();
});

test("Schlummermodus-Zeitpunkt: Wechsel auf feste Uhrzeit setzt eine Uhrzeit", async () => {
  const schlummer = modul.leererModus("schlummer", []);
  const { panel } = neuesPanel({ liste: [{ id: "a", daten: { ...modul.leererRollladen(), name: "K", modi: [schlummer] } }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  panel._waehleModus(0);
  await eingabe(panel, "modi.0.einstellungen.plaene.sommer.zeitpunkte.0.art", "uhrzeit");
  assert.equal(panel._entwurf.modi[0].einstellungen.plaene.sommer.zeitpunkte[0].wert, "09:00"); // war ein Morgen-Ereignis
  const e = () => panel._entwurf.modi[0].einstellungen;
  e().plaene.sommer.zeitpunkte[0] = { art: "uhrzeit", wert: "20:00" };
  panel._zeichne();
  await eingabe(panel, "modi.0.einstellungen.plaene.sommer.zeitpunkte.0.art", "sonne");
  assert.equal(e().plaene.sommer.zeitpunkte[0].wert, "blueHourDuskStart");
  await klick(panel, '[data-aktion="latch-ende"]');
  await eingabe(panel, "modi.0.einstellungen.ende.art", "sonne");
  assert.equal(e().ende.wert, "goldenHourDawnEnd", "das automatische Ende bleibt am Morgen");
  await eingabe(panel, "modi.0.einstellungen.ende.art", "uhrzeit");
  assert.equal(e().ende.wert, "08:00");
  panel.remove();
});

test("Kopie: teilweise weggelassene „und“-Bedingungen werden gemeldet", () => {
  const entwurf = {
    kontakte: [{ id: "k1", entity_id: "binary_sensor.a" }, { id: "k2", entity_id: "binary_sensor.b" }],
    fensterzustaende: [{ id: "z", name: "Gekippt", verknuepfung: "und", bedingungen: [{ kontakt_id: "k1" }, { kontakt_id: "k2" }] },
      { id: "o", name: "Offen", verknuepfung: "oder", bedingungen: [{ kontakt_id: "k1" }, { kontakt_id: "k2" }] }],
    modi: [{ id: "m", name: "Katze", einstellungen: { bedingung: { verknuepfung: "und", konditionen: [{ entity_id: "binary_sensor.a" }, { entity_id: "binary_sensor.c" }] } } }],
  };
  assert.deepEqual(modul.abgeschwaecht(entwurf, [], { "binary_sensor.a": null }), ["Fensterzustand „Gekippt“", "Bedingung bei „Katze“"]);
  assert.deepEqual(modul.abgeschwaecht(entwurf, ["m"], {}), []);
});

test("Nach dem Speichern: Abfrage nur bei Abweichung; Ja fährt, Nein nicht", async () => {
  for (const [knopf, faehrt] of [["anfahrt-ja", true], ["anfahrt-nein", false]]) {
    const { panel, aufrufe } = neuesPanel({ liste: [JSON.parse(JSON.stringify(BESTEHEND))], abweichung: { position: 100, ziel: 40, pause: true } });
    await warte();
    await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
    await klick(panel, '[data-aktion="speichern"]');
    await warte();
    assert.match(finde(panel, "[data-anfahrt]").textContent, /steht auf 100 %, die Automatik will 40 %\. Jetzt dorthin fahren\? Die manuelle Pause wird dafür beendet\./);
    await klick(panel, `[data-aktion="${knopf}"]`);
    await warte();
    assert.equal(finde(panel, "[data-anfahrt]"), null);
    assert.equal(aufrufe.some((a) => a.type === "shuttermind/anfahren" && a.rollladen_id === "buero_og"), faehrt);
  }
});

test("Nach dem Speichern: ohne Abweichung keine Abfrage", async () => {
  const { panel, aufrufe } = neuesPanel({ liste: [JSON.parse(JSON.stringify(BESTEHEND))] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="speichern"]');
  await warte();
  assert.ok(aufrufe.some((a) => a.type === "shuttermind/abweichung"));
  assert.equal(finde(panel, "[data-anfahrt]"), null);
});

test("Modus: „Wie bestätigen“ erscheint erst mit einer Bestätigung und wird gespeichert", async () => {
  const { panel, aufrufe } = neuesPanel({ liste: [JSON.parse(JSON.stringify(BESTEHEND))] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"][data-id="buero_og"]');
  await klick(panel, '[data-aktion="tab"][data-tab="modi"]');
  panel._waehleModus(0);
  assert.equal(finde(panel, '[data-pfad="modi.0.karte_bestaetigen_art"]'), null);
  await eingabe(panel, "modi.0.karte_bestaetigen", "aus");
  await eingabe(panel, "modi.0.karte_bestaetigen_art", "beides");
  await klick(panel, '[data-aktion="speichern"]');
  const m = aufrufe.find((a) => a.type === "shuttermind/speichern").daten.modi[0];
  assert.equal(m.karte_bestaetigen, "aus");
  assert.equal(m.karte_bestaetigen_art, "beides");
});

test("Übersicht: Rollläden stehen alphabetisch, Umlaute wie im Deutschen", async () => {
  const eintrag = (name) => ({ id: name, daten: { name, cover: { entity_id: "cover.buero" }, modi: [] } });
  const { panel } = neuesPanel({ liste: ["Küche OG", "Büro OG", "Zimmer 10", "Zimmer 2", "Äußeres", "Bad OG"].map(eintrag) });
  await warte();
  assert.deepEqual(panel._liste.map((r) => r.daten.name), ["Äußeres", "Bad OG", "Büro OG", "Küche OG", "Zimmer 2", "Zimmer 10"]);
  const text = root(panel).textContent;
  assert.ok(text.indexOf("Bad OG") < text.indexOf("Büro OG") && text.indexOf("Büro OG") < text.indexOf("Küche OG"));
  panel.remove();
});

test("Assistent: Kopie ohne Fensterkontakt speichert keine Regeln für fehlende Fensterzustände", async () => {
  const daten = vorlage();
  daten.modi = daten.modi.filter((m) => m.typ === "zeit" || m.typ === "hitzeschutz");
  const plan = daten.modi.find((m) => m.typ === "zeit").einstellungen.plaene.winter;
  plan.fenster_verhalten = { standard: { aktion: "standard", wert: null }, pro_zustand: { offen: { aktion: "position", wert: 50 } } };
  const { panel, aufrufe } = neuesPanel({ liste: [{ id: "a", daten }] });
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  await klick(panel, '[data-aktion="as-start"][data-wert="a"]');
  await asAntrieb(panel);
  assert.equal(panel._as.schritt, "fenster");
  await klick(panel, '[data-aktion="as-nein"]');
  const d = panel._bereinigt(panel._asEndstand());
  assert.deepEqual(d.kontakte, []);
  assert.deepEqual(d.fensterzustaende, []);
  for (const m of d.modi) assert.deepEqual(m.fenster_verhalten.pro_zustand, {}, m.typ);
  assert.deepEqual(d.modi.find((m) => m.typ === "zeit").einstellungen.plaene.winter.fenster_verhalten.pro_zustand, {});
  await klick(panel, '[data-aktion="as-ja"]');
  const zurueck = panel._bereinigt(panel._entwurf);
  assert.ok(zurueck.modi.find((m) => m.typ === "hitzeschutz").fenster_verhalten.pro_zustand.offen, "mit „Ja“ sind die Regeln wieder da");
  assert.equal(aufrufe.some((a) => a.type === "shuttermind/speichern"), false);
  panel.remove();
});

test("Laden ohne Verbindung: verständliche Meldung, kein „Willkommen“, lädt von selbst nach", async () => {
  assert.equal(modul.fehlertext({ type: "result", success: false, error: { code: 3, message: "Connection lost" } }), "Die Verbindung zu Home Assistant war unterbrochen.");
  assert.equal(modul.fehlertext({ code: 3 }), "Fehler 3");
  let weg = true;
  const eintrag = { id: "a", daten: { ...modul.leererRollladen(), name: "Büro" } };
  const panel = document.createElement("shuttermind-panel");
  panel._ladeWarten = [30];
  document.body.appendChild(panel);
  panel.hass = {
    states: {},
    async callWS(msg) {
      if (weg) throw { type: "result", success: false, error: { code: 3, message: "Connection lost" } };
      if (msg.type === "shuttermind/info") return INFO;
      if (msg.type === "shuttermind/liste") return { rollladen: [eintrag] };
      throw new Error("unbekannt " + msg.type);
    },
  };
  await warte();
  assert.match(text2(panel), /Verbindung zu Home Assistant war unterbrochen/);
  assert.doesNotMatch(text2(panel), /object Object|Willkommen bei Shuttermind/);
  assert.ok(finde(panel, '[data-aktion="neu-laden"]'));
  weg = false;
  await new Promise((r) => setTimeout(r, 80));
  assert.match(text2(panel), /Büro/);
  assert.doesNotMatch(text2(panel), /Laden fehlgeschlagen/);
  panel.remove();
});

test("Assistent: Antriebswerte im ersten Schritt, Handbedienung sichtbar und nicht aus der Vorlage kopiert", async () => {
  const daten = vorlage();
  daten.cover.handbedienung = "befehle";
  const { panel } = neuesPanel({ liste: [{ id: "a", daten }] });
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  await klick(panel, '[data-aktion="as-start"][data-wert="a"]');
  assert.equal(panel._as.schritt, "antrieb");
  const auswahl = finde(panel, '[data-pfad="cover.handbedienung"]');
  assert.equal(auswahl.value, "", "bleibt offen, bis die Messfahrt des neuen Antriebs sie klärt");
  assert.equal(auswahl.closest("details"), null, "ohne Aufklappen sichtbar");
  assert.equal(panel._entwurf.cover.fahrzeit_auf_s, null, "Fahrzeiten werden nicht kopiert");
  const klappe = finde(panel, 'details[data-abschnitt="as-fahren"]');
  assert.equal(klappe.open, false);
  for (const pfad of ["cover.position", "cover.fahrzeit_zu_s", "motorschutz_min", "mindest_abstand_s", "start_wartezeit_s", "cover.invertiert"]) {
    assert.ok(klappe.querySelector(`[data-pfad="${pfad}"]`), pfad);
  }
  assert.equal(root(panel).querySelectorAll('[data-pfad="cover.handbedienung"]').length, 1);
  await eingabe(panel, "motorschutz_min", 7);
  await eingabe(panel, "cover.handbedienung", "rueckmeldung");
  assert.equal(panel._entwurf.motorschutz_min, 7);
  assert.equal(panel._entwurf.cover.handbedienung, "rueckmeldung");
  panel.remove();
});

test("Nachladen nach einem Fehler wirft niemanden aus dem Assistenten; leere Felder werden nicht zu 0", async () => {
  let weg = true;
  const panel = document.createElement("shuttermind-panel");
  panel._ladeWarten = [30];
  document.body.appendChild(panel);
  panel.hass = {
    states: {},
    async callWS(msg) {
      if (weg) throw new Error("weg");
      if (msg.type === "shuttermind/info") return INFO;
      if (msg.type === "shuttermind/liste") return { rollladen: [] };
      throw new Error("unbekannt " + msg.type);
    },
  };
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  const ansicht = panel._ansicht;
  assert.notEqual(ansicht, "liste");
  weg = false;
  await new Promise((r) => setTimeout(r, 80));
  assert.equal(panel._ansicht, ansicht);
  const daten = panel._bereinigt({ ...modul.leererRollladen(), motorschutz_min: "", mindest_abstand_s: "7" });
  assert.equal("motorschutz_min" in daten, false);
  assert.equal(daten.mindest_abstand_s, 7);
  panel.remove();
});

test("Grenze/Sperre: „Mindestposition geht vor“ bleibt nur mit Mindestposition erhalten", () => {
  const e = { ...modul.leereBegrenzerEinstellungen(), min_position: "38", min_vorrang: true };
  modul.bereinigeBegrenzer(e);
  assert.equal(e.min_vorrang, true);
  const ohne = { ...modul.leereBegrenzerEinstellungen(), max_position: "25", min_vorrang: true };
  modul.bereinigeBegrenzer(ohne);
  assert.equal(ohne.min_vorrang, false);
  assert.match(modul.begrenzerText(e), /darf nicht unter 38 % zufahren \(geht vor/);
});

test("Protokoll aller Rollläden: Filter, Suche, Anzeige und CSV", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], fenster_modus: {}, modi: [] };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/protokoll") {
      aufrufe.push(msg);
      return {
        eintraege: [
          { zeit: "2026-12-09T10:00:00+00:00", text: 'Handbedienung "Karte"', stufe: "warning", rollladen: "r1", name: "Büro OG" },
          { zeit: "2026-12-09T09:00:00+00:00", text: "Fahrt auf 40 %", stufe: "info", rollladen: "r1", name: "Büro OG" },
        ],
        abgeschnitten: false, aufbewahrung: 30,
      };
    }
    return ursprung(msg);
  };
  await warte();
  assert.equal(finde(panel, '[data-aktion="protokollbuch"]'), null); // kein Knopf mehr auf der Hauptseite
  await klick(panel, '[data-aktion="zentrale"]');
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/protokoll").length, 0); // geladen wird erst im Reiter
  await klick(panel, '[data-aktion="z-tab"][data-tab="protokoll"]');
  assert.ok(!finde(panel, '[data-z-panel="protokoll"]').hidden);
  assert.ok(finde(panel, '[data-z-panel="allgemein"]').hidden);
  const anfragen = () => aufrufe.filter((a) => a.type === "shuttermind/protokoll");
  const heute = anfragen()[0];
  assert.equal(heute.von, heute.bis); // Standard: heute
  assert.equal(heute.rollladen, undefined);
  assert.match(text2(panel), /Büro OG Handbedienung "Karte"/);
  assert.match(text2(panel), /Aufbewahrt werden 30 Tage/);

  const setze = async (feld, wert) => {
    const el = finde(panel, `[data-pb="${feld}"]`);
    assert.ok(el, `Feld fehlt: ${feld}`);
    el.value = wert;
    el.dispatchEvent(new window.Event("change", { bubbles: true }));
    await warte();
  };
  await setze("rollladen", "r1");
  await setze("suche", "  hand ");
  await setze("zeitraum", "7");
  const letzte = anfragen().at(-1);
  assert.deepEqual(letzte.rollladen, ["r1"]);
  assert.equal(letzte.suche, "hand");
  assert.equal((new Date(letzte.bis) - new Date(letzte.von)) / 86400000, 6);

  await setze("zeitraum", "eigen");
  assert.ok(finde(panel, '[data-pb="von"]') && finde(panel, '[data-pb="bis"]'));
  await setze("von", "2026-12-01");
  await setze("bis", "2026-12-05");
  assert.equal(anfragen().at(-1).von, "2026-12-01");
  assert.equal(anfragen().at(-1).bis, "2026-12-05");

  let csv = null;
  panel._herunterladen = (name, text) => { csv = { name, text }; };
  await klick(panel, '[data-aktion="pb-csv"]');
  assert.equal(csv.name, "shuttermind-protokoll_2026-12-01_2026-12-05.csv");
  const zeilen = csv.text.replace(/^\uFEFF/, "").split("\r\n");
  assert.equal(zeilen[0], "Datum;Uhrzeit;Rollladen;Stufe;Text");
  assert.match(zeilen[1], /;"Büro OG";"Warnung";"Handbedienung ""Karte"""$/);
  assert.equal(zeilen.length, 3);

  await klick(panel, '[data-aktion="z-tab"][data-tab="wetter"]');
  assert.equal(finde(panel, '[data-pb="zeitraum"]'), null);
  assert.ok(!finde(panel, '[data-z-panel="wetter"]').hidden);
});

test("Protokoll: Fehler beim Laden wird angezeigt, Einstellung der Aufbewahrung in der Zentrale", async () => {
  const { panel, hass } = neuesPanel();
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/protokoll") throw new Error("Höchstens 365 Tage auf einmal");
    return ursprung(msg);
  };
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  await klick(panel, '[data-aktion="z-tab"][data-tab="protokoll"]');
  assert.match(text2(panel), /Protokoll konnte nicht geladen werden: Höchstens 365 Tage/);
  assert.ok(finde(panel, '[data-aktion="pb-csv"]').disabled);
  assert.ok(finde(panel, '[data-feld="protokoll_tage"]'));
});

test("Plausibilitätshinweise: Zähler in der Liste, Box im Editor, Ausblenden und Neuprüfen nach Änderungen", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [],
    fenster_modus: {}, modi: [{ id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} }, einstellungen: {} }],
  };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten, hinweise: 1 }] });
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/plausibel") {
      aufrufe.push(msg);
      return { hinweise: [
        { schluessel: "verdeckt:zeit", art: "verdeckt", text: "„Zeit“ kommt nie zum Zug", modus_id: "zeit", ausgeblendet: false },
        { schluessel: "testbetrieb", art: "testbetrieb", text: "Probebetrieb ist an", modus_id: null, ausgeblendet: true },
      ] };
    }
    if (msg.type === "shuttermind/hinweis_ausblenden") {
      aufrufe.push(msg);
      return { ok: true };
    }
    return ursprung(msg);
  };
  await warte();
  assert.equal(finde(panel, ".rk-kopf .etikett.hinweise").textContent.trim(), "⚠ 1");
  await klick(panel, '[data-aktion="bearbeiten"]');
  await warte();
  const anfragen = () => aufrufe.filter((a) => a.type === "shuttermind/plausibel");
  assert.equal(anfragen().length, 1);
  assert.equal(anfragen()[0].rollladen_id, "r1");
  assert.equal(anfragen()[0].daten.name, "Büro OG");
  const box = finde(panel, ".meldung.plausibel");
  assert.ok(box, "Hinweisbox fehlt");
  assert.match(box.textContent, /kommt nie zum Zug/);
  assert.ok(finde(panel, '.plausibel [data-aktion="modus-tab"][data-i="0"]'), "Sprung zum Modus");
  assert.match(finde(panel, ".pl-weg summary").textContent, /1 ausgeblendeter Hinweis/);

  await klick(panel, '[data-aktion="pl-ausblenden"][data-schluessel="verdeckt:zeit"]');
  const aus = aufrufe.find((a) => a.type === "shuttermind/hinweis_ausblenden");
  assert.deepEqual(aus, { type: "shuttermind/hinweis_ausblenden", rollladen_id: "r1", schluessel: "verdeckt:zeit", text: "„Zeit“ kommt nie zum Zug" });
  assert.equal(finde(panel, ".meldung.plausibel"), null, "nichts Sichtbares mehr");
  assert.match(finde(panel, ".pl-weg summary").textContent, /2 ausgeblendete Hinweise/);

  await klick(panel, '[data-aktion="pl-zeigen"][data-schluessel="testbetrieb"]');
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/hinweis_ausblenden").at(-1).text, undefined, "einblenden: ohne Text");

  await eingabe(panel, "standardposition", 60);
  await new Promise((r) => setTimeout(r, 700));
  assert.equal(anfragen().length, 2, "nach einer Änderung neu geprüft");
  assert.equal(anfragen()[1].daten.standardposition, 60);
});

test("Assistent: mehrere Fenster- und Türsensoren – offen, sobald einer offen ist; Griff ergibt „Gekippt“", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  await klick(panel, '[data-aktion="as-start"]');
  await asAntrieb(panel);
  await klick(panel, '[data-aktion="as-ja"]'); // Fenster
  assert.equal(finde(panel, '[data-aktion="as-kontakt-weg"]'), null, "ein einzelner Sensor lässt sich nicht entfernen");
  await eingabe(panel, "kontakte.0.entity_id", "binary_sensor.buero_fenster");
  await klick(panel, '[data-aktion="as-kontakt-neu"]');
  const e = panel._entwurf;
  assert.equal(e.kontakte.length, 2);
  assert.ok(finde(panel, '[data-pfad="kontakte.1.name"]'), "bei mehreren Sensoren ein Name je Sensor");
  await eingabe(panel, "kontakte.1.name", "Tür");
  await eingabe(panel, "kontakte.1.entity_id", "binary_sensor.buero_tuer");
  await eingabe(panel, "kontakte.1.typ", "griff");
  const offen = e.fensterzustaende.find((z) => z.id === "offen");
  assert.equal(offen.verknuepfung, "oder");
  assert.deepEqual(offen.bedingungen.map((b) => [b.kontakt_id, b.ist]), [["fenster", "offen"], [e.kontakte[1].id, "offen"]]);
  const gekippt = e.fensterzustaende.find((z) => z.id === "gekippt");
  assert.deepEqual(gekippt.bedingungen, [{ kontakt_id: e.kontakte[1].id, ist: "gekippt" }]);
  assert.equal(e.fensterzustaende[0].id, "offen", "„Offen“ zuerst: der erste passende Zustand gilt");
  assert.match(text2(panel), /sobald einer der Sensoren offen ist/);

  await eingabe(panel, "fensterzustaende.0.verhalten.wert", 100);
  await klick(panel, '[data-aktion="as-kontakt-weg"][data-i="1"]');
  assert.equal(e.kontakte.length, 1);
  assert.equal(e.fensterzustaende.some((z) => z.id === "gekippt"), false, "ohne Griff kein „Gekippt“");
  assert.deepEqual(e.fensterzustaende[0].bedingungen, [{ kontakt_id: "fenster", ist: "offen" }]);
  assert.equal(e.fensterzustaende[0].verhalten.wert, 100, "gewählte Position bleibt");
  panel.remove();
});

test("FRITZ!Box-Cover: Verzögerung der Rückmeldung wird vorgeschlagen, eine eigene bleibt", () => {
  const hass = { entities: { "cover.fritz": { platform: "fritzbox" }, "cover.shelly": { platform: "shelly" } } };
  const entwurf = modul.leererRollladen();
  assert.equal(entwurf.cover.meldeverzoegerung_s, null, "leer = offen");
  entwurf.cover.entity_id = "cover.shelly";
  assert.equal(modul.schlageMeldeverzoegerungVor(entwurf, hass), false);
  assert.equal(entwurf.cover.meldeverzoegerung_s, null);
  entwurf.cover.entity_id = "cover.fritz";
  assert.equal(modul.schlageMeldeverzoegerungVor(entwurf, hass), true);
  assert.equal(entwurf.cover.meldeverzoegerung_s, 30);
  entwurf.cover.meldeverzoegerung_s = 45;
  assert.equal(modul.schlageMeldeverzoegerungVor(entwurf, hass), false);
  assert.equal(entwurf.cover.meldeverzoegerung_s, 45);
  assert.equal(modul.schlageMeldeverzoegerungVor(entwurf, {}), false);
});

test("Messfahrt: Optionen, anderes Cover derselben Plattform, Schritt von Hand, Vorschläge übernehmen", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "auto", fahrzeit_auf_s: null, fahrzeit_zu_s: null, handbedienung: "rueckmeldung", meldeverzoegerung_s: 0 },
    standardposition: 100, kontakte: [], fensterzustaende: [], modi: [],
  };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  hass.entities = {
    "cover.buero": { platform: "fritzbox" }, "cover.kueche": { platform: "fritzbox" },
    "cover.velux": { platform: "velux" }, "cover.weg": { platform: "fritzbox" },
  };
  hass.states["cover.kueche"] = { state: "open", attributes: { friendly_name: "Küche" } };
  hass.states["cover.velux"] = { state: "open" };
  const ursprung = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/antriebstest") { aufrufe.push(msg); return { ok: true }; }
    return ursprung(msg);
  };
  assert.deepEqual(modul.andereCoverDerPlattform(hass, "cover.buero"), ["cover.kueche"], "gleiche Plattform, vorhanden, nicht das eigene");
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  assert.match(root(panel).textContent, /Messfahrt/);
  assert.equal(finde(panel, '[data-at="hand"]').value, "hand", "Schritt von Hand ist vorgewählt");
  assert.ok(!finde(panel, '[data-at="fremd"]'), "anderes Cover erst nach dem Haken");
  await klick(panel, '[data-aktion="at-fremd-an"]');
  assert.deepEqual([...finde(panel, '[data-at="fremd"]').options].map((o) => o.value), ["cover.kueche"]);
  await klick(panel, '[data-aktion="at-start"]');
  const start = aufrufe.find((a) => a.type === "shuttermind/antriebstest");
  assert.deepEqual({ aktion: start.aktion, hand: start.hand, keine: start.keine_bedienung, fremd: start.fremd }, { aktion: "start", hand: true, keine: false, fremd: "cover.kueche" });

  const setzeSensor = (zustand, attribute) => {
    panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_antriebstest": { state: zustand, attributes: attribute } } };
  };
  const seit = new Date(Date.now() - 75000).toISOString();
  setzeSensor("Wartet auf Bedienung von Hand", {
    status: "laeuft", phase: "hand", text: "Jetzt bitte den Rollladen von Hand fahren …", wartet_auf_hand: true,
    schritte: ["hand", "ausrollen", "beobachten", "fremd_hin", "fremd_zurueck"], erledigt: ["zu", "auf", "stopp"],
    phase_seit: seit, phase_dauer_s: null,
  });
  await warte();
  // Fortschritt D: Schrittleiste, Kreisel mit „seit m:ss“, kein Countdown (Handbedienung hat keine feste Dauer)
  const leiste = [...root(panel).querySelectorAll(".stepper li")].map((li) => `${li.className}:${li.textContent.replace("✓", "")}`);
  assert.deepEqual(leiste, ["fertig:ganz zu", "fertig:ganz auf", "fertig:Stopp", "aktiv:von Hand", "offen:beobachten", "offen:anderes Cover"]);
  assert.ok(finde(panel, ".kreisel") && finde(panel, "[data-fortschritt]"));
  assert.match(finde(panel, ".fs-jetzt").textContent, /seit 1:1[56]/);
  assert.ok(!finde(panel, "[data-balken]"), "ohne feste Dauer kein Balken");
  assert.match(finde(panel, "[data-letzte]").textContent, /Letzte Meldung: /);
  assert.ok(!finde(panel, '[data-aktion="at-start"]'), "während des Tests kein Start");
  assert.match(finde(panel, "[data-at-hand-hinweis]").textContent, /wenn der Rollladen nach der Handbedienung steht/);
  await klick(panel, '[data-aktion="at-fertig"]');
  assert.ok(aufrufe.some((a) => a.type === "shuttermind/antriebstest" && a.aktion === "fertig"));

  setzeSensor("Fertig", {
    status: "fertig", text: "Fertig: 2 Vorschläge.", zeit: "2026-12-09T10:00:00+00:00",
    ergebnis: {
      fahrstatus: false, meldeabstand_s: 30, fahrzeit_zu_s: 34.3, fahrzeit_auf_s: 33.3, endlage_zu: 1, endlage_auf: 100,
      position: 50, hand_gemeldet: true, spruenge: 0, hinweise: ["Meldet ganz zu als 1 % (statt 0 %); das gleicht Shuttermind aus."],
      vorschlaege: [
        { feld: "meldeverzoegerung_s", wert: 30, aktuell: 0, grund: "Der Antrieb meldet die Position nur etwa alle 30 Sekunden." },
        { feld: "fahrzeit_zu_s", wert: 38, aktuell: null, grund: "Zufahren: 34.3 s hochgerechnet." },
      ],
    },
  });
  await warte();
  const text = root(panel).textContent.replace(/\s+/g, " ");
  assert.match(text, /Abstand der Meldungen\s*bis 30 s/);
  assert.match(text, /Verzögerung der Rückmeldung: 0 s → 30 s/);
  assert.match(text, /ganz zu als 1 %/);
  finde(panel, '[data-at-vorschlag="1"]').checked = false;  // nur die Verzögerung übernehmen
  await klick(panel, '[data-aktion="at-uebernehmen"]');
  assert.match(root(panel).textContent, /Übernommen/);
  await klick(panel, '[data-aktion="speichern"]');
  const gespeichert = aufrufe.find((a) => a.type === "shuttermind/speichern").daten;
  assert.equal(gespeichert.cover.meldeverzoegerung_s, 30);
  assert.equal(gespeichert.cover.fahrzeit_zu_s, null);
});

test("Messfahrt: Werte der Vorschläge lesbar", () => {
  assert.equal(modul.atWert("handbedienung", "befehle"), "Nur über Home Assistant");
  assert.equal(modul.atWert("handbedienung", "rueckmeldung"), "Auch am Antrieb selbst", "alter gespeicherter Wert, neue Beschriftung");
  assert.equal(modul.atWert("position", "auto"), "offen", "altes „auto“ gilt als offen");
  assert.equal(modul.atWert("stopp", "ja"), "ja");
  assert.equal(modul.atWert("meldeverzoegerung_s", null), "offen");
  assert.equal(modul.atWert("meldeverzoegerung_s", 0), "0 s");
  assert.equal(modul.atWert("fahrzeit_zu_s", null), "offen");
  assert.equal(modul.atWert("fahrzeit_zu_s", 38), "38 s");
});

test("Gruppen: Reihenfolge mit ▲▼ und durch Ziehen am Griff", async () => {
  const daten = (name) => ({ name, cover: { entity_id: `cover.${name}` }, kontakte: [], fensterzustaende: [], modi: [] });
  const { panel, aufrufe, hass } = neuesPanel({ liste: ["a", "b", "c"].map((id) => ({ id, daten: daten(id.toUpperCase()), entitaeten: {} })) });
  const original = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/zentrale") return { einstellungen: { gruppen: [{ id: "eg", name: "EG", rollladen: ["a", "b", "c"], staffelung_s: 10, regeln: [] }] } };
    if (msg.type.startsWith("shuttermind/gruppe_")) { aufrufe.push(msg); return { ok: true, id: "eg" }; }
    return original(msg);
  };
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="eg"]');
  const reihe = () => [...root(panel).querySelectorAll(".rf-name")].map((x) => x.textContent);
  assert.deepEqual(reihe(), ["A", "B", "C"]);
  assert.ok(finde(panel, '[data-aktion="rf-hoch"][data-i="0"]').disabled, "der Erste kann nicht höher");
  await klick(panel, '[data-aktion="rf-runter"][data-i="0"]');
  assert.deepEqual(reihe(), ["B", "A", "C"]);
  // ziehen: „B“ am Griff packen und unter die letzte Zeile ziehen
  finde(panel, '[data-rf-griff="0"]').dispatchEvent(new window.MouseEvent("pointerdown", { bubbles: true, cancelable: true }));
  window.dispatchEvent(new window.MouseEvent("pointermove", { clientY: 500 }));
  window.dispatchEvent(new window.MouseEvent("pointerup", {}));
  await warte();
  assert.deepEqual(reihe(), ["A", "C", "B"]);
  // abwählen und wieder wählen: kommt ans Ende
  await klick(panel, '[data-aktion="gruppe-mitglied"][data-id="a"]');
  assert.deepEqual(reihe(), ["C", "B"]);
  await klick(panel, '[data-aktion="gruppe-mitglied"][data-id="a"]');
  assert.deepEqual(reihe(), ["C", "B", "A"]);
  await klick(panel, '[data-aktion="gruppe-speichern"]');
  assert.deepEqual(aufrufe.find((m) => m.type === "shuttermind/gruppe_speichern").gruppe.rollladen, ["c", "b", "a"]);
  panel.remove();
});

test("Reihenfolge: verschieben und Zielplatz aus der Zeigerhöhe", () => {
  assert.deepEqual(modul.verschiebe(["a", "b", "c"], 0, 2), ["b", "c", "a"]);
  assert.deepEqual(modul.verschiebe(["a", "b", "c"], 2, 0), ["c", "a", "b"]);
  assert.deepEqual(modul.verschiebe(["a", "b", "c"], 1, 9), ["a", "c", "b"]);
  assert.deepEqual(modul.verschiebe(["a", "b"], 5, 0), ["a", "b"]);
  const rects = [0, 40, 80].map((top) => ({ top, height: 40 }));
  assert.equal(modul.zielPlatz(rects, 10, 2), 0);  // über der Mitte der ersten Zeile
  assert.equal(modul.zielPlatz(rects, 70, 0), 1);  // untere Hälfte der zweiten: hinter sie
  assert.equal(modul.zielPlatz(rects, 90, 0), 1);  // obere Hälfte der dritten: davor
  assert.equal(modul.zielPlatz(rects, 300, 0), 2);
  assert.equal(modul.zielPlatz([], 10, 0), 0);
});

test("Fortschritt: Schritte zusammenfassen, m:ss, Namen der Durchläufe, Dauer", () => {
  const name = (x) => ({ zu: "ganz zu", auf: "ganz auf", hand: "von Hand", ausrollen: "von Hand", fremd_hin: "anderes Cover", fremd_zurueck: "anderes Cover" })[x];
  assert.deepEqual(modul.fortschrittSchritte(["zu", "auf", "hand"], "ausrollen", ["fremd_hin", "fremd_zurueck"], name), [
    { label: "ganz zu", zustand: "fertig" }, { label: "ganz auf", zustand: "fertig" },
    { label: "von Hand", zustand: "aktiv" }, { label: "anderes Cover", zustand: "offen" },
  ]);
  assert.equal(modul.mmss(75.9), "1:15");
  assert.equal(modul.mmss(-3), "0:00");
  assert.deepEqual(["vorbereitung", "zu", "pause2", "auf3", "stopp"].map((x) => modul.atSchrittName(x)), ["ganz auf", "ganz zu", "Pause", "3. ganz auf", "Stopp"]);
  assert.equal(modul.atSchrittName("zu", true), "1. ganz zu", "bei mehreren Durchläufen auch der erste nummeriert");
  assert.equal(modul.atDauerMin({ umfang: "spruenge" }), 2);
  assert.equal(modul.atDauerMin({ umfang: "fahrzeit", durchlaeufe: 3, pause_s: 120, fahrzeit_s: 50 }), 10);  // 3 × 2 × 60 + 2 × 120
});

test("Antriebswerte: offene Felder erkennen (auch altes „auto“)", () => {
  assert.deepEqual(modul.fahrverhaltenOffen({ fahrstatus: "ja", position: "auto", stopp: "", handbedienung: "befehle" }), ["Position anfahrbar", "Stopp möglich"]);
  assert.deepEqual(modul.fahrverhaltenOffen({ fahrstatus: "nein", position: "nein", stopp: "ja", handbedienung: "rueckmeldung" }), []);
  const leer = modul.leererRollladen().cover;
  assert.equal(leer.fahrstatus, null);
  assert.equal(leer.handbedienung, null);
  assert.equal(leer.meldeverzoegerung_s, null);
});

test("Übersicht: Etikett „Test läuft“", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, testbetrieb: true, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  assert.ok(!finde(panel, ".etikett.laeuft"));
  panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_antriebstest": { state: "Läuft", attributes: { status: "laeuft" } } } };
  await warte();
  assert.equal(finde(panel, ".etikett.laeuft").textContent, "🔧 Test läuft");
});

test("Messfahrt: Countdown in der Pause zwischen den Durchläufen", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "ja" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  const seit = new Date(Date.now() - 30000).toISOString();
  panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_antriebstest": { state: "Läuft", attributes: {
    status: "laeuft", text: "Pause", umfang: "fahrzeit", durchlaeufe: 2, phase: "pause2", erledigt: ["zu", "auf"], schritte: ["pause2", "zu2", "auf2"],
    phase_seit: seit, phase_dauer_s: 120, messwerte: { zu: [20], auf: [22] } } } } };
  await warte();
  const leiste = [...root(panel).querySelectorAll("[data-at-laeuft] .stepper li")].map((li) => li.className);
  assert.deepEqual(leiste, ["fertig", "fertig", "aktiv", "offen", "offen"]);
  const breite = parseFloat(finde(panel, "[data-at-laeuft] [data-balken]").style.width);
  assert.ok(breite > 20 && breite < 30, `Balken etwa 25 %: ${breite}`);
  assert.match(finde(panel, "[data-at-laeuft] [data-rest]").textContent, /^1:(29|3[01])$/);
  panel._tick();  // der Sekundentakt rechnet dieselben Werte nach
  assert.match(finde(panel, "[data-at-laeuft] [data-rest]").textContent, /^1:(29|3[01])$/);
  panel.disconnectedCallback();
  assert.equal(panel._uhr, null, "Takt beim Entfernen gestoppt");
});

test("Antriebswerte: Kasten „unvollständig“, Pflicht ohne Fahrstatus, leere Auswahl", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "nein", position: "auto" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  const kasten = finde(panel, "[data-fahrverhalten-offen]");
  assert.ok(kasten, "Kasten sichtbar");
  assert.deepEqual([...kasten.querySelectorAll("li")].map((li) => li.textContent).slice(-3), ["Position anfahrbar", "Stopp möglich", "Art der Bedienung"]);
  assert.equal(finde(panel, '[data-feld="cover.position"]').value, "", "altes „auto“ zeigt „noch offen“");
  assert.ok(![...finde(panel, '[data-feld="cover.position"]').options].some((o) => o.value === "auto"), "kein „automatisch“ mehr");
  assert.match(finde(panel, '[data-feld="cover.meldeverzoegerung_s"]').closest(".feld").textContent, /\(Pflicht\)/);
  await klick(panel, '[data-aktion="zum-antriebstest"]');
  assert.equal(panel._tab, "testen");
});

test("Messfahrt-Karte: nicht angekommene Fahrten mit Außentemperatur", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "ja" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  assert.ok(!finde(panel, "details.blockaden"), "ohne Blockaden keine Liste");
  panel.hass = { ...hass, states: { ...hass.states, "sensor.buro_og_antriebstest": { state: "Bereit", attributes: {
    status: "bereit", blockaden: [
      { zeit: "2026-12-08T19:11:30+00:00", ziel: 0, position: 13, temp: -0.1, frost: true },
      { zeit: "2026-12-01T07:00:00+00:00", ziel: 100, position: 30, temp: 5, frost: false },
    ] } } } };
  await warte();
  const text = finde(panel, "details.blockaden").textContent.replace(/\s+/g, " ");
  assert.match(text, /Nicht angekommen \(2\)/);
  assert.match(text, /sollte auf 0 %, stand auf 13 % bei -0,1 °C – vermutlich festgefroren/);
  assert.match(text, /sollte auf 100 %, stand auf 30 % bei 5 °C(?! –)/);
});

test("Messfahrt: „Keine Bedienung am Rollladen“ statt Schritt von Hand", async () => {
  const daten = { name: "Büro OG", cover: { entity_id: "cover.buero", fahrstatus: "ja" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] };
  const { panel, aufrufe } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="testen"]');
  const auswahl = finde(panel, '[data-at="hand"]');
  auswahl.value = "keine";
  auswahl.dispatchEvent(new window.Event("change", { bubbles: true }));
  await warte();
  assert.match(finde(panel, '[data-at="hand"]').closest(".feld").textContent, /Nur über Home Assistant/);
  await klick(panel, '[data-aktion="at-start"]');
  const start = aufrufe.find((a) => a.type === "shuttermind/antriebstest");
  assert.equal(start.hand, false);
  assert.equal(start.keine_bedienung, true);
});

test("Reiter im Rollladen: Testen mit Messfahrt und Testwerkzeug, Diagnose mit Diagnose-Karte und Protokoll", async () => {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [],
    fenster_modus: {},
    modi: [{ id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, einstellungen: {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } }],
  };
  const { panel } = neuesPanel({ liste: [{ id: "r1", daten }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="diagnose"]');
  const diag = finde(panel, '[data-tab-panel="diagnose"]');
  assert.ok(!diag.hidden);
  assert.match(diag.textContent, /warum steht der Rollladen so/);
  assert.match(diag.textContent, /Die letzten 20 Ereignisse/);
  const testen = finde(panel, '[data-tab-panel="testen"]');
  assert.ok(testen.hidden);
  assert.match(testen.textContent, /Messfahrt/);
  assert.match(testen.textContent, /Modus festhalten/);
  assert.doesNotMatch(testen.textContent, /warum steht/);
});

test("Einstellungen in Reitern: Wechsel zeigt nur den gewählten, Felder bleiben beim Speichern erhalten", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  const reiter = [...root(panel).querySelectorAll('[data-aktion="z-tab"]')].map((b) => b.getAttribute("data-tab"));
  assert.deepEqual(reiter, ["allgemein", "wetter", "fahrbefehle", "meldungen", "protokoll", "diagnose", "sichern"]);
  assert.ok(!finde(panel, '[data-z-panel="allgemein"]').hidden);
  assert.ok(finde(panel, '[data-z-panel="wetter"] [data-feld="lux_entity"]'));
  assert.ok(finde(panel, '[data-z-panel="fahrbefehle"] [data-feld="frost_grenze"]'));
  assert.ok(finde(panel, '[data-z-panel="allgemein"] [data-feld="land"]'));
  await klick(panel, '[data-aktion="z-tab"][data-tab="fahrbefehle"]');
  assert.ok(finde(panel, '[data-z-panel="allgemein"]').hidden);
  assert.ok(!finde(panel, '[data-z-panel="fahrbefehle"]').hidden);
  await klick(panel, '[data-aktion="abbrechen"]');
  await klick(panel, '[data-aktion="zentrale"]');
  assert.ok(!finde(panel, '[data-z-panel="allgemein"]').hidden, "beim Öffnen wieder der erste Reiter");
});

const DG_ROLLLADEN = {
  art: "rollladen", id: "r1", name: "Büro OG", version: "1.0", zeit: "10.12. 12:00:00",
  auffaelligkeiten: [{ stufe: "fehler", text: "Kontakt „Fenster“ fehlt in Home Assistant" }, { stufe: "info", text: "Probebetrieb ist an" }],
  jetzt: { Status: "Zeit", Ziel: "30 %", Automatik: true, Fahrplan: null },
  fahrverhalten: { "Fahrzeit auf": "25 s" },
  blockaden: [{ zeit: "10.12. 08:00:00", text: "Ziel 0 %, stehen geblieben bei 20 %" }],
  entitaeten: [
    { entity_id: "cover.buero", name: "Büro", verwendung: ["Rollladen"], zustand: "open", alter_s: 120 },
    { entity_id: "binary_sensor.f", name: "binary_sensor.f", verwendung: ["Kontakt"], zustand: null, alter_s: null },
  ],
  protokoll: [], text: "Shuttermind-Diagnose: Büro OG\n",
};

function diagnosePanel() {
  const daten = {
    name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [],
    fenster_modus: {},
    modi: [{ id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, einstellungen: {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } }],
  };
  const t = neuesPanel({ liste: [{ id: "r1", daten }] });
  const ursprung = t.hass.callWS;
  t.hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/diagnose") {
      t.aufrufe.push(msg);
      if (msg.rollladen_id) return { bericht: DG_ROLLLADEN, ...(msg.voll ? { datei: { rolllaeden: { r1: {} } } } : {}) };
      return {
        bericht: {
          art: "gesamt", version: "1.0", home_assistant: "2026.12", zeit: "x", auffaelligkeiten: [],
          allgemein: { Hauptschalter: true, Sonnenaufgang: "08:05" },
          rolllaeden: [{ id: "r1", name: "Büro OG", status: "Zeit", ziel: 30, position: 40, fehler: 1, warnungen: 0, auffaelligkeiten: [] }],
          gruppen: [{ name: "OG", mitglieder: ["Büro OG"] }], entitaeten: [], text: "gesamt",
        },
      };
    }
    if (msg.type === "shuttermind/zentrale") return { einstellungen: {} };
    return ursprung(msg);
  };
  return t;
}

test("Diagnose im Rollladen: lädt beim Öffnen des Reiters, zeigt Auffälligkeiten, Stand, Entitäten; Kopieren und Herunterladen", async () => {
  const { panel, aufrufe } = diagnosePanel();
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/diagnose").length, 0);
  await klick(panel, '[data-aktion="tab"][data-tab="diagnose"]');
  await warte();
  const anfrage = aufrufe.find((a) => a.type === "shuttermind/diagnose");
  assert.equal(anfrage.rollladen_id, "r1");
  const reiter = finde(panel, '[data-tab-panel="diagnose"]');
  assert.match(reiter.textContent, /❌ Kontakt „Fenster“ fehlt in Home Assistant/);
  assert.ok(finde(panel, ".dg-zeile.dg-fehler"));
  assert.match(reiter.textContent, /Ziel0 %|Ziel\s*30 %/);
  assert.match(reiter.textContent, /stehen geblieben bei 20 %/);
  assert.ok(finde(panel, "tr.dg-schlecht"), "fehlende Entität ist markiert");
  assert.match(reiter.textContent, /vor 2 Min\./);
  assert.match(reiter.textContent, /warum steht der Rollladen so/);

  // Kopieren ohne Zwischenablage: Text wird zum Markieren aufgeklappt
  await klick(panel, '[data-aktion="dg-kopieren"]');
  await warte();
  assert.match(text2(panel), /Kopiert|Den Text unten markieren/);
  assert.equal(finde(panel, "[data-dg-text]").value, "Shuttermind-Diagnose: Büro OG\n");

  let datei = null;
  panel._herunterladen = (name, text, typ) => { datei = { name, text, typ }; };
  await klick(panel, '[data-aktion="dg-datei"]');
  await warte();
  assert.equal(datei.name, "shuttermind-diagnose_büro_og.json");
  assert.equal(datei.typ, "application/json");
  assert.deepEqual(JSON.parse(datei.text), { rolllaeden: { r1: {} } });
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/diagnose").at(-1).voll, true);
});

test("Diagnose gesamt: eigener Reiter der Einstellungen, Rollladen per Klick öffnen, Einstellung „veraltet“", async () => {
  const { panel, aufrufe } = diagnosePanel();
  await warte();
  await klick(panel, '[data-aktion="zentrale"]');
  assert.equal(finde(panel, '[data-feld="diagnose_veraltet_h"]').value, "24");
  await klick(panel, '[data-aktion="z-tab"][data-tab="diagnose"]');
  await warte();
  const anfrage = aufrufe.find((a) => a.type === "shuttermind/diagnose");
  assert.equal(anfrage.rollladen_id, undefined);
  const reiter = finde(panel, '[data-z-panel="diagnose"]');
  assert.ok(!reiter.hidden);
  assert.match(reiter.textContent, /Nichts Auffälliges/);
  assert.match(reiter.textContent, /Sonnenaufgang/);
  assert.match(reiter.textContent, /❌ 1/);
  assert.match(reiter.textContent, /OG: Büro OG/);
  await klick(panel, '[data-aktion="dg-rollladen"][data-id="r1"]');
  await warte();
  assert.equal(panel._ansicht, "bearbeiten");
  assert.equal(panel._tab, "diagnose");
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/diagnose").at(-1).rollladen_id, "r1");
});

async function einfachesPanel(ansicht = { beta: true, experte: false, experimentell_gewaehlt: false, experimentell: false }, daten = {}) {
  const rollladen = {
    name: "Büro OG", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [],
    fenster_modus: {}, start_wartezeit_s: 120,
    modi: [{ id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, automatik_gesteuert: true, einstellungen: {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } }],
    ...daten,
  };
  const t = neuesPanel({ liste: [{ id: "r1", daten: rollladen }] });
  const ursprung = t.hass.callWS;
  t.hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/info") return { ...(await ursprung(msg)), ansicht };
    if (msg.type === "shuttermind/zentrale") return { einstellungen: {} };
    return ursprung(msg);
  };
  await t.panel._laden();
  await warte();
  return t;
}

test("Einfacher Modus: Feineinstellungen ausgeblendet, abweichende sichtbar und markiert, Vorschau statt Testwerkzeug", async () => {
  const { panel } = await einfachesPanel();
  await klick(panel, '[data-aktion="bearbeiten"]');
  assert.ok(finde(panel, '[data-feld="motorschutz_min"]'), "Motorschutz bleibt sichtbar");
  assert.ok(!finde(panel, '[data-feld="mindest_aenderung_prozent"]'));
  assert.ok(!finde(panel, '[data-feld="neustart_korrektur_prozent"]'));
  const wartezeit = finde(panel, '[data-feld="start_wartezeit_s"]');
  assert.ok(wartezeit, "vom Standard abweichend (120 statt 60) bleibt sichtbar");
  assert.ok(wartezeit.closest(".experte-markiert"));
  assert.match(text2(panel), /Experteneinstellung, vom Standard abweichend/);
  assert.ok(!finde(panel, '[data-feld="modi.0.automatik_gesteuert"]'), "Standard für Zeit: ausgeblendet");
  assert.ok(!finde(panel, '[data-feld="modi.0.karte_bestaetigen"]'));
  const testen = finde(panel, '[data-tab-panel="testen"]');
  assert.ok(!testen.querySelector('[data-aktion="test-modus"]'), "Modus festhalten nur für Experten");
  assert.ok(testen.querySelector('[data-aktion="vorschau"]'), "Vorschau bleibt");
  assert.match(testen.textContent, /Messfahrt/);
});

test("Einfacher Modus: Hinweis auf ausgeblendete Feineinstellungen im Rollladen und im Modus; im Expertenmodus nicht", async () => {
  const { panel } = await einfachesPanel();
  await klick(panel, '[data-aktion="bearbeiten"]');
  const tipps = panel.shadowRoot.querySelectorAll("[data-expertentipp]");
  assert.ok(tipps.length >= 2, "im Reiter Allgemein und in den Grundeinstellungen des Modus");
  assert.match(tipps[0].textContent, /Expertenmodus.*Allgemein.*Darstellung/);
  panel.remove();
  const e = await einfachesPanel({ beta: true, experte: true, experimentell_gewaehlt: false, experimentell: false });
  await klick(e.panel, '[data-aktion="bearbeiten"]');
  assert.equal(e.panel.shadowRoot.querySelectorAll("[data-expertentipp]").length, 0);
  e.panel.remove();
});

test("Einfacher Modus: Modus-Felder erscheinen, wenn sie vom Standard abweichen", async () => {
  const { panel } = await einfachesPanel(undefined, {
    modi: [{ id: "zeit", typ: "zeit", name: "Zeit", aktiv: true, automatik_gesteuert: false, karte_bestaetigen: "immer", mindest_abstand_s: 300, einstellungen: {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } }],
  });
  await klick(panel, '[data-aktion="bearbeiten"]');
  for (const feld of ["modi.0.automatik_gesteuert", "modi.0.karte_bestaetigen", "modi.0.mindest_abstand_s"]) {
    const el = finde(panel, `[data-feld="${feld}"]`);
    assert.ok(el, feld);
    assert.ok(el.closest(".experte-markiert"), feld);
  }
});

test("Stabile Version: kein Schalter für experimentelle Funktionen, auch im Expertenmodus", async () => {
  const { panel } = await einfachesPanel({ beta: false, experte: true, experimentell_gewaehlt: true, experimentell: false });
  await klick(panel, '[data-aktion="zentrale"]');
  assert.ok(finde(panel, '[data-feld="expertenmodus"]').checked);
  assert.ok(!finde(panel, '[data-feld="experimentell"]'));
  assert.ok(finde(panel, '[data-feld="frost_versuche"]'), "Expertenmodus zeigt alles");
});

test("Beta im Expertenmodus: Schalter für Experimentelles; Expertenmodus aus blendet ihn sofort aus", async () => {
  const { panel } = await einfachesPanel({ beta: true, experte: true, experimentell_gewaehlt: false, experimentell: false });
  await klick(panel, '[data-aktion="zentrale"]');
  assert.ok(finde(panel, '[data-feld="experimentell"]'));
  const haken = finde(panel, '[data-feld="expertenmodus"]');
  haken.checked = false;
  haken.dispatchEvent(new window.Event("change", { bubbles: true }));
  await warte();
  assert.ok(!finde(panel, '[data-feld="experimentell"]'));
  assert.ok(!finde(panel, '[data-feld="frost_versuche"]'));
  assert.ok(finde(panel, '[data-feld="frost_grenze"]'), "Frostgrenze bleibt");
});

test("Hilfetexte: im Expertenmodus gekürzt mit „?“, im einfachen Modus ganz", async () => {
  assert.equal(modul.hilfeTeilen("Kurz."), null);
  const lang = "Wird mit der Messfahrt ermittelt. Rückmeldungen des Antriebs: jede Bewegung ohne Befehl zählt, auch Fernbedienung und App.";
  assert.deepEqual(modul.hilfeTeilen(lang), { kurz: "Wird mit der Messfahrt ermittelt.", rest: lang.slice("Wird mit der Messfahrt ermittelt.".length) });
  assert.equal(modul.hilfeTeilen("z. B. eins. Zwei"), null, "zu kurz zum Teilen");
  const abk = "Hierhin fährt der Rollladen, wenn kein Modus etwas will (z. B. morgens nach dem Zufahren). 100 % = ganz offen. Gilt nur, wenn der Automatik-Schalter an ist.";
  assert.equal(modul.hilfeTeilen(abk).kurz, "Hierhin fährt der Rollladen, wenn kein Modus etwas will (z. B. morgens nach dem Zufahren).", "nicht nach „z.“ und nicht in der Klammer");

  const { panel } = neuesPanel({ liste: [{ id: "a", daten: { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi: [] }, entitaeten: {} }] });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  const knopf = finde(panel, '[data-aktion="hilfe"]');
  assert.ok(knopf, "lange Hilfen haben ein „?“");
  const hinweis = knopf.closest(".hilfe-lang");
  assert.ok(!hinweis.classList.contains("offen"));
  assert.ok(hinweis.textContent.length > 140, "der ganze Text steht im Dokument");
  const kurz = knopf.getAttribute("data-kurz");
  await klick(panel, `[data-aktion="hilfe"][data-kurz="${kurz}"]`);
  assert.ok(finde(panel, `[data-aktion="hilfe"][data-kurz="${kurz}"]`).closest(".hilfe-lang").classList.contains("offen"), "bleibt nach dem Neuzeichnen offen");
  panel.remove();

  const einfach = await einfachesPanel();
  await klick(einfach.panel, '[data-aktion="bearbeiten"]');
  assert.ok(!finde(einfach.panel, '[data-aktion="hilfe"]'), "einfacher Modus: Texte ganz");
  einfach.panel.remove();
});

test("Übersicht: Zustandspunkt statt doppeltem „Rollladen“", async () => {
  assert.deepEqual(["open", "closed", "opening", "unavailable", undefined].map(modul.punktKlasse), ["offen", "zu", "faehrt", "fehlt", "fehlt"]);
  const { panel, hass } = neuesPanel({ liste: [{ id: "a", daten: { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi: [] }, entitaeten: {} }] });
  hass.states["cover.buero"] = { state: "open", attributes: { current_position: 100, friendly_name: "Büro Rollladen" } };
  panel.hass = hass;
  await warte();
  const zeile = finde(panel, ".rollladen-karte .rk-zeile");
  assert.ok(zeile.querySelector(".zustand-punkt.offen"));
  assert.doesNotMatch(zeile.textContent, /^Rollladen/);
  assert.match(zeile.textContent, /100 %/);
  panel.remove();
});

test("Gruppen-Editor: Rollläden als Chips, Regeln zugeklappt mit Kurzfassung, Löschen im Gefahrenbereich", async () => {
  const regel = { id: "r1", typ: "begrenzer", name: "Frost", aktiv: true, einstellungen: { art: "sperre" } };
  const { panel } = mitGruppen([{ id: "dach", name: "Dach", rollladen: ["a"], regeln: [regel] }]);
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  const chip = finde(panel, '.chip-wahl input[data-aktion="gruppe-mitglied"]');
  assert.ok(chip.checked);
  assert.ok(chip.closest(".chip-wahl").classList.contains("an"));
  assert.ok(finde(panel, '.karte.gefahrbereich [data-aktion="gruppe-loeschen"]'));
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  assert.ok(finde(panel, ".regel-zu"), "vorhandene Regel ist zugeklappt");
  assert.match(finde(panel, ".regel-zu").textContent, /Frost/);
  await klick(panel, '[data-aktion="regel-auf"][data-id="r1"]');
  assert.ok(finde(panel, '.regel [data-feld="modi.0.name"]'), "aufgeklappt mit allen Feldern");
  await klick(panel, '[data-aktion="regel-neu"]');
  assert.equal(root(panel).querySelectorAll(".regel").length, 2, "neue Regel ist gleich offen");
  panel.remove();
});

const ZWEI_GRUPPEN = [
  { id: "dach", name: "Dach", rollladen: ["a"], regeln: [
    { id: "frost", typ: "begrenzer", name: "Frost", einstellungen: { art: "sperre" } },
    { id: "hitze", typ: "begrenzer", name: "Hitze", einstellungen: { art: "sperre" } }] },
  { id: "sued", name: "Süd", rollladen: ["a"], regeln: [{ id: "sturm", typ: "begrenzer", name: "Sturm", einstellungen: { art: "sperre" } }] },
];
const reiheIds = (liste) => liste.map((x) => (x.art === "regel" ? x.mid : x.modus.id));

test("Gemischte Reihenfolge: wie logic/gruppen.py (oben, nach Modus, nach Regel, Ringe, abgeschaltet)", () => {
  const modi = [{ id: "m", typ: "manuell" }, { id: "z", typ: "zeit" }];
  const r = (gruppen_regeln) => reiheIds(modul.gemischteReihenfolge({ modi, gruppen_regeln }, ZWEI_GRUPPEN, "a"));
  assert.deepEqual(r({}), ["g_dach_frost", "g_dach_hitze", "g_sued_sturm", "m", "z"]);
  assert.deepEqual(reiheIds(modul.gemischteReihenfolge({ modi }, ZWEI_GRUPPEN, "fremd")), ["m", "z"]);
  assert.deepEqual(reiheIds(modul.gemischteReihenfolge({ modi }, ZWEI_GRUPPEN, null)), ["m", "z"], "neuer Rollladen: keine Gruppen");
  assert.deepEqual(r({ g_sued_sturm: { nach: "" }, g_dach_hitze: { nach: "m" }, g_dach_frost: { nach: "z" } }),
    ["g_sued_sturm", "m", "g_dach_hitze", "z", "g_dach_frost"]);
  assert.deepEqual(r({ g_dach_frost: { nach: "z" }, g_sued_sturm: { nach: "g_dach_frost" }, g_dach_hitze: { nach: "g_sued_sturm" } }),
    ["m", "z", "g_dach_frost", "g_sued_sturm", "g_dach_hitze"]);
  assert.deepEqual(r({ g_dach_frost: { nach: "g_dach_hitze" }, g_dach_hitze: { nach: "g_dach_frost" }, g_sued_sturm: { nach: "g_sued_sturm" } }),
    ["g_dach_frost", "g_dach_hitze", "g_sued_sturm", "m"].concat(["z"]));
  const mitAus = modul.gemischteReihenfolge({ modi, gruppen_regeln: { g_dach_frost: { nach: "m", aus: true } } }, ZWEI_GRUPPEN, "a");
  assert.equal(mitAus.find((x) => x.mid === "g_dach_frost").aus, true, "abgeschaltet bleibt sichtbar an seinem Platz");
  assert.deepEqual(reiheIds(mitAus), ["g_dach_hitze", "g_sued_sturm", "m", "g_dach_frost", "z"]);
});

test("Gemischte Reihenfolge: Zurückschreiben ergibt dieselbe Liste, „gilt“ setzt und löscht „aus“", () => {
  const modi = [{ id: "m", typ: "manuell" }, { id: "z", typ: "zeit" }];
  const daten = { modi, gruppen_regeln: { g_dach_frost: { aus: true } } };
  const liste = modul.gemischteReihenfolge(daten, ZWEI_GRUPPEN, "a");
  const neu = modul.verschiebe(liste, 0, 4); // Frost hinter „z“, „z“ rückt vor
  const zurueck = modul.reihenfolgeAnwenden(daten, neu);
  assert.deepEqual(reiheIds(modul.gemischteReihenfolge(zurueck, ZWEI_GRUPPEN, "a")), reiheIds(neu));
  assert.deepEqual(zurueck.gruppen_regeln.g_dach_frost, { aus: true, nach: "z" }, "„aus“ bleibt erhalten");
  assert.equal(zurueck.gruppen_regeln.g_dach_hitze, undefined, "ganz oben braucht keinen Eintrag");
  assert.deepEqual(zurueck.modi, modi);
  assert.deepEqual(daten.gruppen_regeln, { g_dach_frost: { aus: true } }, "Eingabe unverändert");
  assert.deepEqual(modul.regelGilt(zurueck, "g_dach_frost", true).gruppen_regeln.g_dach_frost, { nach: "z" });
  assert.deepEqual(modul.regelGilt({ modi }, "g_x", true).gruppen_regeln, {});
  assert.deepEqual(modul.regelGilt({ modi }, "g_x", false).gruppen_regeln, { g_x: { aus: true } });
});

function mitZweiGruppen(modi = [{ id: "m", typ: "manuell", name: "Manuell", aktiv: true, einstellungen: {}, fenster_verhalten: { standard: { aktion: "ignorieren" }, pro_zustand: {} } }]) {
  const daten = { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi, standardposition: 100 };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "a", daten, entitaeten: {} }] });
  const original = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/zentrale") return { einstellungen: { gruppen: ZWEI_GRUPPEN } };
    if (msg.type.startsWith("shuttermind/gruppe_")) {
      aufrufe.push(msg);
      return { ok: true, id: "dach" };
    }
    return original(msg);
  };
  return { panel, aufrufe, hass, daten };
}

test("Rollladen → Modi: Gruppenregeln stehen einzeln in der Liste, verschiebbar, „gilt hier“ und Sprung zur Gruppe", async () => {
  const { panel } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="modi"]');
  const zeilen = () => alle(panel, ".modus-zeile").map((z) => z.querySelector("b").textContent);
  assert.deepEqual(zeilen().slice(0, 3), ["🚧 Frost", "🚧 Hitze", "🚧 Sturm"]);
  assert.match(zeilen()[3], /Manuell/);
  assert.match(finde(panel, ".gruppen-regel").textContent, /Gruppe Dach/);
  assert.match(finde(panel, ".gruppen-regel").textContent, /wirkt unabhängig vom Platz/, "Sperre");
  assert.ok(!root(panel).textContent.includes("Platz in der Reihenfolge"), "alter Block ist weg");
  await klick(panel, '[data-aktion="reihe-runter"][data-i="2"]'); // Sturm unter Manuell
  assert.deepEqual(panel._entwurf.gruppen_regeln, { g_dach_hitze: { nach: "g_dach_frost" }, g_sued_sturm: { nach: "m" } });
  assert.match(zeilen()[3], /Sturm/);
  await klick(panel, '[data-aktion="reihe-hoch"][data-i="2"]'); // Manuell (jetzt Platz 3) eins nach oben, vor Hitze
  assert.equal(panel._entwurf.modi[0].id, "m");
  assert.deepEqual(panel._entwurf.gruppen_regeln.g_dach_hitze, { nach: "m" });
  const haken = finde(panel, '.gruppen-regel [data-gr="aus"][data-mid="g_dach_frost"]');
  haken.checked = false;
  haken.dispatchEvent(new Event("change"));
  assert.deepEqual(panel._entwurf.gruppen_regeln.g_dach_frost, { aus: true });
  assert.ok(finde(panel, '.gruppen-regel.aus'));
  await klick(panel, '[data-aktion="gruppe-aus-rollladen"][data-id="dach"][data-regel="frost"]');
  assert.equal(panel._ansicht, "gruppe");
  assert.equal(panel._grTab, "regeln");
  assert.ok(finde(panel, '.regel [data-feld="modi.0.name"]'), "die Regel steht aufgeklappt");
  panel.remove();
});

test("Gruppen-Editor: „Gilt für“ je Regel und Reihenfolge je Rollladen, gespeichert mit der Gruppe", async () => {
  const { panel, aufrufe } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  assert.match(finde(panel, ".regel-zu").textContent, /gilt für alle/);
  await klick(panel, '[data-aktion="regel-auf"][data-id="frost"]');
  const chip = finde(panel, '[data-aktion="gr-gilt"][data-id="a"][data-regel="frost"]');
  assert.ok(chip.checked);
  await klick(panel, '[data-aktion="gr-gilt"][data-id="a"][data-regel="frost"]');
  assert.deepEqual(panel._grRollladen.a.gruppen_regeln, { g_dach_frost: { aus: true } });
  assert.match(root(panel).textContent, /gilt für 0 von 1/);

  await klick(panel, '[data-aktion="gr-tab"][data-tab="reihenfolge"]');
  const badges = () => alle(panel, ".rb[data-pos]").map((b) => b.querySelector("b").textContent);
  assert.deepEqual(badges().slice(0, 3), ["🚧 Frost", "🚧 Hitze", "🚧 Sturm"]);
  assert.ok(finde(panel, ".rb-regel.aus"), "abgeschaltet: grau");
  assert.ok(finde(panel, ".rb-regel.fremd"), "Regel einer anderen Gruppe");
  assert.ok(finde(panel, ".rb-modus"), "eigener Modus");
  assert.match(finde(panel, ".rb-standard").textContent, /100 %/);
  await klick(panel, '.rb[data-pos="0"]');
  assert.ok(finde(panel, '.rb[data-pos="0"] + .rb-steuer'), "Pfeile direkt hinter dem gewählten Kärtchen");
  assert.equal(alle(panel, ".rb-steuer").length, 1);
  await klick(panel, '[data-aktion="gr-schieb"][data-wert="1"]');
  assert.deepEqual(badges().slice(0, 2), ["🚧 Hitze", "🚧 Frost"]);
  assert.ok(finde(panel, '.rb[data-pos="1"] + .rb-steuer'), "die Auswahl wandert mit");
  await klick(panel, '[data-aktion="gr-hier"]');
  assert.deepEqual(panel._grRollladen.a.gruppen_regeln.g_dach_frost, { nach: "g_dach_hitze" }, "wieder an");
  assert.ok(finde(panel, '[data-aktion="gr-rollladen"][data-id="a"]'), "Rollladen öffnen");

  await klick(panel, '[data-aktion="gruppe-speichern"]');
  const typen = aufrufe.map((a) => a.type).filter((t) => t === "shuttermind/gruppe_speichern" || t === "shuttermind/speichern");
  assert.deepEqual(typen, ["shuttermind/gruppe_speichern", "shuttermind/speichern"], "erst die Gruppe, dann der Rollladen");
  const s = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.equal(s.rollladen_id, "a");
  assert.deepEqual(s.daten.gruppen_regeln, { g_dach_frost: { nach: "g_dach_hitze" }, g_sued_sturm: { nach: "g_dach_frost" } });
  assert.equal(panel._ansicht, "liste");
  assert.match(root(panel).textContent, /Gruppe und Rollläden gespeichert/);
  panel.remove();
});

test("ablageZiel: vor oder hinter dem Kärtchen, egal ob nach vorn oder hinten gezogen", () => {
  const { ablageZiel, verschiebe } = modul;
  const liste = ["A", "B", "C", "D"];
  const ablegen = (von, ziel, dahinter) => verschiebe(liste, von, ablageZiel(von, ziel, dahinter)).join("");
  assert.equal(ablegen(0, 2, false), "BACD", "das erste vor C: landet direkt vor C");
  assert.equal(ablegen(0, 2, true), "BCAD", "das erste hinter C");
  assert.equal(ablegen(0, 3, true), "BCDA", "ans Ende");
  assert.equal(ablegen(3, 1, false), "ADBC", "nach vorn vor B");
  assert.equal(ablegen(3, 1, true), "ABDC", "nach vorn hinter B");
  assert.equal(ablegen(1, 0, false), "BACD", "an den Anfang");
  assert.equal(ablegen(1, 2, false), "ABCD", "vor den direkten Nachbarn: bleibt");
  assert.equal(ablageZiel(2, 2, true), 2, "auf sich selbst: bleibt");
  assert.equal(ablageZiel(2, 2, false), 2);
  assert.equal(ablegen(1, 0, true), "ABCD", "hinter den linken Nachbarn: bleibt");
});

test("Gruppen-Reihenfolge: Ablegen auf ein Kärtchen setzt das erste davor (nicht dahinter)", async () => {
  const { panel } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="reihenfolge"]');
  const badges = () => alle(panel, ".rb[data-pos]").map((b) => b.querySelector("b").textContent);
  const vorher = badges();
  const ziel = finde(panel, '.rb[data-pos="2"]');
  const ablegen = new window.Event("drop", { bubbles: true, cancelable: true });
  ablegen.dataTransfer = { getData: () => `${ziel.closest("[data-rb-leiste]").getAttribute("data-rb-leiste")}|0` };
  ablegen.clientX = 0; // ohne Layout (jsdom): linke Hälfte = davor
  ziel.dispatchEvent(ablegen);
  await warte();
  assert.deepEqual(badges().slice(0, 3), [vorher[1], vorher[0], vorher[2]]);
  // rechte Hälfte = dahinter (Maße von Hand, jsdom kennt kein Layout)
  const ziel2 = finde(panel, '.rb[data-pos="2"]');
  ziel2.getBoundingClientRect = () => ({ left: 0, width: 100, top: 0, height: 30 });
  const ueber = new window.Event("dragover", { bubbles: true, cancelable: true });
  ueber.clientX = 80;
  ziel2.dispatchEvent(ueber);
  assert.ok(ziel2.classList.contains("rb-ziel-hinten") && !ziel2.classList.contains("rb-ziel"), "Strich rechts");
  const hinten = new window.Event("drop", { bubbles: true, cancelable: true });
  hinten.dataTransfer = ablegen.dataTransfer;
  hinten.clientX = 80;
  ziel2.dispatchEvent(hinten);
  await warte();
  assert.deepEqual(badges().slice(0, 3), [vorher[0], vorher[2], vorher[1]], "das erste (jetzt vorher[1]) hinter vorher[2]");
  panel.remove();
});

test("Gruppen-Editor: anderswo geänderter Rollladen wird nicht überschrieben", async () => {
  const { panel, aufrufe, daten } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="reihenfolge"]');
  await klick(panel, '.rb[data-pos="0"]');
  await klick(panel, '[data-aktion="gr-schieb"][data-wert="1"]');
  daten.name = "Büro neu"; // gleichzeitig in einem anderen Fenster gespeichert
  await klick(panel, '[data-aktion="gruppe-speichern"]');
  assert.ok(!aufrufe.some((a) => a.type === "shuttermind/gruppe_speichern" || a.type === "shuttermind/speichern"));
  assert.match(finde(panel, ".fehler").textContent, /inzwischen anderswo geändert/);
  assert.equal(panel._ansicht, "gruppe");
  panel.remove();
});

test("Gruppen-Editor: neue Gruppe erst speichern, dann „Gilt für“ und Reihenfolge", async () => {
  const { panel } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"]:not([data-id])');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="reihenfolge"]');
  assert.match(root(panel).textContent, /Erst die Gruppe speichern/);
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  await klick(panel, '[data-aktion="regel-neu"]');
  assert.match(root(panel).textContent, /Nach dem ersten Speichern/);
  panel.remove();
});

test("Gruppenvorlage: Anpassungen je Rollladen wie in logic/gruppen.py", () => {
  const zeit = modul.leererModus("zeit", []);
  zeit.einstellungen.plaene.winter.zufahren.position = 10;
  zeit.einstellungen.plaene.winter.zufahren.zeitpunkt.versatz_min = 5;
  zeit.einstellungen.plaene.winter.auffahren.position = 100;
  const neu = modul.regelAngepasst(zeit, { position_zu: 0, position_auf: 80, versatz_min: -15 });
  const w = neu.einstellungen.plaene.winter;
  assert.deepEqual([w.zufahren.position, w.auffahren.position, w.zufahren.zeitpunkt.versatz_min, w.auffahren.zeitpunkt.versatz_min, w.auffahren.frei.zeitpunkt.versatz_min], [0, 80, -10, -15, -15]);
  assert.equal(zeit.einstellungen.plaene.winter.zufahren.position, 10, "Vorlage unverändert");
  for (const a of [{ position_zu: 150 }, { position_zu: "0" }, { versatz_min: 9999 }, {}]) assert.equal(modul.regelAngepasst(zeit, a), zeit);
  const schlummer = modul.leererModus("schlummer", []);
  const k = modul.regelAngepasst(schlummer, { position_zu: 30, versatz_min: 10 }).einstellungen.plaene.winter;
  assert.deepEqual([k.position, k.zeitpunkte[0].versatz_min], [30, 10]);
  const sperre = { id: "s", typ: "begrenzer", einstellungen: { art: "sperre" } };
  assert.equal(modul.regelAngepasst(sperre, { position_zu: 0 }), sperre);
  assert.equal(modul.anpassungText(zeit, { position_zu: 0, position_auf: 80, versatz_min: -15 }), "zu 0 %, auf 80 %, −15 Min.");
  assert.equal(modul.anpassungText(schlummer, { position_auf: 80, versatz_min: 5 }), "+5 Min.", "Kinder kennt kein Auffahren");
  assert.equal(modul.anpassungText(sperre, { position_zu: 0 }), "");
});

test("Modus löschen: Gruppenregeln dahinter bleiben an ihrer Stelle (rutschen nicht nach oben)", async () => {
  const fv = { standard: { aktion: "ignorieren" }, pro_zustand: {} };
  const modus = (id, name) => ({ id, typ: "manuell", name, aktiv: true, einstellungen: {}, fenster_verhalten: fv });
  const { panel, daten } = mitZweiGruppen([modus("m", "Manuell"), modus("w", "Wetter"), modus("z", "Zweit")]);
  daten.gruppen_regeln = { g_dach_frost: { nach: "w", position_zu: 20 }, g_dach_hitze: { nach: "g_dach_frost" }, g_sued_sturm: { nach: "z" } };
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  const vorher = reiheIds(panel._reihe());
  assert.deepEqual(vorher, ["m", "w", "g_dach_frost", "g_dach_hitze", "z", "g_sued_sturm"]);
  panel._aktion("modus-weg", { i: 1 }); // „Wetter“
  assert.deepEqual(reiheIds(panel._reihe()), ["m", "g_dach_frost", "g_dach_hitze", "z", "g_sued_sturm"]);
  assert.deepEqual(panel._entwurf.gruppen_regeln.g_dach_frost, { nach: "m", position_zu: 20 }, "Anpassungen bleiben");
  panel._aktion("modus-weg", { i: 0 }); // erster Modus: die Regel wird die erste
  assert.deepEqual(reiheIds(panel._reihe()), ["g_dach_frost", "g_dach_hitze", "z", "g_sued_sturm"]);
  panel.remove();
});

test("Gruppe: Regel entfernen – eine Regel dahinter bleibt beim Rollladen an dieser Stelle", async () => {
  const { panel, daten } = mitZweiGruppen();
  daten.gruppen_regeln = { g_dach_frost: { nach: "m" }, g_dach_hitze: { nach: "g_dach_frost" } };
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  await klick(panel, '[data-aktion="regel-weg"][data-i="0"]');
  assert.deepEqual(panel._grRollladen.a.gruppen_regeln, { g_dach_hitze: { nach: "m" } });
  assert.deepEqual(reiheIds(panel._grReihe("a")), ["g_sued_sturm", "m", "g_dach_hitze"]);
  panel.remove();
});

test("Gruppe: Regel entfernen – eine Regel einer anderen Gruppe dahinter bleibt an ihrer Stelle", async () => {
  const { panel, daten } = mitZweiGruppen();
  daten.gruppen_regeln = { g_dach_frost: { nach: "m" }, g_sued_sturm: { nach: "g_dach_frost" } };
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  await klick(panel, '[data-aktion="regel-weg"][data-i="0"]');
  assert.equal(panel._grRollladen.a.gruppen_regeln.g_sued_sturm.nach, "m");
  panel.remove();
});

test("Gruppe löschen: Regeln anderer Gruppen dahinter bleiben beim Rollladen an ihrer Stelle", async () => {
  const { panel, aufrufe, daten } = mitZweiGruppen();
  daten.gruppen_regeln = { g_dach_frost: { nach: "m", position_zu: 30 }, g_dach_hitze: { nach: "g_dach_frost" }, g_sued_sturm: { nach: "g_dach_hitze" } };
  await warte();
  await klick(panel, '[data-aktion="gruppe-loeschen-liste"][data-id="dach"]');
  await warte();
  const typen = aufrufe.map((a) => a.type).filter((t) => t === "shuttermind/gruppe_loeschen" || t === "shuttermind/speichern");
  assert.deepEqual(typen, ["shuttermind/gruppe_loeschen", "shuttermind/speichern"], "erst die Gruppe, dann der Rollladen");
  const s = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.equal(s.rollladen_id, "a");
  assert.deepEqual(s.daten.gruppen_regeln, { g_sued_sturm: { nach: "m" } }, "Sturm hinter Manuell, Anpassungen der gelöschten Gruppe weg");
  panel.remove();
});

test("Gruppe löschen ohne betroffene Reihenfolge speichert keinen Rollladen", async () => {
  const { panel, aufrufe } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="gruppe-loeschen-liste"][data-id="dach"]');
  await warte();
  assert.ok(aufrufe.some((a) => a.type === "shuttermind/gruppe_loeschen"));
  assert.ok(!aufrufe.some((a) => a.type === "shuttermind/speichern"));
  panel.remove();
});

test("Rollladen aus der Gruppe nehmen: Regeln anderer Gruppen dahinter bleiben an ihrer Stelle", async () => {
  const { panel, aufrufe, daten } = mitZweiGruppen();
  daten.gruppen_regeln = { g_dach_frost: { nach: "m" }, g_sued_sturm: { nach: "g_dach_frost" } };
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  panel._entwurf.rollladen = [];
  await klick(panel, '[data-aktion="gruppe-speichern"]');
  await warte();
  const s = aufrufe.find((a) => a.type === "shuttermind/speichern");
  assert.ok(s, "Rollladen wird mitgespeichert");
  assert.deepEqual(s.daten.gruppen_regeln, { g_sued_sturm: { nach: "m" } });
  panel.remove();
});

test("ohneGruppe: nichts zu tun, wenn keine Regel nach einer Regel dieser Gruppe steht", () => {
  const daten = { modi: [{ id: "m", typ: "manuell" }], gruppen_regeln: { g_sued_sturm: { nach: "m" } } };
  assert.equal(modul.ohneGruppe(daten, ZWEI_GRUPPEN, "a", "dach"), null);
  assert.equal(modul.ohneGruppe({ modi: [] }, ZWEI_GRUPPEN, "a", "dach"), null);
});

test("ohneEintrag: entfernte Gruppenregel verliert ihre Anpassung, die nächste rückt an ihre Stelle", () => {
  const modi = [{ id: "m", typ: "manuell" }];
  const daten = { modi, gruppen_regeln: { g_dach_frost: { nach: "m", aus: true }, g_dach_hitze: { nach: "g_dach_frost" } } };
  const liste = modul.gemischteReihenfolge(daten, ZWEI_GRUPPEN, "a");
  const neu = modul.ohneEintrag(daten, liste, (x) => x.mid === "g_dach_frost");
  assert.equal(neu.gruppen_regeln.g_dach_frost, undefined);
  assert.equal(neu.gruppen_regeln.g_dach_hitze.nach, "m");
});

function mitVorlage({ eigenerZeitmodus = false } = {}) {
  const zeit = { ...modul.leererModus("zeit", []), id: "abend", name: "Abend" };
  const gruppen = [{ id: "schlummer", name: "Kinderzimmer", rollladen: ["a"], regeln: [zeit] }];
  const fv = { standard: { aktion: "ignorieren" }, pro_zustand: {} };
  const modi = [{ id: "m", typ: "manuell", name: "Manuell", aktiv: true, einstellungen: {}, fenster_verhalten: fv }];
  if (eigenerZeitmodus) modi.push({ ...modul.leererModus("zeit", ["m"]), id: "z", name: "Mein Zeitplan" });
  const daten = { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi, standardposition: 100 };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "a", daten, entitaeten: {} }] });
  const original = hass.callWS;
  hass.callWS = async (msg) => {
    if (msg.type === "shuttermind/zentrale") return { einstellungen: { gruppen } };
    if (msg.type.startsWith("shuttermind/gruppe_")) {
      aufrufe.push(msg);
      return { ok: true, id: "schlummer" };
    }
    return original(msg);
  };
  return { panel, aufrufe };
}

test("Gruppen-Editor: Zeit- und Schlummermodus anlegen, Fensterverhalten nur „Standard“", async () => {
  const { panel, aufrufe } = mitVorlage();
  await warte();
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="schlummer"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  assert.match(finde(panel, '[data-aktion="gr-tab"][data-tab="regeln"]').textContent, /Modi \(1\)/);
  assert.match(finde(panel, ".regel-zu").textContent, /Abend/);
  await klick(panel, '[data-aktion="regel-neu"][data-typ="schlummer"]');
  assert.equal(panel._entwurf.modi[1].typ, "schlummer");
  assert.ok(finde(panel, ".regel-modus .modus-kopf"), "offen mit dem vollen Modus-Formular");
  assert.match(root(panel).textContent, /die Gruppe kennt die Fensterzustände der einzelnen Rollläden nicht/);
  panel._entwurf.modi[0].fenster_verhalten.pro_zustand = { gekippt: { aktion: "pausieren" } }; // z. B. aus einer Sicherung
  await klick(panel, '[data-aktion="gruppe-speichern"]');
  const g = aufrufe.find((a) => a.type === "shuttermind/gruppe_speichern").gruppe;
  assert.deepEqual(g.regeln.map((r) => r.typ), ["zeit", "schlummer"]);
  assert.deepEqual(g.regeln[0].fenster_verhalten.pro_zustand, {});
  panel.remove();
});

test("Rollladen → Modi: Gruppenvorlage anpassen, Doppelung zeigen, als eigenen Modus übernehmen", async () => {
  const { panel } = mitVorlage({ eigenerZeitmodus: true });
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  await klick(panel, '[data-aktion="tab"][data-tab="modi"]');
  const zeile = () => finde(panel, ".gruppen-regel");
  assert.match(zeile().textContent, /hat schon einen eigenen Modus „Zeit“/);
  await klick(panel, '[data-aktion="gr-anpassen"][data-mid="g_schlummer_abend"]');
  const setze = (feld, wert) => {
    const el = finde(panel, `[data-ga="${feld}"][data-mid="g_schlummer_abend"]`);
    el.value = wert;
    el.dispatchEvent(new Event("change"));
  };
  setze("position_zu", "0");
  setze("versatz_min", "-15");
  setze("position_auf", "150"); // ungültig: bleibt leer
  assert.deepEqual(panel._entwurf.gruppen_regeln.g_schlummer_abend, { position_zu: 0, versatz_min: -15 });
  assert.match(zeile().textContent, /angepasst: zu 0 %, −15 Min\./);
  setze("versatz_min", "");
  assert.deepEqual(panel._entwurf.gruppen_regeln.g_schlummer_abend, { position_zu: 0 });
  await klick(panel, '[data-aktion="gr-uebernehmen"][data-mid="g_schlummer_abend"]');
  const e = panel._entwurf;
  const kopie = e.modi.find((m) => m.name === "Abend (eigen)");
  assert.ok(kopie && kopie.id !== "g_schlummer_abend" && !kopie.id.startsWith("g_"));
  assert.equal(kopie.einstellungen.plaene.winter.zufahren.position, 0, "mit der Anpassung kopiert");
  assert.equal(e.gruppen_regeln.g_schlummer_abend.aus, true, "der Gruppenmodus gilt hier nicht mehr");
  const reihe = modul.gemischteReihenfolge(e, panel._gruppen, "a").map((x) => (x.art === "regel" ? x.mid : x.modus.id));
  assert.equal(reihe[reihe.indexOf("g_schlummer_abend") + 1], kopie.id, "die Kopie steht direkt dahinter");
  assert.equal(e.modi[panel._modusTab], kopie, "der Reiter der Kopie ist offen");
  panel.remove();
});

test("Gruppen-Editor: „Gilt für“ zeigt Doppelung und Anpassung", async () => {
  const { panel } = mitVorlage({ eigenerZeitmodus: true });
  await warte();
  panel._liste[0].daten.gruppen_regeln = { g_schlummer_abend: { position_zu: 0 } };
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="schlummer"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="regeln"]');
  await klick(panel, '[data-aktion="regel-auf"][data-id="abend"]');
  const chip = finde(panel, '[data-aktion="gr-gilt"][data-id="a"]').closest(".chip");
  assert.match(chip.textContent, /⚠/);
  assert.match(chip.textContent, /✎/);
  assert.match(chip.getAttribute("title"), /angepasst: zu 0 %/);
  assert.match(root(panel).textContent, /hat schon einen eigenen Modus „Zeit“/);
  await klick(panel, '[data-aktion="gr-tab"][data-tab="reihenfolge"]');
  assert.ok(finde(panel, ".rb-regel.angepasst"));
  panel.remove();
});


test("Gruppenvorlage: fehlender Zeitpunkt bleibt fehlend, Versatz begrenzt, Gruppen wie der Server gelesen", () => {
  const zeit = { id: "z", typ: "zeit", einstellungen: { plaene: { winter: { aktiv: true, zufahren: { position: 10 }, auffahren: { aktiv: false } } } } };
  const w = modul.regelAngepasst(zeit, { position_zu: 0, versatz_min: 30 }).einstellungen.plaene.winter;
  assert.ok(!("zeitpunkt" in w.zufahren) && !("zeitpunkt" in w.auffahren));
  const weit = modul.leererModus("zeit", []);
  weit.einstellungen.plaene.winter.zufahren.zeitpunkt.versatz_min = 700;
  assert.equal(modul.regelAngepasst(weit, { versatz_min: 60 }).einstellungen.plaene.winter.zufahren.zeitpunkt.versatz_min, 720);
  const gelesen = modul.gruppenLesen([{ id: "g", rollladen: ["a"], regeln: [
    { id: "m", typ: "manuell" }, { typ: "zeit" }, { id: "s", typ: "begrenzer", fenster_verhalten: { standard: {}, pro_zustand: { gekippt: {} } } }] }, { name: "ohne id" }, null]);
  assert.equal(gelesen.length, 1);
  assert.deepEqual(gelesen[0].regeln.map((r) => r.id), ["s"]);
  assert.deepEqual(gelesen[0].regeln[0].fenster_verhalten.pro_zustand, {});
});

test("Übersicht: Rollladen-Karte zeigt auch die Modi aus Gruppen, in der Reihenfolge", async () => {
  const { panel } = mitZweiGruppen();
  await warte();
  const chips = [...finde(panel, ".rollladen-karte:not(.gruppen-karte)").querySelectorAll(".chip")];
  assert.deepEqual(chips.map((c) => c.textContent.trim()).slice(0, 3), ["🚧 Frost", "🚧 Hitze", "🚧 Sturm"]);
  assert.ok(chips[0].classList.contains("chip-gruppe"));
  assert.match(chips[0].getAttribute("title"), /Dach/);
  assert.match(chips[3].textContent, /Manuell/);
});

test("Rollladen speichern: anderswo geänderte Daten werden nicht ohne Rückfrage überschrieben", async () => {
  const { panel, aufrufe, daten } = mitZweiGruppen();
  await warte();
  await klick(panel, '[data-aktion="bearbeiten"]');
  daten.gruppen_regeln = { g_dach_frost: { aus: true } }; // inzwischen über die Gruppe gespeichert
  const bestaetigen = window.confirm;
  let frage = "";
  window.confirm = (t) => { frage = t; return false; };
  await klick(panel, '[data-aktion="speichern"]');
  window.confirm = bestaetigen;
  assert.match(frage, /inzwischen anderswo gespeichert/);
  assert.ok(!aufrufe.some((a) => a.type === "shuttermind/speichern"), "abgelehnt: nichts gespeichert");
  panel.remove();
});

test("Gruppen-Editor: scheitert ein Rollladen, bleibt der Editor mit seinen Änderungen offen; Doppelklick speichert einmal", async () => {
  const { panel, aufrufe, hass } = mitZweiGruppen();
  await warte();
  const vorher = hass.callWS;
  hass.callWS = async (msg) => (msg.type === "shuttermind/speichern" ? (aufrufe.push(msg), { ok: false, fehler: ["Position fehlt"] }) : vorher(msg));
  await klick(panel, '[data-aktion="gruppe-bearbeiten"][data-id="dach"]');
  await klick(panel, '[data-aktion="gr-tab"][data-tab="reihenfolge"]');
  await klick(panel, '.rb[data-pos="0"]');
  await klick(panel, '[data-aktion="gr-schieb"][data-wert="1"]');
  const knopf = finde(panel, '[data-aktion="gruppe-speichern"]');
  knopf.click();
  knopf.click();
  await warte();
  await warte();
  assert.equal(aufrufe.filter((a) => a.type === "shuttermind/gruppe_speichern").length, 1);
  assert.equal(panel._ansicht, "gruppe");
  assert.match(finde(panel, ".fehler").textContent, /Gruppe ist gespeichert, aber nicht alle Rollläden/);
  assert.match(finde(panel, ".fehler").textContent, /Büro: Position fehlt/);
  assert.ok(panel._grRollladen.a, "die Änderung am Rollladen bleibt stehen");
  panel.remove();
});

test("Wandschalter anlernen: Schritte aufnehmen, Frage beantworten, übernehmen", async () => {
  const manuell = modul.leererModus("manuell", []);
  manuell.einstellungen.wandschalter = [{ id: "w", name: "Flur", auf_entity: "", zu_entity: "" }];
  const daten = { ...modul.leererRollladen(), name: "Büro", cover: { ...modul.leererRollladen().cover, entity_id: "cover.buero" }, modi: [manuell] };
  const { panel, aufrufe, hass } = neuesPanel({ liste: [{ id: "b", daten }] });
  const auswertungen = [
    { fragen: ["eine_taste"], hinweise: [], fertig: false, unterstuetzt: false, am_antrieb: false, uebernahme: null,
      tasten: { auf: { typ: "text", entity: "sensor.aktion", wiederholen: [], kandidaten: [], text: "Meldung als Text", richtung: "Auf" } } },
    { fragen: [], hinweise: [], fertig: true, unterstuetzt: true, am_antrieb: false,
      tasten: { auf: { typ: "text", entity: "sensor.aktion", wiederholen: [], kandidaten: [], text: "Meldung als Text", richtung: "Auf" } },
      uebernahme: { auf_entity: "sensor.aktion", zu_entity: null, am_antrieb: false, angelernt: { auf: { quell_entity: "sensor.aktion", typ: "text", beschreibung: "Meldung als Text" } } } },
  ];
  const ursprung = hass.callWS;
  let aufnahmen = 0;
  panel._anlPause = 0;
  hass.callWS = async (msg) => {
    if (msg.type !== "shuttermind/anlernen") return ursprung(msg);
    aufrufe.push(msg);
    if (msg.aktion === "aufnehmen") {
      aufnahmen += 1;
      if (aufnahmen === 4) return new Promise(() => {}); // „Zu“ drückt niemand
      // die zweite Meldung steht noch auf „an“: dort wartet der Assistent
      return { ok: true, meldungen: [{ entity_id: "sensor.aktion", zeit: 1, zustand: "x" }], antrieb_gefahren: false,
        bleibt_an: aufnahmen === 2 ? ["switch.rast"] : [] };
    }
    if (msg.aktion === "auswerten") return { ok: true, ergebnis: auswertungen.shift() };
    return { ok: true };
  };
  await warte();
  panel._bearbeiten("b");
  await klick(panel, '[data-aktion="tab"][data-tab="wandschalter"]');
  assert.ok(finde(panel, '[data-tab-panel="wandschalter"] [data-aktion="anl-start"]'));
  assert.equal(finde(panel, '[data-tab-panel="modi"] [data-aktion="anl-start"]'), null); // nicht doppelt bei den Modi
  await klick(panel, '[data-aktion="anl-start"]');
  assert.match(finde(panel, "[data-anlernen]").textContent, /Schritt 1 von 6/);
  await klick(panel, '[data-aktion="anl-aufnehmen"]'); await warte(); // „Los“: die nächste Aufnahme läuft von selbst an
  assert.match(finde(panel, "[data-anlernen]").textContent, /Schritt 3 von 6.*switch\.rast steht noch auf „an“/s);
  await klick(panel, '[data-aktion="anl-aufnehmen"]'); await warte();
  assert.match(finde(panel, "[data-anlernen]").textContent, /Schritt 4 von 6.*Jetzt drücken/s);
  assert.equal(finde(panel, '[data-aktion="anl-aufnehmen"]'), null);
  await klick(panel, '[data-aktion="anl-keine-zu"]');
  assert.match(finde(panel, "[data-anlernen]").textContent, /nur diese eine Taste/);
  await klick(panel, '[data-aktion="anl-frage"][data-wert="nein"]');
  await klick(panel, '[data-aktion="anl-uebernehmen"]');
  const w = panel._entwurf.modi.find((m) => m.typ === "manuell").einstellungen.wandschalter[0];
  assert.equal(w.auf_entity, "sensor.aktion");
  assert.equal(w.angelernt.auf.typ, "text");
  const anlern = aufrufe.filter((a) => a.type === "shuttermind/anlernen");
  assert.deepEqual(anlern.map((a) => a.aktion), ["aufnehmen", "aufnehmen", "aufnehmen", "aufnehmen", "auswerten", "auswerten", "beenden"]);
  assert.equal(anlern[5].antworten.eine_taste, false);
  assert.match(root(panel).textContent, /Angelernt/);
  panel.remove();
});


async function wandPanel(wand, states = {}) {
  const manuell = modul.leererModus("manuell", []);
  manuell.einstellungen.wandschalter = [wand];
  const daten = { ...modul.leererRollladen(), name: "Büro", cover: { ...modul.leererRollladen().cover, entity_id: "cover.buero" }, modi: [manuell] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "b", daten }] });
  panel.hass = { ...hass, states: { ...hass.states, ...states } };
  await warte();
  panel._bearbeiten("b");
  await klick(panel, '[data-aktion="tab"][data-tab="wandschalter"]');
  return { panel, w: () => panel._entwurf.modi[0].einstellungen.wandschalter[0] };
}

const HM = ["press_short", "press_long", "press_long_start", "press_cont", "press_long_release"];
const GELERNT = { quell_entity: "event.auf", typ: "ereignis", kurz: "press_short", lang: "press_long_release", beschreibung: "Ereignis-Taster" };

test("Wandschalter: ohne Anlernen sind die Aktionen gesperrt und zeigen Auf/Zu", async () => {
  const { panel } = await wandPanel({ id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: "event.zu" });
  const kurz = finde(panel, '[data-pfad$="aktionen.auf.kurz"]');
  assert.ok(kurz.disabled && kurz.value === "auf");
  assert.ok(finde(panel, '[data-pfad$="aktionen.zu.lang"]').disabled);
  assert.equal(finde(panel, '[data-pfad$="aktionen.zu.kurz"]').value, "zu");
  assert.match(text2(panel), /Erst nach dem Anlernen wählbar/);
  panel.remove();
});

test("Wandschalter: angelernter Ereignis-Taster – Rollen, Aktion, Position", async () => {
  const { panel, w } = await wandPanel(
    { id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: "event.zu", angelernt: { auf: GELERNT } },
    { "event.auf": { state: "x", attributes: { event_types: HM } } },
  );
  assert.equal(finde(panel, '[data-pfad$="aktionen.auf.kurz"]').disabled, false);
  assert.ok(finde(panel, '[data-pfad$="aktionen.auf.lang"]'));
  assert.equal(finde(panel, '[data-pfad$="rollen.auf.press_short"]').value, "kurz");
  assert.equal(finde(panel, '[data-pfad$="rollen.auf.press_long_start"]').value, "ignorieren");
  assert.equal(finde(panel, '[data-pfad$="rollen.auf.press_long_release"]').value, "lang");
  // eine Rolle ändern hält alle fest (sonst würden die übrigen vergessen)
  await eingabe(panel, "modi.0.einstellungen.wandschalter.0.rollen.auf.press_long", "ignorieren");
  assert.deepEqual(w().rollen.auf, { press_short: "kurz", press_long: "ignorieren", press_long_start: "ignorieren", press_cont: "ignorieren", press_long_release: "lang" });
  // Aktion „Position“ legt „position:50“ ab, die Zahl darunter ändert sie
  await eingabe(panel, "modi.0.einstellungen.wandschalter.0.aktionen.auf.kurz", "position");
  assert.equal(w().aktionen.auf.kurz, "position:50");
  const zahl = finde(panel, 'input[data-pfad$="aktionen.auf.kurz"]');
  zahl.value = "70";
  zahl.dispatchEvent(new window.Event("change", { bubbles: true }));
  await warte();
  assert.equal(w().aktionen.auf.kurz, "position:70");
  await eingabe(panel, "modi.0.einstellungen.wandschalter.0.aktionen.auf.lang", "stopp");
  assert.equal(w().aktionen.auf.lang, "stopp");
  assert.ok([...root(panel).querySelectorAll('[data-pfad$="aktionen.auf.lang"] option')].some((o) => o.value.startsWith("modus:")));
  panel.remove();
});

test("Wandschalter: eine Druckart und Betrieb bei Rast- und Wechselschaltern", async () => {
  const { panel, w } = await wandPanel({
    id: "w", name: "Keller", auf_entity: "switch.rast", zu_entity: "",
    angelernt: { auf: { quell_entity: "switch.rast", typ: "wechsel", beschreibung: "Stromstoß" } },
  });
  assert.equal(finde(panel, '[data-pfad$="aktionen.auf.lang"]'), null);
  assert.equal(finde(panel, '[data-pfad$="betrieb.auf"]').value, "aenderung");
  await eingabe(panel, "modi.0.einstellungen.wandschalter.0.betrieb.auf", "fahren");
  assert.equal(w().betrieb.auf, "fahren");
  panel.remove();
});

test("Wandschalter: eigene Entität für den langen Druck schaltet die Wahl frei", async () => {
  const { panel, w } = await wandPanel({ id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: "" });
  await eingabe(panel, "modi.0.einstellungen.wandschalter.0.auf_lang_entity", "event.auf_lang");
  assert.equal(w().auf_lang_entity, "event.auf_lang");
  assert.equal(finde(panel, '[data-pfad$="aktionen.auf.lang"]').disabled, false);
  panel.remove();
});


test("Wandschalter: Entität wechseln verwirft Rollen und Betrieb dieser Taste", async () => {
  const { panel, w } = await wandPanel(
    { id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: "", angelernt: { auf: GELERNT },
      rollen: { auf: { press_short: "kurz" } }, betrieb: { auf: "fahren" } },
    { "event.auf": { state: "x", attributes: { event_types: HM } } },
  );
  await eingabe(panel, "modi.0.einstellungen.wandschalter.0.auf_entity", "event.neu");
  assert.equal(w().rollen.auf, undefined);
  assert.equal(w().betrieb.auf, undefined);
  panel.remove();
});

test("Wandschalter: Aufheben-Aktionen erscheinen nur, wenn es den Modus gibt", async () => {
  const wand = { id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: null, angelernt: { auf: GELERNT } };
  const werte = (panel) => [...finde(panel, '[data-pfad$="aktionen.auf.kurz"]').options].map((o) => o.value);
  const { panel } = await wandPanel(wand);
  assert.ok(werte(panel).includes("weiter"));
  for (const w of ["schlummer_aufheben", "hitze_aussetzen", "alles_aufheben"]) assert.ok(!werte(panel).includes(w));
  panel._entwurf.modi.push(modul.leererModus("schlummer", []), modul.leererModus("hitzeschutz", []));
  panel._zeichne();
  const alle = werte(panel);
  assert.deepEqual(alle.slice(alle.indexOf("schlummer_aufheben"), alle.indexOf("schlummer_aufheben") + 4),
    ["schlummer_aufheben", "hitze_aussetzen", "alles_aufheben", "weiter"]);
});

test("Wandschalter: Modi aus der Gruppe zählen beim Schalten und Aufheben mit", async () => {
  const wand = { id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: null, angelernt: { auf: GELERNT } };
  const { panel } = await wandPanel(wand);
  panel._gruppen = [{ id: "og", name: "OG", rollladen: ["b"], regeln: [{ ...modul.leererModus("schlummer", []), id: "k", name: "Kinder" }] }];
  panel._zeichne();
  const werte = () => [...finde(panel, '[data-pfad$="aktionen.auf.kurz"]').options].map((o) => o.value);
  for (const w of ["schlummer_aufheben", "alles_aufheben", "modus:g_og_k"]) assert.ok(werte().includes(w), w);
  panel._entwurf.gruppen_regeln = { g_og_k: { aus: true } }; // hier abgeschaltet
  panel._zeichne();
  for (const w of ["schlummer_aufheben", "modus:g_og_k"]) assert.ok(!werte().includes(w), w);
});

test("Fehlende Position steht auffällig im Kasten, lange Hilfetexte dürfen breit umbrechen", async () => {
  const { panel } = await wandPanel({ id: "w", name: "Flur", auf_entity: "event.auf", zu_entity: null });
  assert.equal(panel._lueckenZeigen("Zufahren auf ? % und höchstens bis ? % zu."),
    'Zufahren <b class="fehlt">⚠ Position fehlt</b> und höchstens <b class="fehlt">⚠ Position fehlt</b>.');
  assert.equal(panel._lueckenZeigen("auf 40 %"), "auf 40 %");
  panel._info = { ...panel._info, ansicht: { experte: false } }; // im Expertenmodus werden lange Texte eingeklappt
  assert.ok(panel._feld("A", "a", "", { hinweis: "x".repeat(140) }).includes("weit"));
  assert.ok(!panel._feld("A", "a", "", { hinweis: "kurz" }).includes("weit"));
});

test("Reiterleisten: seitlich scrollbar, aber ohne senkrechte Leiste", async () => {
  // Die Unterstreichung ragte 2 px heraus und erzeugte eine senkrechte Scrollleiste.
  const { panel } = neuesPanel();
  await panel._laden();
  const css = root(panel).querySelector("style").textContent;
  const leiste = css.match(/\.tabs, \.modus-tabs, \.unter-tabs \{([^}]*)\}/)[1];
  assert.match(leiste, /overflow-y: hidden/);
  assert.doesNotMatch(css.match(/\.tab, \.modus-tab, \.unter-tab \{([^}]*background[^}]*)\}/)[1], /margin-bottom: -/);
});

test("Allgemein: Hinweis, solange kein Wetterschutz eingerichtet ist", async () => {
  const { panel } = neuesPanel();
  await panel._laden();
  const hinweis = (modi) => panel._htmlWetterHinweis({ modi });
  assert.match(hinweis([]), /Kein Wetterschutz eingerichtet/);
  assert.match(hinweis([{ typ: "zeit", aktiv: true }, { typ: "wetterschutz", aktiv: false }]), /Antriebe/);
  assert.equal(hinweis([{ typ: "wetterschutz", aktiv: true }]), "");
});

test("Markise: Vorgaben nach den Zahlen von Home Assistant (100 % = ausgefahren)", async () => {
  const entwurf = modul.leererRollladen();
  modul.stelleBehangUm(entwurf, "markise");
  assert.equal(entwurf.standardposition, 0, "Grundstellung eingefahren");
  const wetter = modul.passeModusAnBehang(modul.leererModus("wetterschutz", []), "markise");
  assert.ok(wetter.einstellungen.ausloeser.every((a) => a.position === 0), "Wetterschutz fährt ein");
  const hitze = modul.passeModusAnBehang(modul.leererModus("hitzeschutz", []), "markise");
  assert.equal(hitze.einstellungen.position, 100, "Hitzeschutz fährt aus");
  assert.equal(hitze.einstellungen.nie_auffahren, false);
  assert.ok(modul.passeModusAnBehang(modul.leererModus("wetterschutz", []), "rollladen").einstellungen.ausloeser.every((a) => a.position === null), "beim Rollladen bleibt die Vorgabe leer (= ganz auf)");
  modul.stelleBehangUm(entwurf, "rollladen");
  assert.equal(entwurf.standardposition, null, "beim Zurückstellen neu wählen");

  const { panel } = neuesPanel();
  await panel._laden();
  assert.equal(panel._htmlBehang({ behangtyp: "rollladen" }), "", "ohne Experimentelles keine Auswahl");
  assert.match(panel._htmlBehang({ behangtyp: "markise" }), /100 % = ganz ausgefahren/);
});

test("Markise: Wörter für Panel und Karten, eigene Namen und Eingaben bleiben", async () => {
  const t = modul.markiseText;
  assert.equal(t("Der Rollladen fährt ganz zu, „Zufahren“ und „auffahren“"), "Die Markise fährt ganz ein, „Einfahren“ und „ausfahren“");
  assert.equal(t("30 % offen, aufgefahren, Zufahr-Zeitpunkt"), "30 % ausgefahren, ausgefahren, Einfahr-Zeitpunkt");
  assert.equal(t("Zufall, Fenster offen, fährt auf 30 %"), "Zufall, Fenster offen, fährt auf 30 %", "nichts anderes anfassen");
  assert.equal(t("Alle Rollläden"), "Alle Rollläden");

  const { panel } = neuesPanel();
  await panel._laden();
  const div = panel._root.ownerDocument.createElement("div");
  div.innerHTML = '<p title="Zufahren">Rollladen Süd: Zufahren</p><input value="Zufahren"><div data-behang-wahl>Rollladen</div>';
  modul.uebersetzeMarkise(div, ["Rollladen Süd"]);
  assert.equal(div.querySelector("p").textContent, "Rollladen Süd: Einfahren");
  assert.equal(div.querySelector("p").title, "Einfahren");
  assert.equal(div.querySelector("input").value, "Zufahren");
  assert.equal(div.querySelector("[data-behang-wahl]").textContent, "Rollladen");

  const block = (datei) => {
    const text = fs.readFileSync(path.join(hier, "..", "custom_components", "shuttermind", "frontend", datei), "utf8").replace(/\r/g, "");
    return text.slice(text.indexOf("const MARKISE_WORTE"), text.indexOf("export function uebersetzeGemischt"));
  };
  assert.equal(block("panel.js"), block("shuttermind-karten.js"), "beide Dateien haben dieselben Wörter");
});

test("Markise: Panel und Karten übersetzen die gemeinsamen Beispiele wie Python", async () => {
  const beispiele = JSON.parse((await import("node:fs")).readFileSync(new URL("./markise_beispiele.json", import.meta.url), "utf-8"));
  const panel = await import("../custom_components/shuttermind/frontend/panel.js");
  const karten = await import("../custom_components/shuttermind/frontend/shuttermind-karten.js");
  for (const modul of [panel, karten]) {
    for (const [vorher, nachher] of beispiele) {
      const el = document.createElement("div");
      el.textContent = vorher;
      modul.uebersetzeMarkise(el, ["Rollladen Süd"]);
      assert.equal(el.textContent, nachher);
    }
  }
});

test("Markise: gemeinsame Seiten nennen beides, nur Markisen heißen Markisen, ohne Markise bleibt alles", async () => {
  const eintrag = (id, name, behangtyp) => ({ id, daten: { name, behangtyp, cover: { entity_id: "cover.buero" }, standardposition: 0, kontakte: [], fensterzustaende: [], modi: [] } });
  const seite = async (liste) => {
    const { panel } = neuesPanel({ liste });
    await warte();
    await panel._laden();
    return { panel, t: () => finde(panel, ".seite").textContent.replace(/\s+/g, " ") };
  };
  const gemischt = await seite([eintrag("a", "Süd", "markise"), eintrag("b", "West", "rollladen")]);
  assert.match(gemischt.t(), /Rollläden und Markisen/, "gemeinsame Sätze (Gruppen)");
  const bloecke = alle(gemischt.panel, ".block-kopf h3").map((h) => h.textContent.trim().replace(/\s+/g, " "));
  assert.deepEqual(bloecke.slice(0, 2), ["🏠Rollläden (1)", "⛱Markisen (1)"]);
  assert.match(gemischt.t(), /\+ Rollladen /);
  assert.match(gemischt.t(), /\+ Markise /);
  assert.equal(gemischt.panel._worte("Alle Rollläden zurücksetzen?"), "Alle Rollläden und Markisen zurücksetzen?");

  const nur = await seite([eintrag("a", "Süd", "markise")]);
  assert.match(nur.t(), /Markisen/);
  assert.doesNotMatch(nur.t(), /Rollläden/);
  assert.match(nur.t(), /\+ Rollladen\+ Markise/, "ein Rollladen lässt sich weiter anlegen");

  const ohne = await seite([eintrag("b", "West", "rollladen")]);
  assert.match(ohne.t(), /Rollläden/);
  assert.doesNotMatch(ohne.t(), /Markise/);
});

test("Markise: der Behang wird beim Anlegen festgelegt, Vorlagen nur vom selben Behang", async () => {
  const eintrag = (id, name, behangtyp) => ({ id, daten: { name, behangtyp, cover: { entity_id: "cover.buero" }, standardposition: 0, kontakte: [], fensterzustaende: [], modi: [] } });
  const { panel } = neuesPanel({ liste: [eintrag("a", "Süd", "markise"), eintrag("b", "West", "rollladen")] });
  await warte();
  await panel._laden();
  await klick(panel, '[data-aktion="assistent"][data-wert="markise"]');
  assert.equal(panel._entwurf.behangtyp, "markise");
  assert.equal(panel._entwurf.standardposition, 0);
  assert.equal(finde(panel, '[data-pfad="behangtyp"]'), null, "keine Auswahl");
  assert.deepEqual(alle(panel, '[data-aktion="as-start"]').map((b) => b.getAttribute("data-wert")), ["a", ""]);
  await klick(panel, '[data-aktion="as-start"][data-wert=""]');
  assert.equal(panel._entwurf.behangtyp, "markise", "bleibt nach der Wahl des Wegs");
});

test("Markise: Wetterschutz nennt den Vorrang und die Frist bei Sensorausfall, beim Rollladen nicht", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"][data-wert="rollladen"]');
  const modus = { typ: "wetterschutz", einstellungen: modul.ergaenzeWetterschutz({}) };
  panel._entwurf.modi = [modus];
  const html = () => Object.values(panel._htmlWetterschutz(0, modus).panels).join("");
  assert.doesNotMatch(html(), /ausfall_nach_min|Sicherheit geht vor/);
  panel._entwurf.behangtyp = "markise";
  assert.match(html(), /ausfall_nach_min/);
  assert.match(html(), /Sicherheit geht vor/);
  modus.einstellungen.ausloeser.forEach((a) => { a.aktiv = true; a.position = 0; });
  assert.doesNotMatch(html(), /Position bei Auslösung/);
  assert.equal(panel._kartenFensterVerhalten(0, modus), "");
  assert.match(modul.wetterschutzText(modus.einstellungen, null, true), /länger als 5 Min\., fährt sie ein/);
  assert.match(modul.wetterschutzText(modus.einstellungen), /bleibt ein laufender Schutz bestehen/);
  modus.einstellungen.ausloeser[0].position = 100;
  assert.match(html(), /Position bei Auslösung/, "eine falsche Position bleibt änderbar");
  modus.einstellungen.ausloeser[0].position = null;
  assert.match(html(), /Position bei Auslösung/, "ein geleertes Feld bleibt sichtbar");
  modus.einstellungen.ausfall_nach_min = 2000;
  assert.match(modul.wetterschutzText(modus.einstellungen, null, true), /länger als 5 Min/);
  modus.einstellungen.ausfall_nach_min = "";
  panel._info = { ...panel._info, zentrale_warnsensoren: ["binary_sensor.warnung_1"],
    nina_ueberschriften: { "binary_sensor.warnung_1": { ueberschrift: "sensor.ueberschrift_1", deaktiviert: true } } };
  assert.match(html(), /fährt die Markise hier nicht ein[\s\S]*sensor\.ueberschrift_1/);
  panel._entwurf.behangtyp = "rollladen";
  assert.doesNotMatch(html(), /hier nicht ein/, "nur bei der Markise");
  panel._entwurf.behangtyp = "markise";
  panel._info.nina_ueberschriften["binary_sensor.warnung_1"].deaktiviert = false;
  assert.doesNotMatch(html(), /hier nicht ein/);
  modul.bereinigeWetterschutz(modus.einstellungen);
  assert.ok(!("ausfall_nach_min" in modus.einstellungen), "leer = Vorgabe");
});

test("Markise: Beim Alarm mit anderer Position steht ein Hinweis", async () => {
  const eintrag = (id, name, behangtyp) => ({ id, daten: { name, behangtyp, cover: { entity_id: "cover.buero" }, standardposition: 0, kontakte: [], fensterzustaende: [], modi: [] } });
  const { panel } = neuesPanel({ liste: [eintrag("m", "Terrasse", "markise"), eintrag("r", "Bad", "rollladen")] });
  await warte();
  await panel._laden();
  assert.match(panel._htmlAlarmMarkise({ position: 100, rollladen: [] }, 0), /Nicht bestätigt[\s\S]*Terrasse fährt bei diesem Alarm ein/);
  assert.match(panel._htmlAlarmMarkise({ position: 100, rollladen: [], markise_bestaetigt: 100 }, 0), /fährt bei diesem Alarm auf 100 %[\s\S]*checked/);
  assert.match(panel._htmlAlarmMarkise({ position: 50, rollladen: ["m", "r"], markise_bestaetigt: 100 }, 0), /Nicht bestätigt[\s\S]*nicht auf 50 %/, "andere Position: neu bestätigen");
  panel._zentraleEntwurf = { alarme: [{ position: 100, rollladen: [] }] };
  panel._zeichne = () => {};
  panel._alarmAktion("alarm-markise", { i: "0" });
  assert.equal(panel._zentraleEntwurf.alarme[0].markise_bestaetigt, 100);
  panel._alarmAktion("alarm-markise", { i: "0" });
  assert.equal(panel._zentraleEntwurf.alarme[0].markise_bestaetigt, null);
  assert.equal(panel._htmlAlarmMarkise({ position: 0, rollladen: [] }), "");
  assert.equal(panel._htmlAlarmMarkise({ position: 100, rollladen: ["r"] }), "", "Markise nicht angehakt");
});

test("Jalousie: eigener Block, Anlegen mit Lamellen-Vorgaben", async () => {
  const eintrag = (id, name, behangtyp) => ({ id, daten: { name, behangtyp, cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] } });
  const { panel } = neuesPanel({ liste: [eintrag("r", "Bad", "rollladen"), eintrag("j", "Büro", "jalousie")] });
  await warte();
  await panel._laden();
  const bloecke = alle(panel, ".block-kopf h3").map((h) => h.textContent.trim().replace(/\s+/g, " "));
  assert.deepEqual(bloecke.slice(0, 2), ["🏠Rollläden (1)", "🪟Jalousien (1)"]);
  await klick(panel, '[data-aktion="assistent"][data-wert="jalousie"]');
  assert.equal(panel._entwurf.behangtyp, "jalousie");
  assert.deepEqual([panel._entwurf.lamellen_standard, panel._entwurf.lamellen_leer], [0, "standard"]);
  const html = panel._htmlBehang(panel._entwurf);
  assert.match(html, /Jalousie \/ Raffstore/);
  assert.match(html, /data-pfad="lamellen_standard"/);
  assert.match(html, /Lamellen so lassen/);
});

test("Jalousie: Lamellen-Felder bei Zeit und Hitzeschutz, beim Rollladen nicht; leer wird nicht gespeichert", async () => {
  const { panel } = neuesPanel();
  await warte();
  const zeit = modul.leererModus("zeit", []);
  zeit.einstellungen.plaene.winter.auffahren.aktiv = true;
  const hitze = modul.leererModus("hitzeschutz", [zeit.id]);
  panel._ansicht = "bearbeiten";
  panel._entwurf = modul.leererRollladen();
  panel._entwurf.modi = [zeit, hitze];
  const seiten = () => Object.values(panel._htmlZeit(0, zeit).panels).join("") + JSON.stringify(panel._htmlHitzeschutz(1, hitze));
  assert.doesNotMatch(seiten(), /lamellen/i);
  modul.stelleBehangUm(panel._entwurf, "jalousie");
  const html = seiten();
  for (const pfad of ["winter.zufahren.lamellen", "winter.auffahren.lamellen", "winter.zufahren.alternative_lamellen", "einstellungen.lamellen"]) {
    assert.ok(html.includes(pfad), pfad);
  }
  zeit.einstellungen.plaene.winter.zufahren.lamellen = "40";
  zeit.einstellungen.plaene.winter.auffahren.lamellen = "";
  hitze.einstellungen.lamellen = "";
  const d = panel._bereinigt(panel._entwurf);
  assert.equal(d.modi[0].einstellungen.plaene.winter.zufahren.lamellen, 40);
  assert.equal(d.modi[0].einstellungen.plaene.winter.auffahren.lamellen, null);
  assert.equal(d.modi[1].einstellungen.lamellen, null);
  assert.match(modul.planText(INFO, "winter", { ...zeit.einstellungen.plaene.winter, aktiv: true }), /\(Lamellen 40 %\)/);
});

test("Jalousie außen oder innen: Wetterschutz nach oben, Lamellen auch bei Fenster, Grenze/Sperre und Alarm", async () => {
  const jal = { id: "j", daten: { name: "Büro", behangtyp: "jalousie", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] } };
  const { panel } = neuesPanel({ liste: [jal] });
  await warte();
  await panel._laden();
  panel._ansicht = "bearbeiten";
  panel._entwurf = modul.leererRollladen();
  modul.stelleBehangUm(panel._entwurf, "jalousie");
  assert.match(panel._htmlBehang(panel._entwurf), /Außen oder innen\?/);
  assert.ok(modul.fehlendeAngaben(panel._entwurf, "antrieb").includes("Außen oder innen"));
  const wetter = modul.leererModus("wetterschutz", []);
  for (const a of wetter.einstellungen.ausloeser) a.position = 0;
  modul.passeModusAnBehang(wetter, "jalousie", "innen");
  assert.ok(wetter.einstellungen.ausloeser.every((a) => a.position === 0));
  modul.passeModusAnBehang(wetter, "jalousie", "aussen");
  assert.ok(wetter.einstellungen.ausloeser.every((a) => a.position === 100));
  panel._entwurf.montage = "aussen";
  assert.equal(modul.wetterVorrang(panel._entwurf), "raffstore");
  panel._entwurf.modi = [wetter];
  const html = panel._htmlWetterschutz(0, wetter).panels.ausloeser;
  assert.match(html, /fährt der Raffstore ganz hoch/);
  assert.match(modul.wetterschutzText({ ausloeser: [{ art: "sturm", aktiv: true, position: 100 }] }, null, "raffstore"), /fährt der Raffstore ganz hoch/);

  assert.match(panel._aktionsFelder("fenster_standard", { aktion: "position", wert: 50 }, [["position", "Feste Position"]], "Aktion"), /fenster_standard\.lamellen/);
  const begrenzer = modul.leererModus("begrenzer", []);
  begrenzer.einstellungen.art = "fest";
  assert.match(JSON.stringify(panel._htmlBegrenzer(0, begrenzer)), /fest_lamellen/);
  panel._entwurf.fenster_standard = { aktion: "position", wert: 50, lamellen: "30" };
  panel._entwurf.modi = [];
  assert.equal(panel._bereinigt(panel._entwurf).fenster_standard.lamellen, 30);
  panel._entwurf.fenster_standard = { aktion: "position", wert: 50, lamellen: "" };
  assert.ok(!("lamellen" in panel._bereinigt(panel._entwurf).fenster_standard));
  panel._ansicht = "zentrale";
  assert.match(panel._htmlAlarme({ alarme: [{ id: "a", position: 100, rollladen: [] }] }).toString(), /alarme\.0\.lamellen/);
});

test("Jalousie: eigene Wörter im Panel", async () => {
  const jal = { id: "j", daten: { name: "Büro", behangtyp: "jalousie", cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] } };
  const { panel } = neuesPanel({ liste: [jal] });
  await warte();
  await panel._laden();
  assert.equal(panel._behangArt(), "jalousie");
  assert.equal(panel._worte("Der Rollladen fährt zu."), "Die Jalousie fährt zu.");
  const text = finde(panel, ".seite").textContent.replace("+ Rollladen", ""); // der Anlege-Knopf meint einen Rollladen
  assert.doesNotMatch(text, /Rollladen(?![\p{L}])/u);
});

test("Jalousie: Wörter wie in Python, Zusammenfassungen mit Lamellen, Vorlagen nur vom selben Behang", async () => {
  const beispiele = JSON.parse(fs.readFileSync(path.join(hier, "jalousie_beispiele.json"), "utf-8"));
  for (const [vorher, nachher] of beispiele) assert.equal(modul.behangText(vorher, "jalousie"), nachher);
  assert.match(modul.begrenzerText({ art: "fest", fest_position: 10, fest_lamellen: 30 }), /auf 10 % \(Lamellen 30 %\)/);
  assert.doesNotMatch(modul.begrenzerText({ art: "fest", fest_position: 10, fest_lamellen: null }), /Lamellen/);
  const hitze = { ...modul.leereHitzeschutzEinstellungen(), position: 30, lamellen: 45 };
  assert.match(modul.hitzeschutzText(INFO, hitze), /auf 30 % \(Lamellen 45 %\)/);

  const eintrag = (id, name, behangtyp) => ({ id, daten: { name, behangtyp, cover: { entity_id: "cover.buero" }, standardposition: 100, kontakte: [], fensterzustaende: [], modi: [] } });
  const { panel } = neuesPanel({ liste: [eintrag("j", "Wohnzimmer", "jalousie"), eintrag("r", "Büro", "rollladen")] });
  await warte();
  await panel._laden();
  await klick(panel, '[data-aktion="assistent"][data-wert="jalousie"]');
  assert.deepEqual(alle(panel, '[data-aktion="as-start"]').map((b) => b.getAttribute("data-wert")), ["j", ""]);
});

// --- Englische Oberfläche (Abschnitt 1: Übersicht und Einstellungen) ----------------------------------------

test("Sprache: jeder Text in tr(…) hat eine englische Fassung mit denselben Platzhaltern", () => {
  const code = fs.readFileSync(quelle, "utf8");
  const [davor, rest] = code.split("export const EN = {");
  const quelltext = davor + rest.slice(rest.indexOf("\n};"));
  const texte = [...quelltext.matchAll(/\btr\("((?:[^"\\]|\\.)*)"/g)].map((m) => JSON.parse(`"${m[1]}"`));
  for (const m of quelltext.matchAll(/\btr\([^()"]*\? "([^"]*)" : "([^"]*)"/g)) texte.push(m[1], m[2]);
  assert.ok(texte.length > 250, `nur ${texte.length} Texte gefunden`);
  assert.deepEqual([...new Set(texte.filter((s) => !(s in modul.EN)))], []);
  for (const [de, en] of Object.entries(modul.EN)) {
    assert.deepEqual((en.match(/\{\w+\}/g) || []).sort(), (de.match(/\{\w+\}/g) || []).sort(), de);
  }
});

const DEUTSCH = /[äöüÄÖÜß]|\b(der|die|das|und|nicht|ist|Uhr|Ein|Aus|oder|für|mit|wird|kein|Keine|Noch|Rollladen|Gruppe|Regel)\b/;
/** Alles Lesbare unter einem Knoten, ohne die genannten Bereiche. */
function lesbarEn(knoten, ohne = "style, [data-z-panel='diagnose']") {
  const teile = [];
  const lauf = (k) => {
    if (k.nodeType === 3) teile.push(k.textContent.trim());
    if (k.nodeType === 1 && k.matches(ohne)) return;
    for (const a of ["title", "aria-label", "placeholder"]) if (k.getAttribute?.(a)) teile.push(k.getAttribute(a));
    for (const kind of k.childNodes) lauf(kind);
  };
  lauf(knoten);
  return teile.filter(Boolean);
}
// Stichwort-Vorgaben der Warnarten sind Suchwörter für deutsche Warnungen, keine Beschriftung
const vorgabe = (s) => /^(Sturm, Orkan|Gewitter|Starkregen, Dauerregen|Glätte, Glatteis|Schnee.*|Frost|Hagel)$/.test(s);

test("Sprache: Übersicht und Einstellungen englisch, Deutsch kommt beim Zurückschalten wieder", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.buero" }, modi: [{ id: "m", typ: "zeit", name: "Time", aktiv: true }] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten, hinweise: 1 }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  panel._gruppen = [{ id: "g", name: "Upstairs", rollladen: ["r1"], staffelung_s: 1.5, regeln: [{ id: "r", typ: "zeit", name: "Night" }] }];
  panel._zeichne();
  const seite = () => finde(panel, ".seite");
  assert.deepEqual(lesbarEn(seite()).filter((s) => DEUTSCH.test(s)), []);
  assert.match(seite().textContent, /Edit/);
  panel._zentraleEntwurf = { jahreszeit: {}, wetter_schwellen: {}, alarme: [{ id: "a", name: "Smoke", entity_id: "", position: 50, rollladen: [] }], wetter_warn_entities: [] };
  panel._ansicht = "zentrale";
  panel._zeichne();
  assert.deepEqual(lesbarEn(seite()).filter((s) => DEUTSCH.test(s) && !vorgabe(s)), []);
  assert.match(seite().textContent, /Weather protection thresholds/);
  panel.hass = { ...hass, language: "de" };
  assert.match(seite().textContent, /Wetterschutz-Schwellen/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
});

test("Sprache: Editor (Allgemein, Fenster, Modus-Übersicht) englisch; neuer Modus bekommt einen englischen Namen", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.buero" }, modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  panel._bearbeiten("r1");
  const e = panel._entwurf;
  e.kontakte = [{ entity_id: "binary_sensor.w", typ: "griff", name: "" }];
  e.fensterzustaende = [{ id: "o", name: "Open", verknuepfung: "oder", bedingungen: [{ entity_id: "binary_sensor.w", op: "ist", wert: "offen" }], verhalten: { aktion: "ignorieren" } }];
  e.modi = ["zeit", "manuell", "schlummer", "begrenzer", "sonderzeitraum", "hitzeschutz", "wetterschutz"].map((t) => modul.leererModus(t, []));
  assert.equal(e.modi[0].name, "Time");
  panel._zeichne();
  const ohne = "style, .modus-zeile .mz-text > .klein, .modus-panel:not([data-modus-panel='uebersicht']), [data-tab-panel='testen'], [data-tab-panel='diagnose'], [data-tab-panel='wandschalter']";
  assert.deepEqual(lesbarEn(finde(panel, ".seite"), ohne).filter((s) => DEUTSCH.test(s)), []);
  assert.match(finde(panel, ".seite").textContent, /Window states/);
  assert.match(finde(panel, ".seite").textContent, /Heat protection/);
  panel.hass = { ...hass, language: "de" };
  assert.match(finde(panel, ".seite").textContent, /Fensterzustände/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
});

test("Sprache: Modi Zeit, Manuell, Schlummer, Grenze/Sperre, Sonderzeitraum und Wandschalter englisch", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.buero" }, modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  panel._bearbeiten("r1");
  const e = panel._entwurf;
  e.modi = ["zeit", "manuell", "schlummer", "begrenzer", "sonderzeitraum"].map((t) => modul.leererModus(t, []));
  const [zeit, manuell, schlummer, begrenzer] = e.modi;
  zeit.einstellungen.plaene.winter.zufahren.zeitpunkt = { art: "helligkeit", wert: 20, fruehestens: "16:00", spaetestens: null };
  zeit.einstellungen.alternative_bedingung = { verknuepfung: "und", konditionen: ["binaer", "zahl", "text", "ereignis"].map((art, i) => ({ ...modul.neueKondition([String(i)]), art })) };
  manuell.einstellungen.spielschutz.aktiv = true;
  manuell.einstellungen.wandschalter = [{ ...modul.neuerWandschalter([]), auf_entity: "switch.a", angelernt: { auf: { quell_entity: "switch.a", typ: "wechsel", beschreibung: "X" } } }];
  assert.equal(manuell.einstellungen.wandschalter[0].name, "Wall switches 1");
  schlummer.einstellungen.plaene.winter.zeitpunkte = [modul.zeitpunktVorgabe("uhrzeit", "19:00")];
  Object.assign(begrenzer.einstellungen, { art: "grenzen", min_position: 15, max_position: 60 });
  const ohne = "style, [data-tab-panel='testen'], [data-tab-panel='diagnose']";
  for (let i = 0; i < e.modi.length; i++) {
    panel._tab = "modi";
    panel._modusTab = i;
    panel._zeichne();
    assert.deepEqual(lesbarEn(finde(panel, ".seite"), ohne).filter((s) => DEUTSCH.test(s)), [], e.modi[i].typ);
  }
  assert.match(finde(panel, ".seite").textContent, /Play protection/);
  assert.match(modul.planText({}, "winter", zeit.einstellungen.plaene.winter), /^Close, as soon as it is darker than 20 lux \(not before 16:00\), to/);
  panel.hass = { ...hass, language: "de" };
  assert.match(modul.planText({}, "winter", zeit.einstellungen.plaene.winter), /^Zufahren, sobald es dunkler als 20 Lux ist \(frühestens 16:00\), auf/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
});

test("Sprache: Hitzeschutz, Wetterschutz und Gruppen englisch", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.buero" }, modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  panel._bearbeiten("r1");
  const e = panel._entwurf;
  e.modi = ["hitzeschutz", "wetterschutz"].map((t) => modul.leererModus(t, []));
  const h = e.modi[0].einstellungen;
  h.geometrie = { ...h.geometrie, ausrichtung: 90, verschattungen: [{ typ: "dach" }, { typ: "horizont", bereiche: [{ von: 300, bis: 20, hoehe: 5 }] }] };
  e.modi[1].einstellungen.ausloeser.forEach((a) => { a.aktiv = true; a.position = 50; });
  const ohne = "style, [data-tab-panel='testen'], [data-tab-panel='diagnose']";
  // Stichwörter für deutsche Wetterwarnungen bleiben deutsch
  const deutsch = () => lesbarEn(finde(panel, ".seite"), ohne).filter((s) => DEUTSCH.test(s) && !vorgabe(s));
  panel._tab = "modi";
  for (let i = 0; i < e.modi.length; i++) {
    panel._modusTab = i;
    panel._zeichne();
    assert.deepEqual(deutsch(), [], e.modi[i].typ);
  }
  assert.match(modul.geometrieText(h.geometrie), /^Window facing E \(90°\), 2 shadings$/);
  assert.match(modul.wetterschutzText(e.modi[1].einstellungen), /gusts above 50 km\/h/);
  panel._gruppen = [{ id: "g", name: "Upstairs", rollladen: ["r1"], staffelung_s: 2, regeln: [] }];
  panel._gruppeOeffnen("g");
  panel._entwurf.modi = ["zeit", "begrenzer"].map((t) => modul.leererModus(t, []));
  for (const tab of ["gruppe", "regeln", "reihenfolge"]) {
    panel._grTab = tab;
    panel._zeichne();
    assert.deepEqual(deutsch(), [], tab);
  }
  panel.hass = { ...hass, language: "de" };
  assert.match(finde(panel, ".seite").textContent, /Reihenfolge der Modi je Rollladen/);
  assert.match(modul.geometrieText(h.geometrie), /^Fenster nach O \(90°\), 2 Verschattungen$/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
});

test("Sprache: Einrichtungsassistent englisch, leer und als Kopie", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.a" }, modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  const deutsch = () => lesbarEn(finde(panel, ".seite")).filter((s) => DEUTSCH.test(s) && !vorgabe(s));
  for (const von of ["", "r1"]) {
    await panel._assistentStart();
    assert.deepEqual(deutsch(), [], "start");
    panel._asWaehle(von);
    panel._entwurf.cover.entity_id = "cover.a";
    panel._entwurf.name = "Study";
    for (const schritt of panel._asSchritte()) {
      panel._as.schritt = schritt;
      panel._zeichne();
      if (["zeit", "manuell", "schlummer", "hitze", "wetter", "fenster"].includes(schritt)) panel._asAntwort(true);
      if (schritt === "begrenzer") for (const art of ["fest", "grenzen", "sperre"]) panel._asBegrenzerNeu(art);
      panel._zeichne();
      assert.deepEqual(deutsch(), [], `${von || "leer"}: ${schritt}`);
    }
    panel._as.schritt = "fertig";
    panel._zeichne();
    assert.deepEqual(deutsch(), [], "fertig");
  }
  panel.hass = { ...hass, language: "de" };
  assert.doesNotMatch(finde(panel, ".seite").textContent, /Setup wizard|Back to/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
});

test("Sprache: Testen-Reiter und Messfahrt englisch", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.buero", fahrzeit_auf_s: 20 }, modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  panel._bearbeiten("r1");
  panel._tab = "testen";
  // Entitätsnamen heißen in Home Assistant noch deutsch
  const deutsch = () => {
    const el = finde(panel, "[data-tab-panel='testen']").cloneNode(true);
    el.querySelectorAll("[data-diag]").forEach((x) => x.closest("section")?.remove()); // Diagnose folgt
    return lesbarEn(el).filter((s) => DEUTSCH.test(s) && !/„?(Test: Modus festhalten|Schlummermodus aufheben)/.test(s));
  };
  for (const umfang of Object.keys(modul.AT_UMFAENGE)) {
    panel._atUmfang = umfang;
    panel._zeichne();
    assert.deepEqual(deutsch(), [], umfang);
  }
  const zeige = async (attributes) => {
    panel.hass = { ...hass, language: "en", states: { ...hass.states, "sensor.office_antriebstest": { state: "x", attributes } } };
    await warte();
    panel._zeichne();
  };
  await zeige({ status: "laeuft", umfang: "komplett", durchlaeufe: 2, phase: "pause2", erledigt: ["zu"], schritte: ["pause2", "zu2", "hand", "fremd_hin"],
    text: "Pause", wartet_auf_hand: true, wartet_auf_ankunft: true, messwerte: { zu: [26.4], auf: [] } });
  assert.deepEqual(deutsch(), []);
  assert.match(finde(panel, "[data-at-gemessen]").textContent, /Measured: closing 26\.4 s/);
  await zeige({ status: "fertig", text: "Done", zeit: "2026-12-10T10:00:00Z", ergebnis: { umfang: "komplett", fahrzeit_zu_s: 26.4, hinweise: [],
    vorschlaege: [{ feld: "handbedienung", wert: "befehle", grund: "g" }, { feld: "stopp", wert: "ja", grund: "g" }] } });
  assert.deepEqual(deutsch(), []);
  assert.match(finde(panel, "[data-at-vorschlaege]").textContent, /not set → Only via Home Assistant/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
  assert.equal(modul.atWert("stopp", null), "offen");
});

test("Sprache: Diagnose und Protokoll englisch", async () => {
  const daten = { name: "Office", cover: { entity_id: "cover.buero" }, modi: [] };
  const { panel, hass } = neuesPanel({ liste: [{ id: "r1", daten }] });
  panel.hass = { ...hass, language: "en" };
  await warte();
  panel._bearbeiten("r1");
  panel._tab = "diagnose";
  const eintrag = { zeit: "2026-05-01T10:00:00Z", name: "Office", stufe: "error", text: "x" };
  const bericht = { zeit: "1", text: "t", auffaelligkeiten: [], jetzt: { k: true }, fahrverhalten: {}, rolllaeden: [], gruppen: [], allgemein: {},
    entitaeten: [{ entity_id: "sensor.x", zustand: null, alter_s: 500 }] };
  panel._dg = { sid: "r1", bericht };
  panel.hass = { ...hass, language: "en", states: { ...hass.states,
    "sensor.office_status": { state: "x", attributes: { ziel_position: 5, automatik: false, diagnose: [{ status: "ueberstimmt", name: "n", text: "t" }] } },
    "sensor.office_protokoll": { state: "x", attributes: { eintraege: [eintrag] } } } };
  await warte();
  panel._zeichne();
  const deutsch = (wo) => lesbarEn(finde(panel, wo)).filter((s) => DEUTSCH.test(s) && !vorgabe(s));
  assert.deepEqual(deutsch("[data-tab-panel='diagnose']"), []);
  assert.match(finde(panel, ".diag-tabelle").textContent, /overruled/);

  await panel._zentraleOeffnen();
  panel._zTab = "protokoll";
  panel._pb = { zeitraum: "eigen", von: "", bis: "", rollladen: "", suche: "", aufbewahrung: 30, eintraege: [eintrag], geladen: ["a", "b"] };
  panel._zeichne();
  assert.deepEqual(deutsch(".seite"), []);
  let csv = "";
  panel._herunterladen = (name, text) => { csv = text; };
  panel._pbCsv();
  assert.match(csv, /Date;Time;Roller shutter;Level;Text/);
  assert.match(csv, /"Error"/);
  panel.remove();
  modul.setzeSprache({ language: "de" });
});

test("Englische Attribute werden beim Einlesen auf die internen Namen zurückgeführt (shuttermind-panel)", () => {
  const beispiel = JSON.parse(fs.readFileSync(path.join(hier, "bezeichner_beispiel.json"), "utf8"));
  const el = document.createElement("shuttermind-panel");
  const states = { "sensor.a": { entity_id: "sensor.a", state: "x", attributes: beispiel.extern }, "sensor.fremd": { state: "1", attributes: { current: 1, mode: "heat" } } };
  try { el.setConfig?.({ rollladen: "buero" }); el.hass = { states, async callWS() { return {}; } }; } catch (e) { /* Zeichnen ist hier nicht Gegenstand */ }
  assert.deepEqual({ ...el._hass.states["sensor.a"].attributes }, beispiel.intern);
  assert.equal(el._hass.states["sensor.fremd"], states["sensor.fremd"], "fremde Zustände bleiben unberührt");
  assert.deepEqual(Object.keys(el._hass.states), Object.keys(states));
});

test("Reiterleiste: alte Position bleibt, der gewählte Reiter bleibt sichtbar", () => {
  assert.equal(modul.leisteScroll(200, 390, 300, 80), 200, "schon sichtbar: nichts verschieben");
  assert.equal(modul.leisteScroll(0, 390, 600, 100), 310, "rechts draußen: bis er ganz zu sehen ist");
  assert.equal(modul.leisteScroll(344, 390, 20, 80), 20, "links draußen: an seinen Anfang");
});

test("Reiterleiste: Verlauf am Rand nur, wo es seitlich weitergeht", () => {
  const leiste = (scrollLeft, scrollWidth, clientWidth) => {
    const k = new Set();
    return { scrollLeft, scrollWidth, clientWidth, classList: { toggle: (n, an) => (an ? k.add(n) : k.delete(n)), has: (n) => k.has(n) } };
  };
  const pruefe = (l) => { modul.leistenRand(l); return [l.classList.has("mehr-links"), l.classList.has("mehr-rechts")]; };
  assert.deepEqual(pruefe(leiste(0, 390, 390)), [false, false], "passt komplett: kein Verlauf");
  assert.deepEqual(pruefe(leiste(0, 700, 390)), [false, true], "Anfang: nur rechts");
  assert.deepEqual(pruefe(leiste(150, 700, 390)), [true, true], "Mitte: beidseitig");
  assert.deepEqual(pruefe(leiste(310, 700, 390)), [true, false], "Ende: nur links");
});

test("Reiter: Symbol und Name getrennt, damit schmale Bildschirme nur das Symbol zeigen", () => {
  assert.deepEqual(modul.reiterTeile("🔧 Testen"), { symbol: "🔧", name: "Testen" });
  assert.deepEqual(modul.reiterTeile("🧩 Modi (6)"), { symbol: "🧩", name: "Modi (6)" });
  assert.deepEqual(modul.reiterTeile("⚙️ Allgemein"), { symbol: "⚙️", name: "Allgemein" });
  assert.deepEqual(modul.reiterTeile("Allgemein"), { symbol: "", name: "Allgemein" }, "ohne Symbol bleibt der Name");
  assert.deepEqual(modul.reiterTeile("Fenster 2"), { symbol: "", name: "Fenster 2" }, "ein Wort ist kein Symbol");
  assert.match(modul.reiterInhalt("🔧 Testen"), /<span class="r-symbol">🔧<\/span><span class="r-name"> Testen<\/span>/);
  assert.equal(modul.reiterInhalt("A <b>"), "A &lt;b>", "kein HTML durchlassen");
});

test("Seitenwechsel beginnt oben; die Liste springt zurück an ihre Stelle", () => {
  const merker = {};
  assert.equal(modul.scrollZiel(undefined, "liste", 0, merker), 0, "erstes Zeichnen: unverändert");
  assert.equal(modul.scrollZiel("liste", "liste", 480, merker), 480, "gleiche Seite: Stelle bleibt");
  assert.equal(modul.scrollZiel("liste", "bearbeiten:bad", 480, merker), 0, "Rollladen öffnen: oben");
  assert.equal(modul.scrollZiel("bearbeiten:bad", "bearbeiten:bad", 900, merker), 900, "im Editor scrollen und neu zeichnen: bleibt");
  assert.equal(modul.scrollZiel("bearbeiten:bad", "liste", 900, merker), 480, "zurück zur Liste: alte Stelle");
  assert.equal(modul.scrollZiel("assistent:antrieb", "assistent:fenster", 300, merker), 0, "nächster Assistent-Schritt: oben");
});

test("Noch zu tun: Außentemperatur nur, wenn ein Modus sie braucht; Land in Kleinbuchstaben wird erkannt", () => {
  assert.deepEqual(modul.nochZuTun(["aussentemperatur", "bundesland"], 1, false).map((x) => x.schluessel), ["bundesland"]);
  assert.deepEqual(modul.nochZuTun(["aussentemperatur"], 1, true).map((x) => x.schluessel), ["aussentemperatur"]);
  assert.ok(modul.landOptionen("at", "DE").some(([c]) => c === "AT"), "die Auswahl kennt AT; das Panel reicht Großbuchstaben");
});

test("Probebetrieb beenden: findet den neuen Schalternamen, sonst Meldung statt Fehlaufruf", async () => {
  const { panel, hass } = neuesPanel({ liste: [{ id: "a", daten: { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi: [], testbetrieb: true }, entitaeten: {} }] });
  await warte();
  const aufrufe = [];
  panel._hass.callService = async (d, s, daten) => { aufrufe.push([d, s, daten.entity_id]); };
  await panel._testbetriebSchalten("a", false);
  assert.deepEqual(aufrufe, [], "ohne vorhandenen Schalter kein Aufruf ins Leere");
  assert.match(panel._meldung, /noch nicht angelegt/);
  panel._hass.states["switch.buro_probebetrieb"] = { state: "on", attributes: {} };
  await panel._testbetriebSchalten("a", false);
  assert.deepEqual(aufrufe, [["switch", "turn_off", "switch.buro_probebetrieb"]]);
  panel.remove();
});

test("Noch zu tun: nur mit Rollladen, nur bekannte Schlüssel, mit Reiter", () => {
  assert.deepEqual(modul.nochZuTun(["aussentemperatur"], 0), [], "ohne Rollladen führt der Willkommenstext");
  assert.deepEqual(modul.nochZuTun(undefined, 2), [], "ohne Angabe kein Hinweis");
  assert.deepEqual(modul.nochZuTun([], 2), []);
  const z = modul.nochZuTun(["aussentemperatur", "unbekannt", "bundesland"], 1);
  assert.deepEqual(z.map((x) => [x.schluessel, x.reiter]), [["aussentemperatur", "wetter"], ["bundesland", "allgemein"]]);
});

test("Messfahrt-Stand: fehlt, bereit zum Scharfschalten, oder nichts", () => {
  const voll = { cover: { fahrstatus: "ja", position: "ja", stopp: "ja", handbedienung: "befehle" } };
  const offen = { cover: { fahrstatus: "auto" } };
  assert.equal(modul.antriebstestStand(offen, true), "fehlt");
  assert.equal(modul.antriebstestStand(offen, false), "fehlt", "auch im Betrieb: Antriebswerte fehlen");
  assert.equal(modul.antriebstestStand(undefined, true), "fehlt");
  const rest = Object.keys(modul.FAHRVERHALTEN).filter((k) => !(k in voll.cover));
  for (const k of rest) voll.cover[k] = "ja";
  assert.equal(modul.antriebstestStand(voll, true), "bereit");
  assert.equal(modul.antriebstestStand(voll, false), "");
});

test("Probebetrieb im Panel beenden: erst wenn die Antriebswerte bekannt sind; schaltet den Schalter des Geräts", async () => {
  const voll = { fahrstatus: "ja", position: "ja", stopp: "ja", handbedienung: "befehle" };
  const rl = (cover) => ({ id: "a", daten: { name: "Büro", testbetrieb: true, cover: { entity_id: "cover.buero", ...cover }, kontakte: [], fensterzustaende: [], modi: [] }, entitaeten: { testbetrieb: "switch.buero_testbetrieb" } });
  const { panel, hass } = neuesPanel({ liste: [rl({})] });
  await warte();
  assert.match(panel._htmlProbebetriebZeile("a"), /data-an="0" disabled/, "Antriebswerte offen: Beenden gesperrt");
  const { panel: p2, hass: h2 } = neuesPanel({ liste: [rl(voll)] });
  await warte();
  const gerufen = [];
  h2.callService = async (domain, dienst, daten) => { gerufen.push([domain, dienst, daten.entity_id]); };
  assert.doesNotMatch(p2._htmlProbebetriebZeile("a"), /disabled/);
  await p2._testbetriebSchalten("a", false);
  assert.deepEqual(gerufen, [["switch", "turn_off", "switch.buero_testbetrieb"]]);
  h2.callService = async () => { throw new Error("nicht erlaubt"); };
  await p2._testbetriebSchalten("a", false);
  assert.match(p2._meldung, /nicht erlaubt/, "Fehler erscheint als Meldung");
  assert.ok(panel && hass);
});

test("Pläne: ausgeschaltete Bereiche sind ausgegraut und gesperrt, eingeschaltete nicht", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  await klick(panel, '[data-aktion="unter-tab"][data-wert="sommer"]');
  const sommerFeld = '[data-pfad="modi.0.einstellungen.plaene.sommer.zufahren.position"]';
  const sommer = finde(panel, sommerFeld)?.closest("fieldset");
  assert.ok(sommer, "Plan-Inhalt liegt in einem abhängigen Bereich");
  assert.equal(sommer.classList.contains("ausgegraut"), true, "Sommer-Plan ist neu aus");
  assert.equal(sommer.disabled, true, "Felder sind gesperrt");
  await eingabe(panel, "modi.0.einstellungen.plaene.sommer.aktiv", true);
  const an = finde(panel, sommerFeld).closest("fieldset");
  assert.equal(an.classList.contains("ausgegraut"), false, "eingeschaltet: nicht ausgegraut");
  assert.equal(an.disabled, false);

  // „Selbst auffahren (statt Standardposition)“: Felder bleiben sichtbar, aber gesperrt, solange es aus ist
  const auf = finde(panel, '[data-pfad="modi.0.einstellungen.plaene.sommer.auffahren.position"]');
  assert.ok(auf, "Auffahr-Felder sind auch bei „aus“ zu sehen");
  assert.equal(auf.closest("fieldset").disabled, true);

  // „Modus aktiv“ aus: alles außer Name, Schalter und Entfernen ist gesperrt
  await eingabe(panel, "modi.0.aktiv", false);
  assert.equal(finde(panel, '[data-pfad="modi.0.name"]').closest("fieldset"), null, "Name bleibt bedienbar");
  assert.equal(finde(panel, '[data-pfad="modi.0.aktiv"]').closest("fieldset"), null, "Schalter bleibt bedienbar");
  assert.equal(finde(panel, '[data-pfad="modi.0.einstellungen.plaene.winter.zufahren.position"]').closest("fieldset[disabled]") !== null, true, "gesperrt durch den Modus-Bereich");
  await eingabe(panel, "modi.0.aktiv", true);
  assert.equal(finde(panel, '[data-pfad="modi.0.name"]').closest("fieldset"), null);
});

test("Sommer-Plan wie Winter-Plan: Felder gesperrt, Winter-Werte sichtbar, Text vom Winter", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await eingabe(panel, "name", "Büro OG");
  await klick(panel, '[data-aktion="modus-neu"][data-typ="zeit"]');
  panel._as.schritt = "zeit"; panel._zeichne(); await warte();
  assert.match(root(panel).textContent, /Der Sommer-Plan ist ausgeschaltet/, "Hinweis im Zeit-Schritt");
  await klick(panel, '[data-aktion="unter-tab"][data-wert="sommer"]');
  const feld = '[data-pfad="modi.0.einstellungen.plaene.sommer.zufahren.position"]';
  await klick(panel, '[data-aktion="unter-tab"][data-wert="winter"]');
  await eingabe(panel, "modi.0.einstellungen.plaene.winter.zufahren.position", 33);
  await klick(panel, '[data-aktion="unter-tab"][data-wert="sommer"]');
  await eingabe(panel, "modi.0.einstellungen.sommer_wie_winter", true);
  const f = finde(panel, feld);
  assert.equal(f.value, "33", "zeigt den Wert vom Winter");
  assert.ok(f.closest("fieldset[disabled]"), "gesperrt");
  assert.doesNotMatch(root(panel).textContent, /Der Sommer-Plan ist ausgeschaltet/, "mit „wie Winter“ kein Hinweis");
  assert.equal(modul.planVon({ sommer_wie_winter: true, plaene: { winter: 1, sommer: 2 } }, "sommer"), 1);
  assert.equal(modul.planVon({ sommer_wie_winter: false, plaene: { winter: 1, sommer: 2 } }, "sommer"), 2);
});

test("Wandschalter: Aktionen sind ausgegraut, wenn Shuttermind nicht auf Tastendruck fährt", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]'); await klick(panel, '[data-aktion="neu"]');
  await klick(panel, '[data-aktion="modus-neu"][data-typ="manuell"]');
  await klick(panel, '[data-aktion="wand-neu"]');
  const aktion = () => finde(panel, '[data-pfad="modi.0.einstellungen.wandschalter.0.aktionen.auf.kurz"]');
  assert.equal(aktion().closest("fieldset.abhaengig").disabled, false);
  await eingabe(panel, "modi.0.einstellungen.wandschalter_fahren", false);
  assert.equal(aktion().closest("fieldset.abhaengig").disabled, true);
  assert.equal(aktion().closest("fieldset.abhaengig").classList.contains("ausgegraut"), true);
});

test("Angelerntes wird in der Sprache des Benutzers beschrieben", () => {
  const g = { typ: "ereignis", kurz: "press_short", lang: "press_long", beschreibung: "Ereignis-Taster: kurz „press_short“, lang „press_long“" };
  assert.equal(modul.anlernText(g), g.beschreibung);
  modul.setzeSprache({ language: "en" });
  assert.equal(modul.anlernText(g), "Event button: short “press_short”, long “press_long”");
  assert.equal(modul.anlernText({ typ: "dauer", schwelle_s: 1.5 }), "Push button with duration: short below 1.5 s, long above");
  assert.equal(modul.anlernText({ beschreibung: "von früher" }), "von früher", "ohne Art bleibt der gespeicherte Text");
  modul.setzeSprache({ language: "de" });
});

test("Antriebswerte unvollständig: die offenen Punkte stehen als Liste", () => {
  const { panel } = neuesPanel();
  const div = document.createElement("div");
  div.innerHTML = panel._htmlFahrverhaltenOffen({ cover: {} });
  assert.ok(div.querySelectorAll("ul.fv-offen li").length >= 2);
  panel.remove();
});

test("Englische Wörter für Markise und Jalousie: Panel und Karten wie die Steuerung", async () => {
  const beispiele = JSON.parse(fs.readFileSync(path.join(hier, "behang_englisch_beispiele.json"), "utf8"));
  modul.setzeSprache({ language: "en" });
  for (const [art, vorher, nachher] of beispiele) assert.equal(modul.behangText(vorher, art), nachher);
  assert.equal(modul.behangText("All roller shutters", "gemischt"), "All roller shutters and awnings");
  modul.setzeSprache({ language: "de" });
});

test("Handy: Vorschläge zu einem Feld stehen als Liste direkt darunter, nicht als Leiste über der Tastatur", async () => {
  const alt = window.matchMedia;
  window.matchMedia = (q) => ({ matches: q.includes("coarse") });
  try {
    const { panel, hass } = neuesPanel();
    hass.states["cover.buero"] = { state: "open", attributes: { friendly_name: "Büro" } };
    hass.states["cover.bad"] = { state: "open", attributes: { friendly_name: "Bad" } };
    await warte();
    await klick(panel, '[data-aktion="assistent"]');
    await klick(panel, '[data-aktion="as-start"]');
    const feld = finde(panel, '[data-pfad="cover.entity_id"]');
    assert.equal(feld.getAttribute("list"), null, "die Leiste des Browsers ist abgeschaltet");
    feld.value = "";
    feld.dispatchEvent(new window.Event("input", { bubbles: true }));
    const zeilen = () => alle(panel, ".vorschlaege .vorschlag");
    assert.equal(feld.nextElementSibling.className, "vorschlaege", "direkt unter dem Feld");
    assert.deepEqual(zeilen().map((z) => z.querySelector("b").textContent).sort(), ["cover.bad", "cover.buero"]);
    feld.value = "bad";
    feld.dispatchEvent(new window.Event("input", { bubbles: true }));
    assert.deepEqual(zeilen().map((z) => z.querySelector("b").textContent), ["cover.bad"]);
    zeilen()[0].dispatchEvent(new window.Event("click", { bubbles: true }));
    await warte();
    assert.equal(panel._entwurf.cover.entity_id, "cover.bad");
    panel.remove();
  } finally {
    window.matchMedia = alt;
  }
});

test("Am Rechner bleibt die Auswahl des Browsers (datalist)", async () => {
  const { panel } = neuesPanel();
  await warte();
  await klick(panel, '[data-aktion="assistent"]');
  await klick(panel, '[data-aktion="as-start"]');
  assert.equal(finde(panel, '[data-pfad="cover.entity_id"]').getAttribute("list"), "dl-cover");
  panel.remove();
});

test("Zeit-Modus in der Modus-Liste: nennt Zufahren und danach Auffahren bzw. Standardposition", async () => {
  const { panel } = neuesPanel();
  await warte();
  panel._entwurf = { standardposition: 100 };
  const plan = (auffahrenAktiv) => ({
    aktiv: true,
    zufahren: { zeitpunkt: { art: "uhrzeit", wert: "20:00" }, position: 0 },
    auffahren: { aktiv: auffahrenAktiv, zeitpunkt: { art: "uhrzeit", wert: "07:30" }, position: 80, frei: { art: "gleich" } },
  });
  const modus = (auf) => ({ typ: "zeit", einstellungen: { plaene: { winter: plan(auf), sommer: { ...plan(auf), aktiv: false } } } });
  assert.match(panel._modusKurzText(modus(true)), /zufahren ab 20:00 Uhr auf 0 %.*ab 07:30 Uhr wieder auf 80 %/);
  assert.match(panel._modusKurzText(modus(false)), /zufahren ab 20:00 Uhr auf 0 %.*ab 07:30 Uhr Standardposition \(100 %\)/);
  panel.remove();
});

test("Kopfzeile: Version, Zwischenstand und Neustart-Hinweis nur mit Daten, ohne Stand nichts", async () => {
  const { panel } = neuesPanel({ liste: [{ id: "a", daten: { name: "Büro", cover: { entity_id: "cover.buero" }, kontakte: [], fensterzustaende: [], modi: [], testbetrieb: false } }] });
  await warte();
  assert.equal(finde(panel, ".stand"), null, "ohne Antwort (Stand-Abfrage nicht vorhanden) bleibt die Kopfzeile wie bisher");
  panel._stand = { version: "1.1.0", dev: false, commit: null, laeuft: null, neustart: false };
  assert.equal(panel._htmlStand().match(/>([^<]*)</)[1], "v1.1.0", "Fremde Installation: nur die Version");
  panel._stand = { version: "1.1.0", dev: true, commit: "abc1234", laeuft: "abc1234", neustart: false };
  assert.match(panel._htmlStand(), />v1\.1\.0 · dev · abc1234</);
  assert.doesNotMatch(panel._htmlStand(), /Neustart/);
  panel._stand = { version: "1.1.0", dev: true, commit: "bbbbbbb", laeuft: "aaaaaaa", neustart: true };
  assert.match(panel._htmlStand(), /Neustart nötig \(läuft noch: aaaaaaa\)/);
  panel._stand = { version: "1.1.0", dev: true, commit: "bbbbbbb", laeuft: null, neustart: true };
  assert.match(panel._htmlStand(), /Neustart nötig<\/b>/);
  panel._stand = null;
  assert.equal(panel._htmlStand(), "");
  panel.remove();
});
