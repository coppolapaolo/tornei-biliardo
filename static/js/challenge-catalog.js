/**
 * Il catalogo degli esercizi (templates/challenge/catalog.html).
 *
 * La pagina funziona senza questo file: i filtri sono collegamenti. Qui si
 * aggiunge la ricerca nel testo delle card già a schermo.
 */
(function () {
  'use strict';

  var list = document.querySelector('[data-exercise-list]');
  if (!list) return;

  // ── cercare nel testo delle card a schermo ───────────────────────────────
  var search = list.querySelector('[data-exercise-search]');
  if (search) {
    var empty = list.querySelector('[data-exercise-empty]');
    var cards = Array.prototype.slice.call(list.querySelectorAll('[data-exercise]'));
    search.addEventListener('input', function () {
      var term = (search.value || '').trim().toLowerCase();
      var visible = 0;
      cards.forEach(function (card) {
        var show = !term || (card.dataset.search || '').indexOf(term) !== -1;
        card.classList.toggle('d-none', !show);
        if (show) visible++;
      });
      if (empty && cards.length) empty.classList.toggle('d-none', visible > 0);
    });
  }
})();
