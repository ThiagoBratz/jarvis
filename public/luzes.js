// Aba "Luzes". As chaves da Tuya ficam na nuvem (cerebro/luzes.py): aqui só chegam nomes e estados.
"use strict";

const CORES = [["Vermelho", "#ff0000"], ["Laranja", "#ff7a00"], ["Amarelo", "#ffd000"], ["Verde", "#00ff3c"],
  ["Ciano", "#00e5ff"], ["Azul", "#0040ff"], ["Roxo", "#8b00ff"], ["Rosa", "#ff2d95"]];
// texto do botão, nome completo (leitor de tela) e temperatura
const BRANCOS = [["Quente", "Branco quente", 0], ["Neutro", "Branco neutro", 50], ["Frio", "Branco frio", 100]];

let lampadas = [];
let falhasLuz = {};
let filaLuz = Promise.resolve();      // um comando por vez, na ordem dos toques
let pendentesLuz = 0;

const avisoLuz = (texto) => { $("aviso-luzes").textContent = texto; };

async function carregarLuzes() {
  lampadas = [];
  falhasLuz = {};
  $("lista-luzes").replaceChildren();
  avisoLuz("Procurando as lâmpadas…");
  try {
    const r = await api("luzes_ver");
    if (!r.configurado) return avisoLuz("Falta conectar as lâmpadas: cadastre as variáveis da Tuya na Vercel.");
    lampadas = r.lampadas;
    avisoLuz(lampadas.length ? "" : "Nenhuma lâmpada na conta vinculada à Tuya.");
    desenharLuzes();
  } catch (erro) { avisoLuz(erro.message); }
}

// A tela só muda o que a Tuya confirmou
function aplicarLuz(ids, mudanca) {
  for (const l of lampadas.filter((l) => ids.includes(l.id))) {
    delete falhasLuz[l.id];
    if ("ligar" in mudanca) l.ligada = mudanca.ligar;
    else l.ligada = true;
    if ("brilho" in mudanca) l.brilho = mudanca.brilho;
    if ("cor" in mudanca) { l.cor = mudanca.cor; l.modo = "colour"; }
    if ("temp" in mudanca) l.modo = "white";
  }
}

function mudarLuz(ids, mudanca) {
  pendentesLuz++;
  avisoLuz("Enviando…");
  filaLuz = filaLuz.then(async () => {
    try {
      const r = await api("luzes_mudar", { ids, ...mudanca });
      aplicarLuz(r.feitas, mudanca);
      for (const f of r.falhas) falhasLuz[f.id] = f.motivo;
      avisoLuz(r.falhas.length ? `Falhou: ${r.falhas.map((f) => `${f.nome} (${f.motivo})`).join(", ")}` : "Pronto.");
    } catch (erro) { avisoLuz(erro.message); }
    // redesenha no fim: se algo falhou, os controles voltam ao estado verdadeiro
    if (--pendentesLuz === 0) desenharLuzes();
  });
}

// Os controles mandam o comando ao soltar ("change"), não a cada movimento
function controlesLuz(ids, { brilho, cor, temBrilho, temCor, temBranco }) {
  const partes = [];
  if (temBrilho) {
    const numero = el("small", { textContent: `Brilho ${brilho}%` });
    const barra = el("input", { type: "range", min: 1, max: 100, value: brilho });
    barra.setAttribute("aria-label", "Brilho");
    barra.addEventListener("input", () => { numero.textContent = `Brilho ${barra.value}%`; });
    barra.addEventListener("change", () => mudarLuz(ids, { brilho: Number(barra.value) }));
    partes.push(el("div", {}, numero, barra));
  }
  if (temCor) {
    const prontas = CORES.map(([nome, valor]) => {
      const b = el("button", { type: "button", title: nome, onclick: () => mudarLuz(ids, { cor: valor }) });
      b.setAttribute("aria-label", nome);
      b.style.background = valor;
      return b;
    });
    const livre = el("input", { type: "color", value: cor, title: "Outra cor" });
    livre.setAttribute("aria-label", "Outra cor");
    let espera;      // o seletor do iPhone avisa várias vezes enquanto se escolhe
    livre.addEventListener("change", () => {
      clearTimeout(espera);
      espera = setTimeout(() => mudarLuz(ids, { cor: livre.value }), 700);
    });
    partes.push(el("div", { className: "luz-cores" }, ...prontas, livre));
  }
  if (temBranco) {
    partes.push(el("div", { className: "luz-brancos" }, ...BRANCOS.map(([texto, nome, temp]) => {
      const b = el("button", { type: "button", textContent: texto, onclick: () => mudarLuz(ids, { temp }) });
      b.setAttribute("aria-label", nome);
      return b;
    })));
  }
  return partes;
}

function cartaoLuz(titulo, estado, botoes, controles, falha) {
  return el("div", { className: "luz" },
    el("div", { className: "luz-topo" }, el("span", {}, el("b", { textContent: titulo }), el("small", { textContent: estado })),
      el("span", { className: "luz-linha" }, ...botoes)),
    falha && el("small", { className: "luz-falha", textContent: `Falhou: ${falha}` }),
    ...controles);
}

const botaoLuz = (texto, ids, ligar) => el("button", { type: "button", textContent: texto, onclick: () => mudarLuz(ids, { ligar }) });

function desenharLuzes() {
  if (!lampadas.length) return;
  const ids = lampadas.map((l) => l.id);
  const tem = (campo) => lampadas.some((l) => l[campo]);
  const brilhos = lampadas.map((l) => l.brilho).filter(Boolean);
  const media = brilhos.length ? Math.round(brilhos.reduce((a, b) => a + b) / brilhos.length) : 100;
  const todas = cartaoLuz("Todas", `${lampadas.length} lâmpadas`,
    [botaoLuz("Ligar", ids, true), botaoLuz("Desligar", ids, false)],
    controlesLuz(ids, { brilho: media, cor: "#ffffff", temBrilho: tem("tem_brilho"), temCor: tem("tem_cor"), temBranco: tem("tem_branco") }));
  const cartoes = lampadas.map((l) => {
    if (!l.online) return cartaoLuz(l.nome, "Sem conexão", [], [], falhasLuz[l.id]);
    if (l.erro) return cartaoLuz(l.nome, l.erro, [], [], falhasLuz[l.id]);
    return cartaoLuz(l.nome, l.ligada ? "Ligada" : "Desligada", [botaoLuz(l.ligada ? "Desligar" : "Ligar", [l.id], !l.ligada)],
      controlesLuz([l.id], { brilho: l.brilho || 100, cor: l.cor, temBrilho: l.tem_brilho, temCor: l.tem_cor, temBranco: l.tem_branco }),
      falhasLuz[l.id]);
  });
  $("lista-luzes").replaceChildren(todas, ...cartoes);
}

// O botão do menu abre a mesma folha das outras seções, sem carregar a memória
$("menu-luzes").addEventListener("click", (ev) => {
  ev.stopPropagation();
  $("menu").close();
  $("titulo-folha").textContent = "Luzes";
  $("erro-folha").textContent = "";
  document.querySelectorAll("#memoria section").forEach((s) => { s.hidden = s.dataset.secao !== "luzes"; });
  $("memoria").showModal();
  carregarLuzes();
});
