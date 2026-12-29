/**
 * Il disegno di un esercizio a tutto schermo (templates/challenge/_challenge_detail.html).
 */
(function () {
  'use strict';

  var lente = document.querySelector('[data-lente]');
  if (!lente || typeof lente.showModal !== 'function') return;

  document.addEventListener('click', function (event) {
    if (event.target.closest('[data-ingrandisci]')) lente.showModal();
    // Il disegno, il fondo, la croce: qualunque tocco richiude.
    else if (event.target.closest('[data-lente]')) lente.close();
  });
})();
