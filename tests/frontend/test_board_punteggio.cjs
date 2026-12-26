/**
 * Headless automation per static/js/board_punteggio.js — il tabellone
 * orizzontale che si aggiorna senza ricaricare la pagina.
 *
 * Fino al 26/12/2026 la pastiglia SPACCA spariva al primo triangolo e non
 * tornava finché il tabellone restava aperto (issue #300): con «spacca chi ha
 * vinto» nessun altro segno sul tabellone dice di chi è il tiro di apertura.
 *
 * 1. la pastiglia sta su chi dice il server, e si sposta ogni volta;
 * 2. se il server non lo dice, o nessuno lo sa, tace su tutte e due le metà;
 * 3. cifre e trattini seguono il punteggio, anche quando scende;
 * 4. il trattino appena acceso è premibile solo se si sa quale triangolo è.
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

function tabellone() {
  const meta = [7, 9].map(function (id) {
    return '<div class="c7-board__half" data-player-id="' + id + '">' +
      '<span class="c7-board__break" hidden>spacca</span>' +
      '<span class="c7-board__name"></span><span class="c7-board__num">0</span>' +
      '<button class="c7-board__pip is-off"></button>'.repeat(3) + "</div>";
  }).join("");
  const w = new JSDOM('<!doctype html><body><div id="b">' + meta + "</div></body>",
    { runScripts: "outside-only" }).window;
  w.eval(SRC);
  const board = w.document.getElementById("b");
  const tutti = function (sel) { return Array.from(board.querySelectorAll(sel)); };
  return {
    scrivi: function (stato) { return w.c7BoardPunteggio.scrivi(board, stato); },
    spacca: function () {
      return tutti(".c7-board__half")
        .filter(function (m) { return !m.querySelector(".c7-board__break").hidden; })
        .map(function (m) { return Number(m.dataset.playerId); });
    },
    cifre: function () { return tutti(".c7-board__num").map(function (n) { return n.textContent; }); },
    accesi: function () { return tutti(".c7-board__pip.is-on").length; },
    premibili: function () {
      return tutti(".c7-board__pip[data-rack-id]").map(function (p) { return p.dataset.rackId; });
    },
  };
}

// 1. La pastiglia segue il server, triangolo dopo triangolo.
(function () {
  const t = tabellone();
  t.scrivi({ player1_score: 1, player2_score: 0, next_break_player_id: 7 });
  assert.deepStrictEqual(t.spacca(), [7]);
  t.scrivi({ player1_score: 1, player2_score: 1, next_break_player_id: 9 });
  assert.deepStrictEqual(t.spacca(), [9]);
  t.scrivi({ player1_score: 2, player2_score: 1, next_break_player_id: 7 });
  assert.deepStrictEqual(t.spacca(), [7]);
})();

// 2. Meglio muta che bugiarda.
(function () {
  const t = tabellone();
  t.scrivi({ player1_score: 1, player2_score: 0, next_break_player_id: 7 });
  t.scrivi({ player1_score: 2, player2_score: 0 });
  assert.deepStrictEqual(t.spacca(), []);
  t.scrivi({ player1_score: 2, player2_score: 1, next_break_player_id: null });
  assert.deepStrictEqual(t.spacca(), []);
})();

// 3. Cifre e trattini, anche all'indietro.
(function () {
  const t = tabellone();
  t.scrivi({ player1_score: 2, player2_score: 1 });
  assert.deepStrictEqual(t.cifre(), ["2", "1"]);
  assert.strictEqual(t.accesi(), 3);
  t.scrivi({ player1_score: 1, player2_score: 1 });
  assert.deepStrictEqual(t.cifre(), ["1", "1"]);
  assert.strictEqual(t.accesi(), 2);
})();

// 4. Il trattino prende il numero del triangolo dalla risposta a chi segna; un
//    evento che non lo porta non lo cancella, un triangolo tolto sì.
(function () {
  const t = tabellone();
  t.scrivi({ player1_score: 0, player2_score: 1, winner_id: 9, rack_id: 42 });
  assert.deepStrictEqual(t.premibili(), ["42"]);
  t.scrivi({ player1_score: 0, player2_score: 1, winner_id: 9 });
  assert.deepStrictEqual(t.premibili(), ["42"]);
  t.scrivi({ player1_score: 0, player2_score: 0 });
  assert.deepStrictEqual(t.premibili(), []);
})();

console.log("test_board_punteggio: ok");
