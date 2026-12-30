/**
 * Headless automation per static/js/testata_compatta.js: la testata fissa si
 * riduce scorrendo, senza spostare il contenuto.
 *
 * 1. in cima è intera, e lo resta finché non si è scorso quanto si accorcia;
 * 2. da lì in poi è ridotta, e tornando su si riapre;
 * 3. lo spazio lasciato è dichiarato in `--c7-head-scarto`;
 * 4. ruotando il telefono le altezze si rimisurano, anche da ridotta;
 * 5. dove il tema non la riduce (desktop) non succede niente;
 * 6. una pagina senza testata non dà errori.
 *
 * jsdom non calcola il layout: le altezze le dà il test, secondo la classe.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "testata_compatta.js"),
  "utf8"
);

function pagina({ intera, ridotta }) {
  const w = new JSDOM('<body><header class="c7-head"></header></body>', {
    runScripts: "outside-only",
  }).window;
  const testata = w.document.querySelector(".c7-head");
  const altezze = { intera, ridotta };
  const compatta = () => testata.classList.contains("is-compatta");
  Object.defineProperty(testata, "offsetHeight", {
    get: () => (compatta() ? altezze.ridotta : altezze.intera),
  });
  let y = 0;
  Object.defineProperty(w, "scrollY", { get: () => y });
  w.eval(SRC);
  return {
    altezze,
    compatta,
    scarto: () => testata.style.getPropertyValue("--c7-head-scarto"),
    scorri: (a) => { y = a; w.dispatchEvent(new w.Event("scroll")); },
    ruota: () => w.dispatchEvent(new w.Event("resize")),
  };
}

{
  const p = pagina({ intera: 155, ridotta: 49 });
  assert.strictEqual(p.compatta(), false, "in cima è intera");
  assert.strictEqual(p.scarto(), "106px");

  p.scorri(105);
  assert.strictEqual(p.compatta(), false, "resterebbe un vuoto sotto la testata");
  p.scorri(106);
  assert.strictEqual(p.compatta(), true);
  p.scorri(900);
  assert.strictEqual(p.compatta(), true);

  p.altezze.intera = 103;
  p.ruota();
  assert.strictEqual(p.scarto(), "54px", "si rimisura anche da ridotta");
  assert.strictEqual(p.compatta(), true, "a metà pagina resta ridotta");

  p.scorri(0);
  assert.strictEqual(p.compatta(), false, "tornando su si riapre");
}

{
  const p = pagina({ intera: 90, ridotta: 90 });
  p.scorri(500);
  assert.strictEqual(p.compatta(), false, "dove non c'è niente da ridurre resta intera");
}

new JSDOM("<body></body>", { runScripts: "outside-only" }).window.eval(SRC);

console.log("test_testata_compatta: ok");
