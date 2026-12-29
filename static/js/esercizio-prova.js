/**
 * «Provalo»: l'esercizio come lo vedrà chi lo fa, prima di pubblicarlo.
 *
 * Gira tutto nella pagina e non manda niente al server: l'esercizio non esiste
 * ancora, e una prova finta fra quelle vere sarebbe un dato sbagliato. I punti
 * di un colpo seguono la stessa regola di `models/challenge/target.py`.
 */
(function () {
  'use strict';

  /** I punti del bersaglio nel punto toccato: sulla riga vale l'anello esterno. */
  function puntiIn(bersaglio, x, y) {
    if (bersaglio.type === 'zone') {
      var dentro = Math.abs(x - bersaglio.x) < bersaglio.w / 2 && Math.abs(y - bersaglio.y) < bersaglio.h / 2;
      return dentro ? bersaglio.value : 0;
    }
    var anello = Math.floor(Math.hypot(x - bersaglio.x, y - bersaglio.y) / bersaglio.step);
    return anello < bersaglio.values.length ? bersaglio.values[anello] : 0;
  }

  function righe(testo) {
    return (testo || '').split('\n').map(function (r) { return r.trim(); }).filter(Boolean);
  }
  /** «nome: voce | voce» — una lista per riga. */
  function liste(testo) {
    return righe(testo).map(function (riga) {
      var due = riga.split(':');
      return (due.length > 1 ? due.slice(1).join(':') : riga).split('|')
        .map(function (v) { return v.trim(); }).filter(Boolean);
    }).filter(function (voci) { return voci.length; });
  }
  /** «nome = punti» — un esito per riga. */
  function esiti(testo) {
    return righe(testo).map(function (riga) {
      var m = riga.match(/^(.*)=\s*(\d+)\s*$/);
      return m && { nome: m[1].trim(), punti: parseInt(m[2], 10) };
    }).filter(Boolean);
  }

  var SVG = 'http://www.w3.org/2000/svg';

  function apri(o) {
    var d = document.querySelector('[data-prova]');
    var q = function (nome) { return d.querySelector('[data-prova-' + nome + ']'); };
    var fatti = q('fatti');
    var comandi = q('comandi');
    var p = o.parole;
    var prove = [];

    function bottone(testo, classe, fatto) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = classe;
      b.textContent = testo;
      b.addEventListener('click', fatto);
      return b;
    }
    function domanda(testo) {
      var s = document.createElement('p');
      s.className = 'c7-provalo__domanda';
      s.textContent = testo;
      return s;
    }
    function segna(etichetta, punti) {
      prove.push(punti);
      var s = document.createElement('span');
      s.className = 'c7-provalo__fatto' + (punti ? '' : ' is-zero');
      s.textContent = etichetta;
      if (prove.length === 1) fatti.replaceChildren();
      fatti.appendChild(s);
    }
    function somma() { return prove.reduce(function (a, b) { return a + b; }, 0); }
    function fine() {
      comandi.replaceChildren(domanda(p.totale + ': ' + somma()),
        bottone(p.daCapo, 'btn btn-secondary', comincia));
    }

    var modi = {
      score: function () {
        var riga = document.createElement('div');
        riga.className = 'c7-provalo__numeri';
        var fino = Math.min(o.massimo || 15, 30);
        for (var n = 0; n <= fino; n++) (function (quante) {
          riga.appendChild(bottone(String(quante), 'c7-provalo__numero', function () { segna(String(quante), quante); }));
        })(n);
        comandi.replaceChildren(domanda(p.quanteNeHai), riga);
      },
      pass_fail: function () {
        var riga = document.createElement('div');
        riga.className = 'c7-duo';
        riga.append(bottone(p.nonRiuscito, 'btn btn-danger', function () { segna('✗', 0); }),
          bottone(p.riuscito, 'btn btn-success', function () { segna('✓', 1); }));
        comandi.replaceChildren(riga);
      },
      shots: function () { comandi.replaceChildren(domanda(p.tocca)); },
      draw: function () {
        var daCui = liste(o.liste);
        var scala = esiti(o.esiti);
        if (!daCui.length || !scala.length) { comandi.replaceChildren(domanda(p.scriviListe)); return; }
        comandi.replaceChildren(bottone(p.estrai, 'btn btn-primary', function () {
          var uscita = daCui.map(function (voci) { return voci[Math.floor(Math.random() * voci.length)]; }).join(', ');
          var riga = document.createElement('div');
          riga.className = 'c7-provalo__numeri';
          scala.forEach(function (esito) {
            riga.appendChild(bottone(esito.nome, 'c7-provalo__numero', function () {
              segna(String(esito.punti), esito.punti);
              if (prove.length >= o.colpi) fine(); else modi.draw();
            }));
          });
          comandi.replaceChildren(domanda(uscita), riga);
        }));
      }
    };

    function comincia() {
      prove = [];
      fatti.replaceChildren();
      q('panno').querySelectorAll('.is-segno').forEach(function (s) { s.remove(); });
      modi[o.modo]();
    }

    q('titolo').textContent = o.titolo;
    q('testo').textContent = o.testo;
    if (o.figura) q('panno').replaceChildren(o.figura);
    else {
      var img = document.createElement('img');
      img.src = o.foto;
      img.alt = '';
      q('panno').replaceChildren(img);
    }
    if (o.modo === 'shots' && o.figura) {
      o.figura.addEventListener('click', function (event) {
        if (prove.length >= o.colpi) return;
        var g = o.figura.querySelector('g');
        var punto = o.figura.createSVGPoint();
        punto.x = event.clientX;
        punto.y = event.clientY;
        var qui = punto.matrixTransform(g.getScreenCTM().inverse());
        var x = Math.max(0, Math.min(800, qui.x));
        var y = Math.max(0, Math.min(400, qui.y));
        var segno = document.createElementNS(SVG, 'circle');
        segno.setAttribute('class', 'is-segno');
        segno.setAttribute('cx', x);
        segno.setAttribute('cy', y);
        segno.setAttribute('r', 11);
        g.appendChild(segno);
        var punti = puntiIn(o.bersaglio, x, y);
        segna(String(punti), punti);
        if (prove.length >= o.colpi) fine();
      });
    }
    q('chiudi').onclick = function () { d.close(); };
    comincia();
    d.showModal();
  }

  window.ProvaEsercizio = { apri: apri, puntiIn: puntiIn, liste: liste, esiti: esiti };
})();
