/**
 * Headless automation per static/js/avvisi-push.js e static/js/sw.js (ADR-114).
 *
 * 1. iPhone nel browser: si spiega come installare, niente pulsante «Attiva»;
 * 2. «Attiva»: permesso, iscrizione, server, e il riquadro diventa «acceso»;
 * 3. se il server rifiuta, l'iscrizione si disfa e la pagina non dice «acceso»;
 * 4. permesso negato: lo si dice e non si iscrive nessuno;
 * 5. chi rientra col permesso già dato torna registrato da solo, una volta;
 * 6. «Non ora» nasconde l'invito, anche alla pagina dopo, ma non la pagina
 *    degli avvisi;
 * 7. il service worker mostra sempre qualcosa e apre l'indirizzo giusto.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const leggi = (nome) =>
  fs.readFileSync(path.join(__dirname, "..", "..", "static", "js", nome), "utf8");
const SRC = leggi("avvisi-push.js");
const SW = leggi("sw.js");
const respiro = () => new Promise((r) => setTimeout(r, 20));

const STATI = ["installa", "spento", "acceso", "negato", "mancante"];
const blocchi = STATI.map(
  (s) => `<div data-quando="${s}" hidden>${s}
    <button data-avvisi-azione="accendi"></button><button data-avvisi-azione="spegni"></button>
    <button data-avvisi-azione="rimanda"></button></div>`
).join("");

async function pagina({
  userAgent = "Android",
  push = true,
  permesso = "default",
  risponde = "granted",
  iscritto = false,
  serverOk = true,
  registrato = false,
  invito = false,
  memoria = null,
} = {}) {
  const dom = new JSDOM(
    `<!doctype html><body><section data-avvisi ${invito ? "data-invito" : ""} hidden>${blocchi}</section></body>`,
    { runScripts: "outside-only", url: "https://sito.test/match/" }
  );
  const w = dom.window;
  const p = { w, chiamate: [], errori: [], iscrizione: null };
  Object.defineProperty(w.navigator, "userAgent", { value: userAgent });
  w.matchMedia = () => ({ matches: false });
  w.csrfToken = () => "t";
  w.showError = (m) => p.errori.push(m);
  w.showSuccess = () => {};
  if (memoria) w.localStorage.setItem("c7-avvisi-rimandati", memoria);

  const nuova = () => ({
    toJSON: () => ({ endpoint: "https://push.test/1", keys: {} }),
    unsubscribe: async () => { p.iscrizione = null; },
  });
  if (iscritto) p.iscrizione = nuova();
  const registrazione = {
    pushManager: {
      getSubscription: async () => p.iscrizione,
      subscribe: async (o) => { p.opzioni = o; return (p.iscrizione = nuova()); },
    },
  };
  if (push) {
    w.PushManager = class {};
    w.Notification = { permission: permesso, requestPermission: async () => (w.Notification.permission = risponde) };
    Object.defineProperty(w.navigator, "serviceWorker", {
      value: {
        getRegistration: async () => registrazione,
        register: async (url) => { p.sw = url; return registrazione; },
        ready: Promise.resolve(registrazione),
      },
    });
  }
  w.fetch = async (url, opzioni) => {
    p.chiamate.push([url, JSON.parse(opzioni.body)]);
    return { ok: serverOk, json: async () => (serverOk ? { success: true } : { error: "no" }) };
  };
  const dataset = {
    chiave: "BAAA", urlRegistra: "/registra", urlDimentica: "/dimentica",
    msgErrore: "generico", ...(registrato ? { registrato: "1" } : {}),
  };
  Object.defineProperty(w.document, "currentScript", { value: { dataset } });
  w.eval(SRC);
  await respiro();
  p.riquadro = w.document.querySelector("[data-avvisi]");
  p.visibile = () =>
    p.riquadro.hidden ? null : p.riquadro.querySelector("[data-quando]:not([hidden])").dataset.quando;
  p.tocca = async (azione) => {
    p.riquadro.querySelector(`[data-quando]:not([hidden]) [data-avvisi-azione="${azione}"]`).click();
    await respiro();
  };
  return p;
}

function serviceWorker(finestre = []) {
  const ascolta = {};
  const esito = { avvisi: [], aperte: [] };
  const self = {
    location: { origin: "https://sito.test" },
    addEventListener: (nome, f) => { ascolta[nome] = f; },
    registration: { showNotification: async (titolo, o) => esito.avvisi.push([titolo, o]) },
    clients: { matchAll: async () => finestre, openWindow: async (u) => esito.aperte.push(u), claim() {} },
    skipWaiting() {},
  };
  new Function("self", SW)(self);
  esito.manda = async (nome, evento) => {
    let attesa;
    ascolta[nome]({ ...evento, waitUntil: (x) => { attesa = x; } });
    await attesa;
  };
  return esito;
}

(async () => {
  // 1. iPhone nel browser
  let p = await pagina({ userAgent: "iPhone", push: false });
  assert.strictEqual(p.visibile(), "installa");
  p = await pagina({ push: false });
  assert.strictEqual(p.visibile(), "mancante");

  // 2. «Attiva»
  p = await pagina();
  assert.strictEqual(p.visibile(), "spento");
  assert.strictEqual(p.chiamate.length, 0, "niente parte prima del tocco");
  await p.tocca("accendi");
  assert.strictEqual(p.visibile(), "acceso");
  assert.strictEqual(p.sw, "/sw.js");
  assert.strictEqual(p.opzioni.userVisibleOnly, true);
  assert.deepStrictEqual(p.chiamate[0], ["/registra", { endpoint: "https://push.test/1", keys: {} }]);
  await p.tocca("spegni");
  assert.strictEqual(p.visibile(), "spento");
  assert.strictEqual(p.chiamate[1][0], "/dimentica");

  // 3. il server rifiuta
  p = await pagina({ serverOk: false });
  await p.tocca("accendi");
  assert.strictEqual(p.visibile(), "spento");
  assert.deepStrictEqual(p.errori, ["no"]);

  // 4. permesso negato
  p = await pagina({ risponde: "denied" });
  await p.tocca("accendi");
  assert.strictEqual(p.visibile(), "negato");
  assert.strictEqual(p.chiamate.length, 0);

  // 5. chi rientra
  p = await pagina({ permesso: "granted", iscritto: true });
  assert.strictEqual(p.chiamate.length, 1);
  p = await pagina({ permesso: "granted", iscritto: true, registrato: true });
  assert.strictEqual(p.chiamate.length, 0);
  p = await pagina({ permesso: "granted", iscritto: false });
  assert.strictEqual(p.chiamate.length, 0, "chi li ha spenti qui resta spento");

  // 6. «Non ora»
  p = await pagina({ invito: true });
  await p.tocca("rimanda");
  assert.strictEqual(p.visibile(), null);
  const ieri = String(Date.now() - 24 * 3600 * 1000);
  assert.strictEqual((await pagina({ invito: true, memoria: ieri })).visibile(), null);
  assert.strictEqual((await pagina({ memoria: ieri })).visibile(), "spento");
  const unMeseEMezzoFa = String(Date.now() - 45 * 24 * 3600 * 1000);
  assert.strictEqual((await pagina({ invito: true, memoria: unMeseEMezzoFa })).visibile(), "spento");

  // 7. il service worker
  let sw = serviceWorker();
  await sw.manda("push", { data: { json: () => ({ titolo: "T", testo: "x", url: "/a", segno: "s" }) } });
  assert.strictEqual(sw.avvisi[0][0], "T");
  assert.strictEqual(sw.avvisi[0][1].data.url, "/a");
  await sw.manda("push", { data: null });
  assert.strictEqual(sw.avvisi.length, 2, "anche senza contenuto si mostra qualcosa");

  const tocco = { notification: { close() {}, data: { url: "/a" } } };
  await sw.manda("notificationclick", tocco);
  assert.deepStrictEqual(sw.aperte, ["https://sito.test/a"]);
  let portata = null;
  const finestra = { visibilityState: "visible", focus: async () => finestra, navigate: async (u) => { portata = u; } };
  sw = serviceWorker([finestra]);
  await sw.manda("notificationclick", tocco);
  assert.strictEqual(portata, "https://sito.test/a");
  assert.deepStrictEqual(sw.aperte, []);

  console.log("avvisi-push: ok");
})().catch((e) => { console.error(e); process.exit(1); });
