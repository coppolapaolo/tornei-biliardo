/* La città della sala nei moduli di gara (ADR-102).
 *
 * Una sala è un nome più una città. Scegliendo una sala dell'elenco la città
 * è la sua; scrivendo un nome nuovo si propone la zona di chi scrive, finché
 * non ne sceglie un'altra. Il campo vero e' `[data-campo-sala]`; la città la
 * tengono i `[data-campo-citta]` della pagina, che `dove_giochi.js` aggiorna
 * tutti insieme.
 */
(function () {
  'use strict';

  function avvia() {
    var campo = document.querySelector('[data-campo-sala]');
    var riquadri = document.querySelectorAll('[data-citta-sala]');
    if (!campo || !riquadri.length) return;

    var zona = JSON.parse(riquadri[0].dataset.zona || '{}');
    var scelta = false; // la città l'ha indicata chi scrive
    var ultimo = pulito();

    function pulito() { return campo.value.trim().replace(/\s+/g, ' ').toLowerCase(); }

    function dell_elenco(nome) {
      return Array.prototype.find.call(
        document.querySelectorAll('#venue-suggestions option'),
        function (o) { return o.value.toLowerCase() === nome; }
      );
    }

    function imposta(nome, id, provincia) {
      document.dispatchEvent(new CustomEvent('campocitta:imposta', {
        detail: { nome: nome || '', id: id || '', provincia: provincia || '' }
      }));
    }

    function aggiorna() {
      var nome = pulito();
      riquadri.forEach(function (r) { r.hidden = !nome; });
      // Lo stesso nome arriva due volte, scrivendo e lasciando il campo: la
      // seconda non deve cancellare la città scelta nel frattempo.
      if (nome === ultimo) return;
      ultimo = nome;
      var sala = nome && dell_elenco(nome);
      if (sala) {
        scelta = false;
        imposta(sala.dataset.citta);
      } else if (!scelta) {
        imposta(zona.nome, zona.citta_id, zona.provincia);
      }
    }

    campo.addEventListener('input', aggiorna);
    campo.addEventListener('change', aggiorna);
    document.addEventListener('dovegiochi:scelta', function () { scelta = true; });
    document.addEventListener('click', function (e) {
      if (e.target.closest('[data-campo-togli]')) scelta = true;
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avvia);
  else avvia();
})();
