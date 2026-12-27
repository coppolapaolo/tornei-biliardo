/**
 * Headless automation per static/js/categorie_foglio.js.
 *
 * Il difetto (2026-12-27): scritte A, B e C accanto agli iscritti, il foglio
 * «Categorie» diceva ancora «Nessuna categoria» finché non si ricaricava la
 * pagina, e i livelli dell'handicap in triangoli non si potevano scrivere.
 *
 * 1. riga e foglio prendono il contenuto nuovo, il resto della pagina no;
 * 2. salvataggi ravvicinati: una lettura in corso e una sola dopo;
 * 3. una rilettura fallita lascia tutto com'è e non blocca la successiva.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "categorie_foglio.js"),
  "utf8"
);

const html = (riga, foglio, campo) =>
  `<!doctype html><body><input value="${campo}">
   <button data-categorie-vivo>${riga}</button>
   <div data-categorie-vivo>${foglio}</div></body>`;

function pagina(risposte) {
  const dom = new JSDOM(html("nessuna categoria", "Nessuna categoria.", "A"), {
    url: "https://example.test/admin/gara/1#categorie",
    runScripts: "outside-only",
  });
  const w = dom.window;
  const letture = [];
  w.fetch = async (url) => {
    letture.push(url);
    const risposta = risposte[letture.length - 1];
    if (risposta instanceof Error) throw risposta;
    return { ok: true, text: async () => risposta };
  };
  w.eval(SRC);
  const pezzi = () =>
    [...w.document.querySelectorAll("[data-categorie-vivo]")].map((p) => p.textContent);
  return { w, letture, pezzi };
}

(async () => {
  {
    const p = pagina([html("1 categoria", "A", "dal server")]);
    await p.w.rileggiCategorie();
    assert.deepStrictEqual(p.pezzi(), ["1 categoria", "A"]);
    assert.strictEqual(p.w.document.querySelector("input").value, "A");
  }
  {
    const p = pagina([html("1", "A", ""), html("3", "A B C", "")]);
    await Promise.all([1, 2, 3].map(() => p.w.rileggiCategorie()));
    assert.strictEqual(p.letture.length, 2);
    assert.deepStrictEqual(p.pezzi(), ["3", "A B C"]);
  }
  {
    const p = pagina([new Error("rete"), html("1", "A", "")]);
    await p.w.rileggiCategorie();
    assert.deepStrictEqual(p.pezzi(), ["nessuna categoria", "Nessuna categoria."]);
    await p.w.rileggiCategorie();
    assert.deepStrictEqual(p.pezzi(), ["1", "A"]);
  }
  console.log("test_categorie_foglio: OK");
})();
