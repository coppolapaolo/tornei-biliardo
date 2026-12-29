/**
 * Un esercizio nuovo in tre passi (templates/challenge/nuovo.html).
 *
 * Tre cose: il giro fra i passi, la bozza che si salva da sola nel browser, e
 * il disegno che al momento di pubblicare diventa un'immagine dentro il modulo.
 * L'invio resta di `challenge-form.js`, che va caricato **dopo**: qui si può
 * ancora fermarlo.
 */
(function () {
  'use strict';

  var pagina = document.querySelector('[data-nuovo]');
  var tavolo = window.DrillBuilder;
  if (!pagina || !tavolo) return;

  var form = document.getElementById('challengeForm');
  var parole = window.nuovoEsercizio || {};
  var PASSI = ['disegna', 'racconta', 'conta'];
  var uno = function (sel, dove) { return (dove || pagina).querySelector(sel); };
  var tutti = function (sel, dove) { return Array.prototype.slice.call((dove || pagina).querySelectorAll(sel)); };
  function avvisa(testo) { if (window.showError) window.showError(testo); }

  // ── la foto, al posto del disegno ────────────────────────────────────────
  var campoFoto = document.getElementById('image');
  function haFoto() { return !!(campoFoto.files && campoFoto.files.length); }
  function mostraFoto() {
    uno('[data-tavolo]').hidden = haFoto();
    uno('[data-foto]').hidden = !haFoto();
    if (haFoto()) window.c7Anteprima(campoFoto.files[0], uno('[data-foto-img]'));
    else misura();
    aggiorna();
  }
  campoFoto.addEventListener('change', mostraFoto);
  function togliFoto() { campoFoto.value = ''; mostraFoto(); }
  uno('[data-torna-disegno]').addEventListener('click', togliFoto);

  // ── il disegno come immagine: si prepara quando si lascia il tavolo ──────
  var immagine = null;
  var scena = '';
  function scenaDiAdesso() { return JSON.stringify(tavolo.scene()); }
  function prepara() {
    if (haFoto()) {
      window.c7Anteprima(campoFoto.files[0], uno('[data-anteprima]'));
      return Promise.resolve(true);
    }
    var adesso = scenaDiAdesso();
    if (immagine && scena === adesso) return Promise.resolve(true);
    return new Promise(function (fatto) {
      tavolo.png(2, function (blob) {
        immagine = blob;
        scena = adesso;
        if (blob) window.c7Anteprima(blob, uno('[data-anteprima]'));
        fatto(!!blob);
      });
    });
  }
  form.addEventListener('formdata', function (event) {
    if (haFoto() || !immagine) return;
    event.formData.set('diagram_scene', scena);
    event.formData.set('image', immagine, 'disegno.jpg');
  });

  // ── come si conta: quello che il disegno sa già ──────────────────────────
  var massimo = document.getElementById('max_score');
  var contate = true; // finché chi scrive non decide un numero suo
  function modo() { return uno('input[name="scoring_type"]:checked').value; }
  function mancaBersaglio() { return modo() === 'shots' && (haFoto() || !tavolo.bersaglio()); }
  function aggiorna() {
    var bilie = haFoto() ? 0 : tavolo.numerate();
    if (contate && modo() === 'score') massimo.value = bilie || '';
    uno('[data-dal-disegno]').hidden = !(contate && bilie);
    uno('[data-manca-bersaglio]').hidden = !mancaBersaglio();
    pagina.classList.toggle('is-vuoto', tavolo.isEmpty());
  }
  massimo.addEventListener('input', function () { contate = false; aggiorna(); });
  tutti('input[name="scoring_type"]').forEach(function (radio) {
    // Dopo `challenge-form.js`, che cambiando modo svuota il massimo.
    radio.addEventListener('change', function () { setTimeout(aggiorna, 0); });
  });

  // ── i tre passi ──────────────────────────────────────────────────────────
  var passo = 'disegna';
  var ritorno = null; // chi è venuto a mettere il bersaglio torna da dove veniva
  function misura() { window.dispatchEvent(new Event('resize')); }
  function manca(verso) {
    var fin = PASSI.indexOf(verso);
    if (fin > 0 && !haFoto() && tavolo.isEmpty()) return ['disegna', parole.tavoloVuoto];
    if (fin > 1 && !form.elements.description.value.trim()) return ['racconta', parole.senzaIstruzioni];
    if (verso === 'pubblica') {
      var primo = manca('conta');
      if (primo) return primo;
      if (mancaBersaglio()) return ['conta', parole.senzaBersaglio];
    }
    return null;
  }
  function mostra(verso) {
    passo = verso;
    pagina.dataset.passo = verso;
    tutti('.c7-passi [data-vai]').forEach(function (b, i) {
      b.classList.toggle('is-fatto', i < PASSI.indexOf(verso));
      if (b.dataset.vai === verso) b.setAttribute('aria-current', 'step');
      else b.removeAttribute('aria-current');
    });
    aggiorna();
    window.scrollTo(0, 0);
    if (verso === 'disegna') misura();
    else prepara();
    salva();
  }
  function vai(verso) {
    if (verso === passo) return;
    var fermo = manca(verso);
    if (fermo) {
      avvisa(fermo[1]);
      if (fermo[0] === passo) {
        if (passo === 'racconta') form.elements.description.focus();
        return;
      }
      verso = fermo[0];
    }
    history.pushState({ passo: verso }, '');
    mostra(verso);
  }
  history.replaceState({ passo: passo }, '');
  window.addEventListener('popstate', function (event) {
    if (event.state && event.state.passo) mostra(event.state.passo);
  });
  pagina.addEventListener('click', function (event) {
    var b = event.target.closest('[data-vai], [data-avanti]');
    if (!b) return;
    var verso = b.dataset.vai || b.dataset.avanti;
    if (b.dataset.avanti && passo === 'disegna' && ritorno) verso = ritorno;
    if (passo === 'disegna') ritorno = null;
    vai(verso);
  });
  uno('[data-metti-bersaglio]').addEventListener('click', function () {
    togliFoto();
    vai('disegna');
    ritorno = 'conta';
    tavolo.strumento('target');
  });

  // ── la bozza ─────────────────────────────────────────────────────────────
  var CHIAVE = 'esercizio-nuovo:' + pagina.dataset.utente;
  var FUORI = ['csrf_token', 'on_evidence', 'then', 'image', 'diagram_scene'];
  var ripresa = uno('[data-ripresa]');
  var stato = document.querySelector('[data-stato-bozza]');
  var statoVuoto = stato ? stato.textContent : '';
  var pubblicato = false;
  var attesa = null;
  function campi() {
    var lista = [];
    new FormData(form).forEach(function (valore, nome) {
      if (FUORI.indexOf(nome) === -1) lista.push([nome, valore]);
    });
    return lista;
  }
  function scritta() {
    return !tavolo.isEmpty() || !!form.elements.title.value.trim() || !!form.elements.description.value.trim();
  }
  function salva() {
    clearTimeout(attesa);
    attesa = null;
    if (pubblicato || !scritta()) return;
    try {
      localStorage.setItem(CHIAVE, JSON.stringify({
        scena: tavolo.scene(), campi: campi(), passo: passo, contate: contate
      }));
      if (stato) stato.textContent = window.matchMedia('(max-width: 991.98px)').matches ? parole.bozzaTelefono : parole.bozzaComputer;
    } catch (e) { /* browser senza memoria: si lavora lo stesso, senza bozza */ }
  }
  function salvaFraPoco() { clearTimeout(attesa); attesa = setTimeout(salva, 400); }
  function dimentica() {
    clearTimeout(attesa);
    try { localStorage.removeItem(CHIAVE); } catch (e) { /* come sopra */ }
  }
  function letta() {
    try { return JSON.parse(localStorage.getItem(CHIAVE)); } catch (e) { return null; }
  }
  function riempi(lista) {
    tutti('[data-variant-row]', form).forEach(function (r) { r.remove(); });
    tutti('input[type="checkbox"][name]', form).forEach(function (c) { c.checked = false; });
    var perNome = {};
    lista.forEach(function (voce) { (perNome[voce[0]] = perNome[voce[0]] || []).push(voce[1]); });
    (perNome.variant_label || []).forEach(function (nome, i) {
      var riga = uno('[data-variant-template]', form).content.firstElementChild.cloneNode(true);
      riga.querySelector('[name="variant_label"]').value = nome;
      var specchiata = (perNome.variant_mirrored || [])[i] === '1';
      riga.querySelector('[name="variant_mirrored"]').value = specchiata ? '1' : '0';
      riga.querySelector('[data-variant-mirror]').checked = specchiata;
      uno('[data-variants]', form).insertBefore(riga, uno('[data-variant-template]', form));
    });
    Object.keys(perNome).forEach(function (nome) {
      if (nome.indexOf('variant_') === 0) return;
      tutti('[name="' + nome + '"]', form).forEach(function (campo) {
        if (campo.type === 'checkbox' || campo.type === 'radio') campo.checked = perNome[nome].indexOf(campo.value) !== -1;
        else campo.value = perNome[nome][0];
      });
    });
    // Gli altri script guardano `change`: abilità al completo, righe del modo.
    tutti('input:checked', form).forEach(function (c) { c.dispatchEvent(new Event('change', { bubbles: true })); });
    // I ripiegati con dentro qualcosa si aprono, o non si saprebbe che c'è.
    tutti('details', form).forEach(function (d) {
      d.open = tutti('input[type="text"], input[type="radio"]:checked', d).some(function (c) { return !!c.value; });
    });
  }
  function riprendi(bozza) {
    if (!tavolo.load(bozza.scena || { items: [] })) return;
    contate = false;
    riempi(bozza.campi || []);
    contate = bozza.contate !== false;
    immagine = null;
    var verso = PASSI.indexOf(bozza.passo) > 0 && !manca(bozza.passo) ? bozza.passo : 'disegna';
    mostra(verso);
  }
  var vuoti = campi();
  function daCapo() {
    var bozza = letta();
    dimentica();
    campoFoto.value = '';
    tavolo.nuovo();
    contate = true;
    riempi(vuoti);
    mostraFoto();
    mostra('disegna');
    if (stato) stato.textContent = statoVuoto;
    return bozza;
  }
  var cancellata = null;
  function banda(testo, siAnnulla) {
    uno('[data-ripresa-testo]').textContent = testo;
    uno('[data-ricomincia]').hidden = siAnnulla;
    uno('[data-ripristina]').hidden = !siAnnulla;
    ripresa.hidden = false;
    misura();
  }
  uno('[data-ricomincia]').addEventListener('click', function () {
    salva();
    cancellata = daCapo();
    banda(parole.cancellata, true);
  });
  uno('[data-ripristina]').addEventListener('click', function () {
    if (cancellata) riprendi(cancellata);
    ripresa.hidden = true;
    misura();
  });
  uno('[data-ripresa-chiudi]').addEventListener('click', function () { ripresa.hidden = true; misura(); });

  // ── pubblicare: prima si controlla, poi si aspetta l'immagine ────────────
  var controllato = false;
  form.addEventListener('submit', function (event) {
    if (controllato) { controllato = false; return; }
    event.preventDefault();
    event.stopImmediatePropagation();
    var fermo = manca('pubblica');
    if (fermo) {
      avvisa(fermo[1]);
      if (fermo[0] !== passo) vai(fermo[0]);
      return;
    }
    prepara().then(function (pronta) {
      if (!pronta) { avvisa(parole.immagineFallita); return; }
      // Con l'immagine già pronta si arriva qui dentro il primo invio, e un
      // `requestSubmit` annidato il browser lo ignora senza dirlo.
      setTimeout(function () { controllato = true; form.requestSubmit(); }, 0);
    });
  });
  form.addEventListener('esercizio:salvato', function () { pubblicato = true; dimentica(); });

  uno('[data-provalo]').addEventListener('click', function () {
    if (!window.ProvaEsercizio) return;
    if (mancaBersaglio()) { avvisa(parole.senzaBersaglio); return; }
    window.ProvaEsercizio.apri({
      titolo: form.elements.title.value.trim() || parole.senzaNome,
      testo: form.elements.description.value.trim(),
      modo: modo(),
      massimo: parseInt(massimo.value, 10) || null,
      colpi: parseInt(form.elements.shots_count.value, 10) || 10,
      liste: form.elements.draw_sources.value,
      esiti: form.elements.draw_outcomes.value,
      bersaglio: haFoto() ? null : tavolo.bersaglio(),
      figura: haFoto() ? null : tavolo.figura(),
      foto: haFoto() ? uno('[data-anteprima]').src : null,
      parole: parole
    });
  });

  // ── si comincia ──────────────────────────────────────────────────────────
  document.addEventListener('disegno:cambiato', function () { aggiorna(); salvaFraPoco(); });
  form.addEventListener('input', salvaFraPoco);
  form.addEventListener('change', salvaFraPoco);
  window.addEventListener('pagehide', function () { if (attesa) salva(); });

  document.addEventListener('DOMContentLoaded', function () {
    var bozza = letta();
    tavolo.nuovo();
    if (bozza && bozza.scena) {
      riprendi(bozza);
      banda(parole.ripresa, false);
    }
    aggiorna();
  });
})();
