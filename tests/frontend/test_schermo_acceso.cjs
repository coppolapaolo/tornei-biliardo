/**
 * Headless automation per static/js/schermo-acceso.js: il telefono sulla sponda
 * non si spegne mentre ci si allena.
 *
 * 1. aprendo la pagina si chiede il blocco dello schermo;
 * 2. finché c'è non se ne chiede un secondo;
 * 3. se il browser lo rilascia (pagina in secondo piano), al ritorno si richiede;
 * 4. dove non esiste, o viene rifiutato, la pagina funziona lo stesso.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "schermo-acceso.js"),
  "utf8"
);
const attesa = () => new Promise((ok) => setTimeout(ok, 0));

function pagina(request) {
  const w = new JSDOM("<body></body>", { runScripts: "outside-only" }).window;
  let visibile = "visible";
  Object.defineProperty(w.document, "visibilityState", { get: () => visibile });
  if (request) w.navigator.wakeLock = { request };
  w.eval(SRC);
  return {
    vai: (stato) => {
      visibile = stato;
      w.document.dispatchEvent(new w.Event("visibilitychange"));
    },
  };
}

(async () => {
  {
    const rilasci = [];
    let richieste = 0;
    const p = pagina(() => {
      richieste++;
      return Promise.resolve({ addEventListener: (_, f) => rilasci.push(f) });
    });
    await attesa();
    assert.strictEqual(richieste, 1);

    p.vai("visible");
    await attesa();
    assert.strictEqual(richieste, 1, "già acceso: non si chiede due volte");

    p.vai("hidden");
    rilasci[0]();
    await attesa();
    assert.strictEqual(richieste, 1, "in secondo piano non si chiede");

    p.vai("visible");
    await attesa();
    assert.strictEqual(richieste, 2);
  }

  pagina(null);
  pagina(() => Promise.reject(new Error("batteria")));
  await attesa();

  console.log("test_schermo_acceso: ok");
})().catch((e) => { console.error(e); process.exit(1); });
