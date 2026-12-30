/* La città della sala nei moduli di gara (ADR-102).
 *
 * Una sala è un nome più una città. Scegliendo una sala dell'elenco la città
 * è la sua; scrivendo un nome nuovo si propone la zona di chi scrive, finché
 * non ne sceglie un'altra. Il campo vero e' `[data-campo-sala]`; la città la
 * tengono i `[data-campo-citta]` della pagina, che `dove_giochi.js` aggiorna
 * tutti insieme.
 *
 * Un nome che non è nell'elenco ma somiglia a una sala che c'è la fa comparire
 * sotto il campo: un tocco la sceglie. È un suggerimento, non blocca niente.
 */
(function () {
  'use strict';

  var QUANTE_SIMILI = 3;
  var LUNGHEZZA_MINIMA = 4;

  /* La chiave di `models.location.sale.chiave_nome`: solo lettere e cifre. */
  function chiave(testo) {
    return testo.normalize('NFKD').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  }

  /* Quante lettere cambiare, aggiungere o togliere per passare da a a b. */
  function distanza(a, b) {
    var riga = Array.from({ length: b.length + 1 }, function (_, i) { return i; });
    for (var i = 1; i <= a.length; i++) {
      var diagonale = riga[0];
      riga[0] = i;
      for (var j = 1; j <= b.length; j++) {
        var sopra = riga[j];
        riga[j] = Math.min(sopra + 1, riga[j - 1] + 1, diagonale + (a[i - 1] === b[j - 1] ? 0 : 1));
        diagonale = sopra;
      }
    }
    return riga[b.length];
  }

  /* Un nome sta dentro l'altro, o li separa un refuso. */
  function somiglia(a, b) {
    if (Math.min(a.length, b.length) < LUNGHEZZA_MINIMA) return false;
    if (a.includes(b) || b.includes(a)) return true;
    return distanza(a, b) <= (Math.min(a.length, b.length) < 6 ? 1 : 2);
  }

  function avvia() {
    var campo = document.querySelector('[data-campo-sala]');
    var riquadri = document.querySelectorAll('[data-citta-sala]');
    if (!campo || !riquadri.length) return;

    var zona = JSON.parse(riquadri[0].dataset.zona || '{}');
    var scelta = false; // la città l'ha indicata chi scrive
    var ultimo = pulito();

    function pulito() { return chiave(campo.value); }

    function elenco() {
      return Array.from(document.querySelectorAll('#venue-suggestions option'));
    }

    function dell_elenco(nome) {
      return elenco().find(function (o) { return chiave(o.value) === nome; });
    }

    function scegli(nome) {
      campo.value = nome;
      document.querySelectorAll('[data-specchio="location"]').forEach(function (s) { s.value = nome; });
      campo.dispatchEvent(new Event('input', { bubbles: true }));
      campo.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function proponi(simili) {
      document.querySelectorAll('[data-sale-simili]').forEach(function (riquadro) {
        riquadro.hidden = !simili.length;
        var bottoni = riquadro.querySelector('.c7-chips');
        bottoni.textContent = '';
        simili.forEach(function (o) {
          var bottone = document.createElement('button');
          bottone.type = 'button';
          bottone.className = 'c7-chip';
          bottone.textContent = o.value;
          bottone.addEventListener('click', function () { scegli(o.value); });
          bottoni.append(bottone);
        });
      });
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
      proponi(!nome || sala ? [] : elenco().filter(function (o) {
        return somiglia(nome, chiave(o.value));
      }).slice(0, QUANTE_SIMILI));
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
