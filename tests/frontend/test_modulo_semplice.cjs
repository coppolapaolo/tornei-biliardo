/**
 * Headless automation per il modulo semplice della gara singola (ADR-090).
 *
 * Carica il vero static/js/modulo_semplice.js dentro jsdom, su un modulo con
 * la stessa forma di templates/admin/gara_create_standalone.html, e presidia
 * due rilievi della revisione della PR #787:
 *
 * 1. passando dal completo al semplice, i valori di partenza del semplice
 *    (girone, al 5, minimo e massimo del formato) non devono riscrivere una
 *    scelta fatta nel completo: una strategia casuale resta casuale;
 * 2. due cambi ravvicinati del selettore salvano la scelta in ordine: il
 *    secondo POST parte solo quando il primo ha risposto, cosi' sul DB resta
 *    l'ultima scelta.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SORGENTE = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "modulo_semplice.js"),
  "utf8"
);

function pagina(modulo) {
  const semplice = modulo === "semplice";
  return `<!doctype html><body>
    <header class="c7-head"><span class="c7-title">${semplice ? "Nuova gara" : "Crea Gara Singola"}</span></header>
    <div data-modulo-gara data-modulo="${modulo}" data-url-ricorda="/admin/gara/modulo"
         data-titolo-semplice="Nuova gara" data-titolo-completa="Crea Gara Singola">
      <button type="button" data-modulo-scelta="semplice">Semplice</button>
      <button type="button" data-modulo-scelta="completa">Completa</button>
    </div>
    <form id="gara-form">
      <input type="hidden" name="modulo" value="${modulo}" data-modulo-campo>
      <div data-solo-semplice ${semplice ? "" : "hidden"}
           data-distanza-di-partenza="5" data-disciplina-di-partenza="9_ball"
           data-formato-di-partenza="round_robin"
           data-testo-al="si vince a {n} triangoli" data-testo-esatti="si giocano {n} triangoli">
        <input type="date" id="s-date" data-specchio="date">
        <input type="time" id="s-time" data-specchio="time" value="20:00">
        <input type="text" id="s-location" data-specchio="location">
        <button type="button" data-disciplina="9_ball">Palla 9</button>
        <button type="button" data-disciplina="8_ball">Palla 8</button>
        <button type="button" data-formato="round_robin" data-min="3" data-max="8">Girone</button>
        <button type="button" data-formato="direct_elimination" data-min="4" data-max="32">Eliminazione</button>
        <button type="button" data-distanza-passo="-1">-</button>
        <div data-distanza-valore></div><div data-distanza-testo></div>
        <button type="button" data-distanza-passo="1">+</button>
        <button type="button" data-provala>Provala prima</button>
      </div>
      <div data-solo-completa ${semplice ? "hidden" : ""}>
        <input id="name" name="name" required>
        <input type="checkbox" id="is_prova" name="is_prova">
        <select id="discipline" name="discipline">
          <option value="">Seleziona disciplina...</option>
          <option value="8_ball">Palla 8</option>
          <option value="9_ball">Palla 9</option>
        </select>
        <input type="date" id="date" name="date">
        <input type="time" id="time" name="time" value="20:00">
        <input id="location" name="location">
        <select id="matchmaking_strategy" name="matchmaking_strategy">
          <option value="round_robin">Girone</option>
          <option value="direct_elimination">Eliminazione</option>
          <option value="amalfi" selected>Amalfi</option>
          <option value="random">Casuale</option>
        </select>
        <input type="number" id="min_participants" name="min_participants" value="6">
        <input type="number" id="max_participants" name="max_participants">
        <input type="number" id="distance" name="distance" min="1" max="15" value="4">
        <input type="checkbox" id="exact_number" name="exact_number">
      </div>
    </form>
  </body>`;
}

/* Un fetch che risponde solo quando il test lo decide: le risposte arrivano
 * nell'ordine che il test sceglie, come su una rete lenta. */
