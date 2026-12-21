// JARVIS: tela em tela cheia. Dados nos cards, briefing em cenas, voz.
// Princípio: fato com número, data ou horário vem dos dados, nunca da IA.
// A IA só resume os e-mails e responde perguntas livres.
"use strict";

const $ = (id) => document.getElementById(id);
const NOME = "Thiago";

async function api(caminho, opcoes) {
  const resp = await fetch(caminho, opcoes);
  const dados = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(dados.detail || `Erro ${resp.status}`);
  return dados;
}

function saudacao() {
  const h = new Date().getHours();
  return h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

const setEstado = (texto) => { $("estado").textContent = texto; };
const estadoParado = () => setEstado("clique no orbe ou diga “Hey Jarvis” para falar");

function mostrarCard(id, ...conteudo) {
  const card = $(id);
  // replaceChildren escreveria "null" na tela: tira os itens vazios antes
  card.querySelector(".conteudo").replaceChildren(...conteudo.flat().filter((c) => c !== null && c !== undefined && c !== false));
  card.classList.add("visivel");
}

// ---------------------------------------------------------------- relógio
function atualizarRelogio() {
  const agora = new Date();
  $("hora").textContent = agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  $("segundos").textContent = String(agora.getSeconds()).padStart(2, "0");
  const h = agora.getHours();
  $("saudacao-topo").textContent = `${h < 5 ? "Boa madrugada" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite"}, Thiago`;
  $("dia-num").textContent = String(agora.getDate()).padStart(2, "0");
  $("dia-semana").textContent = agora.toLocaleDateString("pt-BR", { weekday: "long" }).replace("-feira", "");
  $("mes-ano").textContent = agora.toLocaleDateString("pt-BR", { month: "long", year: "numeric" }).replace(" de ", " ");
}
// Barra de baixo: o nome e a tecla de cada botão viram a dica que aparece com o mouse
for (const b of document.querySelectorAll(".botoes button")) {
  const nome = b.querySelector("span")?.textContent.trim() || b.title;
  const tecla = b.querySelector("kbd")?.textContent.trim();
  b.dataset.dica = tecla ? `${nome}  ·  ${tecla}` : nome;
  b.setAttribute("aria-label", nome);
  b.removeAttribute("title");
}

// ---------------------------------------------------------- dados + cards
const dados = { clima: null, agenda: null, noticias: [], email: null, notion: null, musica: null };
// De manhã, depois do briefing, o JARVIS solta uma música no Spotify (como no vídeo de referência)
const MUSICA_DEPOIS_DO_BRIEFING = { ligado: true, ate_as: 12 };

async function carregarClima() {
  try {
    const c = await api("/api/clima");
    dados.clima = c.configurado ? c : null;
    if (dados.clima) setTimeout(() => Cenas.preCarregarMapa(dados.clima), 1500);
    if (!c.configurado) {
      return mostrarCard("card-clima", el("p", { class: "vazio" }, "Coloque a chave do OpenWeatherMap em .openjarvis\\connectors\\weather.json"));
    }
    mostrarCard("card-clima",
      el("div", { class: "clima-agora" },
        el("img", { src: iconeClima(c.icone, "4x"), alt: "" }),
        el("div", {},
          el("div", { class: "clima-temp" }, `${c.temperatura}°`),
          el("div", { class: "clima-desc" }, `${c.descricao} · ${c.cidade}`))),
      el("div", { class: "clima-prev" }, c.previsao.map((p) =>
        el("div", {}, p.hora, el("img", { src: iconeClima(p.icone), alt: "" }), el("b", {}, `${p.temperatura}°`), el("br"), `${p.chuva}%`))));
  } catch (erro) {
    mostrarCard("card-clima", el("p", { class: "vazio" }, `Clima indisponível: ${erro.message}`));
  }
}

async function carregarAgenda() {
  try {
    const a = await api("/api/agenda");
    if (!a.configurado) {
      dados.agenda = null;
      return mostrarCard("card-agenda", el("p", { class: "vazio" }, "Cole o endereço secreto iCal do Google Agenda em .openjarvis\\connectors\\agenda.json"));
    }
    dados.agenda = a;
    $("agenda-novo").hidden = !a.escrita;
    const item = (e) => el("li", { class: e.agora ? "agora" : "" }, e.titulo,
      el("small", {}, e.agora ? `Agora · ${e.inicio}–${e.fim}` : e.dia_todo ? "Dia todo" : `${e.inicio}–${e.fim}`),
      a.escrita && e.id ? el("button", { class: "apagar", title: "Apagar evento", "data-id": e.id }, "×") : null);
    const partes = [];
    partes.push(a.hoje.length ? el("ul", { class: "lista" }, a.hoje.slice(0, 4).map(item)) : el("p", { class: "vazio" }, "Nada mais para hoje."));
    if (a.amanha.length && a.hoje.length < 4) {
      partes.push(el("h3", {}, "Amanhã"), el("ul", { class: "lista" }, a.amanha.slice(0, Math.max(1, 3 - a.hoje.length)).map(item)));
    }
    mostrarCard("card-agenda", partes);
  } catch (erro) {
    mostrarCard("card-agenda", el("p", { class: "vazio" }, `Agenda indisponível: ${erro.message}`));
  }
}

async function carregarNoticias() {
  try {
    const { noticias } = await api("/api/noticias");
    dados.noticias = noticias;
    if (!noticias.length) return mostrarCard("card-noticias", el("p", { class: "vazio" }, "Nenhuma notícia nas últimas 24 h."));
    mostrarCard("card-noticias", el("ul", { class: "noticias-mini" }, noticias.slice(0, 3).map((n) =>
      el("li", {},
        el("div", { class: "thumb", style: n.imagem ? `background-image:url("${n.imagem.replace(/"/g, "%22")}")` : "" }),
        el("div", {}, el("span", {}, n.titulo), el("small", {}, `${n.fonte}${n.hora ? " · " + n.hora : ""}`))))));
  } catch (erro) {
    mostrarCard("card-noticias", el("p", { class: "vazio" }, `Notícias indisponíveis: ${erro.message}`));
  }
}

let timerResumo = null;
async function carregarEmail() {
  clearTimeout(timerResumo);
  try {
    const e = await api("/api/email");
    if (!e.configurado) {
      dados.email = null;
      return mostrarCard("card-email", el("p", { class: "vazio" }, "Rode scripts\\configurar-email.bat e cole a senha de app do Gmail."));
    }
    dados.email = e;
    const n = e.total_nao_lidos ?? e.mensagens.length;
    $("card-email").querySelector("h2").replaceChildren("E-mail", el("em", {}, "não lidos"));
    mostrarCard("card-email",
      el("div", { class: "email-topo" }, el("span", { class: "email-num" }, n), el("span", { class: "vazio" }, n === 1 ? "não lido na caixa de entrada" : "não lidos na caixa de entrada")),
      e.resumo ? el("p", { class: "email-resumo" }, e.resumo)
        : e.resumindo ? el("p", { class: "email-resumo pendente" }, "A IA está resumindo os assuntos…") : null,
      n ? el("ul", { class: "lista" }, e.mensagens.slice(0, e.resumo ? 2 : 3).map((m) => el("li", {}, m.assunto, el("small", {}, `${m.remetente} · ${m.hora}`))))
        : el("p", { class: "vazio" }, "Tudo em dia."));
    // O resumo da IA fica pronto em segundo plano: pergunta de novo em 20 s
    if (e.resumindo) timerResumo = setTimeout(carregarEmail, 20 * 1000);
  } catch (erro) {
    dados.email = null;
    mostrarCard("card-email", el("p", { class: "vazio" }, erro.message));
  }
}

// ---------------------------------------------------- Notion (tarefas)
const PRIORIDADE = { high: "alta", medium: "média", low: "baixa" };
async function carregarNotion() {
  try {
    const d = await api("/api/notion");
    if (!d.configurado) {
      dados.notion = null;
      $("notion-novo").hidden = true;
      return mostrarCard("card-notion", el("p", { class: "vazio" }, "Rode scripts\\configurar-notion.bat e cole o token da integração."));
    }
    dados.notion = d;
    $("notion-novo").hidden = false;
    const lista = d.tarefas.slice(0, 4);
    mostrarCard("card-notion",
      el("div", { class: "notion-topo" },
        el("span", { class: "pilula fazendo" }, el("b", {}, d.contagem.fazendo), "em andamento"),
        el("span", { class: "pilula fazer" }, el("b", {}, d.contagem.fazer), "a fazer"),
        el("span", { class: "pilula feito" }, el("b", {}, d.contagem.feito), "feitas")),
      lista.length ? el("ul", { class: "tarefas" }, lista.map((t) =>
        el("li", { class: t.etapa, "data-id": t.id, title: `${t.status || "Sem status"} · clique para avançar (não iniciada → em andamento → concluída)` },
          el("i", { class: "marca" }), el("span", {}, t.titulo),
          t.prioridade ? el("em", { class: `prio ${t.prioridade.toLowerCase()}` }, PRIORIDADE[t.prioridade.toLowerCase()] || t.prioridade) : null)))
        : el("p", { class: "vazio" }, "Nenhuma tarefa aberta. Lista zerada!"),
      d.tarefas.length > lista.length ? el("small", { class: "mais" }, `+ ${d.tarefas.length - lista.length} na lista`) : null);
  } catch (erro) {
    dados.notion = null;
    mostrarCard("card-notion", el("p", { class: "vazio" }, erro.message));
  }
}

async function avancarTarefa(li) {
  if (li.classList.contains("mudando")) return;
  li.classList.add("mudando");
  try {
    const r = await api(`/api/notion/${li.dataset.id}/avancar`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const nome = li.querySelector("span").textContent;
    li.className = `${r.etapa} mudando`;
    avisar(r.etapa === "feito" ? `Concluída: ${nome} 🙌` : `${nome} → ${r.status}`);
    setTimeout(carregarNotion, r.etapa === "feito" ? 900 : 300);
  } catch (erro) {
    li.classList.remove("mudando");
    avisar(erro.message, { erro: true });
  }
}

// ------------------------------------------------------- música (Spotify)
const fmtTempo = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
let musicaAtual = null;
async function carregarMusica() {
  let m;
  try { m = await api("/api/musica"); } catch { return; }
  const chave = JSON.stringify([m.titulo, m.artista, m.tocando, Boolean(m.capa), m.disponivel, m.aberto]);
  dados.musica = m;
  if (chave === musicaAtual) return atualizarProgresso(m);
  musicaAtual = chave;
  const controles = el("div", { class: "musica-controles" },
    el("button", { "data-musica": "anterior", title: "Anterior" }, el("svg", {}, )),
    el("button", { "data-musica": m.tocando ? "pausa" : "tocar", class: "principal", title: m.tocando ? "Pausar" : "Tocar" }),
    el("button", { "data-musica": "proxima", title: "Próxima" }));
  controles.children[0].innerHTML = '<svg viewBox="0 0 24 24"><path d="M6 5v14M19 5l-10 7 10 7z"/></svg>';
  controles.children[1].innerHTML = m.tocando ? '<svg viewBox="0 0 24 24"><path d="M8 5v14M16 5v14"/></svg>' : '<svg viewBox="0 0 24 24"><path d="M7 5l12 7-12 7z"/></svg>';
  controles.children[2].innerHTML = '<svg viewBox="0 0 24 24"><path d="M18 5v14M5 5l10 7-10 7z"/></svg>';
  if (!m.titulo) {
    return mostrarCard("card-musica",
      el("div", { class: "musica" },
        el("div", { class: "capa vazia" }),
        el("div", { class: "musica-info" }, el("strong", {}, m.aberto ? "Nada tocando" : "Spotify fechado"), el("span", {}, "diga “toca música” ou aperte S"))),
      controles);
  }
  mostrarCard("card-musica",
    el("div", { class: `musica ${m.tocando ? "tocando" : ""}` },
      el("div", { class: "capa", style: m.capa ? `background-image:url("${m.capa}")` : "" }, el("div", { class: "barras" }, el("i"), el("i"), el("i"), el("i"))),
      el("div", { class: "musica-info" }, el("strong", {}, m.titulo), el("span", {}, m.artista || m.album || ""))),
    el("div", { class: "progresso" }, el("small", { class: "pos" }, fmtTempo(m.posicao || 0)), el("div", { class: "trilho" }, el("i")), el("small", {}, m.duracao ? fmtTempo(m.duracao) : "")),
    controles);
  atualizarProgresso(m);
}
function atualizarProgresso(m) {
  const barra = $("card-musica").querySelector(".trilho i");
  if (!barra || !m.duracao) return;
  barra.style.width = `${Math.min(100, (100 * (m.posicao || 0)) / m.duracao)}%`;
  $("card-musica").querySelector(".pos").textContent = fmtTempo(m.posicao || 0);
}
async function controlarMusica(acao, termo = "") {
  try {
    const r = await api("/api/musica", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ acao, termo }) });
    if (r.fala && acao === "tocar") avisar(r.fala);
    setTimeout(carregarMusica, 700);
    setTimeout(carregarMusica, 2500);
    return r;
  } catch (erro) {
    avisar(erro.message, { erro: true });
    return { ok: false, fala: "" };
  }
}

