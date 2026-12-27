/*
 * static/js/punti_per_posizione.js — le bande oltre la sedicesima si scoprono
 * e si tolgono senza ricaricare, e nascosta vuol dire zero (issue #237).
 */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const SORGENTE = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "punti_per_posizione.js"),
  "utf8"
);

function pagina(valori = {}) {
  const ultima = Math.max(0, ...Object.keys(valori).map(Number));
  const bande = [32, 64, 128]
    .map(
      (s) => `<div data-banda-aggiungibile ${s > ultima ? "hidden" : ""}>
        <input id="p${s}" type="number" value="${valori[s] || 0}"></div>`
    )
    .join("");
  const dom = new JSDOM(
    `<!doctype html><body><div id="position_points_section">${bande}
      <button data-banda-aggiungi></button><button data-banda-togli></button>
    </div></body>`,
    { runScripts: "outside-only" }
  );
  const { document, Event } = dom.window;
  dom.window.eval(SORGENTE);
  document.dispatchEvent(new Event("DOMContentLoaded"));
  const input = (s) => document.getElementById("p" + s);
  return {
    document,
    input,
    aggiungi: document.querySelector("[data-banda-aggiungi]"),
    togli: document.querySelector("[data-banda-togli]"),
    visibili: () => [32, 64, 128].filter((s) => !input(s).parentNode.hidden),
    scrivi: (s, v) => {
      input(s).value = String(v);
      input(s).dispatchEvent(new Event("change", { bubbles: true }));
    },
  };
}

let controlli = 0;
function check(nome, fn) {
  fn();
  controlli += 1;
  console.log("  ok -", nome);
}

console.log("punti_per_posizione.js");

check("ogni pressione apre la banda successiva, fino all'ultima", () => {
  const p = pagina();
  assert.deepStrictEqual(p.visibili(), []);
  assert.strictEqual(p.togli.hidden, true);
  p.aggiungi.click();
  assert.deepStrictEqual(p.visibili(), [32]);
  assert.strictEqual(p.document.activeElement, p.input(32));
  p.aggiungi.click();
  p.aggiungi.click();
  assert.deepStrictEqual(p.visibili(), [32, 64, 128]);
  assert.strictEqual(p.aggiungi.hidden, true);
});

check("togliere una banda la azzera, e le altre restano", () => {
  const p = pagina({ 32: 2, 64: 1 });
  assert.deepStrictEqual(p.visibili(), [32, 64]);
  p.togli.click();
  assert.deepStrictEqual(p.visibili(), [32]);
  assert.strictEqual(p.input(64).value, "0");
  assert.strictEqual(p.input(32).value, "2");
});

check("un preset che riempie una banda nascosta la fa vedere", () => {
  const p = pagina();
  p.scrivi(32, 0);
  assert.deepStrictEqual(p.visibili(), []);
  p.scrivi(64, 1);
  assert.deepStrictEqual(p.visibili(), [32, 64]);
});

console.log(`${controlli} controlli superati`);