function avvia(modulo) {
  const dom = new JSDOM(pagina(modulo), { runScripts: "outside-only" });
  const w = dom.window;
  const richieste = [];
  w.fetch = (url, opzioni) =>
    new Promise((risolvi) => {
      richieste.push({ corpo: JSON.parse(opzioni.body), risolvi });
    });
  w.scrollTo = () => {};
  w.eval(SORGENTE);
  w.document.dispatchEvent(new w.Event("DOMContentLoaded"));
  return new Promise((ok) => setTimeout(() => ok({ w, d: w.document, richieste }), 10));
}

const attendi = () => new Promise((ok) => setTimeout(ok, 10));
let controlli = 0;
function check(cond, msg) {
  assert.ok(cond, msg);
  controlli += 1;
}

(async () => {
  // --- Aperta in semplice: i valori di partenza ci sono ----------------
  {
    const { d } = await avvia("semplice");
    check(d.getElementById("matchmaking_strategy").value === "round_robin", "aperta in semplice: girone");
    check(d.getElementById("distance").value === "5", "aperta in semplice: al 5");
    check(d.getElementById("max_participants").value === "8", "aperta in semplice: fino a 8");
    check(d.getElementById("discipline").value === "9_ball", "aperta in semplice: Palla 9");
    check(d.getElementById("name").required === false, "nel semplice il nome non e' obbligatorio");
  }

  // --- Completa -> Semplice: una scelta fatta nel completo resta --------
  {
    const { w, d } = await avvia("completa");
    const strategia = d.getElementById("matchmaking_strategy");
    strategia.value = "random";
    strategia.dispatchEvent(new w.Event("change", { bubbles: true }));
    d.getElementById("distance").value = "7";
    d.getElementById("min_participants").value = "10";
    d.querySelector('[data-modulo-scelta="semplice"]').click();
    check(strategia.value === "random", "la strategia casuale del completo non diventa girone");
    check(d.getElementById("distance").value === "7", "la distanza del completo resta");
    check(d.getElementById("min_participants").value === "10", "il minimo del completo resta");
    check(d.getElementById("max_participants").value === "", "il massimo non si inventa");
    check(!d.querySelector("[data-formato].is-selected"), "nessun formato acceso per una strategia che il semplice non ha");
  }

  // --- Completa intatto -> Semplice: si parte dai valori del semplice ---
  {
    const { d } = await avvia("completa");
    d.querySelector('[data-modulo-scelta="semplice"]').click();
    check(d.getElementById("matchmaking_strategy").value === "round_robin", "completo intatto: girone");
    check(d.getElementById("distance").value === "5", "completo intatto: al 5");
    check(d.querySelector(".c7-title").textContent === "Nuova gara", "nel semplice la testata dice Nuova gara");
    check(d.title === "Nuova gara", "nel semplice la linguetta dice Nuova gara");
    d.querySelector('[data-modulo-scelta="completa"]').click();
    check(d.querySelector(".c7-title").textContent === "Crea Gara Singola", "nel completo torna il titolo di sempre");
  }

  // --- Due cambi ravvicinati: i POST partono in fila --------------------
  {
    const { d, richieste } = await avvia("completa");
    d.querySelector('[data-modulo-scelta="semplice"]').click();
    d.querySelector('[data-modulo-scelta="completa"]').click();
    await attendi();
    check(richieste.length === 1, "il secondo POST aspetta la risposta del primo");
    check(richieste[0].corpo.modulo === "semplice", "il primo POST e' la prima scelta");
    richieste[0].risolvi({ ok: true });
    await attendi();
    check(richieste.length === 2, "risposto il primo, parte il secondo");
    check(richieste[1].corpo.modulo === "completa", "l'ultima scelta si scrive per ultima");
  }

  console.log(`test_modulo_semplice: ${controlli} controlli superati`);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
