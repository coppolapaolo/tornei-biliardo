/* Modulo della gara singola: Semplice o Completa (ADR-090).
 *
 * Il modulo semplice non ha campi suoi da inviare: i suoi comandi scrivono
 * nei campi del modulo completo, che restano nel form (nascosti) con i loro
 * valori di partenza. L'invio e' quindi sempre quello del completo, e passa
 * dallo stesso parser; e passare dal semplice al completo non perde niente,
 * perche' i valori sono gia' nei campi del completo.
 *
 * Ogni cambio di modulo si ricorda sull'utente (POST al server): la prossima
 * volta il modulo si apre come lo si e' lasciato, anche su un altro telefono.
 */
(function () {
  'use strict';

  function avvia() {
    var scelta = document.querySelector('[data-modulo-gara]');
    var form = document.getElementById('gara-form');
    var pannello = document.querySelector('[data-solo-semplice]');
    if (!scelta || !form || !pannello) return;

    var campoModulo = form.querySelector('[data-modulo-campo]');
    var completi = document.querySelectorAll('[data-solo-completa]');
    var bottoni = scelta.querySelectorAll('[data-modulo-scelta]');

    function campo(id) { return document.getElementById(id); }
    var nome = campo('name');
    var disciplina = campo('discipline');
    var strategia = campo('matchmaking_strategy');
    var distanza = campo('distance');
    var esatti = campo('exact_number');
    var minimo = campo('min_participants');
    var massimo = campo('max_participants');
    var prova = campo('is_prova');
    var sData = campo('s-date');

    // Scrivere un campo del completo come lo scriverebbe chi lo usa: con gli
    // eventi, cosi' i moduli che lo ascoltano (formato, tabellone, gironi,
    // anteprima della distanza) si adattano come sempre.
    function scrivi(el, valore) {
      if (!el || el.value === String(valore)) return;
      el.value = valore;
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    }

    // --- Specchi: data, ora, sala --------------------------------------
    var specchi = pannello.querySelectorAll('[data-specchio]');
    specchi.forEach(function (s) {
      s.addEventListener('input', function () { scrivi(campo(s.dataset.specchio), s.value); });
      s.addEventListener('change', function () { scrivi(campo(s.dataset.specchio), s.value); });
    });

    // --- Disciplina ----------------------------------------------------
    var bottoniDisciplina = pannello.querySelectorAll('[data-disciplina]');
    bottoniDisciplina.forEach(function (b) {
      b.addEventListener('click', function () {
        scrivi(disciplina, b.dataset.disciplina);
        leggi();
      });
    });

    // --- Formato: strategia, minimo e massimo di iscritti --------------
    var bottoniFormato = pannello.querySelectorAll('[data-formato]');
    function applicaFormato(b) {
      scrivi(strategia, b.dataset.formato);
      scrivi(minimo, b.dataset.min);
      scrivi(massimo, b.dataset.max);
    }
    bottoniFormato.forEach(function (b) {
      b.addEventListener('click', function () { applicaFormato(b); leggi(); });
    });

    // --- Distanza ------------------------------------------------------
    var valoreDistanza = pannello.querySelector('[data-distanza-valore]');
    var testoDistanza = pannello.querySelector('[data-distanza-testo]');
    pannello.querySelectorAll('[data-distanza-passo]').forEach(function (b) {
      b.addEventListener('click', function () {
        var min = parseInt(distanza.min, 10) || 1;
        var max = parseInt(distanza.max, 10) || 15;
        var n = (parseInt(distanza.value, 10) || min) + parseInt(b.dataset.distanzaPasso, 10);
        scrivi(distanza, Math.max(min, Math.min(max, n)));
        leggi();
      });
    });

    function seleziona(lista, attributo, valore) {
      lista.forEach(function (b) {
        var si = b.dataset[attributo] === valore;
        b.classList.toggle('is-selected', si);
        b.setAttribute('aria-checked', si ? 'true' : 'false');
      });
    }

    // Il semplice mostra cio' che c'e' nei campi del completo.
    function leggi() {
      specchi.forEach(function (s) {
        var origine = campo(s.dataset.specchio);
        if (origine && document.activeElement !== s) s.value = origine.value;
      });
      seleziona(bottoniDisciplina, 'disciplina', disciplina.value);
      seleziona(bottoniFormato, 'formato', strategia.value);
      var n = distanza.value;
      valoreDistanza.textContent = n;
      var testo = esatti && esatti.checked ? pannello.dataset.testoEsatti : pannello.dataset.testoAl;
      testoDistanza.textContent = testo.replace('{n}', n);
    }

    // Un campo del completo e' ancora com'e' arrivato dal server: nessuno
    // l'ha scelto, ne' a mano ne' da un preset.
    function intatto(el) {
      if (!el) return true;
      if (el.tagName === 'SELECT') {
        var scelta = el.options[el.selectedIndex];
        return !scelta || scelta.defaultSelected ||
          (el.selectedIndex === 0 && !Array.prototype.some.call(el.options, function (o) { return o.defaultSelected; }));
      }
      return el.value === el.defaultValue;
    }

    // I valori di partenza del semplice: 9-Ball, girone, al 5. Si scrivono
    // solo nei campi del completo che nessuno ha ancora toccato, cioe'
    // sempre quando la pagina si apre in semplice, e passando dal completo
    // solo se la' quei campi sono rimasti come erano. Una scelta fatta nel
    // completo, per esempio la strategia casuale o un minimo di iscritti,
    // non si riscrive mai: il semplice la lascia e non accende nessun formato.
    function valoriDiPartenza() {
      if (!disciplina.value) scrivi(disciplina, pannello.dataset.disciplinaDiPartenza);
      if (intatto(strategia) && intatto(minimo) && intatto(massimo)) {
        var primo = pannello.querySelector('[data-formato="' + pannello.dataset.formatoDiPartenza + '"]');
        if (primo) applicaFormato(primo);
      }
      if (intatto(distanza)) scrivi(distanza, pannello.dataset.distanzaDiPartenza);
    }

    // Nel completo il nome e' obbligatorio; nel semplice non si chiede (lo
    // compone il server). La data si chiede nel campo che si vede.
    function mostra(modulo) {
      var semplice = modulo === 'semplice';
      pannello.hidden = !semplice;
      completi.forEach(function (el) { el.hidden = semplice; });
      bottoni.forEach(function (b) {
        var on = b.dataset.moduloScelta === modulo;
        b.classList.toggle('is-on', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      campoModulo.value = modulo;
      scelta.dataset.modulo = modulo;
      if (nome) nome.required = !semplice;
      if (sData) sData.required = semplice;
      if (semplice) { valoriDiPartenza(); leggi(); }
      var titolo = semplice ? scelta.dataset.titoloSemplice : scelta.dataset.titoloCompleta;
      if (titolo) {
        document.title = titolo;
        var testata = document.querySelector('.c7-head .c7-title');
        if (testata) testata.textContent = titolo;
      }
    }

    // Le scelte si salvano una dopo l'altra, nell'ordine in cui sono state
    // fatte: due tocchi ravvicinati non devono lasciare sul DB la prima.
    var coda = Promise.resolve();
    function ricorda(modulo) {
      var headers = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
      if (typeof window.csrfToken === 'function') headers['X-CSRFToken'] = window.csrfToken();
      coda = coda.then(function () {
        return window.fetch(scelta.dataset.urlRicorda, {
          method: 'POST', credentials: 'same-origin', headers: headers,
          body: JSON.stringify({ modulo: modulo })
        });
      }).catch(function () { /* la scelta si ricorda comunque alla creazione */ });
    }

    bottoni.forEach(function (b) {
      b.addEventListener('click', function () {
        var modulo = b.dataset.moduloScelta;
        if (modulo === scelta.dataset.modulo) return;
        mostra(modulo);
        ricorda(modulo);
        window.scrollTo({ top: 0 });
      });
    });

    // «Provala prima»: la stessa gara, con la spunta della prova. Senza una
    // data la prova si fa oggi: e' una gara finta, il giorno non conta.
    var provala = pannello.querySelector('[data-provala]');
    if (provala && prova) {
      provala.addEventListener('click', function () {
        if (provala.disabled || prova.disabled) return;
        if (!sData.value) {
          var oggi = new Date();
          var mm = String(oggi.getMonth() + 1).padStart(2, '0');
          var gg = String(oggi.getDate()).padStart(2, '0');
          sData.value = oggi.getFullYear() + '-' + mm + '-' + gg;
          scrivi(campo('date'), sData.value);
        }
        prova.checked = true;
        if (typeof form.requestSubmit === 'function') form.requestSubmit();
        else form.submit();
      });
    }

    mostra(scelta.dataset.modulo);
  }

  // Dopo gli altri moduli della pagina: i loro ascoltatori devono esserci
  // quando il semplice scrive i valori di partenza.
  document.addEventListener('DOMContentLoaded', function () { window.setTimeout(avvia, 0); });
})();
