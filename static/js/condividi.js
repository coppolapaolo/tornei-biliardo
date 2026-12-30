/* «Condividi» una frase con il foglio di condivisione del telefono.
 *
 * Si condivide il testo e l'indirizzo del sito, non la pagina: l'esito di un
 * esame lo legge solo chi c'era. Senza `navigator.share` la frase si copia. */
(function () {
  'use strict';

  document.querySelectorAll('[data-condividi]').forEach(function (bottone) {
    bottone.addEventListener('click', function () {
      var dati = { text: bottone.dataset.condividi, url: location.origin + '/?da=condiviso' };
      if (typeof navigator.share === 'function') {
        navigator.share(dati).catch(function () { /* foglio chiuso: va bene così */ });
        return;
      }
      navigator.clipboard.writeText(dati.text + ' ' + dati.url).then(function () {
        bottone.textContent = bottone.dataset.copiato;
      });
    });
  });
})();
