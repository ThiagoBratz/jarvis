// App do JARVIS no celular (PWA). A chave do aparelho fica num cookie HttpOnly:
// este código nunca a vê. Toda a inteligência está na nuvem (cerebro/).
"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...filhos) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...filhos.filter(Boolean));
  return n;
};
const APARELHOS = { iphone: "iPhone", pc: "PC", alexa: "Alexa", siri: "Siri" };

async function api(acao, dados = {}) {
  let resp;
  try {
    resp = await fetch("/api/jarvis", {
      method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
      body: JSON.stringify({ acao, ...dados }),
    });
  } catch { throw new Error("Sem internet. Tenta de novo quando voltar."); }
  const corpo = await resp.json().catch(() => ({}));
  if (resp.status === 401 && acao !== "entrar") { mostrarEntrada(); throw new Error("Este aparelho foi desconectado."); }
  if (!resp.ok) throw new Error(corpo.erro || "O Jarvis não respondeu.");
  return corpo;
}

// ------------------------------------------------------------- entrada
const instalado = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
const ehIphone = /iPhone|iPad/.test(navigator.userAgent);

function mostrarEntrada() {
  if ($("menu").open) $("menu").close();
  if ($("memoria").open) $("memoria").close();
  $("app").hidden = true;
  $("entrada").hidden = false;
  $("dica-instalar").hidden = instalado || !ehIphone;
}

$("codigo").addEventListener("input", (ev) => {
  const limpo = ev.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8);
  ev.target.value = limpo.length > 4 ? `${limpo.slice(0, 4)}-${limpo.slice(4)}` : limpo;
});
$("form-entrar").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("erro-entrar").textContent = "";
  try {
    await api("entrar", { codigo: $("codigo").value, nome: ehIphone ? "iPhone" : "Navegador" });
    $("codigo").value = "";
    abrirApp();
  } catch (erro) { $("erro-entrar").textContent = erro.message; }
});

// ------------------------------------------------------------ conversa
let orbeLigado = false;
let ocupado = false;

async function abrirApp() {
  $("entrada").hidden = true;
  $("app").hidden = false;
  if (!orbeLigado) { orbeLigado = true; Orbe.iniciar($("orbe"), { aoClicar: tocarMicrofone }); }
  $("estado").textContent = "";
  await atualizarConversa();
  mostrarInicio();
}

// Sem mensagens na tela, aparecem a saudação e as sugestões
function mostrarInicio() {
  const hora = new Date().getHours();
  const oi = hora >= 5 && hora < 12 ? "Bom dia" : hora >= 12 && hora < 18 ? "Boa tarde" : "Boa noite";
  $("saudacao").textContent = `${oi}, Thiago`;
  $("app").classList.toggle("vazia", !$("conversa").childElementCount);
  mostrarDescer();
}

function noFim() { const c = $("conversa"); c.scrollTop = c.scrollHeight; mostrarDescer(); }

// O botão de descer só aparece quando a conversa está rolada para cima
function mostrarDescer() {
  const c = $("conversa");
  $("descer").hidden = c.scrollHeight - c.scrollTop - c.clientHeight < 120;
}
$("conversa").addEventListener("scroll", mostrarDescer, { passive: true });
$("descer").addEventListener("click", noFim);

function nomeDoDia(data) {
  const hoje = new Date();
  const ontem = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - 1);
  if (data.toDateString() === hoje.toDateString()) return "Hoje";
  if (data.toDateString() === ontem.toDateString()) return "Ontem";
  return data.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
}

// Coloca o separador quando a mensagem é de um dia diferente da anterior
function separarDia(data) {
  const separadores = [...$("conversa").querySelectorAll(".dia")];
  separadores.forEach((s) => { s.textContent = nomeDoDia(new Date(s.dataset.dia)); });
  const dia = data.toDateString();
  if (separadores.at(-1)?.dataset.dia === dia) return;
  const separador = el("p", { className: "dia", textContent: nomeDoDia(data) });
  separador.dataset.dia = dia;
  $("conversa").append(separador);
}

// Negrito e listas. Tudo entra como texto: nada do que a IA escreve vira HTML.
function comNegrito(no, linha) {
  linha.split(/\*\*(.+?)\*\*/g).forEach((parte, i) => {
    if (parte) no.append(i % 2 ? el("strong", { textContent: parte }) : parte);
  });
  return no;
}

