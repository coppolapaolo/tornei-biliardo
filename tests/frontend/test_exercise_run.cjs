/**
 * Headless automation per static/js/exercise-run.js — i comandi della cornice
 * di esecuzione di un esercizio (fase 5a).
 *
 * 1. più e meno muovono la cifra dentro 0…massimo, e nel campo si può scrivere;
 * 2. «Registra» spedisce il punteggio, con la variante accesa;
 * 3. la risposta porta il pezzo «come sta andando» già disegnato dal server:
 *    la pagina lo sostituisce, non lo ricompone;
 * 4. dopo una prova la cifra torna a zero e l'annulla si accende;
 * 5. sul superato/non superato il tasto dell'esito *è* la registrazione;
 * 6. l'annulla chiama la sua route e ridisegna lo stesso pezzo;
 * 7. un errore del server si mostra e non tocca la pagina;
 * 8. i due formati (verticale e tabellone) si aggiornano insieme;
 * 9. l'altezza dei comandi viene detta al CSS;
 * 11. coi numeri da toccare il tocco *è* la registrazione, e uno solo.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

// La variante scelta la dice un modulo suo, che la pagina carica prima.
const VARIANTE = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "exercise-variant.js"),
  "utf8"
);

// La coda da cui passa ogni prova: la carica `base.html`.
const CODA = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "prove-in-attesa.js"),
  "utf8"
);

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "exercise-run.js"),
  "utf8"
);

// La risposta che `fetch` consegna a sessione scaduta: ha seguito il 302 verso
// il login e porta il 200 di quella pagina, HTML al posto del JSON.
const LOGIN = {
  __grezza: {
    status: 200,
    ok: true,
    redirected: true,
    headers: { get: () => "text/html; charset=utf-8" },
    json: () => Promise.reject(new SyntaxError("Unexpected token '<'")),
  },
};

function pagina({ passFail = false, tasti = false, max = 3, risposte = [] } = {}) {
  const comandi = passFail
    ? `<button data-outcome="true"></button><button data-outcome="false"></button>`
    : tasti
    ? [0, 1, 2, 3].map((n) => `<button data-score="${n}">${n}</button>`).join("")
    : `<button data-score-step="-1"></button>
       <span data-score-display>0</span>
       <button data-score-step="1"></button>
       <input data-score-display value="0">
       <button data-record><span data-record-label>Registra la prova</span></button>`;
  const dom = new JSDOM(
    `<div data-run data-pass-fail="${passFail}" data-max-score="${max}"
          data-record-url="/train" data-undo-url="/undo"
          data-msg-recording="Registro…" data-msg-error="errore"
          data-msg-undo-error="annulla-errore"
          data-msg-session="sessione scaduta">
       <label><input type="radio" name="variant_id" value="" checked></label>
       <label><input type="radio" name="variant_id" value="7"></label>
       <div data-run-progress>prima</div>
       <span data-drill-count>0</span><span data-drill-count>0</span>
       <span data-drill-best>—</span>
       <p data-run-waiting hidden><b data-run-waiting-count>0</b></p>
       <aside data-run-dock>${comandi}<button data-undo disabled></button></aside>
     </div>`,
    { runScripts: "outside-only", url: "https://sala.test/" }
  );
  const w = dom.window;
  const chiamate = [];
  const coda = risposte.slice();
  w.csrfToken = () => "tok";
  w.showError = (m) => { w.__errore = m; };
  w.fetch = (url, opt) => {
    // Chiave ed età le presidia test_prove_in_attesa.cjs.
    const { client_key, age_ms, ...body } = opt.body ? JSON.parse(opt.body) : {};
    chiamate.push({ url, body: opt.body ? body : null, headers: opt.headers });
    const r = coda.shift();
    return r instanceof Error
      ? Promise.reject(r)
      : Promise.resolve(r.__grezza || {
          status: 200,
          ok: true,
          headers: { get: () => "application/json" },
          json: () => Promise.resolve(r),
        });
  };
  w.eval(VARIANTE);
  w.eval(CODA);
  w.eval(SRC);
  const $ = (s) => w.document.querySelector(s);
  const attesa = () => new Promise((ok) => setTimeout(ok, 5));
  return { w, $, chiamate, attesa };
}

const ok = (extra) => Object.assign(
  { success: true, progress_html: "<b>dopo</b>", attempts_count: 1, best_score: 2, passed_count: 1 },
  extra
);

(async () => {
  // 1. la cifra sta dentro 0…massimo, e il campo la segue
  {
    const p = pagina();
    p.$('[data-score-step="-1"]').click();
    assert.strictEqual(p.$("[data-score-display]").textContent, "0");
    for (let i = 0; i < 5; i++) p.$('[data-score-step="1"]').click();
    assert.strictEqual(p.$("[data-score-display]").textContent, "3");
    assert.strictEqual(p.$("input[data-score-display]").value, "3");
  }

  // senza tetto (max 0) si sale quanto si vuole
  {
    const p = pagina({ max: 0 });
    for (let i = 0; i < 25; i++) p.$('[data-score-step="1"]').click();
    assert.strictEqual(p.$("[data-score-display]").textContent, "25");
  }

  // 2–4. registra: punteggio e variante, pezzo sostituito, cifra a zero
  {
    const p = pagina({ risposte: [ok()] });
    p.$('input[name="variant_id"][value="7"]').checked = true;
    p.$('[data-score-step="1"]').click();
    p.$('[data-score-step="1"]').click();
    p.$("[data-record]").click();
    assert.strictEqual(p.$("[data-record-label]").textContent, "Registro…");
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0].body, { score: 2, variant_id: "7" });
    assert.strictEqual(p.chiamate[0].headers["X-CSRFToken"], "tok");
    assert.strictEqual(p.$("[data-run-progress]").innerHTML, "<b>dopo</b>");
    assert.strictEqual(p.$("[data-score-display]").textContent, "0");
    assert.strictEqual(p.$("[data-undo]").disabled, false);
    assert.strictEqual(p.$("[data-record-label]").textContent, "Registra la prova");
    // 8. i due contatori del tabellone orizzontale salgono insieme
    const conti = [...p.w.document.querySelectorAll("[data-drill-count]")].map((e) => e.textContent);
    assert.deepStrictEqual(conti, ["1", "1"]);
    assert.strictEqual(p.$("[data-drill-best]").textContent, "2");
  }

  // 5. superato / non superato: un tocco, una prova
  {
    const p = pagina({ passFail: true, risposte: [ok({ best_score: null, passed_count: 4 })] });
    p.$('[data-outcome="false"]').click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0].body, { passed: false });
    assert.strictEqual(p.$("[data-drill-best]").textContent, "4");
  }

  // 1b. il numero scritto a mano vale quanto quello composto, tetto compreso
  {
    const p = pagina({ max: 90, risposte: [ok()] });
    const campo = p.$("input[data-score-display]");
    const scrivi = (v) => {
      campo.value = v;
      campo.dispatchEvent(new p.w.Event("change"));
    };
    scrivi("120");
    assert.strictEqual(p.$("span[data-score-display]").textContent, "90");
    scrivi("87");
    p.$("[data-record]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0].body, { score: 87 });
    assert.strictEqual(campo.value, "0");
  }

  // 11. i numeri da toccare: un tocco, una prova, anche con due tocchi vicini
  {
    const p = pagina({ tasti: true, risposte: [ok(), ok()] });
    p.$('[data-score="2"]').click();
    assert.strictEqual(p.$('[data-score="3"]').disabled, true, "in attesa non si tocca altro");
    p.$('[data-score="2"]').click();
    await p.attesa();
    assert.strictEqual(p.chiamate.length, 1);
    assert.deepStrictEqual(p.chiamate[0].body, { score: 2 });
    // Lo zero è una prova come le altre, non un tasto spento.
    p.$('[data-score="0"]').click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[1].body, { score: 0 });
  }

  // 6. l'annulla
  {
    const p = pagina({ risposte: [ok(), ok({ progress_html: "vuoto", attempts_count: 0, best_score: null })] });
    p.$("[data-record]").click();
    await p.attesa();
    p.$("[data-undo]").click();
    await p.attesa();
    assert.strictEqual(p.chiamate[1].url, "/undo");
    assert.strictEqual(p.$("[data-run-progress]").innerHTML, "vuoto");
    assert.strictEqual(p.$("[data-undo]").disabled, true);
    assert.strictEqual(p.$("[data-drill-best]").textContent, "—");
  }

  // 7. l'errore si mostra e la pagina resta com'era
  {
    const p = pagina({ risposte: [{ success: false, error: "troppo alto" }, new Error("giù")] });
    p.$("[data-record]").click();
    await p.attesa();
    assert.strictEqual(p.w.__errore, "troppo alto");
    assert.strictEqual(p.$("[data-run-progress]").innerHTML, "prima");
    p.$("[data-record]").click();
    await p.attesa();
    assert.strictEqual(p.$("[data-run-waiting]").hidden, false, "senza rete la prova aspetta, e si dice");
    assert.strictEqual(p.$("[data-run-waiting-count]").textContent, "1");
    assert.strictEqual(p.$("[data-record]").disabled, false, "e si può segnare la prossima");
    assert.strictEqual(p.$("[data-undo]").disabled, false, "o annullarla");
  }

  // 9. l'altezza dei comandi arriva al CSS
  {
    const p = pagina();
    assert.ok(
      p.w.document.documentElement.style.getPropertyValue("--c7-run-dock-h").endsWith("px")
    );
  }

  // 10. a sessione scaduta il messaggio dice di rientrare (2026-11-10), sia
  //     registrando sia annullando: non «errore di rete», non il testo grezzo
  //     del JSON mancato
  {
    const p = pagina({ risposte: [LOGIN, ok(), ok(), LOGIN] });
    p.$("[data-record]").click();
    await p.attesa();
    assert.strictEqual(p.w.__errore, "sessione scaduta");
    assert.strictEqual(p.$("[data-run-progress]").innerHTML, "prima");
    assert.strictEqual(p.$("[data-record]").disabled, false);
    p.$("[data-record]").click();
    await p.attesa();
    p.w.__errore = null;
    p.$("[data-undo]").click();
    await p.attesa();
    assert.strictEqual(p.w.__errore, "sessione scaduta");
  }

  console.log("test_exercise_run: ok");
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
