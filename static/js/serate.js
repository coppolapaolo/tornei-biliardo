/* Le serate sul quadrante: una accesa per volta. Si sceglie toccando la sua
   corsia o con le frecce; tutto quello che porta `data-serata` la segue. */
(function () {
  "use strict";

  function mostra(quadro, scelta) {
    quadro.querySelectorAll("[data-serata]").forEach(function (pezzo) {
      pezzo.classList.toggle("is-on", Number(pezzo.dataset.serata) === scelta);
    });
    quadro.querySelectorAll("[data-passo]").forEach(function (freccia) {
      const prossima = scelta + Number(freccia.dataset.passo);
      freccia.disabled = !quadro.querySelector('[data-serata="' + prossima + '"]');
    });
  }

  document.addEventListener("click", function (evento) {
    const quadro = evento.target.closest("[data-serate]");
    if (!quadro) return;
    const freccia = evento.target.closest("[data-passo]");
    const serata = evento.target.closest("[data-serata]");
    if (freccia) {
      const accesa = quadro.querySelector("[data-serata].is-on");
      mostra(quadro, Number(accesa.dataset.serata) + Number(freccia.dataset.passo));
    } else if (serata) {
      mostra(quadro, Number(serata.dataset.serata));
    }
  });
})();