// ---------------------------------------------- avisos e janela (modal)
function avisar(texto, { erro = false, acao = null, tempo = 4500 } = {}) {
  const aviso = el("div", { class: `aviso ${erro ? "erro" : ""}` }, el("span", {}, texto),
    acao ? el("button", {}, acao.rotulo) : null);
  if (acao) aviso.querySelector("button").onclick = () => { acao.fn(); fecharAviso(); };
  const fecharAviso = () => { aviso.classList.add("saindo"); setTimeout(() => aviso.remove(), 400); };
  $("avisos").append(aviso);
  setTimeout(fecharAviso, tempo);
}

// Janela: confirmar (sim/não) ou digitar um texto. Devolve uma Promise.
let janelaAberta = null;
function janela({ titulo, corpo = null, campo = null, sim = "Confirmar" }) {
  return new Promise((resolve) => {
    if (janelaAberta) janelaAberta(null);
    $("janela-titulo").textContent = titulo;
    const entrada = campo ? el("input", { type: "text", placeholder: campo, autocomplete: "off", spellcheck: "false" }) : null;
    $("janela-corpo").replaceChildren(...[corpo, entrada].filter(Boolean));
    $("janela-sim").firstChild.textContent = `${sim} `;
    $("janela").hidden = false;
    requestAnimationFrame(() => $("janela").classList.add("aberta"));
    if (entrada) setTimeout(() => entrada.focus(), 50);
    janelaAberta = (valor) => {
      janelaAberta = null;
      $("janela").classList.remove("aberta");
      setTimeout(() => { if (!janelaAberta) $("janela").hidden = true; }, 300);
      resolve(valor);
    };
    $("janela-sim").onclick = () => janelaAberta?.(entrada ? entrada.value.trim() || null : true);
    $("janela-nao").onclick = () => janelaAberta?.(null);
  });
}

