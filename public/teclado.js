// Mantém o fim da conversa à vista quando o teclado abre (ou o campo cresce).
// Carrega depois do app.js, de onde vêm noFim() e mostrarDescer().
"use strict";

(() => {
  const conversa = document.getElementById("conversa");
  const app = document.getElementById("app");

  // Só acompanha quem já estava no fim: quem rolou para ler algo antigo fica onde está
  let noFinal = true;
  conversa.addEventListener("scroll", () => {
    noFinal = conversa.scrollHeight - conversa.scrollTop - conversa.clientHeight < 120;
  }, { passive: true });
  new ResizeObserver(() => { if (noFinal) noFim(); else mostrarDescer(); }).observe(conversa);

  // No iPhone o teclado cobre a tela sem encolher a página: o app passa a ter a altura da parte visível
  const tela = window.visualViewport;
  if (!tela) return;
  tela.addEventListener("resize", () => {
    const teclado = window.innerHeight - tela.height > 120 && tela.scale <= 1.01;   // zoom não conta
    app.style.height = teclado ? `${tela.height}px` : "";
    if (teclado) window.scrollTo(0, 0);
  });
})();
