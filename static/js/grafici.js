/* I grafici si leggono toccandoli (ADR-110).

   Ogni segno porta la sua frase in `data-dice`; toccarlo, o passarci sopra, la
   scrive nel `data-lettura` dello stesso `data-grafico` e lo accende. Col mouse
   la frase di partenza torna quando si esce; col dito resta, perché il dito si
   alza proprio per leggere. */
(function () {
  "use strict";

  const iniziali = new WeakMap();

  function spegni(grafico) {
    grafico.querySelectorAll("[data-dice].is-on").forEach(function (segno) {
      segno.classList.remove("is-on");
    });
  }

  function leggi(evento) {
    const segno = evento.target.closest("[data-dice]");
    const grafico = segno && segno.closest("[data-grafico]");
    const lettura = grafico && grafico.querySelector("[data-lettura]");
    if (!lettura) return;
    if (!iniziali.has(lettura)) iniziali.set(lettura, lettura.textContent);
    spegni(grafico);
    segno.classList.add("is-on");
    lettura.textContent = segno.dataset.dice;
  }

  function lascia(evento) {
    if (evento.pointerType !== "mouse") return;
    const grafico = evento.target.closest("[data-grafico]");
    if (!grafico || grafico.contains(evento.relatedTarget)) return;
    const lettura = grafico.querySelector("[data-lettura]");
    if (!iniziali.has(lettura)) return;
    spegni(grafico);
    lettura.textContent = iniziali.get(lettura);
  }

  document.addEventListener("pointerover", leggi);
  document.addEventListener("pointerdown", leggi);
  document.addEventListener("pointerout", lascia);
})();
