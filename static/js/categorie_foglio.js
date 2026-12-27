/* La riga e il foglio «Categorie» dopo un salvataggio sul posto (ADR-049).
 *
 * La categoria scritta accanto a un iscritto si salva senza ricaricare la
 * pagina, ma riga e foglio li ha composti il server prima: senza rileggerli,
 * chi scrive A, B e C e apre il foglio per dare i livelli trova «Nessuna
 * categoria». Si rilegge la pagina e si sostituisce il contenuto dei suoi
 * pezzi marcati `data-categorie-vivo`: il markup resta solo nel template
 * (`direttore/_squadre_categorie.html`).
 *
 * `rileggiCategorie()` si può chiamare a ogni salvataggio: finché una lettura
 * è in corso le altre si fondono in una sola, che parte dopo.
 */
(function () {
  'use strict';

  var PEZZI = '[data-categorie-vivo]';
  var inCorso = null;
  var daRifare = false;

  function sostituisci(html) {
    var nuovi = new DOMParser().parseFromString(html, 'text/html').querySelectorAll(PEZZI);
    var attuali = document.querySelectorAll(PEZZI);
    // Numeri diversi: la gara nel frattempo ha cambiato fase, e i pezzi non
    // si corrispondono più.
    if (nuovi.length !== attuali.length) return;
    attuali.forEach(function (pezzo, indice) {
      pezzo.innerHTML = nuovi[indice].innerHTML;
    });
  }

  async function leggi() {
    do {
      daRifare = false;
      var risposta = await fetch(window.location.href);
      if (risposta.ok) sostituisci(await risposta.text());
    } while (daRifare);
  }

  window.rileggiCategorie = function () {
    if (inCorso) {
      daRifare = true;
      return inCorso;
    }
    inCorso = leggi()
      // La categoria è già salvata: se la rilettura non riesce, riga e foglio
      // si aggiornano al prossimo salvataggio o al ricaricamento.
      .catch(function () {})
      .finally(function () { inCorso = null; });
    return inCorso;
  };
})();
