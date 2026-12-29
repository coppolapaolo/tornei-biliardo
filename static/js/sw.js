/* Il service worker degli avvisi (ADR-114).
 *
 * Fa due cose: mostra l'avviso che arriva e apre la pagina giusta quando lo si
 * tocca. Non intercetta le richieste e non tiene pagine in memoria: una copia
 * vecchia di un punteggio sarebbe peggio di nessuna pagina.
 *
 * Sta in static/js ma si serve da /sw.js: un service worker vale solo per gli
 * indirizzi sotto il proprio.
 */
'use strict';

self.addEventListener('push', function (evento) {
  // iPhone toglie il permesso a chi riceve un messaggio e non mostra niente:
  // anche un contenuto illeggibile diventa un avviso.
  var dati = {};
  try { dati = evento.data.json(); } catch (e) { /* si mostra il minimo */ }
  evento.waitUntil(self.registration.showNotification(dati.titolo || 'Tornei Biliardo', {
    body: dati.testo || '',
    icon: '/static/img/app/icon-192.png',
    tag: dati.segno,
    data: { url: dati.url || '/player/notifications' }
  }));
});

self.addEventListener('notificationclick', function (evento) {
  evento.notification.close();
  var url = new URL(evento.notification.data.url, self.location.origin).href;
  evento.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (finestre) {
      // Una finestra già aperta potrebbe avere un modulo a metà, ma due copie
      // dell'app sul telefono confondono di più: si riusa quella davanti.
      var visibile = finestre.filter(function (f) { return f.visibilityState === 'visible'; })[0];
      if (!visibile) return self.clients.openWindow(url);
      return visibile.focus().then(function (f) { return f.navigate(url); })
        .catch(function () { return self.clients.openWindow(url); });
    })
  );
});

self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (evento) { evento.waitUntil(self.clients.claim()); });
