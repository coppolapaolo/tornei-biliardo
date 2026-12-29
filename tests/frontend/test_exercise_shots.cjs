/**
 * Headless automation per static/js/exercise-shots.js — l'esecuzione colpo per
 * colpo di un esercizio (fase 5b).
 *
 * 1. il tocco sul panno apre l'ingrandimento con la battente dove si è toccato;
 * 2. le coordinate sono quelle del disegnatore, non pixel: il conto tiene conto
 *    del viewBox e del riquadro, comprese le bande di «xMidYMid meet»;
 * 3. trascinare la battente sposta il punto, e non lo fa uscire dal panno;
 * 4. «Conferma» manda l'ultimo punto, non quello del primo tocco;
 * 5. «Indietro» richiude senza mandare niente;
 * 6. «Non è entrata» manda subito un colpo senza posizione;
 * 7. la risposta ridisegna sia «come sta andando» sia i comandi;
 * 8. annulla e chiudi chiamano le loro route; un errore si mostra e la pagina
 *    resta com'era;
 * 9. la variante scelta viaggia col colpo che apre la prova, e poi è ferma;
 * 10. con una variante ribaltata figura e panno si girano, e il punto toccato
 *    torna nelle coordinate del disegno (issue #539);
 * 11. «Tutto il tavolo» allarga la vista e il conto dei punti la segue.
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

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "exercise-shots.js"),
  "utf8"
);

// Il panno: viewBox -30 -30 860 460, riquadro 860x460 a partire da (0, 0), quindi
// una unità del disegnatore = un pixel e l'origine del panno sta a (30, 30).
const VB = "-30 -30 860 460";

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

// La scelta «da che parte»: la 7 è dritta, la 8 è il disegno ribaltato.
const VARIANTI = `
  <img data-disegno>
  <fieldset data-variant-picker>
    <input type="radio" name="variant_id" value="" checked>
    <input type="radio" name="variant_id" value="7">
    <input type="radio" name="variant_id" value="8" data-mirror="1">
    <div data-variant-hint hidden></div>
  </fieldset>`;

function pagina({ risposte = [], varianti = "", asse = "x" } = {}) {
  const dom = new JSDOM(
    `<div data-run data-mirror-axis="${asse}" data-shot-url="/shot" data-shot-undo-url="/shot/undo"
          data-shot-close-url="/shot/close" data-shot-restart-url="/shot/restart"
          data-draw-url="/draw" data-outcome-url="/outcome"
          data-msg-error="errore" data-msg-network="rete"
          data-msg-session="sessione scaduta">
       ${varianti}
       <div data-run-progress>
         <div class="c7-cloth is-meta" data-cloth>
           <button data-cloth-vista="-30 -30 1720 920" data-altra="Da vicino">Tutto il tavolo</button>
           <svg data-cloth-full data-vb="${VB}"></svg>
           <div data-cloth-zoom hidden>
             <svg data-cloth-zoomsvg data-vb="450 50 300 300">
               <line data-cross-x></line><line data-cross-y></line>
               <circle data-cloth-marker cx="600" cy="200" r="18"></circle>
             </svg>
             <button data-cloth-cancel></button>
             <button data-cloth-confirm></button>
           </div>
         </div>
       </div>
       <aside data-run-dock>
         <button data-shot-miss></button>
         <button data-shot-undo></button>
         <button data-shot-close></button>
         <button data-shot-restart></button>
       </aside>
     </div>`,
    { runScripts: "outside-only" }
  );
  const w = dom.window;
  const doc = w.document;
  const chiamate = [];
  const coda = risposte.slice();
  w.csrfToken = () => "tok";
  w.showError = (m) => { w.__errore = m; };
  w.fetch = (url, opt) => {
    chiamate.push({ url, body: opt.body ? JSON.parse(opt.body) : null });
    const r = coda.shift();
    return r instanceof Error
      ? Promise.reject(r)
      : Promise.resolve(r.__grezza || { json: () => Promise.resolve(r) });
  };
  // jsdom non calcola i riquadri: li dichiariamo noi, uno a uno.
  const riquadro = (el, box) => { el.getBoundingClientRect = () => box; };
  riquadro(doc.querySelector("[data-cloth-full]"), { left: 0, top: 0, width: 860, height: 460 });
  riquadro(doc.querySelector("[data-cloth-zoomsvg]"), { left: 0, top: 0, width: 300, height: 300 });
  w.eval(VARIANTE);
  w.eval(SRC);
  const $ = (s) => doc.querySelector(s);
  const tocca = (el, clientX, clientY) => {
    const ev = new w.MouseEvent("pointerdown", { clientX, clientY, bubbles: true });
    el.dispatchEvent(ev);
  };
  const scegli = (id) => {
    const radio = doc.querySelector(`input[name="variant_id"][value="${id}"]`);
    radio.checked = true;
    radio.dispatchEvent(new w.Event("change", { bubbles: true }));
  };
  return { w, doc, $, scegli, chiamate, tocca, riquadro, attesa: () => new Promise((ok) => setTimeout(ok, 0)) };
}

const ok = () => ({
  success: true,
  progress_html: "<b>dopo</b>",
  dock_html: "<i>comandi</i>",
});

(async () => {
  // 1–2. il tocco apre l'ingrandimento nel punto giusto
  {
    const p = pagina();
    // (330, 230) sullo schermo → (300, 200) sul panno: l'origine sta a (30, 30).
    p.tocca(p.$("[data-cloth-full]"), 330, 230);
    assert.strictEqual(p.$("[data-cloth-zoom]").hidden, false);
    const m = p.$("[data-cloth-marker]");
    assert.strictEqual(m.getAttribute("cx"), "300");
    assert.strictEqual(m.getAttribute("cy"), "200");
    assert.strictEqual(p.chiamate.length, 0, "il tocco non registra niente da solo");
  }

  // il riquadro più largo del viewBox lascia due bande ai lati: il conto le toglie
  {
    const p = pagina();
    // Scala 1 (la altezza è il lato stretto) e due bande da 430px ai lati:
    // l'origine del panno finisce a 460px dal bordo del riquadro.
    p.riquadro(p.$("[data-cloth-full]"), { left: 0, top: 0, width: 1720, height: 460 });
    p.tocca(p.$("[data-cloth-full]"), 460 + 300, 230);
    assert.strictEqual(p.$("[data-cloth-marker]").getAttribute("cx"), "300");
  }

  // 3–4. trascinare sposta il punto, e «Conferma» manda l'ultimo
  {
    const p = pagina({ risposte: [ok()] });
    p.tocca(p.$("[data-cloth-full]"), 330, 230);
    const zoom = p.$("[data-cloth-zoomsvg]");
    // viewBox 450 50 300 300 su un riquadro 300x300: una unità = un pixel.
    zoom.dispatchEvent(new p.w.MouseEvent("pointermove", { clientX: 200, clientY: 150, bubbles: true }));
    assert.strictEqual(p.$("[data-cloth-marker]").getAttribute("cx"), "650");
    assert.strictEqual(p.$("[data-cross-x]").getAttribute("x1"), "650");
    p.$("[data-cloth-confirm]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0], {
      url: "/shot",
      body: { made: true, x: 650, y: 200 },
    });
    // 7. la risposta ridisegna i due pezzi
    assert.strictEqual(p.$("[data-run-progress]").innerHTML, "<b>dopo</b>");
    assert.strictEqual(p.$("[data-run-dock]").innerHTML, "<i>comandi</i>");
  }

  // il punto non esce dal panno
  {
    const p = pagina();
    p.tocca(p.$("[data-cloth-full]"), 330, 230);
    p.$("[data-cloth-zoomsvg]").dispatchEvent(
      new p.w.MouseEvent("pointermove", { clientX: 5000, clientY: -5000, bubbles: true })
    );
    assert.strictEqual(p.$("[data-cloth-marker]").getAttribute("cx"), "800");
    assert.strictEqual(p.$("[data-cloth-marker]").getAttribute("cy"), "0");
  }

  // 5. «Indietro» richiude e non manda niente
  {
    const p = pagina();
    p.tocca(p.$("[data-cloth-full]"), 330, 230);
    p.$("[data-cloth-cancel]").click();
    assert.strictEqual(p.$("[data-cloth-zoom]").hidden, true);
    assert.strictEqual(p.chiamate.length, 0);
  }

  // 6. «Non è entrata»: un colpo senza posizione
  {
    const p = pagina({ risposte: [ok()] });
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0], { url: "/shot", body: { made: false } });
  }

  // 8. annulla, chiudi, ricomincia
  {
    // Risposte senza `dock_html`: qui interessa che ogni comando chiami la sua
    // route, e ridisegnare i comandi toglierebbe di mezzo i pulsanti seguenti.
    const soloProgresso = { success: true, progress_html: "<b>dopo</b>" };
    const p = pagina({ risposte: [soloProgresso, soloProgresso, { success: true, redirect_url: "/fine" }] });
    p.$("[data-shot-undo]").click();
    await p.attesa();
    p.$("[data-shot-restart]").click();
    await p.attesa();
    p.$("[data-shot-close]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate.map((c) => c.url), ["/shot/undo", "/shot/restart", "/shot/close"]);
  }

  // l'errore si mostra e la pagina resta com'era
  {
    const p = pagina({ risposte: [{ success: false, error: "troppo tardi" }, new Error("giù")] });
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.strictEqual(p.w.__errore, "troppo tardi");
    assert.ok(p.$("[data-run-progress]").innerHTML.includes("c7-cloth"));
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.strictEqual(p.w.__errore, "rete");
  }

  // 9. con estrazione (#452): si estrae, e l'esito manda quale voce, non quanto vale
  {
    const p = pagina({ risposte: [ok(), ok()] });
    const dock = p.doc.querySelector("[data-run-dock]");
    dock.insertAdjacentHTML("beforeend", "<button data-draw-next></button>");
    p.$("[data-draw-next]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0], { url: "/draw", body: {} });

    // Gli esiti stanno nel pezzo «come sta andando», che il server ridisegna.
    p.doc
      .querySelector("[data-run-progress]")
      .insertAdjacentHTML("beforeend", '<button data-draw-outcome="2"></button>');
    p.$('[data-draw-outcome="2"]').click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[1], {
      url: "/outcome",
      body: { outcome_index: "2" },
    });
  }

  // 10. a sessione scaduta il messaggio dice di rientrare (2026-11-10)
  {
    const p = pagina({ risposte: [LOGIN, ok()] });
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.strictEqual(p.w.__errore, "sessione scaduta");
    assert.ok(p.$("[data-run-progress]").innerHTML.includes("c7-cloth"));
    // e dopo si può riprovare
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.strictEqual(p.chiamate.length, 2);
  }

  // 11. la variante viaggia col colpo; a prova aperta la scelta è ferma
  {
    const aperta = { ...ok(), run_open: true, variant_id: 7 };
    const chiusa = { ...ok(), dock_html: undefined, run_open: false, variant_id: null };
    const p = pagina({ varianti: VARIANTI, risposte: [{ ...aperta, dock_html: undefined }, chiusa] });
    p.scegli(7);
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0].body, { made: false, variant_id: "7" });
    assert.strictEqual(p.$("[data-variant-picker]").disabled, true);
    assert.strictEqual(p.$("[data-variant-hint]").hidden, false);
    // annullato l'unico colpo si torna a scegliere, e la scelta è rimasta
    p.$("[data-shot-undo]").click();
    await p.attesa();
    assert.strictEqual(p.$("[data-variant-picker]").disabled, false);
    assert.strictEqual(p.w.c7Variante.id(), "7");
  }

  // una prova aperta altrove, dall'altra parte: la pagina si mette in pari
  {
    const p = pagina({
      varianti: VARIANTI,
      risposte: [{ ...ok(), progress_html: "<div data-cloth></div>", run_open: true, variant_id: 8 }],
    });
    p.$("[data-shot-miss]").click();
    await p.attesa();
    assert.strictEqual(p.w.c7Variante.id(), "8");
    assert.strictEqual(p.$("[data-cloth]").dataset.mirror, "x", "il panno nuovo va girato");
  }

  // 12. ribaltata: si gira la vista, e il punto torna nelle coordinate del disegno
  {
    const p = pagina({ varianti: VARIANTI, risposte: [ok()] });
    p.scegli(8);
    assert.ok(p.$("[data-disegno]").classList.contains("is-mirrored"));
    assert.strictEqual(p.$("[data-cloth]").dataset.mirror, "x");
    // (330, 230) sullo schermo è (300, 200) sul panno visto, (500, 200) nel disegno.
    p.tocca(p.$("[data-cloth-full]"), 330, 230);
    assert.strictEqual(p.$("[data-cloth-marker]").getAttribute("cx"), "500");
    // anche l'ingrandimento si legge allo specchio: 450 + (300 - 100) = 650
    p.tocca(p.$("[data-cloth-zoomsvg]"), 100, 150);
    p.$("[data-cloth-confirm]").click();
    await p.attesa();
    assert.deepStrictEqual(p.chiamate[0].body, { made: true, x: 650, y: 200, variant_id: "8" });
  }

  // disegno in verticale: destra e sinistra sono i capi della larghezza
  {
    const p = pagina({ varianti: VARIANTI, asse: "y" });
    p.scegli(8);
    p.tocca(p.$("[data-cloth-full]"), 330, 130);
    const m = p.$("[data-cloth-marker]");
    assert.deepStrictEqual([m.getAttribute("cx"), m.getAttribute("cy")], ["300", "300"]);
    // cambiando parte il punto indicato non vale più
    p.scegli(7);
    assert.strictEqual(p.$("[data-cloth-zoom]").hidden, true);
    assert.strictEqual(p.$("[data-cloth]").dataset.mirror, undefined);
  }

  // 11. la vista cambia, e con lei la scala: un pixel diventa due unità
  {
    const p = pagina();
    const comando = p.$("[data-cloth-vista]");
    comando.click();
    assert.strictEqual(comando.textContent, "Da vicino");
    assert.strictEqual(p.$("[data-cloth]").classList.contains("is-meta"), false);
    p.tocca(p.$("[data-cloth-full]"), 330, 130);
    assert.strictEqual(p.$("[data-cloth-marker]").getAttribute("cx"), "630");
    comando.click();
    assert.strictEqual(comando.textContent, "Tutto il tavolo");
    assert.strictEqual(p.$("[data-cloth-full]").dataset.vb, VB);
  }

  console.log("test_exercise_shots: ok");
})().catch((e) => { console.error(e); process.exit(1); });
