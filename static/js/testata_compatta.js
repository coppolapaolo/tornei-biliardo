/* La testata che si riduce scorrendo.
 *
 * Sul telefono la testata resta fissa in cima, e con sottotitolo e comandi
 * arriva a coprire un quinto dello schermo. La pagina che carica questo modulo
 * la tiene intera solo in cima: scorrendo restano freccia e nome su una riga
 * (`.c7-head.is-compatta` nel tema, solo sotto lg).
 *
 * Lo spazio che la testata lascia lo riprende il suo margine
 * (`--c7-head-scarto`): la pagina non cambia altezza, quindi il contenuto non
 * salta sotto il dito. Per questo si riduce solo quando si è già scorso di
 * altrettanto: prima, fra la testata e il contenuto resterebbe un vuoto.
 */
(function () {
  'use strict';

  var testata = document.querySelector('.c7-head');
  if (!testata) return;

  var scarto = 0;

  function altezza(compatta) {
    testata.classList.toggle('is-compatta', compatta);
    return testata.offsetHeight;
  }

  function aggiorna() {
    testata.classList.toggle('is-compatta', scarto > 0 && window.scrollY >= scarto);
  }

  // Le due altezze dipendono da larghezza, testo e carattere: si misurano,
  // e il foglio di stile resta l'unico a sapere com'è fatta la riga ridotta.
  function misura() {
    scarto = altezza(false) - altezza(true);
    testata.style.setProperty('--c7-head-scarto', scarto + 'px');
    aggiorna();
  }

  misura();
  window.addEventListener('scroll', aggiorna, { passive: true });
  window.addEventListener('resize', misura);
  // Manrope può arrivare dopo il primo disegno e mandare a capo il titolo
  // senza che scatti `resize`.
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(misura);
})();