// ------------------------------------------- agenda: criar e apagar
async function novoEvento() {
  const texto = await janela({ titulo: "Novo evento na agenda", campo: "ex.: dentista amanhã às 15h · reunião sexta das 14 às 16", sim: "Criar" });
  if (texto) comando(/^(marca|agendar|adiciona|cria|coloca|anota)\b/i.test(texto) ? texto : `marca ${texto}`);
}

async function apagarEvento(ev) {
  const quando = `${ev.data ? ev.data.split("-").reverse().slice(0, 2).join("/") + " · " : ""}${ev.dia_todo ? "dia todo" : `${ev.inicio}–${ev.fim}`}`;
  const ok = await janela({
    titulo: "Apagar este evento?",
    corpo: el("div", { class: "janela-evento" }, el("strong", {}, ev.titulo), el("span", {}, quando),
      ev.recorrente ? el("small", {}, "É um evento repetido: só esta vez será apagada.") : null),
    sim: "Apagar",
  });
  if (!ok) return false;
  try {
    await api(`/api/agenda/evento/${encodeURIComponent(ev.id)}`, { method: "DELETE" });
    avisar(`Apagado: ${ev.titulo}`);
    await carregarAgenda();
    return true;
  } catch (erro) {
    avisar(erro.message, { erro: true });
    return false;
  }
}

function acharEvento(id) {
  for (const d of dados.agenda?.dias || []) {
    const ev = d.eventos.find((e) => e.id === id);
    if (ev) return { ...ev, data: d.data };
  }
  return null;
}

// ------------------------------------------- frases montadas com os dados
const horaFalada = (hhmm) => { const [h, m] = hhmm.split(":"); return m === "00" ? `${+h}h` : `${+h}h${m}`; };
const juntar = (itens) => (itens.length > 1 ? `${itens.slice(0, -1).join(", ")} e ${itens.at(-1)}` : itens[0] || "");
const nomesEventos = (lista) => lista.map((e) => (e.dia_todo ? e.titulo : `${e.titulo} às ${horaFalada(e.inicio)}`));

