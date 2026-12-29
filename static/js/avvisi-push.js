/* Gli avvisi sul telefono: chiederli, spegnerli, tenerli allineati (ADR-114).
 *
 * Ogni riquadro `[data-avvisi]` contiene un blocco `[data-quando="..."]` per
 * ciascuno stato possibile, e qui si mostra quello vero:
 *   installa  iPhone nel browser: prima va aggiunta alla schermata Home
 *   spento    si può accendere
 *   acceso    questo dispositivo riceve gli avvisi
 *   negato    il permesso è stato rifiutato, si cambia nelle impostazioni
 *   mancante  il browser non sa farlo
 * Uno stato senza blocco lascia il riquadro nascosto.
 *
 * Il permesso si chiede solo toccando «Attiva»: chiesto all'apertura si
 * rifiuta d'istinto, e il browser non lo lascia richiedere.
 */
(function () {
  'use strict';

  var io = document.currentScript;
  var dati = (io && io.dataset) || {};
  var RIMANDATO = 'c7-avvisi-rimandati';
  var GIORNI_DI_SILENZIO = 30;

  function eIPhone() {
    var n = window.navigator;
    // iPad si presenta come un Mac, ma i Mac non hanno lo schermo a tocco.
    return /iPhone|iPad|iPod/.test(n.userAgent) ||
      (/Macintosh/.test(n.userAgent) && n.maxTouchPoints > 1);
  }
  function eInstallata() {
    return window.navigator.standalone === true ||
      window.matchMedia('(display-mode: standalone)').matches;
  }
  function saRicevere() {
    return 'serviceWorker' in window.navigator && 'PushManager' in window && 'Notification' in window;
  }

  function iscrizione() {
    return window.navigator.serviceWorker.getRegistration('/').then(function (r) {
      return r ? r.pushManager.getSubscription() : null;
    });
  }
  function stato() {
    if (!saRicevere()) return Promise.resolve(eIPhone() && !eInstallata() ? 'installa' : 'mancante');
    if (window.Notification.permission === 'denied') return Promise.resolve('negato');
    return iscrizione().then(function (i) { return i ? 'acceso' : 'spento'; });
  }

  function chiedi(url, corpo) {
    return window.fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': window.csrfToken(),
        'X-Requested-With': 'XMLHttpRequest'
      },
      body: JSON.stringify(corpo || {})
    }).then(function (r) {
      return r.json().then(function (risposta) {
        if (!r.ok) throw new Error(risposta.error || dati.msgErrore);
        return risposta;
      }, function () { throw new Error(dati.msgErrore); });
    });
  }

  function inByte(base64url) {
    var testo = window.atob(base64url.replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(testo, function (c) { return c.charCodeAt(0); });
  }
  function iscrivi(registrazione) {
    var opzioni = { userVisibleOnly: true, applicationServerKey: inByte(dati.chiave) };
    return registrazione.pushManager.subscribe(opzioni).catch(function (errore) {
      // Un'iscrizione fatta con una chiave precedente del server: si rifà.
      if (errore.name !== 'InvalidStateError') throw errore;
      return registrazione.pushManager.getSubscription()
        .then(function (vecchia) { return vecchia.unsubscribe(); })
        .then(function () { return registrazione.pushManager.subscribe(opzioni); });
    });
  }

  function accendi() {
    // Per prima la domanda: Safari la ammette solo dentro il tocco.
    return window.Notification.requestPermission().then(function (permesso) {
      if (permesso !== 'granted') return null;
      return window.navigator.serviceWorker.register('/sw.js')
        .then(function () { return window.navigator.serviceWorker.ready; })
        .then(iscrivi)
        .then(function (i) {
          return chiedi(dati.urlRegistra, i.toJSON()).catch(function (errore) {
            // Senza il server l'iscrizione non serve, e la pagina direbbe «acceso».
            return i.unsubscribe().then(function () { throw errore; });
          });
        });
    });
  }
  function spegni() {
    return chiedi(dati.urlDimentica).then(iscrizione).then(function (i) { return i && i.unsubscribe(); });
  }

  // Chi esce e rientra, o entra dopo un altro sullo stesso telefono, ha ancora
  // il permesso del browser ma il server non lo sa più.
  function riallinea() {
    if (dati.registrato || !saRicevere() || window.Notification.permission !== 'granted') return;
    iscrizione().then(function (i) { return i && chiedi(dati.urlRegistra, i.toJSON()); })
      .catch(function () { /* ci riprova la prossima pagina */ });
  }

  function rimandato() {
    try {
      return Date.now() - Number(window.localStorage.getItem(RIMANDATO)) < GIORNI_DI_SILENZIO * 24 * 3600 * 1000;
    } catch (e) { return false; }
  }
  function rimanda() {
    try { window.localStorage.setItem(RIMANDATO, String(Date.now())); } catch (e) { /* solo per ora */ }
  }

  function mostra(riquadro) {
    return stato().then(function (quale) {
      var trovato = false;
      riquadro.querySelectorAll('[data-quando]').forEach(function (blocco) {
        blocco.hidden = blocco.dataset.quando !== quale;
        trovato = trovato || !blocco.hidden;
      });
      riquadro.hidden = !trovato || ('invito' in riquadro.dataset && rimandato());
    });
  }
  function mostraTutti() {
    return Promise.all(Array.prototype.map.call(document.querySelectorAll('[data-avvisi]'), mostra));
  }

  var AZIONI = {
    accendi: accendi,
    spegni: spegni,
    prova: function () {
      return chiedi(dati.urlProva).then(function (r) { window.showSuccess(r.message); });
    },
    rimanda: function () { rimanda(); return Promise.resolve(); }
  };
  document.addEventListener('click', function (evento) {
    var tasto = evento.target.closest('[data-avvisi-azione]');
    if (!tasto) return;
    tasto.disabled = true;
    AZIONI[tasto.dataset.avvisiAzione]()
      .catch(function (errore) {
        // Gli errori del browser sono in inglese e tecnici: si mostrano i nostri.
        window.showError(errore.constructor === Error ? errore.message : dati.msgErrore);
      })
      .then(mostraTutti)
      .then(function () { tasto.disabled = false; });
  });

  mostraTutti();
  riallinea();
})();
