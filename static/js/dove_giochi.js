/* Il foglio «Dove giochi?» (ADR-088). Markup: components/_dove_giochi.html.
 *
 * Ricerca delle città mentre si scrive, «Usa la mia posizione» e scelta.
 * La posizione del telefono va al server solo per trovare la città più
 * vicina, arrotondata a due decimali (circa un chilometro): non si salva, e
 * non serve più precisa per indicare un comune.
 *
 * Alla scelta il foglio emette `dovegiochi:scelta` (detail = la città). Se
 * nessuno chiama `preventDefault()`, fa da sé secondo `data-modo`:
 *   - "zona": POST /zona, poi `data-next` o la pagina ricaricata. Se il foglio
 *     ha le pastiglie dei raggi ([data-raggio]), manda anche il raggio scelto;
 *   - "campo": riempie il [data-campo-citta] della pagina e si chiude.
 *
 * Fuori dal foglio, un elemento con `data-dove-apri` lo apre: con il valore
 * "posizione" parte subito la ricerca della posizione, con "cerca" il cursore
 * va nel campo della città (home pubblica, tavola Posizione1).
 */
(function () {
  'use strict';

  var ATTESA_MS = 180;

  // Stessa chiave di `utils.geo.normalizza_nome_citta`, carattere per
  // carattere: serve a evidenziare la parte del nome che corrisponde.
  function chiaveDi(car) {
    var c = car.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    return /^[a-z0-9]$/.test(c) ? c : ' ';
  }

  function normalizza(testo) {
    return Array.from(testo || '').map(chiaveDi).join('').replace(/\s+/g, ' ').trim();
  }

  // Il nome con la parte che comincia come il testo cercato in evidenza.
  function nomeEvidenziato(nome, cercato) {
    var q = normalizza(cercato);
    var frammento = document.createDocumentFragment();
    if (!q) {
      frammento.append(nome);
      return frammento;
    }
    var caratteri = Array.from(nome);
    var chiavi = caratteri.map(chiaveDi);
    for (var inizio = 0; inizio < caratteri.length; inizio++) {
      if (inizio > 0 && chiavi[inizio - 1] !== ' ') continue;
      var i = inizio, j = 0;
      while (i < caratteri.length && j < q.length && chiavi[i] === q[j]) { i++; j++; }
      if (j === q.length) {
        var hl = document.createElement('span');
        hl.className = 'c7-dove__hl';
        hl.textContent = caratteri.slice(inizio, i).join('');
        frammento.append(caratteri.slice(0, inizio).join(''), hl, caratteri.slice(i).join(''));
        return frammento;
      }
    }
    frammento.append(nome);
    return frammento;
  }

  function token() {
    return typeof window.csrfToken === 'function' ? window.csrfToken() : '';
  }

  function inizia(foglio) {
    var testi = JSON.parse(foglio.dataset.testi || '{}');
    var input = foglio.querySelector('[data-cerca]');
    var risultati = foglio.querySelector('[data-risultati]');
    var nessuno = foglio.querySelector('[data-nessuno]');
    var testoNessuno = nessuno.textContent;
    var vive = foglio.querySelector('[data-vive]');
    var avviso = foglio.querySelector('[data-avviso]');
    var avvisoTesto = foglio.querySelector('[data-avviso-testo]');
    var posizione = foglio.querySelector('[data-posizione]');
    var posizioneTesto = foglio.querySelector('[data-posizione-testo]');
    var nota = foglio.querySelector('[data-posizione-nota]');
    var timer = null;
    var ultima = 0;
    var posizioneFallita = false;
    var raggi = Array.from(foglio.querySelectorAll('[data-raggio]'));

    function raggioScelto() {
      var attivo = raggi.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; })[0];
      return attivo ? Number(attivo.dataset.raggio) : null;
    }

    function scegliRaggio(bottone) {
      raggi.forEach(function (b) {
        var si = b === bottone;
        b.setAttribute('aria-pressed', si ? 'true' : 'false');
        b.classList.toggle('is-active', si);
      });
    }

    function sotto(c, conRegione) {
      var parti = [];
      if (conRegione && c.regione) parti.push(c.regione);
      if (c.sale === 1) parti.push(testi.sala);
      else if (c.sale > 1) parti.push(testi.sale.replace('{n}', c.sale));
      if (c.giocatori) parti.push(testi.giocatori.replace('{n}', c.giocatori));
      if (c.gare === 1 && testi.gara) parti.push(testi.gara);
      else if (c.gare > 1 && testi.gare) parti.push(testi.gare.replace('{n}', c.gare));
      return parti.join(' · ');
    }

    function riga(c, cercato) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'c7-rows__row c7-rows__row--btn';
      b.dataset.citta = JSON.stringify(c);
      var main = document.createElement('span');
      main.className = 'c7-rows__main';
      var titolo = document.createElement('span');
      titolo.className = 'c7-rows__title d-block';
      titolo.append(nomeEvidenziato(c.nome, cercato));
      if (c.provincia) titolo.append(' (' + c.provincia + ')');
      main.append(titolo);
      var testoSotto = sotto(c, true);
      if (testoSotto) {
        var s = document.createElement('span');
        s.className = 'c7-rows__sub d-block';
        s.textContent = testoSotto;
        main.append(s);
      }
      var chev = document.createElement('i');
      chev.className = 'fas fa-chevron-right c7-rows__chev';
      chev.setAttribute('aria-hidden', 'true');
      b.append(main, chev);
      return b;
    }

    // Ogni ricerca ha un numero; una risposta che arriva dopo un'altra
    // battitura, un campo svuotato o il foglio riaperto non è più la domanda
    // in corso e si butta. Si annulla anche l'attesa della ricerca pendente.
    function invalida() {
      clearTimeout(timer);
      timer = null;
      ultima++;
    }

    function statoIniziale() {
      invalida();
      risultati.hidden = true;
      risultati.replaceChildren();
      nessuno.hidden = true;
      if (vive) vive.hidden = false;
      posizione.hidden = posizioneFallita;
      nota.hidden = posizioneFallita;
    }

    function disegna(elenco, cercato) {
      risultati.replaceChildren.apply(risultati, elenco.map(function (c) { return riga(c, cercato); }));
      risultati.hidden = elenco.length === 0;
      nessuno.hidden = elenco.length !== 0;
      nessuno.textContent = testoNessuno;
      if (vive) vive.hidden = true;
      nota.hidden = true;
    }

    function cerca() {
      var q = input.value.trim();
      if (normalizza(q).length < 2) { statoIniziale(); return; }
      var numero = ++ultima;
      fetch(foglio.dataset.urlCerca + '?q=' + encodeURIComponent(q), {
        headers: { Accept: 'application/json' }, credentials: 'same-origin'
      })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (dati) { if (numero === ultima) disegna(dati.citta || [], q); })
        .catch(function () {
          if (numero !== ultima) return;
          disegna([], q);
          nessuno.textContent = testi.errore;
        });
    }

    function nonDisponibile(testo) {
      posizioneFallita = true;
      posizione.removeAttribute('aria-busy');
      posizioneTesto.textContent = testi.posizione;
      avvisoTesto.textContent = testo || testi.avviso;
      avviso.hidden = false;
      posizione.hidden = true;
      nota.hidden = true;
      input.focus();
    }

    function salvaZona(c) {
      var dati = { citta_id: c.id };
      var raggio = raggioScelto();
      if (raggio) dati.raggio = raggio;
      fetch(foglio.dataset.urlZona, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': token() },
        body: JSON.stringify(dati)
      })
        .then(function (r) { if (!r.ok) throw new Error(r.status); })
        .then(function () {
          var next = foglio.dataset.next;
          if (next) window.location.assign(next);
          else window.location.replace(window.location.href);
        })
        .catch(function () {
          avvisoTesto.textContent = testi.errore_zona;
          avviso.hidden = false;
        });
    }

    function scegli(c) {
      var evento = new CustomEvent('dovegiochi:scelta', { detail: c, cancelable: true, bubbles: true });
      if (!foglio.dispatchEvent(evento)) return;
      if (foglio.dataset.modo === 'campo') {
        riempiCampo(c);
        if (window.bootstrap) window.bootstrap.Modal.getOrCreateInstance(foglio).hide();
      } else {
        salvaZona(c);
      }
    }

    input.addEventListener('input', function () {
      invalida();
      timer = setTimeout(cerca, ATTESA_MS);
    });

    foglio.addEventListener('click', function (e) {
      var raggio = e.target.closest('[data-raggio]');
      if (raggio && foglio.contains(raggio)) { scegliRaggio(raggio); return; }
      var scelta = e.target.closest('[data-citta]');
      if (scelta && foglio.contains(scelta)) scegli(JSON.parse(scelta.dataset.citta));
    });

    posizione.addEventListener('click', function () {
      if (!navigator.geolocation) { nonDisponibile(); return; }
      posizione.setAttribute('aria-busy', 'true');
      posizioneTesto.textContent = testi.cerco;
      navigator.geolocation.getCurrentPosition(function (pos) {
        fetch(foglio.dataset.urlVicina, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': token() },
          body: JSON.stringify({
            lat: Math.round(pos.coords.latitude * 100) / 100,
            lng: Math.round(pos.coords.longitude * 100) / 100
          })
        })
          .then(function (r) {
            if (r.status === 404) { nonDisponibile(testi.lontano); return null; }
            if (!r.ok) throw new Error(r.status);
            return r.json();
          })
          .then(function (dati) {
            if (!dati) return;
            posizione.removeAttribute('aria-busy');
            posizioneTesto.textContent = testi.posizione;
            scegli(dati.citta);
          })
          .catch(function () { nonDisponibile(); });
      }, function () { nonDisponibile(); }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 });
    });

    // Aperto da un'altra finestra (il modulo «Nuova gara» del campionato):
    // Bootstrap ne tiene una alla volta e chiude la prima, che si riapre qui.
    var finestraSotto = null;
    foglio.addEventListener('show.bs.modal', function (e) {
      finestraSotto = e.relatedTarget ? e.relatedTarget.closest('.modal') : null;
      input.value = '';
      statoIniziale();
    });
    foglio.addEventListener('hidden.bs.modal', function () {
      if (finestraSotto && window.bootstrap) window.bootstrap.Modal.getOrCreateInstance(finestraSotto).show(foglio);
      finestraSotto = null;
    });
    // Aperto da un comando della pagina (`data-dove-apri`): cosa fare appena
    // il foglio è visibile.
    foglio.addEventListener('shown.bs.modal', function () {
      var intento = foglio.dataset.intento;
      delete foglio.dataset.intento;
      if (intento === 'posizione' && !posizione.hidden) posizione.click();
      else if (intento === 'cerca') input.focus();
    });
    statoIniziale();
  }

  function apriDaFuori(e) {
    var comando = e.target.closest('[data-dove-apri]');
    if (!comando) return;
    var foglio = document.querySelector('[data-dove-giochi]');
    if (!foglio || foglio.contains(comando)) return;
    e.preventDefault();
    foglio.dataset.intento = comando.dataset.doveApri || '';
    if (window.bootstrap) window.bootstrap.Modal.getOrCreateInstance(foglio).show();
    else foglio.dispatchEvent(new CustomEvent('shown.bs.modal'));
  }

  // La città della pagina è una: se il campo compare due volte (modulo
  // semplice e completo) le due viste cambiano insieme. Senza nome, si toglie.
  function riempiCampo(c) {
    document.querySelectorAll('[data-campo-citta]').forEach(function (campo) {
      var nome = campo.querySelector('[data-campo-nome]');
      var id = campo.querySelector('[data-campo-id]');
      if (nome) nome.value = c.nome || '';
      if (id) id.value = c.id || '';
      var testo = campo.querySelector('[data-campo-testo]');
      testo.textContent = !c.nome ? testo.dataset.vuoto
        : c.provincia ? c.nome + ' (' + c.provincia + ')' : c.nome;
      testo.classList.toggle('is-vuoto', !c.nome);
      campo.querySelector('[data-campo-togli]').hidden = !c.nome;
      var aMano = campo.querySelector('[data-campo-a-mano]');
      if (aMano) aMano.hidden = true;
    });
  }

  function togliCitta(e) {
    if (e.target.closest('[data-campo-togli]')) riempiCampo({});
  }

  function avvia() {
    document.querySelectorAll('[data-dove-giochi]').forEach(inizia);
    document.addEventListener('click', togliCitta);
    document.addEventListener('campocitta:imposta', function (e) { riempiCampo(e.detail); });
    document.addEventListener('click', apriDaFuori);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avvia);
  else avvia();
})();
