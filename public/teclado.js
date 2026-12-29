// Prende o app na parte visível da tela, com ou sem teclado, e mantém o fim da conversa à vista.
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

  const tela = window.visualViewport;
  if (!tela) return;
  let cheia = 0, largura = 0;      // altura sem teclado
  function encaixar() {
    if (tela.scale > 1.01) return;                              // zoom com os dedos: não mexe
    if (tela.width !== largura) { largura = tela.width; cheia = 0; }      // girou o aparelho
    cheia = Math.max(cheia, tela.height);
    const teclado = cheia - tela.height > 120;
    // O iPhone empurra a página para cima ao abrir o teclado: o app desce o mesmo tanto e o topo não some
    app.style.setProperty("--topo", `${tela.offsetTop}px`);
    app.style.setProperty("--altura", `${tela.height}px`);
    if (teclado) app.style.setProperty("--rodape", "6px");
    else if (instalado && ehIphone && screen.height > screen.width) {
      // Instalado, o iPhone já deixa uma sobra embaixo da página: desconta da margem da barrinha de início
      const sobra = Math.max(0, screen.height - tela.height);
      app.style.setProperty("--rodape", `max(6px, calc(env(safe-area-inset-bottom) - ${sobra}px))`);
    } else app.style.removeProperty("--rodape");
  }
  tela.addEventListener("resize", encaixar);
  tela.addEventListener("scroll", encaixar);
  document.getElementById("texto").addEventListener("blur", () => { window.scrollTo(0, 0); });
  encaixar();
})();
