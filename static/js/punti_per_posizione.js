/*
 * Le bande oltre la sedicesima nei «Punti per posizione» del campionato
 * (templates/components/_position_points.html, issue #237).
 *
 * Le caselle le scrive tutte il server; quelle non aggiunte sono nascoste e
 * valgono zero, che è ciò che il default dice già di quelle posizioni. Quindi
 * togliere una banda è azzerarla e nasconderla, e il server non deve sapere
 * quali si vedevano.
 */
(function () {
  'use strict';

  function avvia() {
    var sezione = document.getElementById('position_points_section');
    if (!sezione) return;
    var aggiungi = sezione.querySelector('[data-banda-aggiungi]');
    var togli = sezione.querySelector('[data-banda-togli]');
    var bande = Array.prototype.slice.call(
      sezione.querySelectorAll('[data-banda-aggiungibile]')
    );

    function casella(banda) { return banda.querySelector('input'); }
    function quante() {
      return bande.filter(function (banda) { return !banda.hidden; }).length;
    }
    function mostra(numero) {
      bande.forEach(function (banda, i) { banda.hidden = i >= numero; });
      aggiungi.hidden = numero === bande.length;
      togli.hidden = numero === 0;
    }

    aggiungi.addEventListener('click', function () {
      var nuova = bande[quante()];
      mostra(quante() + 1);
      casella(nuova).focus();
      casella(nuova).select();
    });

    togli.addEventListener('click', function () {
      var rimaste = quante() - 1;
      casella(bande[rimaste]).value = '0';
      mostra(rimaste);
      if (togli.hidden) aggiungi.focus();
    });

    // Un preset (`preset_modulo.js`) scrive anche nelle bande nascoste: se una
    // riceve dei punti si deve vedere, con quelle che la precedono.
    bande.forEach(function (banda, i) {
      casella(banda).addEventListener('change', function () {
        if (banda.hidden && Number(casella(banda).value) > 0) mostra(i + 1);
      });
    });

    mostra(quante());
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avvia);
  else avvia();
})();
