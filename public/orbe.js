// JARVIS: orbe de partículas (esfera 3D desenhada num canvas 2D), interativo.
// Estados: parado (respira), pensando (gira rápido), falando (pulsa com a voz),
// ouvindo (contrai e solta ondas, quando o microfone ou a Alexa estão abertos).
//
// Interação com o mouse:
//   passar por cima  -> as partículas fogem do cursor e o orbe "olha" para ele
//   arrastar         -> gira a esfera (com inércia, como uma bola de verdade)
//   clicar           -> onda de choque + o que estiver em aoClicar (abrir o microfone)
//   rodinha          -> expande / contrai a nuvem de partículas
"use strict";

const Orbe = (() => {
  // ---------------------------------------------------------- partículas
  const NS = 2300;   // na superfície (esfera de Fibonacci: bem espalhadas, sem polos amontoados)
  const NI = 650;    // poeira dentro da esfera (dá profundidade, como no vídeo de referência)
  const N = NS + NI;
  const P = {
    x: new Float32Array(N), y: new Float32Array(N), z: new Float32Array(N),
    fase: new Float32Array(N), tam: new Float32Array(N),
    ox: new Float32Array(N), oy: new Float32Array(N),   // deslocamento na tela (empurrão do mouse)
    vx: new Float32Array(N), vy: new Float32Array(N),
  };
  const ouro = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < NS; i++) {
    const y = 1 - (i / (NS - 1)) * 2, r = Math.sqrt(1 - y * y), a = ouro * i;
    P.x[i] = Math.cos(a) * r; P.y[i] = y; P.z[i] = Math.sin(a) * r;
    P.fase[i] = Math.random() * Math.PI * 2; P.tam[i] = 0.55 + Math.random() * 1.05;
  }
  for (let i = NS; i < N; i++) {
    const t = Math.random() * Math.PI * 2, u = Math.acos(2 * Math.random() - 1);
    const r = Math.cbrt(Math.random()) * 0.92;
    P.x[i] = Math.sin(u) * Math.cos(t) * r; P.y[i] = Math.cos(u) * r; P.z[i] = Math.sin(u) * Math.sin(t) * r;
    P.fase[i] = Math.random() * Math.PI * 2; P.tam[i] = 0.4 + Math.random() * 0.7;
  }
  // Fiapos que saem da esfera (as "antenas" do orbe)
  const fios = Array.from({ length: 90 }, () => {
    const t = Math.random() * Math.PI * 2, u = Math.acos(2 * Math.random() - 1);
    return { x: Math.sin(u) * Math.cos(t), y: Math.cos(u), z: Math.sin(u) * Math.sin(t), comp: 0.08 + Math.random() * 0.22, fase: Math.random() * 6 };
  });

  // Cores prontas por nível de transparência (montar a string a cada partícula pesa)
  const NIVEIS = 48;
  const paleta = (rgb) => Array.from({ length: NIVEIS + 1 }, (_, i) => `rgba(${rgb}, ${(i / NIVEIS).toFixed(3)})`);
  const COR_AZUL = paleta("120, 205, 255"), COR_OUVINDO = paleta("190, 245, 255"), COR_BRANCA = paleta("215, 250, 255");
  const tom = (lista, alfa) => lista[Math.max(0, Math.min(NIVEIS, Math.round(alfa * NIVEIS)))];

  const s = {
    estado: "parado",
    energia: 0.15, pulso: 0, giroY: 0, giroX: 0.35,
    velY: 0, velX: 0,               // velocidade extra de giro (arrastar + inércia)
    inclX: 0, inclY: 0,             // orbe "olhando" para o cursor
    expandir: 1, expandirAlvo: 1, timerExpandir: null,
    ondas: [],                      // ondas do modo "ouvindo": raio relativo (0..1)
    choques: [],                    // ondas de choque dos cliques: {x, y, r, forca}
    voz: 0,
    mouse: { x: -1e4, y: -1e4, dentro: false, perto: 0 },
    arrasto: null,                  // {x, y, moveu}
    canvas: null, ctx: null, aoClicar: null,
  };

  function nivelDoEstado(t) {
    switch (s.estado) {
      case "pensando": return 0.5 + Math.sin(t / 180) * 0.08;
      case "falando": return 0.32 + s.pulso * 0.75;
      case "ouvindo": return 0.22 + Math.sin(t / 260) * 0.06 + s.voz * 0.6;
      default: return 0.12 + Math.sin(t / 1400) * 0.05 + s.mouse.perto * 0.12;
    }
  }

  // ---------------------------------------------------------- mouse
  function posicaoNoCanvas(ev) {
    const r = s.canvas.getBoundingClientRect();
    const dpr = s.canvas.width / (r.width || 1);
    return { x: (ev.clientX - r.left) * dpr, y: (ev.clientY - r.top) * dpr, r };
  }

  function ligarMouse() {
    const c = s.canvas;
    window.addEventListener("pointermove", (ev) => {
      const p = posicaoNoCanvas(ev);
      s.mouse.x = p.x; s.mouse.y = p.y;
      if (s.arrasto) {
        const dx = ev.clientX - s.arrasto.x, dy = ev.clientY - s.arrasto.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) s.arrasto.moveu = true;
        s.velY = dx * 0.0016; s.velX = dy * 0.0012;
        s.giroY += dx * 0.009; s.giroX = Math.max(-1.2, Math.min(1.2, s.giroX + dy * 0.006));
        s.arrasto.x = ev.clientX; s.arrasto.y = ev.clientY;
      }
    }, { passive: true });
    document.addEventListener("pointerleave", () => { s.mouse.x = s.mouse.y = -1e4; });
    c.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) return;
      s.arrasto = { x: ev.clientX, y: ev.clientY, moveu: false };
      c.setPointerCapture?.(ev.pointerId);
      document.body.classList.add("arrastando-orbe");
    });
    const soltar = (ev) => {
      if (!s.arrasto) return;
      const clique = !s.arrasto.moveu;
      s.arrasto = null;
      document.body.classList.remove("arrastando-orbe");
      if (clique && ev.type === "pointerup") {
        const p = posicaoNoCanvas(ev);
        choque(p.x, p.y, 1);
        s.aoClicar?.();
      }
    };
    c.addEventListener("pointerup", soltar);
    c.addEventListener("pointercancel", soltar);
    c.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      s.expandirAlvo = Math.max(0.75, Math.min(1.6, s.expandirAlvo - Math.sign(ev.deltaY) * 0.08));
      clearTimeout(s.timerExpandir);
      s.timerExpandir = setTimeout(() => { s.expandirAlvo = 1; }, 4000);   // volta sozinho
    }, { passive: false });
  }

  function choque(x, y, forca) {
    s.choques.push({ x, y, r: 0, forca });
    s.pulso = Math.max(s.pulso, 0.6 * forca);
  }

  // ---------------------------------------------------------- desenho
  function quadro(t) {
    const c = s.canvas;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const lado = Math.round(c.clientWidth * dpr);
    if (!lado) return requestAnimationFrame(quadro);
    if (c.width !== lado) { c.width = lado; c.height = lado; }
    const ctx = s.ctx;
    const meio = lado / 2;
    const R0 = lado * 0.3;

    // mouse perto do orbe? (0 = longe, 1 = em cima)
    const mdx = s.mouse.x - meio, mdy = s.mouse.y - meio;
    const mdist = Math.hypot(mdx, mdy);
    const pertoAlvo = Math.max(0, Math.min(1, 1 - (mdist - R0) / (R0 * 0.9)));
    s.mouse.perto += (pertoAlvo - s.mouse.perto) * 0.08;
    c.style.cursor = s.arrasto ? "grabbing" : mdist < R0 * 1.15 ? "pointer" : "";

    s.pulso *= 0.9;
    s.voz *= 0.85;
    s.energia += (nivelDoEstado(t) - s.energia) * 0.1;
    s.expandir += (s.expandirAlvo - s.expandir) * 0.08;
    const e = s.energia;
    const ouvindo = s.estado === "ouvindo";

    // giro: base + inércia do arrasto; inclinação suave na direção do cursor
    if (!s.arrasto) {
      s.giroY += (s.estado === "pensando" ? 0.025 : 0.0035 + e * 0.006) + s.velY;
      s.giroX += s.velX;
      s.giroX += (0.35 - s.giroX) * 0.01;      // volta devagar para a inclinação normal
      s.velY *= 0.96; s.velX *= 0.94;
    }
    const alvoIX = s.mouse.perto * Math.max(-1, Math.min(1, mdy / R0)) * 0.22;
    const alvoIY = s.mouse.perto * Math.max(-1, Math.min(1, mdx / R0)) * 0.3;
    s.inclX += (alvoIX - s.inclX) * 0.06;
    s.inclY += (alvoIY - s.inclY) * 0.06;

    ctx.clearRect(0, 0, lado, lado);
    ctx.globalCompositeOperation = "lighter";

    const R = R0 * (ouvindo ? 0.9 : 1) * (1 + e * 0.12) * s.expandir;

    // Brilho do núcleo (mais forte com o mouse em cima)
    const cor = ouvindo ? "140, 235, 255" : "79, 190, 255";
    const nucleo = ctx.createRadialGradient(meio, meio, 0, meio, meio, R * (0.9 + e * 0.5));
    nucleo.addColorStop(0, `rgba(235, 250, 255, ${0.8 + s.mouse.perto * 0.2})`);
    nucleo.addColorStop(0.12, `rgba(${cor}, ${0.7 + e * 0.25})`);
    nucleo.addColorStop(0.45, `rgba(30, 110, 255, ${0.14 + e * 0.15})`);
    nucleo.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = nucleo;
    ctx.beginPath(); ctx.arc(meio, meio, R * 1.6, 0, Math.PI * 2); ctx.fill();

    // ondas de choque (clique)
    for (const ch of s.choques) ch.r += lado * 0.012;
    s.choques = s.choques.filter((ch) => ch.r < lado * 0.8);

    const gy = s.giroY + s.inclY, gx = s.giroX + s.inclX;
    const cy = Math.cos(gy), sy = Math.sin(gy), cx = Math.cos(gx), sx = Math.sin(gx);
    const escala = lado / 520;
    const raioMouse = R * 0.42;
    const mouseAtivo = s.mouse.perto > 0.02 && !s.arrasto;
    const corP = ouvindo ? COR_OUVINDO : COR_AZUL;

    // orbe pequeno no canto (durante as cenas): metade das partículas basta e alivia o mapa
    const pulo = lado < 420 ? 2 : 1;
    for (let i = 0; i < N; i += pulo) {
      const dentro = i >= NS;
      const desloca = 1 + Math.sin(t / 700 + P.fase[i]) * 0.025 * (1 + e * 4) + s.pulso * 0.06 * Math.sin(P.fase[i] * 3);
      let x = P.x[i] * desloca, y = P.y[i] * desloca, z = P.z[i] * desloca;
      let tmp = x * cy - z * sy; z = x * sy + z * cy; x = tmp;
      tmp = y * cx - z * sx; z = y * sx + z * cx; y = tmp;
      const prof = (z + 1.6) / 2.6;                 // 0 = fundo, 1 = frente
      const bx = meio + x * R, by = meio + y * R;

      // física do empurrão: mola puxa de volta, mouse e ondas empurram para fora
      let fx = -P.ox[i] * 0.05, fy = -P.oy[i] * 0.05;
      if (mouseAtivo && prof > 0.45) {
        const dx = bx + P.ox[i] - s.mouse.x, dy = by + P.oy[i] - s.mouse.y;
        const d = Math.hypot(dx, dy);
        if (d < raioMouse && d > 0.01) {
          const f = (1 - d / raioMouse) ** 2 * 5 * escala * prof;
          fx += (dx / d) * f; fy += (dy / d) * f;
        }
      }
      for (const ch of s.choques) {
        const dx = bx - ch.x, dy = by - ch.y;
        const d = Math.hypot(dx, dy) || 1;
        const borda = Math.abs(d - ch.r);
        if (borda < 30 * escala) {
          const f = (1 - borda / (30 * escala)) * 7 * escala * ch.forca * (1 - ch.r / (lado * 0.8));
          fx += (dx / d) * f; fy += (dy / d) * f;
        }
      }
      P.vx[i] = (P.vx[i] + fx) * 0.84; P.vy[i] = (P.vy[i] + fy) * 0.84;
      P.ox[i] += P.vx[i]; P.oy[i] += P.vy[i];

      const px = bx + P.ox[i], py = by + P.oy[i];
      const agitado = Math.min(1, Math.hypot(P.ox[i], P.oy[i]) / (18 * escala));
      const alfa = (dentro ? 0.08 + prof * 0.35 : 0.12 + prof * prof * 0.8) + agitado * 0.3;
      ctx.fillStyle = agitado > 0.25 ? tom(COR_BRANCA, alfa) : tom(corP, alfa);
      const tam = P.tam[i] * escala * (0.6 + prof) * (1 + agitado * 0.6);
      ctx.fillRect(px, py, tam, tam);
    }

    // Fiapos para fora (crescem quando fala ou com o mouse perto)
    ctx.lineWidth = 1 * escala;
    for (const f of fios) {
      let x = f.x, y = f.y, z = f.z;
      let tmp = x * cy - z * sy; z = x * sy + z * cy; x = tmp;
      tmp = y * cx - z * sx; z = y * sx + z * cx; y = tmp;
      if (z < -0.2) continue;
      const comp = f.comp * (0.6 + e * 1.6 + s.mouse.perto * 0.6 + Math.sin(t / 500 + f.fase) * 0.2);
      ctx.strokeStyle = `rgba(120, 210, 255, ${0.12 + (z + 1) * 0.18})`;
      ctx.beginPath();
      ctx.moveTo(meio + x * R, meio + y * R);
      ctx.lineTo(meio + x * R * (1 + comp), meio + y * R * (1 + comp));
      ctx.stroke();
    }

    // Anéis em volta (o tracejado gira mais rápido com o mouse em cima)
    ctx.strokeStyle = `rgba(79, 216, 255, ${0.16 + e * 0.2 + s.mouse.perto * 0.15})`;
    ctx.lineWidth = 1.2 * escala;
    ctx.beginPath(); ctx.arc(meio, meio, R * 1.32, 0, Math.PI * 2); ctx.stroke();
    ctx.setLineDash([4 * escala, 10 * escala]);
    const angulo = s.giroY * (1 + s.mouse.perto);
    ctx.beginPath(); ctx.arc(meio, meio, R * 1.42, angulo, angulo + Math.PI * 1.3); ctx.stroke();
    ctx.setLineDash([2 * escala, 6 * escala]);
    ctx.globalAlpha = 0.35 + s.mouse.perto * 0.4;
    ctx.beginPath(); ctx.arc(meio, meio, R * 1.5, -angulo * 0.7, -angulo * 0.7 + Math.PI * 0.7); ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.setLineDash([]);

    // Ondas de choque visíveis
    for (const ch of s.choques) {
      ctx.strokeStyle = `rgba(160, 240, 255, ${0.5 * (1 - ch.r / (lado * 0.8))})`;
      ctx.lineWidth = 2 * escala;
      ctx.beginPath(); ctx.arc(ch.x, ch.y, ch.r, 0, Math.PI * 2); ctx.stroke();
    }

    // Ondas do modo ouvindo
    if (ouvindo && (!s.ondas.length || s.ondas.at(-1) > 0.33)) s.ondas.push(0);
    s.ondas = s.ondas.map((o) => o + 0.012).filter((o) => o < 1);
    for (const o of s.ondas) {
      ctx.strokeStyle = `rgba(140, 235, 255, ${(1 - o) * 0.5})`;
      ctx.lineWidth = 2 * escala;
      ctx.beginPath(); ctx.arc(meio, meio, R * (1.05 + o * 0.6), 0, Math.PI * 2); ctx.stroke();
    }

    ctx.globalCompositeOperation = "source-over";
    requestAnimationFrame(quadro);
  }

  return {
    iniciar(canvas, { aoClicar } = {}) {
      s.canvas = canvas;
      s.ctx = canvas.getContext("2d");
      s.aoClicar = aoClicar || null;
      ligarMouse();
      requestAnimationFrame(quadro);
    },
    get estado() { return s.estado; },
    set estado(v) { s.estado = v; document.body.dataset.orbe = v; },
    pulsar() { s.pulso = 1; },
    ouvir(nivel) { s.voz = Math.max(s.voz, nivel); },
    // onda de choque a partir do centro (usada nas transições do briefing)
    onda(forca = 0.8) { if (s.canvas) choque(s.canvas.width / 2, s.canvas.height / 2, forca); },
  };
})();
