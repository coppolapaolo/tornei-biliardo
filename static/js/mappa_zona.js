/* La mappa della zona sulla home pubblica (ADR-092).
 * Markup: templates/components/_vicino_a_te.html, macro `mappa`.
 *
 * La pagina arriva già con uno schema disegnato dal server (SVG: il cerchio
 * del raggio e i segnaposto), che basta da solo: senza JavaScript, o se
 * Leaflet non si carica, resta quello. Qui lo si sostituisce con la mappa
 * vera di OpenStreetMap, e se le tessere non arrivano restano comunque il
 * cerchio e i segnaposto sul fondo della mappa.
 *
 * Regole d'uso delle tessere: la mappa è ferma (niente trascinamento né
 * zoom), quindi si chiedono solo le tessere della vista; nessun
 * precaricamento; la citazione «© OpenStreetMap contributors» è sempre
 * visibile.
 *
 * I nomi delle sale entrano come testo, mai come HTML: arrivano da chi ha
 * registrato la sala.
 */
(function () {
  'use strict';

  function elemento(tag, classe, testo) {
    var el = document.createElement(tag);
    if (classe) el.className = classe;
    if (testo !== undefined && testo !== null) el.textContent = String(testo);
    return el;
  }

  // Il segnaposto: pieno col numero dei giocatori, pieno piccolo se ci gioca
  // qualcuno ma sono troppo pochi per dirlo, vuoto se non ci gioca nessuno.
  function icona(L, punto) {
    var radice = elemento('div', 'c7-mappa__punto');
    var grande = punto.si_gioca && punto.giocatori;
    var pin = elemento(
      'span',
      'c7-mappa__pin ' + (punto.si_gioca ? 'c7-mappa__pin--pieno' : 'c7-mappa__pin--vuoto') +
        (grande ? ' c7-mappa__pin--numero' : ''),
      grande ? punto.giocatori : ''
    );
    if (punto.etichetta) radice.appendChild(elemento('span', 'c7-mappa__data', punto.etichetta));
    radice.appendChild(pin);
    var lato = grande ? 40 : 22;
    return L.divIcon({
      html: radice,
      className: 'c7-mappa__icona',
      iconSize: [lato, lato],
      iconAnchor: [lato / 2, lato / 2]
    });
  }

  function disegna(box) {
    var L = window.L;
    var sorgente = box.querySelector('[data-mappa-dati]');
    var vera = box.querySelector('[data-mappa-vera]');
    if (!L || !sorgente || !vera) return null;
    var dati;
    try { dati = JSON.parse(sorgente.textContent); } catch (e) { return null; }
    if (!dati || !dati.centro) return null;

    vera.hidden = false;
    box.classList.add('is-viva');

    var mappa = L.map(vera, {
      zoomControl: false,
      attributionControl: false,
      dragging: false,
      touchZoom: false,
      scrollWheelZoom: false,
      doubleClickZoom: false,
      boxZoom: false,
      keyboard: false,
      // Zoom frazionario: il cerchio riempie la mappa invece di restare
      // piccolo nel mezzo per l'arrotondamento al livello intero.
      zoomSnap: 0.1
    });
    // Il cerchio del raggio, tutto dentro: la vista si fissa prima di
    // aggiungere qualunque livello (Leaflet li disegna solo a vista fissata).
    var riquadro = L.latLng(dati.centro).toBounds(dati.raggio_km * 2000);
    function inquadra() {
      mappa.invalidateSize();
      mappa.fitBounds(riquadro, { padding: [12, 12] });
    }
    inquadra();

    L.control.attribution({ prefix: false, position: 'bottomright' })
      .addAttribution('&copy; <a href="' + dati.copyright + '" rel="noopener">OpenStreetMap</a> contributors')
      .addTo(mappa);

    var tessere = L.tileLayer(dati.tessere, { maxZoom: dati.zoom_massimo, minZoom: 5 });
    var arrivate = 0;
    tessere.on('tileload', function () { arrivate++; box.classList.remove('senza-tessere'); });
    tessere.on('tileerror', function () { if (!arrivate) box.classList.add('senza-tessere'); });
    tessere.addTo(mappa);

    L.circle(dati.centro, {
      radius: dati.raggio_km * 1000,
      className: 'c7-mappa__raggio',
      interactive: false
    }).addTo(mappa);
    L.circleMarker(dati.centro, {
      radius: 6,
      className: 'c7-mappa__centro',
      interactive: false
    }).addTo(mappa);

    (dati.punti || []).forEach(function (p) {
      var segnaposto = L.marker([p.lat, p.lng], {
        icon: icona(L, p),
        keyboard: false,
        riseOnHover: true,
        title: '',
        // Sopra la sala della gara, poi quelle dove si gioca di più: un
        // numero non resta coperto da un segnaposto vuoto.
        zIndexOffset: (p.etichetta ? 10000 : 0) + (p.si_gioca ? 1000 : 0) + (p.giocatori || 0) * 10
      }).addTo(mappa);
      segnaposto.bindTooltip(elemento('span', '', p.nome), { direction: 'top', offset: [0, -14] });
    });

    // Dal telefono al computer la mappa cambia altezza: il cerchio deve
    // restare tutto dentro.
    if (window.ResizeObserver) new window.ResizeObserver(inquadra).observe(vera);
    return mappa;
  }

  function avvia() {
    document.querySelectorAll('[data-mappa-zona]').forEach(disegna);
  }

  window.c7MappaZona = { disegna: disegna };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', avvia);
  else avvia();
})();