function formatar(texto) {
  const caixa = el("div", { className: "texto" });
  let lista = null, espaco = false;
  const por = (no) => {
    if (espaco && caixa.childElementCount) no.className = "espaco";
    espaco = false;
    caixa.append(no);
    return no;
  };
  for (const linha of texto.split("\n")) {
    const item = linha.match(/^\s*(?:[-*•]|(\d{1,2})[.)])\s+(.*)$/);
    if (item) {
      const tag = item[1] ? "ol" : "ul";
      if (lista?.tagName !== tag.toUpperCase()) {
        lista = por(el(tag));
        if (item[1]) lista.start = Number(item[1]);
      }
      lista.append(comNegrito(el("li"), item[2]));
      continue;
    }
    lista = null;
    if (linha.trim()) por(comNegrito(el("p"), linha));
    else espaco = true;
  }
  return caixa;
}

function mensagem(papel, texto, { nota = "", quando = Date.now() } = {}) {
  const data = new Date(quando);
  separarDia(data);
  const hora = data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const rodape = [nota, hora].filter(Boolean).join(" · ");
  const m = el("div", { className: `msg ${papel}${rodape.length > 22 ? " larga" : ""}` },
    papel === "jarvis" ? formatar(texto) : el("span", { textContent: texto }),
    el("small", { className: "hora", textContent: rodape }));
  if (rodape.length <= 22) m.style.setProperty("--hora", `${rodape.length * 6 + 10}px`);
  $("conversa").append(m);
  mostrarInicio();
  noFim();
  return m;
}

// Balão com três pontinhos enquanto o Jarvis pensa
function digitando() {
  const m = el("div", { className: "msg jarvis digitando" }, el("i"), el("i"), el("i"));
  m.setAttribute("role", "status");
  m.setAttribute("aria-label", "Jarvis está digitando");
  $("conversa").append(m);
  mostrarInicio();
  noFim();
  return m;
}

// "Nova conversa" não apaga nada: só guarda a partir de qual mensagem a tela mostra
const CHAVE_CORTE = window.PREVIA ? "corte-previa" : "corte";
let corte = 0;
try { corte = Number(localStorage.getItem(CHAVE_CORTE)) || 0; } catch { /* sem armazenamento: mostra tudo */ }

let ultimoId = null;
async function atualizarConversa() {
  if (ocupado) return;
  try {
    const { conversas } = await api("historico");
    // Inclui o dia de hoje: depois da meia-noite, "Hoje" precisa virar "Ontem"
    const id = `${conversas.at(-1)?.id ?? 0}|${new Date().toDateString()}`;
    if (id === ultimoId || ocupado) return;
    ultimoId = id;
    $("conversa").replaceChildren();
    for (const c of conversas.filter((c) => c.id > corte)) {
      const outro = c.papel === "thiago" && c.aparelho !== "iphone";
      mensagem(c.papel, c.texto, { quando: c.quando, nota: outro ? APARELHOS[c.aparelho] || c.aparelho : "" });
    }
    mostrarInicio();
  } catch (erro) { if (!$("app").hidden) $("estado").textContent = erro.message; }
}

$("nova").addEventListener("click", async () => {
  if (ocupado || gravacao) { $("estado").textContent = "Espere eu terminar para começar outra conversa"; return; }
  window.speechSynthesis?.cancel();
  parado();
  $("conversa").replaceChildren();
  mostrarInicio();
  try {
    const { conversas } = await api("historico");
    corte = conversas.at(-1)?.id ?? corte;
    try { localStorage.setItem(CHAVE_CORTE, String(corte)); } catch { /* vale até fechar o app */ }
    ultimoId = null;
    await atualizarConversa();
  } catch (erro) { $("estado").textContent = erro.message; }
});

