/**
 * Il catalogo degli esercizi (templates/challenge/catalog.html).
 *
 * La pagina funziona senza questo file: i filtri sono collegamenti. Qui si
 * aggiungono due comodità — il cuore che non ricarica la pagina e la ricerca
 * nel testo delle card già a schermo.
 */
(function () {
  'use strict';

  var list = document.querySelector('[data-exercise-list]');
  if (!list) return;
  var messages = window.challengeCatalogMessages || {};

  // ── il cuore ─────────────────────────────────────────────────────────────
  list.addEventListener('click', function (event) {
    var button = event.target.closest('[data-favorite]');
    if (!button) return;
    event.preventDefault();
    var headers = { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' };
    if (typeof window.csrfToken === 'function') headers['X-CSRFToken'] = window.csrfToken();
    fetch(button.dataset.favoriteUrl, { method: 'POST', headers: headers })
      .then(function (response) { return response.json(); })
      .then(function (data) {
        if (!data || !data.success) throw new Error('favorite');
        var on = !!data.is_favorite;
        button.classList.toggle('is-on', on);
        button.setAttribute('aria-pressed', on ? 'true' : 'false');
        button.setAttribute('aria-label', on ? messages.favRemove : messages.favAdd);
        button.querySelector('i').className = (on ? 'fas' : 'far') + ' fa-heart';
      })
      .catch(function () {
        if (typeof window.showError === 'function') window.showError(messages.favError);
      });
  });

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
