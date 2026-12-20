/**
 * Headless automation per la mappa della zona sulla home pubblica (ADR-092).
 *
 * Carica il vero static/js/mappa_zona.js dentro jsdom con un Leaflet finto che
 * registra le chiamate. Si difende:
 *
 * - senza Leaflet resta lo schema disegnato dal server, e la mappa vera resta
 *   nascosta;
 * - con Leaflet la mappa è ferma (niente trascinamento né zoom: le regole delle
 *   tessere di OpenStreetMap) e cita «OpenStreetMap contributors»;
 * - i nomi delle sale entrano come testo, mai come HTML;
 * - se nessuna tessera arriva la mappa lo sa, e lo dimentica alla prima che
 *   arriva.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "mappa_zona.js"),
  "utf8"
);

const DATI = {
  centro: [44.0, 11.0],
  raggio_km: 30,
  tessere: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  zoom_massimo: 16,
  copyright: "https://www.openstreetmap.org/copyright",
  punti: [
    { lat: 44.01, lng: 11.0, nome: "Sala <b>Piena</b>", si_gioca: true, giocatori: 12, etichetta: "29 DIC" },
    { lat: 44.02, lng: 11.0, nome: "Sala Poca", si_gioca: true, giocatori: null, etichetta: null },
    { lat: 44.03, lng: 11.0, nome: "Sala Vuota", si_gioca: false, giocatori: null, etichetta: null },
  ],
};

function markup(dati) {
  return `<!doctype html><body>
<div class="c7-mappa" data-mappa-zona>
  <svg class="c7-mappa__schema"></svg>
  <div class="c7-mappa__vera" data-mappa-vera hidden></div>
  <script type="application/json" data-mappa-dati>${JSON.stringify(dati)}</script>
</div></body>`;
}

// Un Leaflet finto: quanto basta per vedere cosa chiede lo script.
function leafletFinto() {
  const reg = { mappa: null, attribuzioni: [], tessere: null, cerchi: [], segnaposto: [] };
  function livello(tipo, extra) {
    const l = Object.assign({ tipo, ascoltatori: {} }, extra);
    l.addTo = function () { return l; };
    l.on = function (evento, f) { l.ascoltatori[evento] = f; return l; };
    l.addAttribution = function (testo) { reg.attribuzioni.push(testo); return l; };
    l.bindTooltip = function (contenuto, opzioni) { l.tooltip = { contenuto, opzioni }; return l; };
    return l;
  }
  return {
    reg,
    L: {
      map: function (el, opzioni) {
        reg.mappa = { el, opzioni, inquadrature: 0 };
        return {
          invalidateSize: function () {},
          fitBounds: function () { reg.mappa.inquadrature++; },
        };
      },
      latLng: function (c) { return { toBounds: function (m) { return { centro: c, metri: m }; } }; },
      control: { attribution: function (o) { return livello("attribuzione", { opzioni: o }); } },
      tileLayer: function (url, o) { reg.tessere = livello("tessere", { url, opzioni: o }); return reg.tessere; },
      circle: function (c, o) { const l = livello("cerchio", { centro: c, opzioni: o }); reg.cerchi.push(l); return l; },
      circleMarker: function (c, o) { const l = livello("centro", { centro: c, opzioni: o }); reg.cerchi.push(l); return l; },
      divIcon: function (o) { return o; },
      marker: function (pos, o) { const l = livello("segnaposto", { pos, opzioni: o }); reg.segnaposto.push(l); return l; },
    },
  };
}

async function ambiente(conLeaflet, dati) {
  const dom = new JSDOM(markup(dati || DATI), { runScripts: "outside-only", url: "http://localhost/" });
  const w = dom.window;
  const finto = leafletFinto();
  if (conLeaflet) w.L = finto.L;
  w.eval(SRC);
  if (w.document.readyState === "loading") {
    await new Promise(function (r) { w.document.addEventListener("DOMContentLoaded", r); });
  }
  const box = w.document.querySelector("[data-mappa-zona]");
  return { w, box, vera: box.querySelector("[data-mappa-vera]"), reg: finto.reg };
}

const prove = [];
function prova(nome, corpo) { prove.push({ nome, corpo }); }

prova("senza Leaflet resta lo schema", async function () {
  const a = await ambiente(false);
  assert.strictEqual(a.box.classList.contains("is-viva"), false);
  assert.strictEqual(a.vera.hidden, true);
});

prova("dati illeggibili: resta lo schema", async function () {
  const dom = new JSDOM(markup(DATI).replace(JSON.stringify(DATI), "{non json"), { runScripts: "outside-only" });
  const w = dom.window;
  w.L = leafletFinto().L;
  w.eval(SRC);
  if (w.document.readyState === "loading") {
    await new Promise(function (r) { w.document.addEventListener("DOMContentLoaded", r); });
  }
  assert.strictEqual(w.document.querySelector("[data-mappa-zona]").classList.contains("is-viva"), false);
});

prova("con Leaflet la mappa vera prende il posto dello schema", async function () {
  const a = await ambiente(true);
  assert.strictEqual(a.box.classList.contains("is-viva"), true);
  assert.strictEqual(a.vera.hidden, false);
  assert.strictEqual(a.reg.mappa.el, a.vera);
  assert.ok(a.reg.mappa.inquadrature >= 1, "il cerchio va inquadrato");
});

prova("la mappa è ferma: niente trascinamento né zoom", async function () {
  const a = await ambiente(true);
  const o = a.reg.mappa.opzioni;
  for (const chiave of ["zoomControl", "dragging", "touchZoom", "scrollWheelZoom", "doubleClickZoom", "boxZoom", "keyboard"]) {
    assert.strictEqual(o[chiave], false, chiave);
  }
});

prova("le tessere sono quelle di OpenStreetMap, con la citazione", async function () {
  const a = await ambiente(true);
  assert.strictEqual(a.reg.tessere.url, DATI.tessere);
  assert.strictEqual(a.reg.tessere.opzioni.maxZoom, 16);
  assert.strictEqual(a.reg.attribuzioni.length, 1);
  assert.ok(a.reg.attribuzioni[0].includes("OpenStreetMap</a> contributors"));
  assert.ok(a.reg.attribuzioni[0].includes(DATI.copyright));
});

prova("cerchio del raggio in metri, centro della zona", async function () {
  const a = await ambiente(true);
  const cerchio = a.reg.cerchi.find(function (c) { return c.tipo === "cerchio"; });
  assert.strictEqual(JSON.stringify(cerchio.centro), "[44,11]");
  assert.strictEqual(cerchio.opzioni.radius, 30000);
});

prova("i segnaposto: numero, pieno senza numero, vuoto", async function () {
  const a = await ambiente(true);
  assert.strictEqual(a.reg.segnaposto.length, 3);
  const pin = a.reg.segnaposto.map(function (s) { return s.opzioni.icon.html.querySelector(".c7-mappa__pin"); });
  assert.ok(pin[0].classList.contains("c7-mappa__pin--numero"));
  assert.strictEqual(pin[0].textContent, "12");
  assert.ok(pin[1].classList.contains("c7-mappa__pin--pieno"));
  assert.strictEqual(pin[1].textContent, "");
  assert.ok(pin[2].classList.contains("c7-mappa__pin--vuoto"));
  // La data della prossima gara sta sopra la sua sala, e solo lì.
  assert.strictEqual(a.reg.segnaposto[0].opzioni.icon.html.querySelector(".c7-mappa__data").textContent, "29 DIC");
  assert.strictEqual(a.reg.segnaposto[1].opzioni.icon.html.querySelector(".c7-mappa__data"), null);
  // La sala della gara resta sopra le altre.
  assert.ok(a.reg.segnaposto[0].opzioni.zIndexOffset > a.reg.segnaposto[2].opzioni.zIndexOffset);
});

prova("il nome della sala entra come testo, mai come HTML", async function () {
  const a = await ambiente(true);
  const contenuto = a.reg.segnaposto[0].tooltip.contenuto;
  assert.strictEqual(contenuto.textContent, "Sala <b>Piena</b>");
  assert.strictEqual(contenuto.querySelector("b"), null);
});

prova("nessuna tessera arrivata: la mappa lo sa, e lo dimentica alla prima", async function () {
  const a = await ambiente(true);
  a.reg.tessere.ascoltatori.tileerror();
  assert.ok(a.box.classList.contains("senza-tessere"));
  a.reg.tessere.ascoltatori.tileload();
  assert.ok(!a.box.classList.contains("senza-tessere"));
  // Una tessera che manca dopo che altre sono arrivate non cambia niente.
  a.reg.tessere.ascoltatori.tileerror();
  assert.ok(!a.box.classList.contains("senza-tessere"));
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
  console.log(`mappa_zona: ${prove.length - falliti}/${prove.length}`);
  process.exit(falliti ? 1 : 0);
})();
