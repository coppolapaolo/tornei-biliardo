/**
 * Headless automation per il foglio «Dove giochi?» (ADR-088).
 *
 * Carica il vero static/js/dove_giochi.js dentro jsdom con un `fetch` finto,
 * le cui risposte arrivano quando decide la prova. Il caso che si difende: una
 * ricerca ancora in volo non deve rimettere risultati vecchi dopo che il
 * campo è stato svuotato o il foglio riaperto — né dopo una battitura nuova.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "dove_giochi.js"),
  "utf8"
);

const ATTESA = 180; // ATTESA_MS del componente

const MARKUP = `<!doctype html><body>
<div id="doveGiochi" class="modal" data-dove-giochi data-modo="campo"
     data-url-cerca="/zona/citta" data-url-vicina="/zona/vicina" data-url-zona="/zona"
     data-testi='{"sala":"1 sala","sale":"{n} sale","giocatori":"{n} giocatori","errore":"errore","avviso":"avviso","posizione":"Usa la mia posizione","cerco":"cerco"}'>
  <div data-avviso hidden><span data-avviso-testo></span></div>
  <input type="text" data-cerca>
  <div data-risultati hidden></div>
  <p data-nessuno hidden>Nessuna città</p>
  <button type="button" data-posizione><span data-posizione-testo>Usa la mia posizione</span></button>
  <p data-posizione-nota></p>
  <section data-vive></section>
</div>
</body>`;

async function ambiente() {
  const dom = new JSDOM(MARKUP, { runScripts: "outside-only", url: "http://localhost/" });
  const w = dom.window;
  const inVolo = [];
  w.fetch = function (url) {
    return new w.Promise(function (risolvi) {
      inVolo.push({
        url: String(url),
        rispondi: function (citta) {
          risolvi({ ok: true, status: 200, json: function () { return w.Promise.resolve({ citta: citta }); } });
        },
      });
    });
  };
  w.eval(SRC);
  // jsdom resta in «loading» finché non gira il ciclo: il componente si avvia
  // su DOMContentLoaded, e lo si aspetta (mandarlo a mano lo avvierebbe due volte).
  if (w.document.readyState === "loading") {
    await new Promise(function (r) { w.document.addEventListener("DOMContentLoaded", r); });
  }
  const foglio = w.document.getElementById("doveGiochi");
  return {
    w,
    foglio,
    inVolo,
    input: foglio.querySelector("[data-cerca]"),
    risultati: foglio.querySelector("[data-risultati]"),
  };
}

function scrivi(a, testo) {
  a.input.value = testo;
  a.input.dispatchEvent(new a.w.Event("input", { bubbles: true }));
}

function aspetta(ms) {
  return new Promise(function (r) { setTimeout(r, ms); });
}

const BOLOGNA = [{ id: 1, nome: "Bologna", provincia: "BO", regione: "Emilia-Romagna", sale: 0, giocatori: null }];
const BOLZANO = [{ id: 2, nome: "Bolzano", provincia: "BZ", regione: "Trentino-Alto Adige", sale: 0, giocatori: null }];

function nomi(a) {
  return Array.from(a.risultati.querySelectorAll("[data-citta]")).map(function (b) {
    return JSON.parse(b.dataset.citta).nome;
  });
}

const prove = [];
function prova(nome, corpo) { prove.push({ nome, corpo }); }

prova("la ricerca normale disegna i risultati", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  assert.strictEqual(a.inVolo.length, 1);
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  assert.deepStrictEqual(nomi(a), ["Bologna"]);
  assert.strictEqual(a.risultati.hidden, false);
});

prova("campo svuotato mentre la ricerca è in volo: la risposta si butta", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  scrivi(a, "");
  await aspetta(ATTESA + 30);
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  assert.deepStrictEqual(nomi(a), []);
  assert.strictEqual(a.risultati.hidden, true);
  assert.strictEqual(a.foglio.querySelector("[data-vive]").hidden, false);
});

prova("campo svuotato prima che scada l'attesa: la risposta vecchia si butta subito", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  // Si svuota e la risposta arriva *prima* che l'attesa della nuova battitura scada.
  scrivi(a, "");
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  assert.deepStrictEqual(nomi(a), []);
});

prova("foglio riaperto mentre la ricerca è in volo: la risposta si butta", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  a.foglio.dispatchEvent(new a.w.Event("show.bs.modal"));
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  assert.strictEqual(a.input.value, "");
  assert.deepStrictEqual(nomi(a), []);
});

prova("foglio riaperto con la ricerca ancora in attesa: non parte", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  a.foglio.dispatchEvent(new a.w.Event("show.bs.modal"));
  await aspetta(ATTESA + 30);
  assert.strictEqual(a.inVolo.length, 0);
});

prova("risposte fuori ordine: vince l'ultima battitura", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  scrivi(a, "Bolz");
  await aspetta(ATTESA + 30);
  assert.strictEqual(a.inVolo.length, 2);
  a.inVolo[1].rispondi(BOLZANO);
  await aspetta(10);
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  assert.deepStrictEqual(nomi(a), ["Bolzano"]);
});

(async function () {
  let falliti = 0;
  for (const p of prove) {
    try {
      await p.corpo();
      console.log("  ok  " + p.nome);
    } catch (e) {
      falliti++;
      console.log("  KO  " + p.nome + "\n      " + e.message);
    }
  }
  console.log(`dove_giochi: ${prove.length - falliti}/${prove.length}`);
  process.exit(falliti ? 1 : 0);
})();
