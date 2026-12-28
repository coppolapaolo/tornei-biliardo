/**
 * static/js/prove-in-attesa.js: la coda delle prove (ADR-110).
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "prove-in-attesa.js"), "utf8"
);
const GIU = new Error("rete giù");
const HTML = { status: 200, ok: true, redirected: true, headers: { get: () => "text/html" } };
const json = (dati, status = 200) => ({
  status, ok: status < 400, headers: { get: () => "application/json" },
  json: () => Promise.resolve(dati),
});
const OK = json({ success: true, attempts_count: 1 });

// `memoria` passa da una pagina all'altra, come fa il browser.
function pagina(risposte, memoria) {
  const dom = new JSDOM("", { runScripts: "outside-only", url: "https://sala.test/" });
  const w = dom.window;
  Object.entries(memoria || {}).forEach(([k, v]) => w.localStorage.setItem(k, v));
  const p = { w, chiamate: [], risposte: risposte.slice(), arrivate: [] };
  w.csrfToken = () => "tok";
  w.showError = (m) => { p.errore = m; };
  w.fetch = (url, opt) => {
    p.chiamate.push({ url, body: JSON.parse(opt.body) });
    const r = p.risposte.shift() || GIU;
    return r instanceof Error ? Promise.reject(r) : Promise.resolve(r);
  };
  w.document.addEventListener("c7:prova-risposta", (e) => p.arrivate.push(e.detail));
  w.eval(SRC);
  p.registra = (score) => w.c7Prove.registra("/train", "/undo", { score });
  p.tornaLaRete = () => w.dispatchEvent(new w.Event("online"));
  p.memoria = () => Object.fromEntries(Object.entries(w.localStorage));
  p.attesa = () => new Promise((ok) => setTimeout(ok, 5));
  p.chiudi = () => w.close();
  return p;
}

(async () => {
  // con la rete la coda si svuota subito
  {
    const p = pagina([OK]);
    assert.strictEqual(await p.registra(5), "fatta");
    assert.strictEqual(p.w.c7Prove.quante("/train"), 0);
    assert.strictEqual(p.arrivate.length, 1);
    p.chiudi();
  }

  // senza rete restano, e partono in ordine quando torna, con la stessa chiave
  {
    const p = pagina([GIU]);
    assert.strictEqual(await p.registra(5), "rete");
    assert.strictEqual(await p.registra(7), "attesa", "non si aspetta di nuovo");
    await p.attesa();
    assert.strictEqual(p.w.c7Prove.quante("/train"), 2);
    const prima = p.chiamate[0].body.client_key;
    p.chiamate.length = 0;
    p.risposte = [OK, OK];
    p.tornaLaRete();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate.map((c) => c.body.score), [5, 7]);
    assert.strictEqual(p.chiamate[0].body.client_key, prima);
    assert.notStrictEqual(p.chiamate[1].body.client_key, prima);
    assert.ok(p.chiamate[0].body.age_ms >= 0);
    assert.strictEqual(p.w.c7Prove.quante("/train"), 0);
    p.chiudi();
  }

  // chiusa la pagina, partono dalla prossima che si apre
  {
    const p = pagina([GIU]);
    await p.registra(5);
    const memoria = p.memoria();
    p.chiudi();
    const q = pagina([OK], memoria);
    await q.attesa();
    assert.strictEqual(q.chiamate[0].body.score, 5);
    assert.strictEqual(q.w.c7Prove.quante("/train"), 0);
    q.chiudi();
  }

  // annullare: partita senza risposta si toglie anche dal server, con la chiave
  {
    const p = pagina([GIU]);
    await p.registra(5);
    p.risposte = [OK];
    assert.strictEqual(p.w.c7Prove.annullaInAttesa("/train"), true);
    await p.attesa();
    assert.strictEqual(p.chiamate[1].url, "/undo");
    assert.strictEqual(p.chiamate[1].body.client_key, p.chiamate[0].body.client_key);
    assert.strictEqual(p.w.c7Prove.annullaInAttesa("/train"), false, "non ce n'è più");
    p.chiudi();
  }

  // annullare: mai partita si dimentica, e l'altra resta
  {
    const p = pagina([GIU, GIU, GIU]);
    await p.registra(5);
    await p.registra(7);
    await p.attesa();
    p.w.c7Prove.annullaInAttesa("/train");
    await p.attesa();
    assert.strictEqual(p.w.c7Prove.quante("/train"), 1);
    assert.ok(p.chiamate.every((c) => c.url === "/train" && c.body.score === 5));
    p.chiudi();
  }

  // un no del server è definitivo; un 503 e la sessione scaduta no
  {
    const p = pagina([json({ success: false, error: "troppo alto" }, 400)]);
    await p.registra(99);
    assert.strictEqual(p.errore, "troppo alto");
    assert.strictEqual(p.w.c7Prove.quante("/train"), 0);
    p.risposte = [json({}, 503)];
    assert.strictEqual(await p.registra(5), "rete");
    p.risposte = [HTML];
    p.tornaLaRete();
    await p.attesa();
    assert.strictEqual(p.w.c7Prove.quante("/train"), 1);
    p.chiudi();
  }

  console.log("test_prove_in_attesa: ok");
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