function fraseClima() {
  const c = dados.clima;
  if (!c) return "";
  const temps = c.previsao.map((p) => p.temperatura);
  const chuva = Math.max(0, ...c.previsao.map((p) => p.chuva));
  let frase = `Agora faz ${c.temperatura} graus em ${c.cidade}, com ${c.descricao}.`;
  if (temps.length) frase += ` Nas próximas horas, entre ${Math.min(...temps)} e ${Math.max(...temps)} graus.`;
  frase += chuva >= 30 ? ` Tem ${chuva}% de chance de chuva, melhor levar guarda-chuva.` : " Sem chuva à vista.";
  return frase;
}

function fraseAgenda(dia = "hoje") {
  const a = dados.agenda;
  if (!a) return "";
  if (dia === "amanha") return a.amanha.length ? `Amanhã você tem ${juntar(nomesEventos(a.amanha.slice(0, 5)))}.` : "Amanhã sua agenda tá livre.";
  const agora = a.hoje.find((e) => e.agora);
  const resto = a.hoje.filter((e) => !e.agora);
  const prefixo = agora ? `Agora é hora de ${agora.titulo}, até as ${horaFalada(agora.fim)}. ` : "";
  if (resto.length) return `${prefixo}${agora ? "Depois, hoje ainda tem" : "Hoje você ainda tem"} ${juntar(nomesEventos(resto.slice(0, 4)))}.`;
  const livre = agora ? "Depois disso, hoje tá livre." : "Hoje sua agenda tá livre.";
  return a.amanha.length ? `${prefixo}${livre} Amanhã tem ${juntar(nomesEventos(a.amanha.slice(0, 3)))}.` : `${prefixo}${livre} Amanhã também.`;
}

function fraseEmail() {
  const e = dados.email;
  if (!e) return "";
  const n = e.total_nao_lidos ?? e.mensagens.length;
  if (!n) return "Nenhum e-mail não lido na caixa de entrada.";
  const frase = `Você tem ${n} ${n === 1 ? "e-mail não lido" : "e-mails não lidos"} na caixa de entrada.`;
  if (e.resumo) return `${frase} ${e.resumo.replace(/\.?$/, ".")}`;
  const nomes = [...new Set(e.mensagens.map((m) => m.remetente))].slice(0, 3);
  return `${frase} ${nomes.length === 1 ? "É de" : "Os mais recentes são de"} ${juntar(nomes)}.`;
}

function fraseTarefas() {
  const d = dados.notion;
  if (!d) return "";
  const fazendo = d.tarefas.filter((t) => t.etapa === "fazendo").map((t) => t.titulo);
  const n = d.tarefas.length;
  if (!n) return "Sua lista de tarefas no Notion está zerada.";
  let f = `No Notion, você tem ${n} ${n === 1 ? "tarefa aberta" : "tarefas abertas"}.`;
  if (fazendo.length) f += ` Em andamento: ${juntar(fazendo.slice(0, 3))}.`;
  return f;
}

// ----------------------------------------------------------------- fala
// Cada roteiro (briefing, clima, resposta...) ganha um número. Esc ou um
// roteiro novo trocam o número, e o roteiro antigo para no próximo passo.
let roteiroAtual = 0;
class Cancelado extends Error {}
const conferir = (id) => { if (id !== roteiroAtual) throw new Cancelado(); };

function escolherVoz() {
  const vozes = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith("pt"));
  for (const nome of ["Francisca", "Antonio", "Thalita", "Maria", "Daniel"]) {
    const v = vozes.find((v) => v.name.includes(nome) && v.lang === "pt-BR");
    if (v) return v;
  }
  return vozes.find((v) => v.lang === "pt-BR") || vozes[0] || null;
}

const dividirFrases = (texto) => texto.match(/[^.!?]+[.!?]*/g)?.map((f) => f.trim()).filter(Boolean) ?? [texto];

function falar(texto, id) {
  return new Promise((resolve, reject) => {
    const lista = dividirFrases(texto);
    const voz = escolherVoz();
    let i = 0;
    Orbe.estado = "falando";
    const proxima = () => {
      if (id !== roteiroAtual) return reject(new Cancelado());
      if (i >= lista.length) return resolve();
      const u = new SpeechSynthesisUtterance(lista[i]);
      u.lang = "pt-BR";
      if (voz) u.voice = voz;
      u.rate = 1.05;
      u.onboundary = () => Orbe.pulsar();
      // Às vezes o Edge não avisa que terminou a frase: um limite de tempo segue em frente
      let passou = false;
      const seguir = () => { if (passou) return; passou = true; clearTimeout(limite); i++; proxima(); };
      const limite = setTimeout(() => { speechSynthesis.cancel(); seguir(); }, 6000 + lista[i].length * 130);
      u.onend = u.onerror = seguir;
      $("fala").textContent = lista[i];
      speechSynthesis.speak(u);
    };
    proxima();
  });
}

function pararTudo({ fecharCena = true } = {}) {
  roteiroAtual++;
  speechSynthesis.cancel();
  pararOuvir();
  Orbe.estado = "parado";
  marcarBotao(null);
  if (fecharCena) Cenas.fechar();
  $("fala").textContent = "";
  estadoParado();
}

// Roda um roteiro: cuida do cancelamento, do botão aceso e da volta à tela inicial.
async function executar(nomeBotao, passos, { segurar = 4500 } = {}) {
  pararTudo({ fecharCena: false });
  const id = roteiroAtual;
  marcarBotao(nomeBotao);
  $("voce").textContent = $("voce").dataset.manter ? $("voce").textContent : "";
  delete $("voce").dataset.manter;
  try {
    await passos(id);
    conferir(id);
    await esperar(segurar);  // deixa a última cena na tela mais um pouco
    conferir(id);
    Cenas.fechar();
    Orbe.estado = "parado";
    marcarBotao(null);
    $("fala").textContent = "";
    estadoParado();
  } catch (erro) {
    if (erro instanceof Cancelado) return;
    Orbe.estado = "parado";
    marcarBotao(null);
    setEstado(`Ops: ${erro.message}`);
  }
}

