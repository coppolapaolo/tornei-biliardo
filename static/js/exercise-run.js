/* La cornice di esecuzione di un esercizio: i comandi (fase 5a).
 *
 * La pagina ha tre posti — il disegno, «come sta andando», i comandi — e
 * questo modulo muove solo il terzo. Il secondo **non lo disegna lui**: ogni
 * risposta del server porta `progress_html`, lo stesso pezzo già pronto, e qui
 * lo si sostituisce. Grafico e frasi hanno così un disegnatore solo, e nessun
 * testo tradotto viene composto nel browser.
 *
 * I due formati (verticale e tabellone orizzontale) mostrano gli **stessi**
 * comandi e gli **stessi** numeri: si lavora per selettore e non per id. Un id
 * si scrive una volta sola, e duplicarlo avrebbe fatto aggiornare un contatore
 * su due, in silenzio, a seconda dell'orientamento.
 *
 * La variante scelta la dice `exercise-variant.js`, che si carica prima.
 *
 * Dati e testi arrivano dai `data-*` di `[data-run]`; `csrfToken()` e
 * `showError()` sono quelli di `base.html`.
 */
(function () {
  'use strict';

  var root = document.querySelector('[data-run]');
  if (!root) return;

  var isPassFail = root.dataset.passFail === 'true';
  var maxScore = parseInt(root.dataset.maxScore, 10) || 0;
  var msg = {
    recording: root.dataset.msgRecording,
    undoError: root.dataset.msgUndoError,
    session: root.dataset.msgSession
  };

  function all(selector) {
    return Array.prototype.slice.call(document.querySelectorAll(selector));
  }
  function setText(selector, value) {
    all(selector).forEach(function (el) { el.textContent = value; });
  }
  function fail(message) {
    if (typeof window.showError === 'function') window.showError(message);
  }

  /* ---- La cifra ---------------------------------------------------------- */
  var score = 0;
  function showScore() {
    all('[data-score-display]').forEach(function (el) {
      // Nel formato verticale la cifra è un campo: si può anche digitare.
      if (el.tagName === 'INPUT') { el.value = String(score); return; }
      // La cifra che cambia sotto gli occhi salta; `c7ScorePop` anima solo se
      // il valore è cambiato davvero.
      if (window.c7ScorePop) window.c7ScorePop.segna(el, String(score));
      else el.textContent = String(score);
    });
  }

  all('input[data-score-display]').forEach(function (campo) {
    campo.addEventListener('focus', function () { campo.select(); });
    campo.addEventListener('change', function () {
      var scritto = Math.max(0, parseInt(campo.value, 10) || 0);
      score = maxScore ? Math.min(maxScore, scritto) : scritto;
      showScore();
    });
  });

  all('[data-score-step]').forEach(function (button) {
    button.addEventListener('click', function () {
      var next = score + parseInt(button.dataset.scoreStep, 10);
      if (next < 0) return;
      // Il tetto ferma il tastierino: è la stessa regola che il server
      // applica, portata dove l'errore si sta per fare.
      if (maxScore && next > maxScore) return;
      score = next;
      showScore();
    });
  });

  /* ---- Dopo ogni risposta ------------------------------------------------ */
  function redraw(data) {
    // `innerHTML` è voluto: il pezzo lo rende Jinja sul nostro server, con
    // l'autoescape acceso, quindi ciò che scrivono gli utenti (l'etichetta di
    // una variante) arriva già neutralizzato. Non ci passa altro.
    if (typeof data.progress_html === 'string') {
      all('[data-run-progress]').forEach(function (el) { el.innerHTML = data.progress_html; });
    }
    setText('[data-drill-count]', data.attempts_count);
    // Sui superato/non superato il secondo contatore mostra le riuscite, non
    // il record: «il tuo record è 1» non vuol dire niente.
    if (isPassFail) {
      if (data.passed_count !== undefined) setText('[data-drill-best]', data.passed_count);
    } else {
      var best = data.best_score;
      setText('[data-drill-best]', best === null || best === undefined ? '—' : best);
    }
    sulServer = data.attempts_count > 0;
    accendiAnnulla();
  }

  // C'è qualcosa da annullare se una prova è sul server, o se aspetta la rete.
  var sulServer = all('[data-undo]').some(function (b) { return !b.disabled; });
  function accendiAnnulla() {
    var spento = !sulServer && !window.c7Prove.quante(root.dataset.recordUrl);
    all('[data-undo]').forEach(function (b) { b.disabled = spento; });
  }

  var busy = false;
  function lock(locked) {
    busy = locked;
    // L'annulla lo governa `redraw`: spento finché non c'è niente da disfare.
    all('[data-outcome], [data-score], [data-record], [data-score-step]').forEach(function (b) {
      b.disabled = locked;
    });
  }

  /* A sessione scaduta `fetch` segue il 302 verso il login e consegna il 200 di
     quella pagina: HTML al posto del JSON. Stesso criterio di `polling.js` — il
     401, la risposta `redirected` — più il 200 che non è JSON, che è lo stesso
     fatto visto da un proxy che nasconde il redirect. */
  function sessioneScaduta(risposta) {
    if (risposta.status === 401 || risposta.redirected === true) return true;
    var tipo = risposta.headers && typeof risposta.headers.get === 'function'
      ? (risposta.headers.get('Content-Type') || '')
      : null;
    return risposta.ok === true && tipo !== null && tipo.indexOf('json') === -1;
  }

  function post(url, payload) {
    var options = {
      method: 'POST',
      headers: { 'X-CSRFToken': window.csrfToken(), 'X-Requested-With': 'XMLHttpRequest' }
    };
    if (payload) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(payload);
    }
    return window.fetch(url, options).then(function (r) {
      if (sessioneScaduta(r)) {
        var scaduta = new Error('session-expired');
        scaduta.sessioneScaduta = true;
        throw scaduta;
      }
      return r.json();
    });
  }

  /* Una prova passa sempre dalla coda di `prove-in-attesa.js`: se la rete manca
     resta lì e parte da sola quando torna. Il ridisegno arriva con l'evento,
     che la risposta sia di adesso o di una prova segnata dieci minuti fa. */
  function mostraAttesa() {
    var quante = window.c7Prove.quante(root.dataset.recordUrl);
    setText('[data-run-waiting-count]', quante);
    all('[data-run-waiting]').forEach(function (el) { el.hidden = !quante; });
    accendiAnnulla();
    tellDockHeight();
  }
  document.addEventListener('c7:prove-attesa', function () { if (!busy) mostraAttesa(); });
  document.addEventListener('c7:prova-risposta', function (e) {
    if (e.detail.recordUrl !== root.dataset.recordUrl) return;
    redraw(e.detail.dati);
  });

  function record(payload) {
    if (busy) return;
    lock(true);
    // L'etichetta torna com'era alla fine, comunque vada: lasciarla su
    // «Registro…» dopo un errore di rete direbbe che sta ancora salvando.
    var labels = all('[data-record-label]').map(function (el) { return [el, el.textContent]; });
    labels.forEach(function (pair) { pair[0].textContent = msg.recording; });

    // La variante scelta viaggia con ogni prova: resta accesa fra una e
    // l'altra, perché chi tira da destra ne fa dieci di fila da destra.
    var variant = window.c7Variante.id();
    if (variant) payload.variant_id = variant;

    window.c7Prove.registra(root.dataset.recordUrl, root.dataset.undoUrl, payload)
      .then(function (esito) {
        if (esito === 'sessione') fail(msg.session);
        score = 0;
        showScore();
        lock(false);
        labels.forEach(function (pair) { pair[0].textContent = pair[1]; });
        mostraAttesa();
      });
  }

  // Superato / non superato: un tocco, una prova. Niente conferma: la via
  // d'uscita è l'annulla, che sta accanto e costa un tocco anche lui.
  all('[data-outcome]').forEach(function (button) {
    button.addEventListener('click', function () {
      record({ passed: button.dataset.outcome === 'true' });
    });
  });
  // Il numero toccato è già la prova: stessa regola dell'esito qui sopra.
  all('[data-score]').forEach(function (button) {
    button.addEventListener('click', function () {
      record({ score: parseInt(button.dataset.score, 10) });
    });
  });
  all('[data-record]').forEach(function (button) {
    button.addEventListener('click', function () { record({ score: score }); });
  });

  all('[data-undo]').forEach(function (button) {
    button.addEventListener('click', function () {
      if (busy) return;
      // L'ultima può non essere ancora partita: allora si toglie dalla coda.
      if (window.c7Prove.annullaInAttesa(root.dataset.recordUrl)) return;
      lock(true);
      post(root.dataset.undoUrl, null).then(function (data) {
        if (!data.success) { fail(data.error || msg.undoError); return; }
        redraw(data);
      }).catch(function (e) {
        fail(e && e.sessioneScaduta && msg.session ? msg.session : msg.undoError);
      }).then(function () { lock(false); });
    });
  });

  /* ---- I comandi agganciati in basso ------------------------------------- */
  // Sotto lg i comandi stanno fissi al posto della nav: la loro altezza vera
  // va detta al CSS, perché il contenuto possa scorrere fin sopra.
  var dock = document.querySelector('[data-run-dock]');
  function tellDockHeight() {
    if (!dock) return;
    document.documentElement.style.setProperty('--c7-run-dock-h', dock.offsetHeight + 'px');
  }
  window.addEventListener('resize', tellDockHeight);

  showScore();
  mostraAttesa();
})();
