/**
 * static/js/cronometro.js: il cronometro delle voci a minuti.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "cronometro.js"), "utf8"
);

function pagina({ memoria = {}, ora = 1e12 } = {}) {
  const dom = new JSDOM(
    `<div data-cell>
       <div data-stopwatch data-key="4-3-0" data-target="10">
         <span data-stopwatch-time></span>
         <button data-stopwatch-reset></button>
         <button data-stopwatch-toggle><i></i><span data-label-start></span><span data-label-pause></span></button>
       </div>
       <div data-pad data-max="10"><button data-step="1"></button><input data-pad-value value="0"></div>
       <button data-pad-save></button>
     </div>`,
    { runScripts: "outside-only", url: "https://sala.test/" }
  );
  const w = dom.window;
  Object.entries(memoria).forEach(([k, v]) => w.localStorage.setItem(k, v));
  const p = { w, ora, vibrazioni: 0 };
  w.Date.now = () => p.ora;
  w.navigator.vibrate = () => { p.vibrazioni++; };
  // Il giro di mezzo secondo si fa a mano.
  w.setInterval = (f) => { p.giro = f; };
  w.eval(SRC);
  p.$ = (s) => w.document.querySelector(s);
  p.passano = (secondi) => { p.ora += secondi * 1000; p.giro(); };
  p.tempo = () => p.$("[data-stopwatch-time]").textContent;
  p.campo = () => p.$("[data-pad-value]").value;
  p.avvia = () => p.$("[data-stopwatch-toggle]").click();
  return p;
}

// conta, riempie i minuti, e in pausa si ferma
{
  const p = pagina();
  assert.strictEqual(p.tempo(), "0:00");
  p.avvia();
  p.passano(5);
  assert.strictEqual(p.tempo(), "0:05");
  assert.strictEqual(p.campo(), "1", "chi ha cominciato non segna zero");
  p.passano(150);
  assert.strictEqual(p.tempo(), "2:35");
  assert.strictEqual(p.campo(), "3");
  p.avvia();
  p.passano(600);
  assert.strictEqual(p.tempo(), "2:35");
  p.avvia();
  p.passano(5);
  assert.strictEqual(p.tempo(), "2:40", "riprende da dov'era");
}

// ricaricata la pagina il tempo è andato avanti
{
  const p = pagina();
  p.avvia();
  const memoria = Object.fromEntries(Object.entries(p.w.localStorage));
  const q = pagina({ memoria, ora: p.ora + 90000 });
  assert.strictEqual(q.tempo(), "1:30");
}

// al traguardo si dice una volta sola, e il campo non supera il tetto
{
  const p = pagina();
  p.avvia();
  p.passano(600);
  p.passano(200);
  assert.ok(p.$("[data-stopwatch]").classList.contains("is-done"));
  assert.strictEqual(p.vibrazioni, 1);
  assert.strictEqual(p.campo(), "10");
}

// segnare o correggere a mano ferma il tempo: il numero scritto resta
{
  const p = pagina();
  p.avvia();
  p.passano(120);
  p.$("[data-step]").click();
  p.$("[data-pad-value]").value = "7";
  p.passano(300);
  assert.strictEqual(p.campo(), "7");
  assert.strictEqual(p.tempo(), "2:00");
  assert.strictEqual(p.$("[data-stopwatch-reset]").hidden, false);
  p.$("[data-stopwatch-reset]").click();
  assert.strictEqual(p.tempo(), "0:00");
}

console.log("test_cronometro: ok");