function marcarBotao(nome) {
  for (const b of document.querySelectorAll(".botoes button")) b.classList.toggle("ativo", b.dataset.acao === nome);
}

// --------------------------------------------------------------- roteiros
async function cenaClima(id, { comVoz = true } = {}) {
  if (!dados.clima) return comVoz && falar("O clima ainda não está configurado.", id);
  const animacao = Cenas.clima(dados.clima);
  if (Orbe.estado === "parado") Orbe.estado = "pensando";  // gira durante o escaneio
  if (comVoz) {
    await esperar(1800); conferir(id);
    await falar(fraseClima(), id);
  }
  await animacao; conferir(id);
}

async function cenaAgenda(id, dia = "hoje", { comVoz = true, fala = "" } = {}) {
  if (!dados.agenda) return comVoz && falar("A agenda ainda não está configurada.", id);
  if (dia !== "hoje" && dia !== "amanha" && !dados.agenda.dias) { await carregarAgenda(); conferir(id); }
  Cenas.agenda(dados.agenda, dia);
  // Outro dia ("domingo"): a frase vem pronta do Hub, montada com os dados da agenda
  if (comVoz) await falar(fala || fraseAgenda(dia), id);
}

async function cenaEmail(id, { comVoz = true } = {}) {
  if (!dados.email) return comVoz && falar("O e-mail ainda não está configurado. Rode o configurar-email.", id);
  Cenas.email(dados.email);
  if (comVoz) await falar(fraseEmail(), id);
}

async function cenaNoticias(id, { comVoz = true } = {}) {
  const lista = dados.noticias.slice(0, 3);
  if (!lista.length) return comVoz && falar("Não achei notícias agora.", id);
  const carrossel = Cenas.noticias(lista);
  if (!comVoz) {
    for (let i = 1; i < carrossel.total; i++) { await esperar(5000); conferir(id); carrossel.mostrar(i); }
    await esperar(4000);
    return;
  }
  await falar("As principais notícias.", id);
  for (let i = 0; i < carrossel.total; i++) {
    carrossel.mostrar(i);
    await esperar(i ? 700 : 300); conferir(id);
    await falar(lista[i].titulo.replace(/\.?$/, "."), id);
    await esperar(600); conferir(id);
  }
}

async function cenaTarefas(id, { comVoz = true } = {}) {
  if (!dados.notion) return comVoz && falar("O Notion ainda não está configurado. Rode o configurar-notion.", id);
  Cenas.tarefas(dados.notion);
  if (comVoz) await falar(fraseTarefas(), id);
}

// Briefing: tudo montado com dados reais, por isso começa na hora (sem esperar a IA)
async function briefing() {
  if (Orbe.estado === "falando" && Cenas.atual) return pararTudo();
  await executar("briefing", async (id) => {
    Orbe.estado = "pensando";
    setEstado("Atualizando os dados…");
    await Promise.race([Promise.all([carregarClima(), carregarAgenda(), carregarEmail(), carregarNoticias(), carregarNotion()]), esperar(5000)]);
    conferir(id);
    const s = saudacao();
    Cenas.saudacao({ texto: s, nome: NOME, clima: dados.clima, agenda: dados.agenda, email: dados.email, noticias: dados.noticias });
    await falar(`${s}, ${NOME}.`, id);
    await esperar(1200); conferir(id);
    if (dados.clima) await cenaClima(id);
    if (dados.agenda) { await esperar(800); conferir(id); await cenaAgenda(id); }
    if (dados.notion && dados.notion.tarefas.length) { await esperar(800); conferir(id); await cenaTarefas(id); }
    if (dados.email) { await esperar(800); conferir(id); await cenaEmail(id); }
    if (dados.noticias.length) { await esperar(800); conferir(id); await cenaNoticias(id); }
    if (MUSICA_DEPOIS_DO_BRIEFING.ligado && new Date().getHours() < MUSICA_DEPOIS_DO_BRIEFING.ate_as && !dados.musica?.tocando) {
      await esperar(600); conferir(id);
      await falar("Pra começar bem o dia, uma música.", id);
      controlarMusica("tocar");
    }
  }, { segurar: 2500 });
}

const ROTEIROS = {
  briefing: () => briefing(),
  clima: () => executar("clima", (id) => cenaClima(id)),
  agenda: (dia, fala) => executar("agenda", (id) => cenaAgenda(id, dia, { fala })),
  noticias: () => executar("noticias", (id) => cenaNoticias(id)),
  email: () => executar("email", async (id) => { await carregarEmail(); conferir(id); await cenaEmail(id); }),
  tarefas: () => executar(null, async (id) => { await carregarNotion(); conferir(id); await cenaTarefas(id); }),
  musica: () => controlarMusica(dados.musica?.tocando ? "pausa" : "tocar"),
  parar: () => pararTudo(),
  inicio: () => pararTudo(),
};

// ------------------------------------------------ voz no PC (microfone)
// O microfone só abre quando você clica em "Falar" ou aperta M. A tela grava
// em 16 kHz e para sozinha quando você fica 1,2 s em silêncio; o áudio vai
// para o Hub (/api/ouvir), que transforma em texto com o Whisper no próprio PC.
const VOZ = { inicioMax: 6000, silencio: 1200, maximo: 12000 };
let gravacao = null;   // {fluxo, ctx, no, partes, parar}

function pararOuvir() {
  if (gravacao) gravacao.cancelar();
}

function mensagemMicrofone(erro) {
  return {
    NotAllowedError: "O microfone foi bloqueado (Windows: Configurações > Privacidade > Microfone)",
    NotFoundError: "Nenhum microfone encontrado",
    NotReadableError: "O microfone está sendo usado por outro programa",
    SecurityError: "O navegador não deixou usar o microfone",
  }[erro.name] || `Microfone: ${erro.message || erro.name}`;
}

