/* La mappa dei rivali: toccare una bilia mostra la scheda di quel rivale. */
(function () {
  "use strict";

  function scegli(bilia) {
    const mappa = bilia.closest("[data-rivali]");
    const scelto = bilia.dataset.rivale;
    mappa.querySelectorAll("[data-rivale]").forEach(function (altra) {
      const acceso = altra === bilia;
      altra.classList.toggle("is-on", acceso);
      altra.setAttribute("aria-pressed", String(acceso));
    });
    mappa.querySelectorAll("[data-rivale-scheda]").forEach(function (scheda) {
      scheda.hidden = scheda.dataset.rivaleScheda !== scelto;
    });
  }

  document.addEventListener("click", function (evento) {
    const bilia = evento.target.closest("[data-rivale]");
    if (bilia) scegli(bilia);
  });
  document.addEventListener("keydown", function (evento) {
    const bilia = evento.target.closest("[data-rivale]");
    if (!bilia || (evento.key !== "Enter" && evento.key !== " ")) return;
    evento.preventDefault();
    scegli(bilia);
  });
})();
