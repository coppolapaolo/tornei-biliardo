/**
 * Il punteggio del tabellone orizzontale, riscritto senza ricaricare la pagina.
 *
 * Una ricarica rilascerebbe il blocco dello schermo, e il telefono appoggiato
 * alla sponda si spegnerebbe fra un triangolo e l'altro (vedi il commento in
 * `components/_match_scoreboard.html`). Quindi a ogni triangolo si riscrivono
 * qui le tre cose che cambiano: le cifre, i trattini e la pastiglia SPACCA.
 *
 * `stato` è ciò che dice il server, nella risposta a un tocco o nell'evento
 * del polling:
 *
 * - `player1_score`, `player2_score`;
 * - `next_break_player_id`: chi apre il prossimo triangolo. Qui non si
 *   ricalcola: la regola di apertura sta nel modello e sarebbe una copia in
 *   più. Se manca, o se nessuno sa chi apre, la pastiglia tace: meglio muta
 *   che bugiarda;
 * - `rack_id` e `winner_id`, solo nella risposta a chi ha segnato: danno
 *   un'identità al trattino che si accende adesso, e quindi lo rendono
 *   premibile per marcare il runout. Senza, il trattino resta acceso e muto
 *   fino alla prima ricarica: accettabile, perché il runout lo marca chi ha
 *   segnato il triangolo.
 */
(function (root) {
  'use strict';

  function scriviCifra(meta, mio, altrui) {
    var cifra = meta.querySelector('.c7-board__num');
    if (cifra) {
      // La cifra che cambia salta (score_pop.js): solo se è cambiata davvero,
      // il giro di polling che riallinea un punteggio uguale non muove niente.
      if (root.c7ScorePop) {
        root.c7ScorePop.segna(cifra, mio);
      } else {
        cifra.textContent = mio;
      }
      cifra.classList.toggle('c7-board__num--behind', mio < altrui);
    }
    var nome = meta.querySelector('.c7-board__name');
    if (nome) {
      nome.classList.toggle('c7-board__name--behind', mio < altrui);
    }
  }

  function scriviTrattini(meta, mio, altrui, rackId) {
    meta.querySelectorAll('.c7-board__pip').forEach(function (pip, i) {
      var acceso = i < mio;
      pip.classList.toggle('is-on', acceso);
      pip.classList.toggle('is-off', !acceso);
      pip.classList.toggle('is-on--muted', acceso && mio < altrui);
      if (!acceso) {
        pip.textContent = '';
        pip.classList.remove('is-runout');
        pip.removeAttribute('data-rack-id');
      }
      if (rackId && i === mio - 1) {
        pip.setAttribute('data-rack-id', rackId);
      }
    });
  }

  function scrivi(board, stato) {
    var meta = board.querySelectorAll('.c7-board__half');
    if (meta.length < 2) { return false; }
    var punti = [stato.player1_score, stato.player2_score];
    meta.forEach(function (mezzo, i) {
      var giocatore = Number(mezzo.getAttribute('data-player-id'));
      var mio = punti[i];
      var altrui = punti[1 - i];
      scriviCifra(mezzo, mio, altrui);
      scriviTrattini(
        mezzo, mio, altrui, giocatore === stato.winner_id ? stato.rack_id : null);
      var spacca = mezzo.querySelector('.c7-board__break');
      if (spacca) {
        spacca.hidden = giocatore !== stato.next_break_player_id;
      }
    });
    return true;
  }

  root.c7BoardPunteggio = { scrivi: scrivi };
})(window);
