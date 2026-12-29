/**
 * Headless automation per static/js/da-quanto.js: da quanto ci si allena su un
 * esercizio, scritto nella testata.
 *
 * 1. parte da zero e conta i secondi;
 * 2. ricaricando la pagina riprende da dov'era;
 * 3. la sera dopo riparte da zero;
 * 4. fuori dall'allenamento non fa niente.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "da-quanto.js"),
  "utf8"
);
const FIGURA = '<span data-da-quanto="4">0:00</span>';
const ORA = 3600 * 1000;

function pagina(html, { adesso, memoria }) {
  const w = new JSDOM(html, { runScripts: "outside-only", url: "https://x.test/" }).window;
  let ora = adesso;
  let scatto = null;
  w.Date.now = () => ora;
  w.setInterval = (f) => { scatto = f; };
  Object.entries(memoria).forEach(([k, v]) => w.sessionStorage.setItem(k, v));
  w.eval(SRC);
  return {
    scritto: () => w.document.querySelector("[data-da-quanto]").textContent,
    passano: (ms) => { ora += ms; scatto(); },
    parte: () => scatto !== null,
    memoria: () => ({ ...w.sessionStorage }),
  };
}

const p = pagina(FIGURA, { adesso: 10 * ORA, memoria: {} });
assert.strictEqual(p.scritto(), "0:00");
p.passano(65 * 1000);
assert.strictEqual(p.scritto(), "1:05");

const ricaricata = pagina(FIGURA, { adesso: 10 * ORA + 70 * 1000, memoria: p.memoria() });
assert.strictEqual(ricaricata.scritto(), "1:10");

const domani = pagina(FIGURA, { adesso: 34 * ORA, memoria: p.memoria() });
assert.strictEqual(domani.scritto(), "0:00");

assert.strictEqual(pagina("<p></p>", { adesso: 0, memoria: {} }).parte(), false);

console.log("test_da_quanto: ok");
