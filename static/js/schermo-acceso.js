/* Lo schermo resta acceso mentre ci si allena.
 *
 * Il telefono sta appoggiato alla sponda e fra una prova e l'altra passano
 * minuti: senza, ogni registrazione comincerebbe con uno sblocco. La pagina che
 * carica questo modulo lo tiene acceso finché è in primo piano — il browser
 * rilascia da sé quando la si lascia, e al ritorno si richiede.
 *
 * Il segnapunti della partita ha il suo (`_match_scoreboard.html`), perché lì
 * vale solo col tabellone aperto.
 */
(function () {
  'use strict';

  if (!('wakeLock' in navigator)) return;

  var acceso = null;

  function tieniAcceso() {
    if (acceso || document.visibilityState !== 'visible') return;
    navigator.wakeLock.request('screen').then(function (lock) {
      acceso = lock;
      lock.addEventListener('release', function () { acceso = null; });
    }).catch(function () {
      // Il browser può rifiutare (risparmio energetico, niente HTTPS): lo
      // schermo si spegne come sempre, e l'allenamento funziona lo stesso.
    });
  }

  document.addEventListener('visibilitychange', tieniAcceso);
  tieniAcceso();
})();
