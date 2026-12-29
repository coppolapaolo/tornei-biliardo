/**
 * Il cuore di un esercizio: lo accende e lo spegne senza ricaricare la pagina.
 * Lo caricano il catalogo e la pagina di un esercizio.
 */
(function () {
  'use strict';

  var messages = window.challengeFavoriteMessages || {};

  document.addEventListener('click', function (event) {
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
})();