function reamostrar(audio, de, para) {
  const razao = de / para;
  const saida = new Float32Array(Math.floor(audio.length / razao));
  for (let i = 0; i < saida.length; i++) {
    const x = i * razao, i0 = Math.floor(x), f = x - i0;
    saida[i] = audio[i0] * (1 - f) + (audio[i0 + 1] ?? audio[i0]) * f;
  }
  return saida;
}

// Avisa o Hub: o "Hey Jarvis" só volta a escutar depois que a tela solta o microfone
function microfoneLivre(motivo) {
  api("/api/despertar/livre", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ motivo }) }).catch(() => {});
}

async function ouvir() {
  if (gravacao) return gravacao.terminar();          // M de novo = "terminei de falar"
  pararTudo({ fecharCena: false });
  const id = roteiroAtual;
  if (!navigator.mediaDevices?.getUserMedia) return setEstado("Este navegador não deixa usar o microfone");
  let fluxo;
  try {
    fluxo = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  } catch (erro) {
    Orbe.estado = "parado";
    microfoneLivre(`microfone não abriu (${erro.name})`);
    return setEstado(mensagemMicrofone(erro));
  }
  if (id !== roteiroAtual) { fluxo.getTracks().forEach((t) => t.stop()); microfoneLivre("desistiu de gravar"); return; }

  // Tenta gravar direto em 16 kHz; se o navegador não deixar, grava normal e converte no fim
  let ctx, fonte;
  try {
    ctx = new AudioContext({ sampleRate: 16000 });
    fonte = ctx.createMediaStreamSource(fluxo);
  } catch {
    if (ctx) ctx.close().catch(() => {});
    ctx = new AudioContext();
    fonte = ctx.createMediaStreamSource(fluxo);
  }
  const taxa = ctx.sampleRate;
  const no = ctx.createScriptProcessor(4096, 1, 1);
  const partes = [];
  const inicio = performance.now();
  let ruido = 0.01, falou = false, ultimaVoz = 0, fim = null;

  const encerrar = (motivo) => {
    if (gravacao?.id !== id) return false;       // já encerrou
    clearInterval(vigia);
    no.onaudioprocess = null;
    no.disconnect(); fonte.disconnect();
    fluxo.getTracks().forEach((t) => t.stop());
    ctx.close().catch(() => {});
    gravacao = null;
    microfoneLivre(motivo);
    return true;
  };
  const resultado = new Promise((resolve) => { fim = resolve; });
  gravacao = {
    id,
    terminar: (motivo = "gravação terminou") => { if (encerrar(motivo)) fim("terminou"); },
    cancelar: () => { if (encerrar("gravação cancelada")) fim("cancelado"); },
  };
  // Vigia: se o som não chegar (microfone preso, áudio suspenso), não fica aberto para sempre
  let ultimoSom = inicio;
  const vigia = setInterval(() => {
    const agora = performance.now();
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    if (agora - ultimoSom > 3000) gravacao?.terminar(`sem som do microfone (áudio ${ctx.state})`);
    else if (agora - inicio > VOZ.maximo + 2000) gravacao?.terminar("tempo máximo");
  }, 500);

  no.onaudioprocess = (ev) => {
    const dados = ev.inputBuffer.getChannelData(0);
    ultimoSom = performance.now();
    partes.push(new Float32Array(dados));
    let soma = 0;
    for (let i = 0; i < dados.length; i++) soma += dados[i] * dados[i];
    const nivel = Math.sqrt(soma / dados.length);
    const agora = performance.now() - inicio;
    if (agora < 400) { ruido = Math.min(0.025, Math.max(ruido, nivel)); return; }   // barulho do ambiente (com teto: você pode já estar falando)
    const limiar = Math.max(0.02, ruido * 2.5);
    Orbe.ouvir(Math.min(1, nivel / (limiar * 3)));
    if (nivel > limiar) { falou = true; ultimaVoz = agora; }
    if (!gravacao) return;
    if (falou && agora - ultimaVoz > VOZ.silencio) gravacao.terminar();
    else if (!falou && agora > VOZ.inicioMax) gravacao.terminar();
    else if (agora > VOZ.maximo) gravacao.terminar();
  };
  fonte.connect(no);
  no.connect(ctx.destination);
  Orbe.estado = "ouvindo";
  marcarBotao("ouvir");
  setEstado("Ouvindo · pode falar (M para terminar)");
  $("voce").textContent = "";

  const motivo = await resultado;
  if (motivo === "cancelado" || id !== roteiroAtual) return;
  marcarBotao(null);
  if (!falou) { Orbe.estado = "parado"; setEstado("Não ouvi nada · aperte M e fale"); return; }

  // Junta os pedaços e manda para o Whisper no PC
  const total = partes.reduce((n, p) => n + p.length, 0);
  let audio = new Float32Array(total);
  let pos = 0;
  for (const p of partes) { audio.set(p, pos); pos += p.length; }
  if (taxa !== 16000) audio = reamostrar(audio, taxa, 16000);
  Orbe.estado = "pensando";
  setEstado("Entendendo o que você falou…");
  let texto = "";
  try {
    ({ texto } = await api("/api/ouvir", { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: audio.buffer }));
  } catch (erro) {
    Orbe.estado = "parado";
    return setEstado(`Voz: ${erro.message}`);
  }
  if (id !== roteiroAtual) return;
  if (!texto.trim()) { Orbe.estado = "parado"; setEstado("Não entendi · aperte M e fale de novo"); return; }
  comando(texto.trim());
}

