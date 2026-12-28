/*
 * static/js/grafici.js — un segno toccato scrive la sua frase nella lettura
 * del suo grafico; col mouse la frase di partenza torna uscendo (ADR-111).
 */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const SORGENTE = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "grafici.js"),
  "utf8"
);

function pagina() {
  const dom = new JSDOM(
    `<!doctype html><body>
      <section data-grafico id="a"><p data-lettura>Tocca</p>
        <svg><g data-dice="uno"><path id="uno"/></g><circle id="due" data-dice="due"/></svg></section>
      <section data-grafico id="b"><p data-lettura>Altro</p></section>
      <i id="fuori" data-dice="orfano"></i></body>`,
    { runScripts: "outside-only" }
  );
  dom.window.eval(SORGENTE);
  const doc = dom.window.document;
  return {
    doc,
    lettura: (id) => doc.querySelector(`#${id} [data-lettura]`).textContent,
    manda: (id, tipo, extra) => {
      const evento = new dom.window.MouseEvent(tipo, { bubbles: true, ...extra });
      evento.pointerType = (extra && extra.pointerType) || "mouse";
      doc.getElementById(id).dispatchEvent(evento);
    },
  };
}

let controlli = 0;
function check(nome, fn) {
  fn();
  controlli += 1;
  console.log(`  ok - ${nome}`);
}

check("il segno scrive la sua frase, anche da un figlio, e solo nel suo grafico", () => {
  const p = pagina();
  p.manda("uno", "pointerover");
  assert.strictEqual(p.lettura("a"), "uno");
  assert.strictEqual(p.lettura("b"), "Altro");
});

check("un solo segno acceso per volta", () => {
  const p = pagina();
  p.manda("uno", "pointerover");
  p.manda("due", "pointerover");
  assert.deepStrictEqual(
    [...p.doc.querySelectorAll(".is-on")].map((e) => e.id),
    ["due"]
  );
});

check("il mouse che esce rimette la frase di partenza", () => {
  const p = pagina();
  p.manda("due", "pointerover");
  p.manda("due", "pointerout", { relatedTarget: p.doc.getElementById("b") });
  assert.strictEqual(p.lettura("a"), "Tocca");
  assert.strictEqual(p.doc.querySelectorAll(".is-on").length, 0);
});

check("il dito che si alza lascia la frase da leggere", () => {
  const p = pagina();
  p.manda("due", "pointerdown", { pointerType: "touch" });
  p.manda("due", "pointerout", { pointerType: "touch" });
  assert.strictEqual(p.lettura("a"), "due");
});

check("un segno fuori da un grafico non fa danni", () => {
  const p = pagina();
  p.manda("fuori", "pointerover");
  assert.strictEqual(p.lettura("a"), "Tocca");
});

console.log(`grafici: ${controlli} controlli superati`);
