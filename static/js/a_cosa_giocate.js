/* «A cosa giocate»: le tessere di `components/_a_cosa_giocate.html`.
 *
 * Le tessere dicono sempre quello che partirebbe adesso e si riscrivono a ogni
 * campo che cambia, con lo stesso testo che il server scrive al caricamento.
 * `window.aCosaGiocate.apri(nome)` apre una tessera da fuori: serve a chi deve
 * portare l'occhio su un valore che manca.
 */
(function () {
  'use strict';

  function avvia() {
    var gioco = document.getElementById('gioco');
    if (!gioco) return;
    var testi = JSON.parse(gioco.dataset.testi);
    var tessere = Array.prototype.slice.call(gioco.querySelectorAll('.c7-recap__cell'));

    function campo(id) { return document.getElementById(id); }

    function scelto(nome) { return gioco.querySelector('input[name="' + nome + '"]:checked'); }

    function formato() { return (scelto('match_format') || { value: 'single' }).value; }

    function opzione(id) { return campo(id).options[campo(id).selectedIndex].text; }

    // Si riscrive solo cio' che e' cambiato: uscendo dal campo della sala
    // toccando una tessera, il browser manda `change` fra il dito giu' e il
    // dito su, e sostituire il testo proprio li' sotto faceva perdere il tocco.
    function scrivi(id, testo) {
      var nodo = campo(id);
      if (nodo.textContent.trim() !== testo) nodo.textContent = testo;
    }

    function distanza() {
      var n = campo('f-distance').value;
      if (formato() === 'free') return testi.libero;
      if (formato() === 'multi') {
        return testi.set.replace('{sets}', campo('f-match_distance').value).replace('{n}', n);
      }
      var esatti = scelto('is_race_to') && scelto('is_race_to').value === 'false';
      return (esatti ? testi.esattamente : testi.al).replace('{n}', n);
    }

    function aggiorna() {
      // Una sola configurazione visibile alla volta: quella del formato scelto.
      campo('distanceConfig').classList.toggle('d-none', formato() === 'free');
      campo('singleSetConfig').classList.toggle('d-none', formato() !== 'single');
      campo('multiSetConfig').classList.toggle('d-none', formato() !== 'multi');

      if (scelto('discipline')) scrivi('tileDiscipline', scelto('discipline').dataset.label);
      scrivi('tileFormat', distanza());
      scrivi('tileLocation', campo('location').value.trim() || testi.senza_sala);
      scrivi('tileOpening', opzione('start_rule') + ' · ' + opzione('break_rule'));
    }

    // Una tessera alla volta: aprirne una chiude le altre.
    function mostra(tessera) {
      tessere.forEach(function (altra) {
        var aperta = altra === tessera;
        altra.setAttribute('aria-expanded', aperta ? 'true' : 'false');
        altra.querySelector('.c7-recap__more').textContent = aperta ? testi.chiudi : testi.cambia;
        campo('panel-' + altra.dataset.tile).classList.toggle('d-none', !aperta);
      });
      if (tessera && tessera.dataset.tile === 'location') campo('location').focus();
    }

    tessere.forEach(function (tessera) {
      tessera.addEventListener('click', function () {
        mostra(tessera.getAttribute('aria-expanded') === 'true' ? null : tessera);
      });
    });
    gioco.addEventListener('change', aggiorna);
    gioco.addEventListener('input', aggiorna);
    aggiorna();

    window.aCosaGiocate = {
      apri: function (nome) {
        mostra(gioco.querySelector('[data-tile="' + nome + '"]'));
      }
    };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avvia);
  else avvia();
})();
