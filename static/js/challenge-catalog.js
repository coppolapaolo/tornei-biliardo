/**
 * Il catalogo degli esercizi (templates/challenge/catalog.html).
 *
 * La pagina funziona senza questo file: i filtri sono collegamenti. Qui si
 * aggiunge la ricerca nel testo delle card già a schermo, e la striscia dei
 * filtri si porta sulla voce accesa.
 */
(function () {
  'use strict';

  var list = document.querySelector('[data-exercise-list]');
  if (!list) return;

  // ── la pillola accesa può stare oltre il bordo ───────────────────────────
  var accesa = list.querySelector('nav.c7-hscroll .is-on');
  if (accesa) accesa.parentNode.scrollLeft = accesa.offsetLeft - accesa.parentNode.offsetLeft - 8;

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
