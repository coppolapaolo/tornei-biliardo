/*
 * static/js/serate.js — sul quadrante delle serate ce n'è una accesa per
 * volta: si cambia con le frecce o toccando la sua corsia.
 */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const SORGENTE = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "serate.js"),
  "utf8"
);

function pagina(quante) {
  const serate = [...Array(quante).keys()];
  const accesa = (n) => (n === quante - 1 ? "is-on" : "");
  const dom = new JSDOM(
    `<!doctype html><body><section data-serate>
      <svg>${serate
        .map((n) => `<g class="${accesa(n)}" data-serata="${n}"><circle id="corsia-${n}"/></g>`)
        .join("")}</svg>
      <button id="prima" data-passo="-1"${quante < 2 ? " disabled" : ""}><i id="icona"></i></button>
      ${serate.map((n) => `<p class="${accesa(n)}" data-serata="${n}"></p>`).join("")}
      <button id="dopo" data-passo="1" disabled></button>
    </section></body>`,
    { runScripts: "outside-only" }
  );
  dom.window.eval(SORGENTE);
  const doc = dom.window.document;
  return {
    tocca: (id) =>
      doc
        .getElementById(id)
        .dispatchEvent(new dom.window.MouseEvent("click", { bubbles: true })),
    accese: () => [...doc.querySelectorAll(".is-on")].map((e) => e.dataset.serata),
    spenta: (id) => doc.getElementById(id).disabled,
  };
}

let controlli = 0;
function check(nome, fn) {
  fn();
  controlli += 1;
  console.log(`  ok - ${nome}`);
}

check("la freccia indietro accende la serata prima, arco e scritta", () => {
  const p = pagina(3);
  p.tocca("icona");
  assert.deepStrictEqual(p.accese(), ["1", "1"]);
  assert.strictEqual(p.spenta("dopo"), false);
});

check("in fondo la freccia si spegne", () => {
  const p = pagina(3);
  p.tocca("prima");
  p.tocca("prima");
  assert.deepStrictEqual(p.accese(), ["0", "0"]);
  assert.strictEqual(p.spenta("prima"), true);
});

check("toccare una corsia la sceglie direttamente", () => {
  const p = pagina(3);
  p.tocca("corsia-0");
  assert.deepStrictEqual(p.accese(), ["0", "0"]);
  p.tocca("corsia-2");
  assert.strictEqual(p.spenta("dopo"), true);
});

console.log(`serate: ${controlli} controlli superati`);