async function enviar(texto) {
  texto = texto.trim();
  if (!texto || ocupado) return;
  ocupado = true;
  document.querySelectorAll(".escolha").forEach((n) => n.remove());
  mensagem("thiago", texto);
  const pensando = digitando();
  Orbe.estado = "pensando";
  $("estado").textContent = "";
  try {
    const r = await api("conversar", { texto });
    pensando.remove();
    const m = mensagem("jarvis", r.fala, { nota: r.fontes?.length ? `Pesquisei em ${r.fontes.join(" e ")}` : "" });
    if (r.confirmar) {
      m.classList.add("larga");
      m.style.removeProperty("--hora");
      m.insertBefore(el("div", { className: "escolha" },
        el("button", { textContent: "Sim", onclick: () => enviar("sim") }),
        el("button", { textContent: "Não", onclick: () => enviar("não") })), m.querySelector(".hora"));
      noFim();
    }
    falar(r.fala);
  } catch (erro) {
    pensando.remove();
    mensagem("jarvis", erro.message).classList.add("falha");
    parado();
  } finally {
    ocupado = false;
    ultimoId = null;      // a próxima atualização busca a lista com horários e aparelhos
  }
}

function parado() { Orbe.estado = "parado"; $("estado").textContent = ""; }

// O campo cresce conforme o texto (o CSS limita a altura)
function ajustarCampo() {
  const campo = $("texto");
  campo.style.height = "auto";
  campo.style.height = `${campo.scrollHeight}px`;
  const vazio = !campo.value.trim();
  $("enviar").disabled = vazio;
  $("enviar").hidden = vazio;           // sem texto, microfone; com texto, enviar
  $("microfone").hidden = !vazio;
}
// Tocar em enviar não tira o foco do campo: o teclado continua aberto
$("enviar").addEventListener("mousedown", (ev) => ev.preventDefault());
$("texto").addEventListener("input", ajustarCampo);
$("texto").addEventListener("keydown", (ev) => {
  if (ev.key !== "Enter" || ev.shiftKey || ev.isComposing) return;
  ev.preventDefault();
  $("form-falar").requestSubmit();
});
$("form-falar").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const texto = $("texto").value;
  if (!texto.trim() || ocupado) return;
  liberarVoz();
  $("texto").value = "";
  ajustarCampo();
  enviar(texto);
});
$("atalhos").addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (b) { liberarVoz(); enviar(b.dataset.texto); }
});

// ----------------------------------------------------------- voz (sair)
let vozLigada = true;
try { vozLigada = localStorage.getItem("voz") !== "nao"; } catch { /* sem armazenamento: começa ligada */ }
let vozLiberada = false;

function mostrarVoz() { $("voz").setAttribute("aria-pressed", String(vozLigada)); }
$("voz").addEventListener("click", () => {
  vozLigada = !vozLigada;
  try { localStorage.setItem("voz", vozLigada ? "sim" : "nao"); } catch { /* tudo bem */ }
  if (!vozLigada) { speechSynthesis.cancel(); parado(); }
  mostrarVoz();
});

// O iPhone só deixa o app falar depois de uma fala iniciada por um toque
function liberarVoz() {
  if (vozLiberada || !window.speechSynthesis) return;
  vozLiberada = true;
  const muda = new SpeechSynthesisUtterance(" ");
  muda.volume = 0;
  speechSynthesis.speak(muda);
}

function falar(texto) {
  if (!vozLigada || !window.speechSynthesis) return parado();
  speechSynthesis.cancel();
  texto = texto.replace(/\*\*/g, "");      // não ler os asteriscos do negrito
  const fala = new SpeechSynthesisUtterance(texto);
  fala.lang = "pt-BR";
  const vozes = speechSynthesis.getVoices().filter((v) => v.lang.replace("_", "-") === "pt-BR");
  fala.voice = vozes.find((v) => /premium|enhanced|aprimorad/i.test(v.name + v.voiceURI)) || vozes[0] || null;
  Orbe.estado = "falando";
  $("estado").textContent = "Toque no microfone para interromper";
  const pulso = setInterval(() => Orbe.pulsar(), 380);
  const limite = setTimeout(() => fala.onend(), 4000 + texto.length * 110);   // às vezes o iOS não avisa o fim
  fala.onend = fala.onerror = () => {
    clearInterval(pulso); clearTimeout(limite);
    if (Orbe.estado === "falando") parado();
  };
  speechSynthesis.speak(fala);
}

// --------------------------------------------------------- voz (entrar)
const VOZ = { inicioMax: 6000, silencio: 1300, maximo: 30000 };
let gravacao = null;

function tocarMicrofone() {
  liberarVoz();
  if (gravacao) return gravacao.terminar();
  if (Orbe.estado === "falando") { speechSynthesis.cancel(); return parado(); }
  if (!ocupado) ouvir();
}
$("microfone").addEventListener("click", tocarMicrofone);

