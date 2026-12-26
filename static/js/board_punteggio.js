/**
 * Il punteggio del tabellone orizzontale, riscritto senza ricaricare la pagina.
 *
 * Una ricarica rilascerebbe il blocco dello schermo, e il telefono appoggiato
 * alla sponda si spegnerebbe fra un triangolo e l'altro (vedi il commento in
 * `components/_match_scoreboard.html`). Quindi a ogni triangolo segnato si
 * riscrive qui tutto ciò che cambia: le cifre, i trattini, la pastiglia SPACCA
 * e il triangolo che «Annulla» toglierebbe.
 *
 * `stato` lo prepara il server (`utils.status_ui.aggiornamento_tabellone`), ed
 * è lo stesso per chi segna, nella risposta, e per l'avversario, nell'evento.
 * Qui non si ricalcola niente: chi apre il prossimo triangolo lo sa il modello.
 * Se `next_break_player_id` manca la pastiglia tace: meglio muta che bugiarda.
 *
 * Vale solo per un triangolo **aggiunto**. Quando se ne toglie uno la pagina si
 * ricarica, quindi i triangoli sul tabellone possono solo crescere: uno stato
 * con meno triangoli è un evento arrivato in ritardo, e si scarta.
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

  function trattinoNuovo(fila) {
    var pip = root.document.createElement('button');
    pip.type = 'button';
    pip.className = 'c7-board__pip';
    fila.appendChild(pip);
    return pip;
  }

  // Accende i trattini fino a `triangoli`. L'ultimo triangolo vinto riceve il
  // suo numero, che lo rende premibile per marcare il runout (ADR-056).
  function scriviTrattini(meta, triangoli, indietro, rackId) {
    var fila = meta.querySelector('.c7-board__pips');
    if (!fila) { return; }
    var trattini = Array.from(fila.querySelectorAll('.c7-board__pip'));
    while (trattini.length < triangoli) {
      trattini.push(trattinoNuovo(fila));
    }
    trattini.slice(0, triangoli).forEach(function (pip) {
      pip.classList.add('is-on');
      pip.classList.remove('is-off');
      pip.classList.toggle('is-on--muted', indietro);
    });
    if (rackId && triangoli > 0) {
      var ultimo = trattini[triangoli - 1];
      ultimo.setAttribute('data-rack-id', rackId);
      ultimo.disabled = false;
      ultimo.removeAttribute('aria-hidden');
      ultimo.setAttribute('aria-label', fila.getAttribute('data-etichetta') || '');
      if (!ultimo.hasAttribute('aria-pressed')) {
        ultimo.setAttribute('aria-pressed', 'false');
      }
    }
  }

  function scrivi(board, stato) {
    var meta = board.querySelectorAll('.c7-board__half');
    if (meta.length < 2) { return false; }
    var punti = [stato.player1_score, stato.player2_score];
    var triangoli = [stato.player1_racks, stato.player2_racks];
    var giaSegnati = board.querySelectorAll('.c7-board__pip.is-on').length;
    if (triangoli[0] + triangoli[1] < giaSegnati) { return false; }

    meta.forEach(function (mezzo, i) {
      var giocatore = Number(mezzo.getAttribute('data-player-id'));
      scriviCifra(mezzo, punti[i], punti[1 - i]);
      scriviTrattini(mezzo, triangoli[i], punti[i] < punti[1 - i],
        giocatore === stato.winner_id ? stato.rack_id : null);
      var spacca = mezzo.querySelector('.c7-board__break');
      if (spacca) {
        spacca.hidden = giocatore !== stato.next_break_player_id;
      }
    });

    var annulla = board.querySelector('[data-board-undo]');
    if (annulla) {
      annulla.setAttribute('data-player-id', stato.winner_id);
      annulla.disabled = false;
    }
    return true;
  }

  // Marca o smarca un triangolo ovunque compaia: il trattino del tabellone, il
  // cerchio dell'elenco verticale e la parola sotto il nome. Senza `lettera` —
  // il server non ha ancora risposto — si mostra R, che la risposta corregge.
  function scriviRunout(rackId, marcato, lettera) {
    var sigla = marcato ? (lettera || 'R') : '';
    var doc = root.document;
    doc.querySelectorAll('button[data-rack-id="' + rackId + '"]').forEach(function (comando) {
      comando.classList.toggle('is-runout', !!marcato);
      comando.setAttribute('aria-pressed', marcato ? 'true' : 'false');
      comando.textContent = sigla;
    });
    doc.querySelectorAll('[data-runout-di="' + rackId + '"]').forEach(function (parola) {
      parola.hidden = !marcato;
      parola.textContent = parola.getAttribute(sigla === 'B' ? 'data-et-b' : 'data-et-r');
    });
  }

  root.c7BoardPunteggio = { scrivi: scrivi, scriviRunout: scriviRunout };
})(window);
