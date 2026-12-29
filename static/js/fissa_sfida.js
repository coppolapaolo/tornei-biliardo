/* «Fissa una sfida»: con chi, quando, e il pulsante che dice cosa parte.
 *
 * Gli invitati sono le caselle spuntate e l'ora è il campo `scheduled_at`: i
 * giorni e le ore da toccare lo scrivono, e tutto il resto (tacche, punti
 * verdi, pulsante) si ridisegna da lì. «Chiunque» ed essere invitati per nome
 * si escludono.
 */
(function () {
  'use strict';

  var ATTESA_MS = 200;

  function avvia() {
    var modulo = document.getElementById('fissaSfida');
    if (!modulo) return;

    var testi = JSON.parse(modulo.dataset.testi);
    var quando = document.getElementById('scheduled_at');
    var persone = modulo.querySelector('[data-persone]');
    var tutti = modulo.querySelector('[data-tutti]');
    var cerca = document.getElementById('cercaGiocatore');
    var trovati = modulo.querySelector('[data-trovati]');
    var giorni = elenco('[data-giorno]');
    var ore = elenco('[data-ora]');
    var adesso = quando.dataset.adesso;

    function elenco(selettore) {
      return Array.prototype.slice.call(modulo.querySelectorAll(selettore));
    }

    function invitati() { return elenco('input[name="invited_user_ids"]:checked'); }

    function giorno() { return quando.value.slice(0, 10); }

    function ora() { return quando.value.slice(11, 16); }

    function riempi(testo, valori) {
      return testo.replace(/\{(\w+)\}/g, function (_, nome) { return valori[nome]; });
    }

    // ---------- Quando ----------

    function premi(pulsanti, chiave, valore) {
      pulsanti.forEach(function (p) {
        p.setAttribute('aria-pressed', p.dataset[chiave] === valore ? 'true' : 'false');
      });
    }

    function scegliGiorno(nuovo) {
      // Oggi, a un'ora già passata, si passa alla prima che resta.
      var resta = ore.map(function (p) { return p.dataset.ora; })
        .filter(function (o) { return nuovo + 'T' + o > adesso; });
      var scelta = nuovo + 'T' + ora() > adesso || !resta.length ? ora() : resta[0];
      quando.value = nuovo + 'T' + scelta;
    }

    // Il giorno come lo dice la sua tacca, «gio 31»; fuori dalla settimana,
    // la data scritta nella lingua della pagina.
    function giornoScritto() {
      var tacca = giorni.filter(function (g) { return g.dataset.giorno === giorno(); })[0];
      if (tacca) return tacca.firstChild.textContent.trim() + ' ' + tacca.querySelector('b').textContent;
      if (!quando.value) return '';
      return new Date(giorno() + 'T12:00').toLocaleDateString(
        document.documentElement.lang || 'it', { day: 'numeric', month: 'long' });
    }

    // ---------- Disegno ----------

    function disegnaGiorni(scelti) {
      var ci_sono = {};
      if (!tutti.checked) {
        scelti.forEach(function (c) {
          c.dataset.giorni.split(',').filter(Boolean).forEach(function (g) { ci_sono[g] = true; });
        });
      }
      giorni.forEach(function (g) {
        g.classList.toggle('is-disponibile', Boolean(ci_sono[g.dataset.settimana]));
      });
      var nota = modulo.querySelector('[data-nota-giorni]');
      nota.hidden = !Object.keys(ci_sono).length;
      if (!nota.hidden) {
        nota.textContent = scelti.length === 1
          ? riempi(testi.ce_uno, { nome: scelti[0].dataset.nome }) : testi.ce_molti;
      }
    }

    function testoDelPulsante(scelti) {
      var chiave = tutti.checked ? 'a_tutti'
        : ['nessuno', 'a_uno', 'a_due'][scelti.length] || 'a_molti';
      return riempi(testi[chiave], {
        quando: giornoScritto(),
        n: scelti.length,
        nome: scelti[0] && scelti[0].dataset.nome,
        altro: scelti[1] && scelti[1].dataset.nome
      });
    }

    function disegna() {
      var scelti = invitati();
      premi(giorni, 'giorno', giorno());
      premi(ore, 'ora', ora());
      ore.forEach(function (p) { p.disabled = giorno() + 'T' + p.dataset.ora <= adesso; });
      modulo.querySelector('[data-nota-tutti]').hidden = !tutti.checked;
      modulo.querySelector('[data-nota-molti]').hidden = scelti.length < 2;
      disegnaGiorni(scelti);
      modulo.querySelector('[data-proponi]').textContent = testoDelPulsante(scelti);
    }

    // ---------- Cercare un giocatore ----------

    function aggiungi(giocatore) {
      var casella = persone.querySelector('input[name="invited_user_ids"][value="' + giocatore.id + '"]');
      if (!casella) {
        var persona = document.createElement('label');
        persona.className = 'c7-persona';
        persona.innerHTML = '<input type="checkbox" name="invited_user_ids">' +
          '<span class="c7-avatar"></span><span class="c7-persona__nome"></span>';
        casella = persona.querySelector('input');
        casella.value = giocatore.id;
        casella.dataset.nome = giocatore.username;
        casella.dataset.giorni = giocatore.giorni.join(',');
        persona.querySelector('.c7-avatar').textContent = giocatore.username.slice(0, 2).toUpperCase();
        persona.querySelector('.c7-persona__nome').textContent = giocatore.username;
        persone.insertBefore(persona, persone.firstChild);
        persone.scrollLeft = 0;
      }
      casella.checked = true;
      tutti.checked = false;
      cerca.value = '';
      mostraTrovati(null);
      disegna();
    }

    function mostraTrovati(giocatori, avviso) {
      trovati.textContent = '';
      trovati.hidden = giocatori === null;
      if (giocatori === null) return;
      if (!giocatori.length) trovati.textContent = avviso || testi.vuoto;
      giocatori.forEach(function (g) {
        var riga = document.createElement('button');
        riga.type = 'button';
        riga.textContent = g.username;
        riga.addEventListener('click', function () { aggiungi(g); });
        trovati.appendChild(riga);
      });
    }

    var attesa = null;
    cerca.addEventListener('input', function () {
      var testo = cerca.value.trim();
      clearTimeout(attesa);
      if (testo.length < 2) return mostraTrovati(null);
      attesa = setTimeout(function () {
        // Una risposta in ritardo non copre quella della parola nuova.
        function seVale(azione) {
          return function (dato) { if (cerca.value.trim() === testo) azione(dato); };
        }
        fetch(modulo.dataset.urlCerca + '?q=' + encodeURIComponent(testo))
          .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
          .then(seVale(function (g) { mostraTrovati(g); }))
          .catch(seVale(function () { mostraTrovati([], testi.errore); }));
      }, ATTESA_MS);
    });
    cerca.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter') return;
      // Invio sceglie il primo trovato, non spedisce la proposta.
      e.preventDefault();
      var primo = trovati.querySelector('button');
      if (primo) primo.click();
    });

    // ---------- Eventi ----------

    persone.addEventListener('change', function (e) {
      if (e.target === tutti) invitati().forEach(function (c) { if (tutti.checked) c.checked = false; });
      else if (e.target.checked) tutti.checked = false;
      disegna();
    });
    giorni.forEach(function (g) {
      g.addEventListener('click', function () { scegliGiorno(g.dataset.giorno); disegna(); });
    });
    ore.forEach(function (p) {
      p.addEventListener('click', function () {
        quando.value = (giorno() || giorni[0].dataset.giorno) + 'T' + p.dataset.ora;
        disegna();
      });
    });
    quando.addEventListener('change', disegna);

    // Quello che manca si dice, e si porta l'occhio dove si mette.
    function cosaManca() {
      if (!tutti.checked && !invitati().length) {
        cerca.focus();
        return testi.manca_chi;
      }
      if (quando.value <= adesso) {
        modulo.querySelector('[data-altra-data]').open = true;
        return testi.passato;
      }
      if (!document.getElementById('location').value.trim()) {
        window.aCosaGiocate.apri('location');
        return testi.manca_sala;
      }
      return null;
    }

    modulo.addEventListener('submit', function (e) {
      var manca = cosaManca();
      if (!manca) return;
      e.preventDefault();
      window.showError(manca);
    });

    disegna();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avvia);
  else avvia();
})();
