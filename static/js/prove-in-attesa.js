/* Le prove che aspettano la rete (ADR-110).
 *
 * Nelle sale il segnale va e viene. Ogni prova registrata entra prima in una
 * coda del browser e ne esce solo quando il server ha risposto: se la rete non
 * c'è resta lì, e parte da sola quando torna, anche da un'altra pagina.
 *
 * Una richiesta persa non dice se il server l'aveva già ricevuta. Per questo
 * ogni prova porta una chiave scelta qui: rispedirla non la registra due volte.
 * E porta la sua età, non la sua ora: l'orologio del telefono può essere
 * sbagliato, il tempo passato no.
 *
 * Chi mostra le prove ascolta due eventi su `document`:
 *   c7:prova-risposta  { recordUrl, dati }   il server ha registrato o annullato
 *   c7:prove-attesa    {}                    è cambiato quante ne aspettano
 */
(function () {
  'use strict';

  var io = document.currentScript;
  var testi = (io && io.dataset) || {};
  // La coda è della persona, non del telefono: due account sullo stesso
  // browser non si scambiano le prove.
  var CHIAVE = 'c7-prove-in-attesa:' + (testi.persona || '');
  var ATTESA_MASSIMA_MS = 8000;
  var RIPROVA_OGNI_MS = 20000;
  var SCADENZA_MS = 30 * 24 * 3600 * 1000;

  // Dove il browser nega la memoria locale (finestra privata) la coda vive
  // finché vive la pagina: meglio di niente.
  var riserva = [];
  function leggi() {
    var lista = riserva;
    try { lista = JSON.parse(window.localStorage.getItem(CHIAVE)) || []; } catch (e) { /* riserva */ }
    return lista.filter(function (v) { return Date.now() - v.at < SCADENZA_MS; });
  }
  function scrivi(lista) {
    riserva = lista;
    try { window.localStorage.setItem(CHIAVE, JSON.stringify(lista)); } catch (e) { /* riserva */ }
    annuncia('c7:prove-attesa', {});
  }
  function cambia(chiave, come) {
    scrivi(leggi().map(function (v) { return v.chiave === chiave ? come(v) : v; }).filter(Boolean));
  }
  function trova(chiave) {
    return leggi().filter(function (v) { return v.chiave === chiave; })[0];
  }
  function annuncia(nome, dettaglio) {
    document.dispatchEvent(new window.CustomEvent(nome, { detail: dettaglio }));
  }
  function nuovaChiave() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 14);
  }
  function mostraErrore(testo) {
    if (testo && typeof window.showError === 'function') window.showError(testo);
  }

  /* ---- Una spedizione ----------------------------------------------------- */
  // Risolve sempre, in uno di quattro modi: `fatta`, `rifiutata` (il server ha
  // letto e detto no), `sessione` (bisogna rientrare), `rete` (tutto il resto:
  // si riprova).
  function chiedi(url, corpo) {
    var stop = window.AbortController ? new window.AbortController() : null;
    var sveglia = window.setTimeout(function () { if (stop) stop.abort(); }, ATTESA_MASSIMA_MS);
    var opzioni = {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': window.csrfToken(),
        'X-Requested-With': 'XMLHttpRequest'
      },
      body: JSON.stringify(corpo)
    };
    if (stop) opzioni.signal = stop.signal;
    return window.fetch(url, opzioni).then(function (r) {
      var tipo = (r.headers && r.headers.get && r.headers.get('Content-Type')) || '';
      // A sessione scaduta `fetch` segue il 302 verso il login e consegna il
      // 200 di quella pagina. Il 400 in HTML è il token non più buono.
      if (r.status === 401 || r.redirected || (r.status < 500 && r.status !== 404 && tipo.indexOf('json') === -1)) {
        return { esito: 'sessione' };
      }
      if (r.status >= 500 || r.status === 429) return { esito: 'rete' };
      if (r.status === 404) return { esito: 'rifiutata', errore: testi.msgError };
      return r.json().then(function (dati) {
        return dati.success
          ? { esito: 'fatta', dati: dati }
          : { esito: 'rifiutata', errore: dati.error || testi.msgError };
      });
    }).catch(function () {
      return { esito: 'rete' };
    }).then(function (risposta) {
      window.clearTimeout(sveglia);
      return risposta;
    });
  }

  function spedisciUna(voce) {
    if (voce.annullata) return chiedi(voce.undoUrl, { client_key: voce.chiave });
    cambia(voce.chiave, function (v) { v.tentata = true; return v; });
    return chiedi(voce.recordUrl, Object.assign({}, voce.prova, {
      client_key: voce.chiave,
      age_ms: Math.max(0, Date.now() - voce.at)
    }));
  }

  /* ---- La coda: in ordine, una alla volta --------------------------------- */
  var inCorso = null;
  function spedisci() {
    if (!inCorso) {
      inCorso = prossima().then(function (esito) { inCorso = null; return esito; });
    }
    return inCorso;
  }
  function prossima() {
    var voce = leggi()[0];
    if (!voce) return Promise.resolve('fatta');
    return spedisciUna(voce).then(function (risposta) {
      if (risposta.esito === 'rete' || risposta.esito === 'sessione') return risposta.esito;
      // Annullata mentre era in viaggio: resta in coda, e il giro dopo la toglie.
      var ora = trova(voce.chiave);
      if (ora && ora.annullata && !voce.annullata && risposta.esito === 'fatta') return prossima();
      cambia(voce.chiave, function () { return null; });
      if (risposta.esito === 'fatta') {
        annuncia('c7:prova-risposta', { recordUrl: voce.recordUrl, dati: risposta.dati });
      } else {
        mostraErrore(risposta.errore);
      }
      return prossima();
    });
  }

  window.c7Prove = {
    /* Mette in coda e spedisce. La promessa dice quando si può segnare la
       prossima: subito, se la rete già mancava; altrimenti a risposta avuta. */
    registra: function (recordUrl, undoUrl, prova) {
      var giaInAttesa = leggi().length > 0;
      scrivi(leggi().concat({
        chiave: nuovaChiave(), at: Date.now(), recordUrl: recordUrl, undoUrl: undoUrl, prova: prova
      }));
      var invio = spedisci();
      if (giaInAttesa || window.navigator.onLine === false) return Promise.resolve('attesa');
      return invio;
    },
    /* Toglie l'ultima prova ancora in coda di quell'esercizio. Falso se non ce
       n'è: l'ultima è sul server, e si annulla là. */
    annullaInAttesa: function (recordUrl) {
      var sue = leggi().filter(function (v) { return v.recordUrl === recordUrl && !v.annullata; });
      var ultima = sue[sue.length - 1];
      if (!ultima) return false;
      cambia(ultima.chiave, function (v) {
        // Mai partita: basta dimenticarla. Partita senza risposta: il server
        // potrebbe averla, e bisogna dirglielo.
        if (!v.tentata) return null;
        v.annullata = true;
        return v;
      });
      spedisci();
      return true;
    },
    quante: function (recordUrl) {
      return leggi().filter(function (v) { return v.recordUrl === recordUrl && !v.annullata; }).length;
    }
  };

  function seServe() { if (leggi().length) spedisci(); }
  window.addEventListener('online', seServe);
  window.setInterval(seServe, RIPROVA_OGNI_MS);
  seServe();
})();
