/**
 * Headless automation per il foglio «Dove giochi?» (ADR-088).
 *
 * Carica il vero static/js/dove_giochi.js dentro jsdom con un `fetch` finto,
 * le cui risposte arrivano quando decide la prova. Il caso che si difende: una
 * ricerca ancora in volo non deve rimettere risultati vecchi dopo che il
 * campo è stato svuotato o il foglio riaperto — né dopo una battitura nuova.
 * Con la home pubblica (ADR-092): il raggio scelto nel foglio viaggia con la
 * città, i comandi fuori dal foglio lo aprono con un'intenzione, e le righe
 * dicono quante gare ci sono in programma.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM, VirtualConsole } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "dove_giochi.js"),
  "utf8"
);

const ATTESA = 180; // ATTESA_MS del componente

const MARKUP = `<!doctype html><body>
<div id="doveGiochi" class="modal" data-dove-giochi data-modo="campo"
     data-url-cerca="/zona/citta" data-url-vicina="/zona/vicina" data-url-zona="/zona"
     data-testi='{"sala":"1 sala","sale":"{n} sale","giocatori":"{n} giocatori","gara":"1 gara in programma","gare":"{n} gare in programma","errore":"errore","avviso":"avviso","posizione":"Usa la mia posizione","cerco":"cerco"}'>
  <div data-avviso hidden><span data-avviso-testo></span></div>
  <input type="text" data-cerca>
  <div data-risultati hidden></div>
  <p data-nessuno hidden>Nessuna città</p>
  <button type="button" data-posizione><span data-posizione-testo>Usa la mia posizione</span></button>
  <p data-posizione-nota></p>
  <section data-vive></section>
</div>
</body>`;

// Il foglio come lo disegna la home pubblica: modo «zona», le pastiglie dei
// raggi con il 30 premuto, e fuori dal foglio i due comandi che lo aprono.
const MARKUP_ZONA = MARKUP
  .replace('data-modo="campo"', 'data-modo="zona"')
  .replace('<div data-avviso hidden>', `<div data-raggi>
    <button type="button" data-raggio="30" aria-pressed="true">30 km</button>
    <button type="button" data-raggio="50" aria-pressed="false">50 km</button>
    <button type="button" data-raggio="100" aria-pressed="false">100 km</button>
  </div><div data-avviso hidden>`)
  .replace("</body>", `<button type="button" data-dove-apri="cerca" id="apriCerca">Oppure scrivi</button>
<button type="button" data-dove-apri="posizione" id="apriPosizione">Usa la mia posizione</button></body>`);

async function ambiente(markup) {
  // La navigazione dopo il salvataggio non esiste in jsdom: la si tace.
  const vc = new VirtualConsole();
  const dom = new JSDOM(markup || MARKUP, { runScripts: "outside-only", url: "http://localhost/", virtualConsole: vc });
  const w = dom.window;
  const inVolo = [];
  w.fetch = function (url, opzioni) {
    return new w.Promise(function (risolvi) {
      inVolo.push({
        url: String(url),
        corpo: opzioni && opzioni.body ? JSON.parse(opzioni.body) : null,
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

prova("le righe dicono quante gare ci sono in programma", async function () {
  const a = await ambiente();
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  a.inVolo[0].rispondi([
    Object.assign({}, BOLOGNA[0], { sale: 2, gare: 1 }),
    Object.assign({}, BOLZANO[0], { gare: 3 }),
  ]);
  await aspetta(10);
  const sotto = Array.from(a.risultati.querySelectorAll(".c7-rows__sub")).map(function (s) { return s.textContent; });
  assert.deepStrictEqual(sotto, [
    "Emilia-Romagna · 2 sale · 1 gara in programma",
    "Trentino-Alto Adige · 3 gare in programma",
  ]);
});

prova("modo zona: il raggio scelto parte con la città", async function () {
  const a = await ambiente(MARKUP_ZONA);
  a.foglio.querySelector('[data-raggio="50"]').click();
  assert.strictEqual(a.foglio.querySelector('[data-raggio="50"]').getAttribute("aria-pressed"), "true");
  assert.strictEqual(a.foglio.querySelector('[data-raggio="30"]').getAttribute("aria-pressed"), "false");
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  a.risultati.querySelector("[data-citta]").click();
  const salvataggio = a.inVolo[1];
  assert.strictEqual(salvataggio.url, "/zona");
  assert.deepStrictEqual(salvataggio.corpo, { citta_id: 1, raggio: 50 });
});

prova("modo zona senza pastiglie: si manda solo la città", async function () {
  const a = await ambiente(MARKUP.replace('data-modo="campo"', 'data-modo="zona"'));
  scrivi(a, "Bolo");
  await aspetta(ATTESA + 30);
  a.inVolo[0].rispondi(BOLOGNA);
  await aspetta(10);
  a.risultati.querySelector("[data-citta]").click();
  assert.deepStrictEqual(a.inVolo[1].corpo, { citta_id: 1 });
});

prova("«Oppure scrivi la città» fuori dal foglio lo apre col campo pronto", async function () {
  const a = await ambiente(MARKUP_ZONA);
  a.w.document.getElementById("apriCerca").click();
  assert.strictEqual(a.w.document.activeElement, a.input);
  assert.strictEqual(a.foglio.dataset.intento, undefined);
});

prova("«Usa la mia posizione» fuori dal foglio chiede la posizione", async function () {
  const a = await ambiente(MARKUP_ZONA);
  let chiesta = 0;
  Object.defineProperty(a.w.navigator, "geolocation", {
    configurable: true,
    value: { getCurrentPosition: function () { chiesta++; } },
  });
  a.w.document.getElementById("apriPosizione").click();
  assert.strictEqual(chiesta, 1);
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
