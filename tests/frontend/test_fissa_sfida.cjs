/**
 * Headless automation per «Fissa una sfida».
 *
 * Carica i veri static/js/a_cosa_giocate.js e fissa_sfida.js in jsdom. Si
 * difende: il campo dell'ora è l'unica verità (giorni e ore lo scrivono),
 * «Chiunque» esclude gli inviti per nome, il pulsante dice cosa parte, una
 * ricerca in ritardo non copre quella nuova, e quello che manca si dice.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const leggi = (nome) =>
  fs.readFileSync(path.join(__dirname, "..", "..", "static", "js", nome), "utf8");

const TESTI = {
  a_uno: "Proponi {quando} a {nome}", a_due: "Proponi {quando} a {nome} e {altro}",
  a_molti: "Proponi {quando} a {n} giocatori", a_tutti: "Proponi {quando} a tutti",
  nessuno: "Proponi {quando}", manca_chi: "manca chi", manca_sala: "manca sala",
  passato: "passato", ce_uno: "{nome} c'è", ce_molti: "qualcuno c'è", vuoto: "nessuno", errore: "errore",
};
const GIOCO = { cambia: "Cambia", chiudi: "Chiudi", senza_sala: "Non indicata", libero: "Senza limite", al: "Al {n}", esattamente: "Esattamente {n}", set: "{sets} set da {n}" };

const tessera = (nome, id) =>
  `<button type="button" class="c7-recap__cell" data-tile="${nome}" aria-expanded="false"><span id="${id}"></span><span class="c7-recap__more">Cambia</span></button>`;

const MARKUP = `<!doctype html><html lang="it"><body>
<form id="fissaSfida" data-url-cerca="/cerca" data-testi='${JSON.stringify(TESTI).replace(/'/g, "&#39;")}'>
  <div data-persone>
    <label><input type="checkbox" name="proposal_type" value="open" data-tutti></label>
    <label><input type="checkbox" name="invited_user_ids" value="1" data-nome="Davide" data-giorni="4"></label>
    <label><input type="checkbox" name="invited_user_ids" value="2" data-nome="Sara" data-giorni=""></label>
  </div>
  <p data-nota-tutti hidden></p><p data-nota-molti hidden></p>
  <input type="search" id="cercaGiocatore"><div data-trovati hidden></div>
  <button type="button" data-giorno="2026-12-30" data-settimana="3">mer<b>30</b></button>
  <button type="button" data-giorno="2026-12-31" data-settimana="4">gio<b>31</b></button>
  <p data-nota-giorni hidden></p>
  <button type="button" data-ora="18:00">18:00</button><button type="button" data-ora="20:30">20:30</button>
  <details data-altra-data><input type="datetime-local" id="scheduled_at" data-adesso="2026-12-30T19:00" value="2026-12-31T18:00"></details>
  <div id="gioco" data-testi='${JSON.stringify(GIOCO)}'>
    ${tessera("discipline", "tileDiscipline")}${tessera("format", "tileFormat")}${tessera("location", "tileLocation")}${tessera("opening", "tileOpening")}
    <div id="panel-discipline" class="d-none"><input type="radio" name="discipline" value="9" data-label="Palla 9" checked></div>
    <div id="panel-format" class="d-none">
      <input type="radio" name="match_format" value="single" checked><input type="radio" name="match_format" value="multi"><input type="radio" name="match_format" value="free">
      <div id="distanceConfig"><input id="f-distance" value="7"></div>
      <div id="singleSetConfig"><input type="radio" name="is_race_to" value="true" checked><input type="radio" name="is_race_to" value="false"></div>
      <div id="multiSetConfig"><input id="f-match_distance" value="3"></div>
    </div>
    <div id="panel-location" class="d-none"><input id="location" value=""></div>
    <div id="panel-opening" class="d-none"><select id="start_rule"><option>Acchito</option></select><select id="break_rule"><option>A turno</option></select></div>
  </div>
  <button type="submit" data-proponi></button>
</form></body></html>`;

const attendi = (ms) => new Promise((r) => setTimeout(r, ms));

function ambiente() {
  const dom = new JSDOM(MARKUP, { runScripts: "outside-only", url: "http://localhost/" });
  const w = dom.window;
  const inVolo = [];
  const errori = [];
  w.fetch = (url) => new w.Promise((risolvi) => inVolo.push({ url, rispondi: (dati) => risolvi({ ok: true, json: () => dati }) }));
  w.showError = (testo) => errori.push(testo);
  w.eval(leggi("a_cosa_giocate.js"));
  w.eval(leggi("fissa_sfida.js"));
  w.document.dispatchEvent(new w.Event("DOMContentLoaded"));
  const $ = (s) => w.document.querySelector(s);
  const pulsante = () => $("[data-proponi]").textContent;
  const scrivi = (testo) => { $("#cercaGiocatore").value = testo; $("#cercaGiocatore").dispatchEvent(new w.Event("input")); };
  const invia = () => { const e = new w.Event("submit", { cancelable: true }); $("#fissaSfida").dispatchEvent(e); return !e.defaultPrevented; };
  return { w, $, inVolo, errori, pulsante, scrivi, invia };
}

(async () => {
  // Il pulsante dice cosa parte; «Chiunque» e gli inviti si escludono.
  let a = ambiente();
  assert.strictEqual(a.pulsante(), "Proponi gio 31");
  a.$('[value="1"]').click();
  assert.strictEqual(a.pulsante(), "Proponi gio 31 a Davide");
  assert.ok(a.$('[data-settimana="4"]').classList.contains("is-disponibile"));
  assert.strictEqual(a.$("[data-nota-giorni]").textContent, "Davide c'è");
  a.$('[value="2"]').click();
  assert.strictEqual(a.pulsante(), "Proponi gio 31 a Davide e Sara");
  assert.strictEqual(a.$("[data-nota-molti]").hidden, false);
  a.$("[data-tutti]").click();
  assert.strictEqual(a.pulsante(), "Proponi gio 31 a tutti");
  assert.strictEqual(a.$('[value="1"]').checked, false);
  assert.strictEqual(a.$("[data-nota-giorni]").hidden, true);
  a.$('[value="2"]').click();
  assert.strictEqual(a.$("[data-tutti]").checked, false);

  // Oggi, a un'ora già passata, si passa alla prima che resta.
  a.$('[data-giorno="2026-12-30"]').click();
  assert.strictEqual(a.$("#scheduled_at").value, "2026-12-30T20:30");
  assert.strictEqual(a.$('[data-ora="18:00"]').disabled, true);
  assert.strictEqual(a.$('[data-ora="20:30"]').getAttribute("aria-pressed"), "true");
  // Un giorno fuori dalla settimana spegne le tacche e si scrive per esteso.
  a.$("#scheduled_at").value = "2027-01-15T16:00";
  a.$("#scheduled_at").dispatchEvent(new a.w.Event("change"));
  assert.strictEqual(a.pulsante(), "Proponi 15 gennaio a Sara");
  assert.strictEqual(a.$('[aria-pressed="true"]'), null);

  // Quello che manca si dice, e si apre dove si mette.
  a = ambiente();
  assert.strictEqual(a.invia(), false);
  a.$('[value="1"]').click();
  assert.strictEqual(a.invia(), false);
  assert.strictEqual(a.$('[data-tile="location"]').getAttribute("aria-expanded"), "true");
  a.$("#location").value = "Sala Centrale";
  a.$("#scheduled_at").value = "2026-12-30T10:00";
  assert.strictEqual(a.invia(), false);
  assert.strictEqual(a.$("[data-altra-data]").open, true);
  a.$("#scheduled_at").value = "2026-12-31T18:00";
  assert.strictEqual(a.invia(), true);
  assert.deepStrictEqual(a.errori, ["manca chi", "manca sala", "passato"]);

  // La ricerca: la risposta vecchia non copre la nuova, e chi si tocca è invitato.
  a = ambiente();
  a.scrivi("an"); await attendi(230);
  a.scrivi("ann"); await attendi(230);
  a.inVolo[1].rispondi([{ id: 9, username: "Anna", giorni: [3] }]); await attendi(5);
  a.inVolo[0].rispondi([{ id: 8, username: "Andrea", giorni: [] }]); await attendi(5);
  assert.strictEqual(a.$("[data-trovati]").textContent, "Anna");
  a.$("[data-trovati] button").click();
  assert.strictEqual(a.pulsante(), "Proponi gio 31 a Anna");
  assert.strictEqual(a.$('[value="9"]').checked, true);
  assert.strictEqual(a.$("[data-trovati]").hidden, true);

  // Le tessere dicono quello che partirebbe.
  a.$('[name="match_format"][value="multi"]').click();
  assert.strictEqual(a.$("#tileFormat").textContent, "3 set da 7");
  a.$('[name="match_format"][value="free"]').click();
  assert.strictEqual(a.$("#tileFormat").textContent, "Senza limite");
  assert.ok(a.$("#distanceConfig").classList.contains("d-none"));

  console.log("fissa_sfida: OK");
})().catch((e) => { console.error(e); process.exit(1); });
