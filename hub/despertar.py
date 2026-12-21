""""Hey Jarvis": o PC acorda com a voz, sem clique nem tecla.

Um modelo pequeno (openWakeWord) escuta o microfone o tempo todo NESTE PC. Ele
só sabe dizer se ouviu "Hey Jarvis" ou não: nada é gravado nem enviado. Quando
ouve, a tela abre o microfone do jeito de sempre (como se você apertasse M).

Liga e desliga: ícone da bandeja > "Ouvir Hey Jarvis". Fica guardado em
~/.openjarvis/connectors/despertar.json -> {"ligado": true, "sensibilidade": 0.5}
(sensibilidade: menor = acorda mais fácil, e também mais vezes por engano).

O modelo "hey jarvis" é CC BY-NC-SA 4.0 (uso não comercial): é baixado na
instalação e não faz parte deste repositório.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from pathlib import Path

ARQ = Path(os.path.expanduser("~")) / ".openjarvis" / "connectors" / "despertar.json"
TAXA, BLOCO = 16000, 1280      # 80 ms, o tamanho que o modelo espera
DESCANSO = 4.0                 # segundos sem acordar de novo depois de acordar
log = logging.getLogger("uvicorn.error")

estado = {"instalado": None, "ouvindo": False, "erro": "", "maior_nota": 0.0}
_linha: threading.Thread | None = None


def config() -> dict:
    try:
        cfg = json.loads(ARQ.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        cfg = {}
    try:
        sensibilidade = min(0.95, max(0.1, float(cfg.get("sensibilidade", 0.5))))
    except (TypeError, ValueError):
        sensibilidade = 0.5
    return {"ligado": bool(cfg.get("ligado", True)), "sensibilidade": sensibilidade}


def ligar(ligado: bool) -> dict:
    cfg = {**config(), "ligado": bool(ligado)}
    ARQ.parent.mkdir(parents=True, exist_ok=True)
    ARQ.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def _acordou() -> None:
    from hub import eventos
    from hub.tela import abrir_tela

    estava_aberta = eventos.tela_aberta()
    eventos.publicar("despertar")
    if not estava_aberta:
        abrir_tela()


def _escutar(modelo, sd) -> None:
    """Fica nisto até desligarem ou o microfone sumir."""
    fila: queue.Queue = queue.Queue(maxsize=50)

    def chegou(dados, _quadros, _tempo, _situacao):
        try:
            fila.put_nowait(dados[:, 0].copy())
        except queue.Full:
            pass

    ultimo, conferido, cfg = 0.0, 0.0, config()
    with sd.InputStream(samplerate=TAXA, blocksize=BLOCO, channels=1, dtype="int16", callback=chegou):
        estado.update(ouvindo=True, erro="")
        log.info('Despertar: ouvindo "Hey Jarvis"')
        while True:
            audio = fila.get(timeout=5)              # 5 s sem áudio: o microfone foi desconectado
            agora = time.monotonic()
            if agora - conferido > 2:                # o menu da bandeja muda o arquivo
                conferido, cfg = agora, config()
                if not cfg["ligado"]:
                    return
            nota = float(max(modelo.predict(audio).values()))
            estado["maior_nota"] = max(nota, estado["maior_nota"] * 0.999)
            if nota >= cfg["sensibilidade"] and agora - ultimo > DESCANSO:
                ultimo = agora
                log.info("Despertar: ouvi o chamado (nota %.2f)", nota)
                modelo.reset()
                _acordou()


def _trabalho() -> None:
    try:
        import sounddevice as sd
        from openwakeword.model import Model

        modelo = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        estado["instalado"] = True
    except Exception as erro:  # noqa: BLE001 - pacote ou modelo que falta
        estado.update(instalado=False, erro=f"{type(erro).__name__}: {erro}"[:200])
        log.warning("Despertar desligado: rode scripts\\etapa5.bat (%s)", estado["erro"])
        return
    while True:
        if config()["ligado"]:
            try:
                _escutar(modelo, sd)
            except queue.Empty:
                estado["erro"] = "microfone sem sinal"
            except Exception as erro:  # noqa: BLE001 - sem microfone, em uso exclusivo...
                estado["erro"] = f"{type(erro).__name__}: {erro}"[:200]
            if estado["erro"] and estado["ouvindo"]:
                log.warning("Despertar: %s. Tento de novo em 20 s", estado["erro"])
            estado["ouvindo"] = False
            time.sleep(20 if estado["erro"] else 1)
        else:
            time.sleep(1)


def iniciar() -> None:
    global _linha
    if _linha is None:
        _linha = threading.Thread(target=_trabalho, daemon=True, name="hey-jarvis")
        _linha.start()
