""""Hey Jarvis": o PC acorda com a voz, sem clique nem tecla.

Um modelo pequeno (openWakeWord) escuta o microfone o tempo todo NESTE PC. Ele
só sabe dizer se ouviu "Hey Jarvis" ou não: nada é gravado nem enviado. Quando
ouve, a tela abre o microfone do jeito de sempre (como se você apertasse M).

Liga e desliga: ícone da bandeja > "Ouvir Hey Jarvis". Fica guardado em
~/.openjarvis/connectors/despertar.json -> {"ligado": true, "sensibilidade": 0.3}
(sensibilidade: menor = acorda mais fácil, e também mais vezes por engano).

Depois de cada chamado o microfone é FECHADO aqui e reaberto do zero quando a tela
termina de gravar. Dois programas no mesmo microfone (este e o Edge, com
cancelamento de eco) às vezes deixam um deles recebendo só silêncio.

Diário para achar problemas: resultados-testes/despertar.txt (fora do Git). Só tem
horários, notas e o que aconteceu, nunca o que foi dito.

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
log = logging.getLogger("uvicorn.error")

estado = {"instalado": None, "ouvindo": False, "erro": "", "maior_nota": 0.0}
_linha: threading.Thread | None = None
_livre = threading.Event()
ESPERA_TELA = 25               # se a tela não avisar que terminou, volta a escutar mesmo assim
DIARIO = Path(__file__).resolve().parent.parent / "resultados-testes" / "despertar.txt"


def anotar(texto: str) -> None:
    try:
        DIARIO.parent.mkdir(exist_ok=True)
        linhas = DIARIO.read_text(encoding="utf-8").splitlines()[-400:] if DIARIO.exists() else []
        DIARIO.write_text("\n".join([*linhas, f"{time.strftime('%d/%m %H:%M:%S')} {texto}"]) + "\n", encoding="utf-8")
    except OSError:
        pass


def liberar(motivo: str = "") -> None:
    anotar(f"tela: {motivo or 'microfone livre'}")
    _livre.set()


def config() -> dict:
    try:
        cfg = json.loads(ARQ.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        cfg = {}
    try:
        sensibilidade = min(0.95, max(0.1, float(cfg.get("sensibilidade", 0.3))))
    except (TypeError, ValueError):
        sensibilidade = 0.3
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
    """Escuta até ouvir o chamado, desligarem ou o microfone sumir."""
    fila: queue.Queue = queue.Queue(maxsize=50)
    chamou = False
    _livre.clear()

    def chegou(dados, _quadros, _tempo, _situacao):
        try:
            fila.put_nowait(dados[:, 0].copy())
        except queue.Full:
            pass

    conferido, cfg = 0.0, config()
    quase, mudo_desde, inicio = 0.0, time.monotonic(), time.monotonic()
    modelo.reset()
    with sd.InputStream(samplerate=TAXA, blocksize=BLOCO, channels=1, dtype="int16", callback=chegou):
        estado.update(ouvindo=True, erro="")
        log.info('Despertar: ouvindo "Hey Jarvis"')
        anotar("escutando")
        while True:
            audio = fila.get(timeout=5)              # 5 s sem áudio: o microfone foi desconectado
            if _livre.is_set():                      # a tela usou o microfone (tecla M ou orbe): reabre do zero
                _livre.clear()
                return
            agora = time.monotonic()
            if agora - conferido > 2:                # o menu da bandeja muda o arquivo
                conferido, cfg = agora, config()
                if not cfg["ligado"]:
                    return
            if int(abs(audio).max()) > 3:
                mudo_desde = agora
            elif agora - mudo_desde > 15:            # zero absoluto: o Windows parou de entregar o som
                anotar("microfone só com silêncio: reabrindo")
                return
            nota = float(max(modelo.predict(audio).values()))
            if agora - inicio < 1:                   # o modelo ainda está enchendo a memória dele
                continue
            estado["maior_nota"] = max(nota, estado["maior_nota"] * 0.999)
            if nota >= cfg["sensibilidade"]:
                log.info("Despertar: ouvi o chamado (nota %.2f)", nota)
                anotar(f"ouvi o chamado (nota {nota:.2f})")
                chamou = True
                break
            if nota > 0.15 and agora - quase > 3:
                quase = agora
                anotar(f"quase (nota {nota:.2f})")
    if chamou:                                       # aqui o microfone já está fechado
        _livre.clear()
        _acordou()
        if not _livre.wait(ESPERA_TELA):
            anotar("a tela não avisou que terminou: voltando a escutar")
        time.sleep(0.3)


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
        if not config()["ligado"]:
            time.sleep(1)
            continue
        erro = ""
        try:
            _escutar(modelo, sd)
        except queue.Empty:
            erro = "microfone sem sinal"
        except Exception as e:  # noqa: BLE001 - sem microfone, em uso exclusivo...
            erro = f"{type(e).__name__}: {e}"[:200]
        estado["ouvindo"] = False
        if not erro:
            time.sleep(0.1)
            continue
        if erro != estado["erro"]:                   # anota cada problema uma vez, não a cada tentativa
            log.warning("Despertar: %s. Tento de novo a cada 5 s", erro)
            anotar(f"erro: {erro}")
        estado["erro"] = erro
        time.sleep(5)
        try:   # a lista de microfones é lida uma vez só: sem isto, um fone reconectado nunca aparece
            sd._terminate()
            sd._initialize()
        except Exception as e:  # noqa: BLE001
            anotar(f"não reiniciei o áudio: {type(e).__name__}")


def iniciar() -> None:
    global _linha
    if _linha is None:
        _linha = threading.Thread(target=_trabalho, daemon=True, name="hey-jarvis")
        _linha.start()
