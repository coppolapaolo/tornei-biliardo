/* Da quanto ci si allena su un esercizio.
 *
 * Parte aprendo la pagina e sopravvive a un ricaricamento, ma non alla sera
 * dopo: passate tre ore senza guardarla, riparte da zero. Resta nel browser:
 * il server non la sa e non la salva.
 */
(function () {
  'use strict';

  var figura = document.querySelector('[data-da-quanto]');
  if (!figura) return;

  var CHIAVE = 'c7-da-quanto:' + figura.dataset.daQuanto;
  var DIMENTICATO = 3 * 60 * 60 * 1000;

  function leggi() {
    try { return JSON.parse(sessionStorage.getItem(CHIAVE)) || {}; } catch (e) { return {}; }
  }

  var adesso = Date.now();
  var salvato = leggi();
  var inizio = adesso - salvato.visto < DIMENTICATO ? salvato.inizio : adesso;

  function segna() {
    var ora = Date.now();
    var secondi = Math.floor((ora - inizio) / 1000);
    var ss = String(secondi % 60);
    figura.textContent = Math.floor(secondi / 60) + ':' + (ss.length < 2 ? '0' : '') + ss;
    try {
      sessionStorage.setItem(CHIAVE, JSON.stringify({ inizio: inizio, visto: ora }));
    } catch (e) { /* senza memoria riparte a ogni apertura */ }
  }

  segna();
  window.setInterval(segna, 1000);
})();
