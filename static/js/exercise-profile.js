/**
 * Abilità, gesto e livello (templates/challenge/_cosa_allena.html), nel modulo
 * dell'esercizio e sotto il disegno.
 */
(function () {
  'use strict';

  // ── al più N abilità: le pillole in più si spengono, non spariscono ──────
  document.querySelectorAll('[data-pick-max]').forEach(function (group) {
    var max = parseInt(group.dataset.pickMax, 10);
    var boxes = Array.prototype.slice.call(group.querySelectorAll('input[type="checkbox"]'));
    function sync() {
      var full = boxes.filter(function (b) { return b.checked; }).length >= max;
      boxes.forEach(function (b) {
        var off = full && !b.checked;
        b.disabled = off;
        b.closest('label').classList.toggle('is-off', off);
      });
    }
    boxes.forEach(function (b) { b.addEventListener('change', sync); });
    sync();
  });

  // ── un gruppo di radio che si può anche spegnere (il livello) ────────────
  document.querySelectorAll('[data-radio-off]').forEach(function (group) {
    var none = group.querySelector('input[value=""]');
    group.querySelectorAll('input[type="radio"]').forEach(function (radio) {
      radio.addEventListener('click', function () {
        if (radio.dataset.wasChecked === '1' && none && radio !== none) {
          none.checked = true;
        }
        group.querySelectorAll('input[type="radio"]').forEach(function (r) {
          r.dataset.wasChecked = r.checked ? '1' : '';
        });
      });
      radio.dataset.wasChecked = radio.checked ? '1' : '';
    });
  });
})();