function reamostrar(audio, de, para) {
  if (de === para) return audio;
  const razao = de / para, saida = new Float32Array(Math.floor(audio.length / razao));
  for (let i = 0; i < saida.length; i++) {      // média do trecho: evita chiado ao reduzir a taxa
    const a = Math.floor(i * razao), b = Math.max(a + 1, Math.min(audio.length, Math.floor((i + 1) * razao)));
    let soma = 0;
    for (let j = a; j < b; j++) soma += audio[j];
    saida[i] = soma / (b - a);
  }
  return saida;
}

function paraWav(audio, taxa) {
  const v = new DataView(new ArrayBuffer(44 + audio.length * 2));
  const txt = (p, s) => [...s].forEach((c, i) => v.setUint8(p + i, c.charCodeAt(0)));
  txt(0, "RIFF"); v.setUint32(4, 36 + audio.length * 2, true); txt(8, "WAVEfmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, taxa, true); v.setUint32(28, taxa * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  txt(36, "data"); v.setUint32(40, audio.length * 2, true);
  audio.forEach((x, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true));
  const bytes = new Uint8Array(v.buffer);
  let s = "";
  for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(s);
}

async function ouvir() {
  let ctx, fluxo;
  try {
    ctx = new (window.AudioContext || window.webkitAudioContext)();   // criado no toque, antes de qualquer espera
    fluxo = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    await ctx.resume();
  } catch (erro) {
    ctx?.close();
    $("estado").textContent = erro.name === "NotAllowedError" ? "Libere o microfone em Ajustes > Jarvis" : "Não consegui abrir o microfone";
    return;
  }
  const fonte = ctx.createMediaStreamSource(fluxo), no = ctx.createScriptProcessor(4096, 1, 1);
  const partes = [], inicio = performance.now();
  let ruido = 0.008, falou = false, ultimaVoz = 0;
  const fim = new Promise((resolve) => {
    gravacao = { terminar: () => {
      if (!gravacao) return;
      gravacao = null;
      no.disconnect(); fonte.disconnect();
      fluxo.getTracks().forEach((t) => t.stop());      // solta o microfone: senão a voz sai baixinha
      ctx.close().catch(() => {});
      resolve();
    } };
  });
  const taxa = ctx.sampleRate;
  no.onaudioprocess = (ev) => {
    const d = ev.inputBuffer.getChannelData(0);
    partes.push(new Float32Array(d));
    let soma = 0;
    for (const x of d) soma += x * x;
    const nivel = Math.sqrt(soma / d.length), agora = performance.now() - inicio;
    if (agora < 300) { ruido = Math.min(0.03, Math.max(ruido, nivel)); return; }
    const limiar = Math.max(0.015, ruido * 2);
    Orbe.ouvir(Math.min(1, nivel / (limiar * 3)));
    if (nivel > limiar) { falou = true; ultimaVoz = agora; }
    if ((falou && agora - ultimaVoz > VOZ.silencio) || (!falou && agora > VOZ.inicioMax) || agora > VOZ.maximo) gravacao?.terminar();
  };
  fonte.connect(no); no.connect(ctx.destination);
  Orbe.estado = "ouvindo";
  $("estado").textContent = "Pode falar. Toque de novo para terminar";
  await fim;

  const total = partes.reduce((n, p) => n + p.length, 0);
  if (!falou || !total) { Orbe.estado = "parado"; $("estado").textContent = "Não ouvi nada. Toque e fale de novo"; return; }
  const audio = new Float32Array(total);
  let pos = 0;
  for (const p of partes) { audio.set(p, pos); pos += p.length; }
  Orbe.estado = "pensando";
  $("estado").textContent = "Entendendo…";
  try {
    const { texto } = await api("ouvir", { audio: paraWav(reamostrar(audio, taxa, 16000), 16000) });
    if (!texto) { Orbe.estado = "parado"; $("estado").textContent = "Não entendi. Toque e fale de novo"; return; }
    enviar(texto);
  } catch (erro) { Orbe.estado = "parado"; $("estado").textContent = erro.message; }
}

// ------------------------------------------- menu, memória e ajustes
function item(texto, nota, rotulo, acao) {
  const li = el("li", {}, el("span", {}, texto, nota && el("small", { textContent: nota })));
  if (acao) li.append(el("button", { textContent: rotulo, onclick: async (ev) => {
    ev.target.disabled = true;
    try { await acao(); await carregarMemoria(); } catch (erro) { ev.target.disabled = false; alert(erro.message); }
  } }));
  return li;
}
const dia = (iso) => iso ? new Date(iso).toLocaleDateString("pt-BR") : "nunca";
const lista = (id, itens, vazio) => $(id).replaceChildren(...(itens.length ? itens : [item(vazio)]));

async function carregarMemoria() {
  const m = await api("memoria");
  lista("lista-fatos", m.fatos.map((f) => item(f.texto, `${APARELHOS[f.aparelho] || f.aparelho}, ${dia(f.quando)}`, "Esquecer", () => api("fato_apagar", { id: f.id }))),
    "Nada ainda. Diga “lembra que…” para guardar algo.");
  lista("lista-registro", m.registro.map((r) => item(`${r.acao[0].toUpperCase()}${r.acao.slice(1)}: ${r.detalhe}`, `${APARELHOS[r.aparelho] || r.aparelho}, ${new Date(r.quando).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}`)),
    "Nada ainda. Eventos e tarefas que eu mexer aparecem aqui.");
  lista("lista-aparelhos", m.aparelhos.map((a) => item(a.este ? `${a.nome} (este)` : a.nome, `Último uso: ${dia(a.visto)}`, "Remover", a.este ? null : () => api("aparelho_remover", { id: a.id }))),
    "Nenhum aparelho.");
}

async function abrirSecao(secao, titulo) {
  $("menu").close();
  $("titulo-folha").textContent = titulo;
  $("erro-folha").textContent = "";
  document.querySelectorAll("#memoria section").forEach((s) => { s.hidden = s.dataset.secao !== secao; });
  $("memoria").showModal();
  if (secao === "ajustes") return;
  try { await carregarMemoria(); } catch (erro) { $("erro-folha").textContent = erro.message; }
}
$("abrir-menu").addEventListener("click", () => $("menu").showModal());
$("menu").addEventListener("click", (ev) => {
  if (ev.target === $("menu")) {      // toque fora da gaveta (o fundo escuro) fecha
    if (ev.clientX > $("menu").getBoundingClientRect().right) $("menu").close();
    return;
  }
  const b = ev.target.closest("button");
  if (b) abrirSecao(b.dataset.secao, b.textContent);
});
$("fechar-memoria").addEventListener("click", () => $("memoria").close());
$("memoria").addEventListener("close", () => { $("siri").hidden = true; $("chave-siri").textContent = ""; });

$("criar-siri").addEventListener("click", async () => {
  try {
    $("chave-siri").textContent = (await api("chave_siri")).chave;
    $("url-siri").textContent = `${location.origin}/api/jarvis`;
    $("siri").hidden = false;
  } catch (erro) { alert(erro.message); }
});
$("copiar-siri").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("chave-siri").textContent);
  $("copiar-siri").textContent = "Chave copiada";
  setTimeout(() => { $("copiar-siri").textContent = "Copiar chave"; }, 2000);
});
$("apagar-conversas").addEventListener("click", async () => {
  if (!confirm("Apagar todas as conversas, de todos os aparelhos? Não dá para desfazer.")) return;
  try { await api("conversas_apagar"); ultimoId = null; await atualizarConversa(); $("memoria").close(); } catch (erro) { alert(erro.message); }
});
$("sair").addEventListener("click", async () => {
  if (!confirm("Desconectar este aparelho? Para voltar, você vai precisar de outro código do PC.")) return;
  try { await api("sair"); mostrarEntrada(); } catch (erro) { alert(erro.message); }
});

// -------------------------------------------------------------- início
mostrarVoz();
if ("serviceWorker" in navigator && !window.PREVIA) navigator.serviceWorker.register("/sw.js").catch(() => {});
// Voltou para o app: mostra o que foi falado no PC ou na Alexa enquanto isso
document.addEventListener("visibilitychange", () => { if (!document.hidden && !$("app").hidden) atualizarConversa(); });
api("quem").then(abrirApp).catch((erro) => {
  if ($("entrada").hidden) { abrirApp(); $("estado").textContent = erro.message; }   // sem internet: abre mesmo assim
});
