// Notificações dos lembretes (Web Push). Usa $, api() e atualizarConversa() do app.js.
"use strict";

(() => {
  const botao = $("ativar-avisos");
  const temPush = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  let chave = "";
  const mostrar = (texto) => { $("estado-avisos").textContent = texto; };

  const emBytes = (b64) => {
    const s = atob(b64.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (b64.length % 4)) % 4));
    return Uint8Array.from(s, (c) => c.charCodeAt(0));
  };

  async function guardar(inscricao) {
    await api("push_inscrever", { inscricao: inscricao.toJSON() });
    mostrar("Notificações ativadas neste aparelho.");
  }

  async function inscrever() {
    const reg = await navigator.serviceWorker.ready;
    const opcoes = { userVisibleOnly: true, applicationServerKey: emBytes(chave) };
    let inscricao;
    try { inscricao = await reg.pushManager.subscribe(opcoes); } catch (erro) {
      const antiga = await reg.pushManager.getSubscription();
      if (!antiga) throw erro;
      await antiga.unsubscribe();      // a chave do servidor mudou
      inscricao = await reg.pushManager.subscribe(opcoes);
    }
    await guardar(inscricao);
  }

  // Busca a chave antes do toque: o iPhone só pede permissão direto no clique
  async function preparar() {
    if (!temPush) return mostrar("Para receber avisos no iPhone, abra o Jarvis pelo ícone da Tela de Início (iOS 16.4 ou mais novo).");
    try {
      chave = (await api("push_chave")).chave || "";
      if (!chave) return mostrar("As notificações ainda não foram configuradas no servidor.");
      botao.disabled = false;
      mostrar("");
      if (Notification.permission !== "granted") return;
      const atual = await (await navigator.serviceWorker.ready).pushManager.getSubscription();
      if (atual) await guardar(atual);
    } catch (erro) { mostrar(erro.message); }
  }

  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      if (await Notification.requestPermission() === "granted") await inscrever();
      else mostrar("Sem permissão. Libere em Ajustes do iPhone > Notificações > Jarvis.");
    } catch (erro) { mostrar(`Não consegui ativar: ${erro.message}`); }
    botao.disabled = false;
  });

  $("menu").addEventListener("click", (ev) => {
    if (ev.target.closest('button[data-secao="ajustes"]')) preparar();
  });

  // Lembrete chegou com o app aberto: mostra a mensagem no chat
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.addEventListener("message", () => { if (!$("app").hidden) atualizarConversa(); });
    navigator.serviceWorker.startMessages?.();
  }

  // Já tinha permissão: confirma a inscrição com o servidor ao abrir
  if (temPush && Notification.permission === "granted") preparar();
})();
