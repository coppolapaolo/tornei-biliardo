/**
 * Headless automation per la città della sala nei moduli di gara (ADR-102).
 *
 * Carica i veri dove_giochi.js e campo_sala.js. Si difende: la città di una
 * sala dell'elenco è la sua, una sala nuova propone la zona di chi scrive, una
 * città scelta a mano non si perde quando il campo della sala viene lasciato,
 * e le due viste del campo (semplice e completo) dicono la stessa cosa.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const js = (nome) => fs.readFileSync(path.join(__dirname, "..", "..", "static", "js", nome), "utf8");

const citta = (nomi) => `<div data-citta-sala hidden data-zona='{"nome":"Udine","citta_id":7,"provincia":"UD"}'>
  <div data-campo-citta>${nomi ? '<input name="sala_citta" data-campo-nome><input name="sala_citta_id" data-campo-id>' : ""}
    <span class="is-vuoto" data-campo-testo data-vuoto="Scegli"></span>
    <button type="button" data-campo-togli hidden></button></div></div>`;

const w = new JSDOM(`<!doctype html><body>
<input id="location" data-campo-sala>
<datalist id="venue-suggestions"><option value="Bar Sport" data-citta="Trieste"></option>
<option value="bingo star" data-citta="Udine"></option></datalist>
<input data-specchio="location"><div data-sale-simili hidden><div class="c7-chips"></div></div>
${citta(true)}${citta(false)}</body>`, { runScripts: "outside-only", url: "http://localhost/" }).window;
w.eval(js("dove_giochi.js"));
w.eval(js("campo_sala.js"));

const d = w.document;
const stato = () => [d.querySelector("[data-campo-nome]").value, d.querySelector("[data-campo-id]").value];
const testi = () => [...d.querySelectorAll("[data-campo-testo]")].map((t) => t.textContent);
function scrivi(valore, evento = "input") {
  d.getElementById("location").value = valore;
  d.getElementById("location").dispatchEvent(new w.Event(evento, { bubbles: true }));
}

d.addEventListener("DOMContentLoaded", () => {
  scrivi("Sala Nuova");
  assert.deepStrictEqual(stato(), ["Udine", "7"], "una sala nuova propone la zona");
  assert.deepStrictEqual(testi(), ["Udine (UD)", "Udine (UD)"], "le due viste dicono la stessa città");
  assert.ok([...d.querySelectorAll("[data-citta-sala]")].every((r) => !r.hidden));

  scrivi("bar  sport ");
  assert.deepStrictEqual(stato(), ["Trieste", ""], "una sala dell'elenco porta la sua città");

  // Chi scrive sceglie un'altra città: lo stesso nome, un'altra sala.
  d.dispatchEvent(new w.CustomEvent("dovegiochi:scelta"));
  d.dispatchEvent(new w.CustomEvent("campocitta:imposta", { detail: { nome: "Milano", id: 9 } }));
  scrivi("bar  sport ", "change");
  assert.deepStrictEqual(stato(), ["Milano", "9"], "lasciare il campo non cancella la scelta");
  scrivi("bar sport due");
  assert.deepStrictEqual(stato(), ["Milano", "9"], "la città scelta vale anche correggendo il nome");

  d.querySelector("[data-campo-togli]").click();
  assert.deepStrictEqual(stato(), ["", ""]);
  assert.deepStrictEqual(testi(), ["Scegli", "Scegli"]);

  // Scritto in un altro modo è la stessa sala; con qualcosa in più si propone.
  const simili = () => [...d.querySelectorAll("[data-sale-simili]:not([hidden]) button")].map((b) => b.textContent);
  for (const nome of ["Bingostar", "Bingo-Star", "BINGO  STAR"]) {
    scrivi(nome);
    assert.deepStrictEqual([stato()[0], simili()], ["Udine", []], nome);
  }
  for (const nome of ["Bingo Star Udine", "bingo stra", "bingo"]) {
    scrivi(nome);
    assert.deepStrictEqual(simili(), ["bingo star"], nome);
  }
  for (const nome of ["bin", "Break Point"]) {
    scrivi(nome);
    assert.deepStrictEqual(simili(), [], nome);
  }
  scrivi("Bingo Star Udine");
  d.querySelector("[data-sale-simili] button").click();
  assert.strictEqual(d.getElementById("location").value, "bingo star");
  assert.strictEqual(d.querySelector("[data-specchio]").value, "bingo star");
  assert.deepStrictEqual([stato()[0], simili()], ["Udine", []], "un tocco sceglie la sala");

  scrivi("");
  assert.ok([...d.querySelectorAll("[data-citta-sala]")].every((r) => r.hidden), "senza sala niente città");
  console.log("✓ campo_sala: tutte le verifiche passate");
});
