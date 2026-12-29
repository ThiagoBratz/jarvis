// Prévia com dados falsos: usa a tela de verdade (index.html, orbe.js e app.js),
// mas responde no lugar da nuvem. Nada sai do navegador e não precisa de conta.
"use strict";

(async () => {
  const buscar = window.fetch.bind(window);
  const agora = () => new Date().toISOString();
  const diasAtras = (n) => new Date(Date.now() - n * 86400000).toISOString();
  let proximo = 1;
  let conversas = [];
  const anotar = (papel, texto, quando = agora(), aparelho = "iphone") => conversas.push({ id: proximo++, quando, aparelho, papel, texto });
  anotar("thiago", "Anota: comprar café", diasAtras(5), "alexa");
  anotar("jarvis", "Anotado. Isto é um exemplo, com dados falsos.", diasAtras(5), "alexa");
  anotar("thiago", "Como tá o tempo?", diasAtras(1));
  anotar("jarvis", "Ontem fez sol, com máxima de 28 graus (exemplo).", diasAtras(1));
  anotar("thiago", "O que eu tenho hoje?");
  anotar("jarvis", "Hoje você tem **duas coisas**:\n- dentista às 14h\n- treino às 18h\n\nPara se preparar:\n1. separar a carteirinha\n2. levar a garrafa de água\n\nIsto é um exemplo, com dados falsos.");
  const memoria = {
    fatos: [{ id: 1, quando: agora(), aparelho: "pc", texto: "Corro 3x por semana (exemplo)" }],
    registro: [{ quando: agora(), aparelho: "alexa", acao: "criou tarefa", detalhe: "comprar café (exemplo)" }],
    aparelhos: [{ id: 1, nome: "iPhone", visto: agora(), este: true }, { id: 2, nome: "PC", visto: agora(), este: false }],
  };

  const responder = {
    historico: () => ({ conversas }),
    conversar: async ({ texto }) => {
      await new Promise((pronto) => setTimeout(pronto, 1500));   // tempo de ver o "digitando..."
      const confirmar = /apag/i.test(texto);
      const fala = confirmar ? "Quer mesmo apagar? Isto é só um exemplo." : `Esta é uma resposta de mentira para: ${texto}`;
      anotar("thiago", texto);
      anotar("jarvis", fala);
      return { fala, confirmar };
    },
    ouvir: () => ({ texto: "Isto é um teste de voz" }),
    memoria: () => memoria,
    fato_apagar: ({ id }) => { memoria.fatos = memoria.fatos.filter((f) => f.id !== id); return {}; },
    aparelho_remover: ({ id }) => { memoria.aparelhos = memoria.aparelhos.filter((a) => a.id !== id); return {}; },
    conversas_apagar: () => { conversas = []; return {}; },
    chave_siri: () => ({ chave: "CHAVE-DE-MENTIRA-DA-PREVIA" }),
  };

  // Todo pedido para a API é respondido aqui: nenhum chega ao servidor
  window.fetch = async (url, opcoes = {}) => {
    if (!String(url).startsWith("/api/")) return buscar(url, opcoes);
    const { acao, ...dados } = JSON.parse(opcoes.body);
    return new Response(JSON.stringify((await responder[acao]?.(dados)) ?? {}), { headers: { "Content-Type": "application/json" } });
  };
  window.PREVIA = true;
  try { localStorage.removeItem("corte-previa"); } catch { /* tudo bem */ }

  const pagina = new DOMParser().parseFromString(await (await buscar("/index.html")).text(), "text/html");
  pagina.querySelectorAll("script").forEach((s) => s.remove());
  document.body.append(...pagina.body.children);
  for (const src of ["/orbe.js", "/app.js", "/teclado.js"]) {
    await new Promise((pronto) => document.body.append(Object.assign(document.createElement("script"), { src, onload: pronto })));
  }
})();