async function comando(texto) {
  $("voce").textContent = texto;
  $("voce").dataset.manter = "1";
  Orbe.estado = "pensando";
  setEstado("Pensando…");
  const id = roteiroAtual;
  let r;
  try {
    r = await api("/api/comando", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texto }) });
  } catch (erro) {
    Orbe.estado = "parado";
    return setEstado(`Ops: ${erro.message}`);
  }
  if (id !== roteiroAtual) return;
  if (r.acao === "musica") {
    Orbe.estado = "parado"; estadoParado();
    setTimeout(carregarMusica, 800); setTimeout(carregarMusica, 3000);
    if (r.fala) { avisar(r.fala); if (r.controle === "tocar" && r.ok === false) return executar(null, (idR) => falar(r.fala, idR), { segurar: 0 }); }
    if (r.controle === "info" && r.fala) return executar(null, (idR) => falar(r.fala, idR), { segurar: 0 });
    return;
  }
  if (r.acao === "tarefas") { dados.notion = r.notion?.configurado ? r.notion : dados.notion; return ROTEIROS.tarefas(); }
  if (r.acao === "tarefa_criar") {
    carregarNotion();
    return executar(null, async (idR) => { await falar(r.fala, idR); }, { segurar: 0 });
  }
  if (r.acao === "agenda_criar") {
    if (!r.evento) return executar(null, async (idR) => { Cenas.resposta(texto, r.fala); await falar(r.fala, idR); }, { segurar: 4000 });
    await carregarAgenda();
    const hoje = new Date();
    const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const amanha = new Date(hoje.getTime() + 864e5);
    const dia = r.evento.data === iso(hoje) ? "hoje" : r.evento.data === iso(amanha) ? "amanha" : r.evento.data;
    avisar(`Criado: ${r.evento.titulo}`, { acao: { rotulo: "Desfazer", fn: async () => {
      await api(`/api/agenda/evento/${encodeURIComponent(r.evento.id)}`, { method: "DELETE" }).catch((e) => avisar(e.message, { erro: true }));
      avisar(`Desfeito: ${r.evento.titulo}`); carregarAgenda();
    } }, tempo: 10000 });
    return executar("agenda", async (idR) => { Cenas.agenda(dados.agenda, dia, r.evento.id); await falar(r.fala, idR); }, { segurar: 4500 });
  }
  if (r.acao === "agenda_remover") {
    if (!r.candidatos || !r.candidatos.length) {
      return executar(null, async (idR) => { Cenas.resposta(texto, r.fala); await falar(r.fala, idR); }, { segurar: 4000 });
    }
    pararTudo({ fecharCena: false });
    const idR = roteiroAtual;
    falar(r.fala, idR).catch(() => {});
    const apagou = await apagarEvento(r.candidatos[0]);
    speechSynthesis.cancel();
    if (apagou) executar(null, (i) => falar("Feito, apaguei.", i), { segurar: 0 });
    else { Orbe.estado = "parado"; estadoParado(); }
    return;
  }
  if (ROTEIROS[r.acao]) return ROTEIROS[r.acao](r.dia, r.fala);
  // Hora e data: frase pronta do Hub, com o relógio do PC (a IA não sabe as horas)
  if (r.acao === "hora" || r.acao === "data") {
    return executar(null, async (idR) => {
      Cenas.resposta(texto, r.fala);
      await falar(r.fala, idR);
    }, { segurar: 5000 });
  }
  // Mini-Pilot: volume, bloquear, abrir programa. Volume responde sem falar.
  if (r.acao === "computador") {
    Orbe.estado = "parado"; estadoParado();
    if (r.fala) { avisar(r.fala); return executar(null, (idR) => falar(r.fala, idR), { segurar: 0 }); }
    return;
  }
  if (r.acao === "pergunta") {
    if (r.atualizar === "agenda") carregarAgenda();
    if (r.atualizar === "tarefas") carregarNotion();
    if (r.confirmar) {   // "Quer que eu apague...?": responde na janela
      pararTudo({ fecharCena: false });
      falar(r.resposta, roteiroAtual).catch(() => {});
      const sim = await janela({ titulo: r.resposta, sim: "Sim" });
      speechSynthesis.cancel();
      return comando(sim ? "sim" : "não");
    }
    return executar(null, async (idR) => {
      Cenas.resposta(texto, r.resposta);
      await falar(r.resposta, idR);
    }, { segurar: 7000 });
  }
  Orbe.estado = "parado";
  setEstado("Não entendi. Tenta de novo (M)");
}

// ------------------------------------------------- recados (ex.: Alexa)
// A tela pergunta ao Hub se tem recado, e o Hub segura a resposta até chegar um.
//  despertar -> ouviu "Hey Jarvis": abre o microfone
//  bom_dia  -> briefing completo (com voz)
//  chamado  -> "Alexa, chama o Jarvis": orbe em modo ouvindo
//  cena     -> mostra a cena do que a Alexa está respondendo (sem voz, quem fala é ela)
let timerMudo = null;
async function verEventos() {
  let eventos = [];
  try { ({ eventos } = await api("/api/eventos?esperar=2")); } catch { return; }  // Hub fora do ar: tenta de novo
  for (const e of eventos) {
    if (e.tipo === "bom_dia") { briefing(); continue; }
    if (e.tipo === "despertar") { if (gravacao) gravacao.cancelar(); Orbe.onda(); ouvir(); continue; }
    if (e.tipo !== "cena") continue;
    clearTimeout(timerMudo);
    if (e.nome === "inicio") { pararTudo(); continue; }
    if (e.nome === "chamado") {
      pararTudo();
      Orbe.estado = "ouvindo";
      setEstado("Alexa · pode falar");
      timerMudo = setTimeout(() => { if (Orbe.estado === "ouvindo" && !gravacao) { Orbe.estado = "parado"; estadoParado(); } }, 12000);
      continue;
    }
    // Cena muda: a Alexa fala, o monitor mostra
    pararTudo({ fecharCena: false });
    const id = roteiroAtual;
    Orbe.estado = "falando";
    setEstado("Alexa respondendo");
    const passos = {
      clima: () => cenaClima(id, { comVoz: false }),
      agenda: () => cenaAgenda(id, e.dia || "hoje", { comVoz: false }),
      email: async () => { await carregarEmail(); cenaEmail(id, { comVoz: false }); },
      noticias: () => cenaNoticias(id, { comVoz: false }),
      resposta: () => Cenas.resposta(e.pergunta, e.texto),
    }[e.nome];
    if (!passos) continue;
    Promise.resolve(passos()).catch(() => {});
    const duracao = e.nome === "noticias" ? 16000 : 13000;
    timerMudo = setTimeout(() => { if (id === roteiroAtual) pararTudo(); }, duracao);
  }
}

