/**
 * Headless automation per static/js/esercizio-nuovo.js ed esercizio-prova.js —
 * un esercizio nuovo in tre passi.
 *
 * 1. col tavolo vuoto non si va avanti, e senza istruzioni non si arriva in fondo;
 * 2. il massimo segue le bilie del disegno finché chi scrive non ne mette uno suo;
 * 3. colpo per colpo senza bersaglio non si pubblica;
 * 4. la bozza si riprende da dove si era, e una bozza cancellata si ripristina;
 * 5. pubblicare invia una volta sola, anche con l'immagine già pronta, e poi la
 *    bozza sparisce;
 * 6. «Provalo» conta i punti come models/challenge/target.py: sulla riga vale
 *    l'anello esterno, sul bordo della zona non vale niente.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const js = (nome) => fs.readFileSync(path.join(__dirname, "..", "..", "static", "js", nome), "utf8");
const SRC = ["esercizio-prova.js", "esercizio-nuovo.js", "challenge-form.js"].map(js).join("\n");
const CHIAVE = "esercizio-nuovo:7";

const HTML = `
<span data-stato-bozza>Parti dal tavolo</span>
<div data-nuovo data-passo="disegna" data-utente="7">
  <nav class="c7-passi"><button data-vai="disegna"></button><button data-vai="racconta"></button><button data-vai="conta"></button></nav>
  <div data-ripresa hidden><span data-ripresa-testo></span><button data-ricomincia></button>
    <button data-ripristina hidden></button><button data-ripresa-chiudi></button></div>
  <div data-tavolo></div>
  <div data-foto hidden><img data-foto-img><button data-torna-disegno></button></div>
  <form id="challengeForm" data-challenge-form action="/challenges/create">
    <input type="hidden" name="on_evidence" value=""><input type="hidden" name="then" value="">
    <input type="file" id="image" name="image"><img data-anteprima>
    <input name="title"><textarea name="description"></textarea>
    <input type="radio" name="scoring_type" value="score" checked>
    <input type="radio" name="scoring_type" value="shots">
    <span data-dal-disegno hidden></span>
    <div data-manca-bersaglio hidden><button type="button" data-metti-bersaglio></button></div>
    <textarea name="draw_sources"></textarea><textarea name="draw_outcomes"></textarea>
    <input name="shots_count" value="10">
    <div id="maxScoreRow"><input id="max_score" name="max_score"></div>
    <button type="button" data-provalo></button><button type="submit" id="pubblica"></button>
  </form>
</div>`;

const tick = () => new Promise((r) => setTimeout(r, 5));

async function pagina(bozza) {
  const dom = new JSDOM(HTML, { runScripts: "outside-only", url: "http://x/challenges/create" });
  const w = dom.window;
  const doc = w.document;
  if (bozza) w.localStorage.setItem(CHIAVE, JSON.stringify(bozza));
  const tavolo = {
    bilie: 0, conBersaglio: false,
    isEmpty() { return !this.bilie && !this.conBersaglio; },
    numerate() { return this.bilie; },
    bersaglio() { return this.conBersaglio ? { type: "target" } : null; },
    scene() { return { bilie: this.bilie, conBersaglio: this.conBersaglio }; },
    load(s) { this.bilie = s.bilie; this.conBersaglio = s.conBersaglio; return true; },
    nuovo() { this.bilie = 0; this.conBersaglio = false; },
    strumento(nome) { this.scelto = nome; },
    png(_scala, fatto) { fatto(new w.Blob(["x"])); },
  };
  const errori = [];
  const inviati = [];
  w.DrillBuilder = tavolo;
  w.nuovoEsercizio = { tavoloVuoto: "vuoto", senzaIstruzioni: "istruzioni", senzaBersaglio: "bersaglio" };
  w.showError = (t) => errori.push(t);
  w.matchMedia = () => ({ matches: true });
  w.scrollTo = () => {};
  w.fetch = (url) => {
    inviati.push(url);
    return Promise.resolve({ status: 200, json: () => Promise.resolve({ success: true, redirect_url: "http://x/challenges/create#ok" }) });
  };
  w.eval(SRC);
  await tick();
  const vai = (passo) => doc.querySelector(`.c7-passi [data-vai="${passo}"]`).click();
  const passo = () => doc.querySelector("[data-nuovo]").dataset.passo;
  const disegna = (bilie, conBersaglio) => {
    Object.assign(tavolo, { bilie, conBersaglio: !!conBersaglio });
    doc.dispatchEvent(new w.Event("disegno:cambiato"));
  };
  return { w, doc, tavolo, errori, inviati, vai, passo, disegna };
}

(async () => {
  // 1. i passi
  {
    const { doc, errori, vai, passo, disegna } = await pagina();
    vai("racconta");
    assert.strictEqual(passo(), "disegna");
    disegna(3);
    vai("conta");
    assert.strictEqual(passo(), "racconta", "senza istruzioni ci si ferma dove mancano");
    doc.querySelector('[name="description"]').value = "Imbuca";
    vai("conta");
    assert.strictEqual(passo(), "conta");
    assert.deepStrictEqual(errori, ["vuoto", "istruzioni"]);
  }

  // 2. il massimo
  {
    const { w, doc, disegna } = await pagina();
    const massimo = doc.getElementById("max_score");
    disegna(4);
    assert.strictEqual(massimo.value, "4");
    massimo.value = "12";
    massimo.dispatchEvent(new w.Event("input", { bubbles: true }));
    disegna(5);
    assert.strictEqual(massimo.value, "12");
  }

  // 3. il bersaglio che manca
  {
    const { doc, tavolo, errori, inviati, passo, vai, disegna } = await pagina();
    disegna(1);
    doc.querySelector('[name="description"]').value = "Ferma la bianca";
    vai("conta");
    doc.querySelector('[value="shots"]').click();
    await tick();
    assert.strictEqual(doc.querySelector("[data-manca-bersaglio]").hidden, false);
    doc.getElementById("pubblica").click();
    await tick();
    assert.deepStrictEqual([errori, inviati], [["bersaglio"], []]);
    doc.querySelector("[data-metti-bersaglio]").click();
    assert.deepStrictEqual([passo(), tavolo.scelto], ["disegna", "target"]);
  }

  // 4. la bozza
  {
    const bozza = {
      scena: { bilie: 2, conBersaglio: false },
      campi: [["title", "Due bilie"], ["description", "Imbuca"], ["scoring_type", "score"], ["max_score", "2"]],
      passo: "conta", contate: true,
    };
    const { w, doc, tavolo, passo } = await pagina(bozza);
    assert.deepStrictEqual([passo(), tavolo.bilie], ["conta", 2]);
    assert.strictEqual(doc.querySelector('[name="title"]').value, "Due bilie");
    assert.strictEqual(doc.querySelector("[data-ripresa]").hidden, false);

    doc.querySelector("[data-ricomincia]").click();
    assert.deepStrictEqual([passo(), tavolo.bilie], ["disegna", 0]);
    assert.strictEqual(doc.querySelector('[name="title"]').value, "");
    assert.strictEqual(w.localStorage.getItem(CHIAVE), null);

    doc.querySelector("[data-ripristina]").click();
    assert.deepStrictEqual([passo(), tavolo.bilie], ["conta", 2]);
    assert.strictEqual(doc.querySelector('[name="title"]').value, "Due bilie");
  }

  // 5. pubblicare
  {
    const { w, doc, inviati, vai, disegna } = await pagina();
    disegna(2);
    doc.querySelector('[name="description"]').value = "Imbuca";
    vai("conta"); // qui l'immagine si prepara: al momento di pubblicare è pronta
    await tick();
    assert.ok(w.localStorage.getItem(CHIAVE));
    doc.getElementById("pubblica").click();
    await tick(); await tick();
    assert.deepStrictEqual(inviati, ["/challenges/create"]);
    assert.strictEqual(w.localStorage.getItem(CHIAVE), null);
  }

  // 6. «Provalo»
  {
    const { w } = await pagina();
    const { puntiIn, liste, esiti } = w.ProvaEsercizio;
    const cerchi = { type: "target", x: 100, y: 100, step: 20, values: [3, 2, 1] };
    assert.deepStrictEqual([100, 119, 120, 159, 160].map((x) => puntiIn(cerchi, x, 100)), [3, 3, 2, 1, 0]);
    const zona = { type: "zone", x: 100, y: 100, w: 40, h: 20, value: 5 };
    assert.deepStrictEqual([puntiIn(zona, 119, 100), puntiIn(zona, 120, 100)], [5, 0]);
    // Gli array nascono in un altro contesto, e deepStrictEqual lo guarda.
    const come = (v) => JSON.parse(JSON.stringify(v));
    assert.deepStrictEqual(come(liste("sponde: 1 | 2\n\nbilie: 7|8")), [["1", "2"], ["7", "8"]]);
    assert.deepStrictEqual(come(esiti("Mancata = 0\nPresa = 2\nstorta")), [{ nome: "Mancata", punti: 0 }, { nome: "Presa", punti: 2 }]);
  }

  console.log("test_esercizio_nuovo.cjs: ok");
})().catch((e) => { console.error(e); process.exit(1); });
