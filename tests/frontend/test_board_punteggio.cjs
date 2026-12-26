/**
 * Headless automation per static/js/board_punteggio.js — il tabellone
 * orizzontale che si aggiorna senza ricaricare la pagina.
 *
 * Tre difetti delle sfide, tutti trovati il 26/12/2026 e tutti figli di un
 * tabellone che riscriveva le cifre e lasciava indietro il resto:
 *
 * - SPACCA spariva al primo triangolo (issue #300);
 * - «Annulla» toglieva l'ultimo triangolo di chi aveva vinto **prima** della
 *   ricarica, non l'ultimo segnato: con B appena segnato spariva quello di A;
 * - il trattino acceso restava `disabled`, quindi il runout non si marcava.
 *
 * Run:  cd tests/frontend && npm install && npm test
 */
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { JSDOM } = require("jsdom");

const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "static", "js", "board_punteggio.js"),
  "utf8"
);
const A = 7;
const B = 9;

// `spenti`: i trattini fino al traguardo; zero dove un traguardo non c'è.
function tabellone(spenti) {
  const meta = [A, B].map(function (id) {
    return '<div class="c7-board__half" data-player-id="' + id + '">' +
      '<span class="c7-board__break" hidden>spacca</span>' +
      '<span class="c7-board__name"></span><span class="c7-board__num">0</span>' +
      '<span class="c7-board__pips" data-etichetta="Chiuso in un turno">' +
      '<button class="c7-board__pip is-off" disabled aria-hidden="true"></button>'.repeat(spenti) +
      "</span></div>";
  }).join("");
  const w = new JSDOM('<!doctype html><body><div id="b">' + meta +
    '<button data-board-undo data-player-id="" disabled></button></div></body>',
    { runScripts: "outside-only" }).window;
  w.eval(SRC);
  const board = w.document.getElementById("b");
  const tutti = function (sel) { return Array.from(board.querySelectorAll(sel)); };
  const triangoli = { [A]: 0, [B]: 0 };
  let numero = 40;
  return {
    scrivi: function (stato) { return w.c7BoardPunteggio.scrivi(board, stato); },
    // Un triangolo a `chi`, come lo racconta il server. `vantaggio`: l'handicap di A.
    segna: function (chi, altro) {
      const extra = Object.assign({ vantaggio: 0 }, altro);
      triangoli[chi] += 1;
      numero += 1;
      const stato = {
        winner_id: chi, rack_id: numero, next_break_player_id: extra.apre,
        player1_score: triangoli[A] + extra.vantaggio, player2_score: triangoli[B],
        player1_racks: triangoli[A], player2_racks: triangoli[B],
      };
      w.c7BoardPunteggio.scrivi(board, stato);
      return stato;
    },
    spacca: function () {
      return tutti(".c7-board__half")
        .filter(function (m) { return !m.querySelector(".c7-board__break").hidden; })
        .map(function (m) { return Number(m.dataset.playerId); });
    },
    cifre: function () { return tutti(".c7-board__num").map(function (n) { return n.textContent; }); },
    accesi: function () {
      return tutti(".c7-board__half").map(function (m) {
        return m.querySelectorAll(".c7-board__pip.is-on").length;
      });
    },
    premibili: function () {
      return tutti(".c7-board__pip[data-rack-id]:not([disabled]):not([aria-hidden])")
        .map(function (p) { return Number(p.dataset.rackId); });
    },
    annulla: board.querySelector("[data-board-undo]"),
  };
}

// La pastiglia segue il server; se il dato manca, o nessuno lo sa, tace.
(function () {
  const t = tabellone(3);
  t.segna(A, { apre: A });
  assert.deepStrictEqual(t.spacca(), [A]);
  t.segna(B, { apre: B });
  assert.deepStrictEqual(t.spacca(), [B]);
  t.segna(B, { apre: null });
  assert.deepStrictEqual(t.spacca(), []);
  t.segna(A, { apre: A });
  t.segna(A);
  assert.deepStrictEqual(t.spacca(), []);
})();

// «Annulla» toglie sempre l'ultimo triangolo segnato, e si accende col primo.
(function () {
  const t = tabellone(3);
  assert.strictEqual(t.annulla.disabled, true);
  t.segna(A);
  assert.strictEqual(t.annulla.disabled, false);
  assert.strictEqual(t.annulla.dataset.playerId, String(A));
  t.segna(B);
  assert.strictEqual(t.annulla.dataset.playerId, String(B));
})();

// Il trattino appena acceso si può premere, e sa quale triangolo è.
(function () {
  const t = tabellone(3);
  t.segna(A);
  t.segna(B);
  assert.deepStrictEqual(t.accesi(), [1, 1]);
  assert.deepStrictEqual(t.premibili(), [41, 42]);
})();

// Senza un traguardo («esattamente N», formato libero) i trattini si aggiungono.
(function () {
  const t = tabellone(0);
  t.segna(A);
  t.segna(A);
  assert.deepStrictEqual(t.accesi(), [2, 0]);
  assert.deepStrictEqual(t.premibili(), [41, 42]);
})();

// Con l'handicap in triangoli (ADR-095) il punteggio comprende il vantaggio, i
// trattini no.
(function () {
  const t = tabellone(0);
  t.segna(A, { vantaggio: 2 });
  assert.deepStrictEqual(t.cifre(), ["3", "0"]);
  assert.deepStrictEqual(t.accesi(), [1, 0]);
})();

// Un evento partito prima dell'ultimo tocco non riporta indietro il punteggio.
(function () {
  const t = tabellone(3);
  const vecchio = t.segna(A);
  t.segna(B);
  assert.strictEqual(t.scrivi(vecchio), false);
  assert.deepStrictEqual(t.cifre(), ["1", "1"]);
  assert.strictEqual(t.annulla.dataset.playerId, String(B));
})();

// Lo stesso triangolo sta sul tabellone e nell'elenco verticale (issue #241):
// marcato da una parte, è marcato dappertutto. La sigla la dice il server.
(function () {
  const w = new JSDOM('<!doctype html><body>' +
    '<button class="c7-board__pip" data-rack-id="4"></button>' +
    '<span data-runout-di="4" data-et-b="break and run" data-et-r="runout" hidden></span>' +
    '<button class="c7-racklist__run" data-rack-id="4"></button>' +
    '<button class="c7-racklist__run" data-rack-id="5"></button></body>',
    { runScripts: "outside-only" }).window;
  w.eval(SRC);
  const comandi = function () {
    return Array.from(w.document.querySelectorAll("button")).map(function (b) {
      return b.textContent + (b.classList.contains("is-runout") ? "!" : "");
    });
  };
  const parola = w.document.querySelector("[data-runout-di]");

  w.c7BoardPunteggio.scriviRunout(4, true, "B");
  assert.deepStrictEqual(comandi(), ["B!", "B!", ""]);
  assert.strictEqual(parola.hidden, false);
  assert.strictEqual(parola.textContent, "break and run");

  w.c7BoardPunteggio.scriviRunout(4, true, "R");
  assert.strictEqual(parola.textContent, "runout");

  w.c7BoardPunteggio.scriviRunout(4, false, "");
  assert.deepStrictEqual(comandi(), ["", "", ""]);
  assert.strictEqual(parola.hidden, true);
})();

console.log("test_board_punteggio: ok");