// ----------------------------------------------------------------- início
// Cliques nos cards: tarefa do Notion avança, × apaga evento, controles do Spotify
document.addEventListener("click", (ev) => {
  const tarefa = ev.target.closest("#card-notion li[data-id]");
  if (tarefa) return avancarTarefa(tarefa);
  const apagar = ev.target.closest("#card-agenda .apagar");
  if (apagar) { const e = acharEvento(apagar.dataset.id); if (e) apagarEvento(e); return; }
  const botaoMusica = ev.target.closest("[data-musica]");
  if (botaoMusica) return controlarMusica(botaoMusica.dataset.musica);
});
$("agenda-novo").addEventListener("click", (ev) => { ev.stopPropagation(); novoEvento(); });
$("notion-novo").addEventListener("click", async (ev) => {
  ev.stopPropagation();
  const titulo = await janela({ titulo: "Nova tarefa no Notion", campo: "ex.: estudar FastAPI", sim: "Adicionar" });
  if (!titulo) return;
  try { await api("/api/notion/tarefa", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ titulo }) }); avisar(`Tarefa criada: ${titulo}`); carregarNotion(); }
  catch (erro) { avisar(erro.message, { erro: true }); }
});

// Cards reagem ao mouse: inclinam na direção do cursor, sobem e acendem um reflexo
function ligarCards() {
  for (const card of document.querySelectorAll(".card")) {
    card.addEventListener("pointermove", (ev) => {
      const r = card.getBoundingClientRect();
      const x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
      card.style.setProperty("--ry", `${(x - 0.5) * 9}deg`);
      card.style.setProperty("--rx", `${(0.5 - y) * 7}deg`);
      card.style.setProperty("--mx", `${x * 100}%`);
      card.style.setProperty("--my", `${y * 100}%`);
      card.style.setProperty("--ty", "-4px");
      card.style.setProperty("--zoom", "1.015");
      card.style.setProperty("--brilho", "0.13");
      card.classList.add("sob-mouse");
    });
    card.addEventListener("pointerleave", () => {
      for (const v of ["--rx", "--ry", "--ty", "--zoom", "--brilho"]) card.style.removeProperty(v);
      card.classList.remove("sob-mouse");
    });
  }
}
ligarCards();
$("botoes").addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  b.blur();
  if (b.dataset.acao === "ouvir") return ouvir();
  ROTEIROS[b.dataset.acao]?.();
});
const ATALHOS = { c: "clima", a: "agenda", n: "noticias", e: "email", s: "musica" };
document.addEventListener("keydown", (ev) => {
  if (janelaAberta) {   // janela aberta: Enter confirma, Esc cancela, o resto é digitação
    if (ev.key === "Enter") { ev.preventDefault(); $("janela-sim").click(); }
    else if (ev.key === "Escape") { ev.preventDefault(); janelaAberta(null); }
    return;
  }
  if (ev.repeat || ev.ctrlKey || ev.altKey || ev.metaKey) return;
  if (ev.key === "+" && dados.agenda?.escrita) { ev.preventDefault(); return novoEvento(); }
  if (ev.key.toLowerCase() === "t" && dados.notion) { ev.preventDefault(); return $("notion-novo").click(); }
  if (ev.key === "MediaTrackNext" || ev.key === "MediaTrackPrevious" || ev.key === "MediaPlayPause") return setTimeout(carregarMusica, 600);
  const tecla = ev.key.toLowerCase();
  if (ev.code === "Space") { ev.preventDefault(); briefing(); }
  else if (tecla === "m") ouvir();
  else if (tecla === "escape") pararTudo();
  else if (tecla === "r") { carregarClima(); carregarAgenda(); carregarNoticias(); carregarEmail(); carregarNotion(); carregarMusica(); setEstado("Dados atualizados"); }
  else if (ATALHOS[tecla]) ROTEIROS[ATALHOS[tecla]]();
});
speechSynthesis.onvoiceschanged = () => escolherVoz();

Orbe.iniciar($("orbe"), { aoClicar: () => ouvir() });
atualizarRelogio();
setInterval(atualizarRelogio, 1000);
estadoParado();
setInterval(() => { if (Orbe.estado === "parado" && !Cenas.atual) estadoParado(); }, 60 * 1000);

carregarClima();
carregarAgenda();
carregarNoticias();
carregarEmail();
carregarNotion();
carregarMusica();
setInterval(carregarNotion, 2 * 60 * 1000);
setInterval(carregarMusica, 3000);
setInterval(carregarClima, 15 * 60 * 1000);
setInterval(carregarAgenda, 5 * 60 * 1000);
setInterval(carregarNoticias, 10 * 60 * 1000);
setInterval(carregarEmail, 5 * 60 * 1000);
(async () => {
  for (;;) {
    const inicio = Date.now();
    await verEventos().catch(() => {});
    if (Date.now() - inicio < 300) await esperar(700);   // Hub fora do ar: não insiste sem parar
  }
})();
