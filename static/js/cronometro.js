/* Il cronometro delle voci a minuti (seduta di una scheda).
 *
 * Tiene l'istante di partenza, non i secondi contati: così il tempo è giusto
 * anche se il telefono si addormenta, si cambia voce o si ricarica la pagina.
 * Lo stato sta nel browser, uno per casella: al server arrivano solo i minuti,
 * col «Segna» di sempre.
 *
 * I comandi li ridisegna il server dopo ogni casella: si lavora per delega, e
 * a ogni giro si cercano i cronometri che ci sono adesso.
 */
(function () {
  'use strict';

  var PREFISSO = 'c7-cronometro:';
  var riserva = {};

  function leggi(chiave) {
    try { return JSON.parse(window.localStorage.getItem(PREFISSO + chiave)) || {}; }
    catch (e) { return riserva[chiave] || {}; }
  }
  function scrivi(chiave, stato) {
    riserva[chiave] = stato;
    try { window.localStorage.setItem(PREFISSO + chiave, JSON.stringify(stato)); } catch (e) { /* riserva */ }
  }
  function trascorsi(stato) {
    var ms = (stato.fermo || 0) + (stato.partito ? Date.now() - stato.partito : 0);
    return Math.max(0, Math.floor(ms / 1000));
  }
  function scritto(secondi) {
    var s = secondi % 60;
    return Math.floor(secondi / 60) + ':' + (s < 10 ? '0' : '') + s;
  }
  // Ai minuti interi più vicini, e mai zero per chi ha cominciato.
  function minuti(secondi) {
    return secondi ? Math.max(1, Math.round(secondi / 60)) : 0;
  }

  function mostra(box) {
    var stato = leggi(box.dataset.key);
    var secondi = trascorsi(stato);
    var traguardo = parseInt(box.dataset.target, 10) * 60;
    var arrivato = traguardo > 0 && secondi >= traguardo;

    box.querySelector('[data-stopwatch-time]').textContent = scritto(secondi);
    box.querySelector('[data-label-start]').hidden = !!stato.partito;
    box.querySelector('[data-label-pause]').hidden = !stato.partito;
    box.querySelector('[data-stopwatch-reset]').hidden = !secondi || !!stato.partito;
    var icona = box.querySelector('i');
    if (icona) icona.className = stato.partito ? 'fas fa-pause' : 'fas fa-play';
    box.classList.toggle('is-done', arrivato);

    if (stato.partito) {
      riempi(box, secondi);
      if (arrivato && !stato.avvisato) {
        stato.avvisato = true;
        scrivi(box.dataset.key, stato);
        if (window.navigator.vibrate) window.navigator.vibrate([200, 100, 200]);
      }
    }
  }
  // Il campo ha un tetto quando la voce ne ha uno: è lo stesso del tastierino.
  function riempi(box, secondi) {
    var pad = box.parentNode.querySelector('[data-pad]');
    var valore = minuti(secondi);
    var massimo = parseInt(pad.dataset.max, 10);
    if (!isNaN(massimo)) valore = Math.min(valore, massimo);
    pad.querySelector('[data-pad-value]').value = String(valore);
  }
  function ferma(box) {
    var stato = leggi(box.dataset.key);
    if (!stato.partito) return;
    stato.fermo = (stato.fermo || 0) + Date.now() - stato.partito;
    stato.partito = null;
    scrivi(box.dataset.key, stato);
  }

  // Segnare i minuti, o correggerli a mano, ferma il tempo: altrimenti il giro
  // dopo riscriverebbe il numero appena messo.
  function fermaQuelloDi(nodo) {
    var casella = nodo && nodo.closest('[data-cell]');
    var suo = casella && casella.querySelector('[data-stopwatch]');
    if (suo) { ferma(suo); mostra(suo); }
  }

  document.addEventListener('input', function (event) {
    if (event.target.matches('[data-pad-value]')) fermaQuelloDi(event.target);
  });
  document.addEventListener('click', function (event) {
    var comando = event.target.closest('[data-stopwatch-toggle],[data-stopwatch-reset]');
    if (comando) {
      var box = comando.closest('[data-stopwatch]');
      if (comando.hasAttribute('data-stopwatch-reset')) {
        scrivi(box.dataset.key, {});
      } else if (leggi(box.dataset.key).partito) {
        ferma(box);
      } else {
        var stato = leggi(box.dataset.key);
        stato.partito = Date.now();
        scrivi(box.dataset.key, stato);
      }
      mostra(box);
      return;
    }
    fermaQuelloDi(event.target.closest('[data-pad-save],[data-step]'));
  }, true);

  function tutti() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-stopwatch]'), mostra);
  }
  window.setInterval(tutti, 500);
  tutti();
})();
