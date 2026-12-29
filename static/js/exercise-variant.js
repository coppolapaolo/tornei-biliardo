/* Da che parte si gioca l'esercizio (ADR-065), per i due modi di eseguirlo.
 *
 * Una variante ribaltata non ha un disegno suo: è lo stesso, allo specchio.
 * Scegliendola si gira ciò che si vede — la figura e, colpo per colpo, il panno
 * da toccare — così chi si allena ha davanti la disposizione dalla parte da cui
 * la sta giocando. Si gira solo la **vista**: le coordinate restano quelle del
 * disegno, e `exercise-shots.js` ci riporta il punto toccato.
 *
 * `exercise-run.js` ed `exercise-shots.js` leggono di qui la variante scelta.
 */
(function () {
  'use strict';

  var root = document.querySelector('[data-run]');
  if (!root) return;
  var scelta = document.querySelector('[data-variant-picker]');

  function all(selector) {
    return Array.prototype.slice.call(document.querySelectorAll(selector));
  }
  function accesa() {
    return document.querySelector('input[name="variant_id"]:checked');
  }

  function specchia() {
    var radio = accesa();
    var ribaltata = !!(radio && radio.dataset.mirror === '1');
    // Il tabellone orizzontale e la lente hanno la loro copia: si girano tutte.
    all('[data-disegno]').forEach(function (figura) {
      figura.classList.toggle('is-mirrored', ribaltata);
    });
    all('[data-cloth]').forEach(function (panno) {
      if (ribaltata) panno.dataset.mirror = root.dataset.mirrorAxis;
      else delete panno.dataset.mirror;
    });
  }

  /* Dopo ogni risposta colpo per colpo. La variante è di tutta la prova: a prova
   * aperta la scelta è quella con cui è nata, anche se è nata in un'altra
   * scheda del browser, e non si tocca. Il panno appena ridisegnato dal server
   * va girato di nuovo. */
  function segui(risposta) {
    if (scelta && risposta.run_open !== undefined) {
      if (risposta.run_open) {
        all('input[name="variant_id"]').forEach(function (radio) {
          radio.checked = radio.value === String(risposta.variant_id || '');
        });
      }
      var fissa = scelta.hasAttribute('data-fixed');
      scelta.disabled = risposta.run_open || fissa;
      scelta.querySelector('[data-variant-hint]').hidden = !risposta.run_open || fissa;
    }
    specchia();
  }

  all('input[name="variant_id"]').forEach(function (radio) {
    radio.addEventListener('change', specchia);
  });
  specchia();

  window.c7Variante = {
    /** L'id della variante scelta, o null se non la si dice. */
    id: function () {
      var radio = accesa();
      return (radio && radio.value) || null;
    },
    segui: segui
  };
})();
