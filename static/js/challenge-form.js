/**
 * Il modulo dell'esercizio, in tre passi (nuovo.html) o in una pagina (form.html).
 *
 * Il modulo funziona anche senza questo file: tutto quello che fa qui è
 * comodità, tranne una cosa — il foglio «ha già delle prove». Il server si
 * rifiuta di salvare (409) finché non arriva una decisione; qui la si chiede
 * sopra il modulo com'è, così la foto appena scelta non va persa, e si
 * rispedisce lo stesso modulo con la risposta.
 */
(function () {
  'use strict';

  var form = document.querySelector('[data-challenge-form]');
  if (!form) return;
  var messages = window.challengeFormMessages || {};

  // ── il massimo riguarda solo gli esercizi a punteggio ────────────────────
  var maxRow = document.getElementById('maxScoreRow');
  var maxInput = document.getElementById('max_score');
  function syncMaxScore() {
    var chosen = form.querySelector('input[name="scoring_type"]:checked');
    var scored = !chosen || chosen.value === 'score';
    // `d-none` e non `hidden`: la riga è un `d-flex`, che vince su [hidden].
    maxRow.classList.toggle('d-none', !scored);
    // Colpo per colpo (ADR-066) si dice quanti colpi, non il massimo: quello
    // lo deriva il server dal bersaglio. La riga c'è solo se il disegno ne ha uno.
    // Colpo per colpo e con estrazione vogliono tutt'e due il numero di colpi;
    // solo la seconda vuole anche le liste e la scala.
    var modo = chosen ? chosen.value : '';
    var aColpi = modo === 'shots' || modo === 'draw';
    var shotsRow = document.getElementById('shotsCountRow');
    if (shotsRow) shotsRow.classList.toggle('d-none', !aColpi);
    var drawRows = document.getElementById('drawSpecRows');
    if (drawRows) drawRows.classList.toggle('d-none', modo !== 'draw');
    // Si svuota: un 15 scritto prima di cambiare idea resterebbe nel modulo,
    // invisibile, e tornerebbe a galla cambiando idea di nuovo.
    if (!scored) maxInput.value = '';
  }
  form.querySelectorAll('input[name="scoring_type"]').forEach(function (radio) {
    radio.addEventListener('change', syncMaxScore);
  });
  if (maxRow) syncMaxScore();

  // ── varianti: aggiungere e togliere righe ────────────────────────────────
  var variants = form.querySelector('[data-variants]');
  if (variants) {
    var template = variants.querySelector('[data-variant-template]');
    var addButton = variants.querySelector('[data-variant-add]');
    addButton.addEventListener('click', function () {
      var row = template.content.firstElementChild.cloneNode(true);
      variants.insertBefore(row, template);
      row.querySelector('input[name="variant_label"]').focus();
    });
    variants.addEventListener('click', function (event) {
      var remove = event.target.closest('[data-variant-remove]');
      if (remove) remove.closest('[data-variant-row]').remove();
    });
    // «È il disegno ribaltato»: la casella muove il campo nascosto, che è
    // quello che viaggia. Una casella non spuntata non si invia, e le liste
    // del modulo si disallineerebbero di una riga.
    variants.addEventListener('change', function (event) {
      var mirror = event.target.closest('[data-variant-mirror]');
      if (!mirror) return;
      var row = mirror.closest('[data-variant-row]');
      var field = row.querySelector('input[name="variant_mirrored"]');
      if (field) field.value = mirror.checked ? '1' : '0';
    });
  }

  // `data:` e non `blob:`, che la Content Security Policy del sito non ammette:
  // l'anteprima restava vuota e nessuno lo diceva.
  window.c7Anteprima = function (file, img) {
    var lettore = new FileReader();
    lettore.onload = function () { img.src = lettore.result; };
    lettore.readAsDataURL(file);
  };

  // ── anteprima della foto: senza, l'immagine sbagliata si scopre dopo ─────
  var imageInput = document.getElementById('image');
  var preview = document.getElementById('imagePreview');
  var current = document.getElementById('currentImage');
  if (imageInput && preview) {
    imageInput.addEventListener('change', function () {
      var file = imageInput.files && imageInput.files[0];
      preview.hidden = !file;
      if (current) current.hidden = !!file;
      if (file) window.c7Anteprima(file, preview.querySelector('img'));
    });
  }

  // ── i numeri che si toccano: vuoto più uno fa uno ────────────────────────
  form.addEventListener('click', function (event) {
    var tasto = event.target.closest('[data-meno], [data-piu]');
    if (!tasto) return;
    var campo = document.getElementById(tasto.dataset.meno || tasto.dataset.piu);
    var minimo = parseInt(campo.min, 10) || 0;
    var massimo = parseInt(campo.max, 10) || 999;
    var adesso = parseInt(campo.value, 10);
    var nuovo = isNaN(adesso) ? minimo : adesso + (tasto.dataset.piu ? 1 : -1);
    campo.value = Math.max(minimo, Math.min(massimo, nuovo));
    campo.dispatchEvent(new Event('input', { bubbles: true }));
  });

  // ── salvare, e la domanda quando ci sono già delle prove ─────────────────
  var sheetEl = document.getElementById('evidenceSheet');
  function openSheet(payload) {
    if (!sheetEl) return false;
    if (payload) {
      sheetEl.querySelector('[data-evidence-title]').textContent = payload.title || '';
      sheetEl.querySelector('[data-evidence-text]').textContent = payload.text || '';
    }
    if (window.bootstrap && window.bootstrap.Modal) {
      window.bootstrap.Modal.getOrCreateInstance(sheetEl).show();
    } else {
      sheetEl.classList.add('show');
      sheetEl.style.display = 'block';
    }
    return true;
  }

  function fail(text) {
    if (typeof window.showError === 'function') window.showError(text);
    else window.alert(text);
  }

  var sending = false;
  function send() {
    if (sending) return;
    sending = true;
    var headers = { 'X-Requested-With': 'XMLHttpRequest' };
    if (typeof window.csrfToken === 'function') headers['X-CSRFToken'] = window.csrfToken();
    return fetch(form.getAttribute('action') || window.location.href, {
      method: 'POST',
      headers: headers,
      body: new FormData(form)
    })
      .then(function (response) {
        return response.json().then(function (body) { return { status: response.status, body: body }; });
      })
      .then(function (result) {
        sending = false;
        if (result.body && result.body.success) {
          form.dispatchEvent(new CustomEvent('esercizio:salvato'));
          window.location.href = result.body.redirect_url;
        } else if (result.status === 409 && result.body && result.body.needs_decision) {
          if (!openSheet(result.body)) fail(result.body.title);
        } else {
          fail((result.body && result.body.error) || messages.saveFailed);
        }
      })
      .catch(function () {
        sending = false;
        fail(messages.saveFailed);
      });
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    var then = event.submitter && event.submitter.dataset ? event.submitter.dataset.then : '';
    form.elements.then.value = then || '';
    // Ogni invio dal pulsante riparte da «chiedi»: la decisione vale solo per
    // il salvataggio su cui è stata presa.
    form.elements.on_evidence.value = '';
    send();
  });

  if (sheetEl) {
    sheetEl.querySelectorAll('[data-evidence-choice]').forEach(function (button) {
      button.addEventListener('click', function () {
        form.elements.on_evidence.value = button.dataset.evidenceChoice;
        send();
      });
    });
    if (form.dataset.decisionOpen) openSheet(null);
  }
})();
