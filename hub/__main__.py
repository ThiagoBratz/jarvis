"""Inicia o JARVIS: Hub (tela + dados), rota da Alexa e o túnel.

Uso (de dentro da pasta do repo, com o Python do venv do OpenJarvis):
    python -m hub                 # tudo + navegador em tela cheia
    python -m hub --sem-navegador # sem abrir a tela
    python -m hub --sem-tunel     # sem ligar o ngrok

Portas (todas só em 127.0.0.1, nada aberto na rede):
    8080  Hub: tela e /api/...           -> só este PC
    8081  Alexa: só POST /alexa          -> é a única porta que o túnel expõe
"""

import asyncio
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import threading

import uvicorn

from hub.tela import HOST, PORTA, abrir_tela

PORTA_ALEXA = 8081
PASTA = os.path.join(os.path.expanduser("~"), ".openjarvis")


VERSAO_MINIMA_NGROK = (3, 16)  # a partir da 3.16 existe o --url e o formato novo de configuração


def versao_ngrok(caminho: str) -> tuple[int, ...]:
    """Pergunta a versão para o próprio ngrok ("ngrok version 3.39.7" -> (3, 39, 7))."""
    try:
        saida = subprocess.run([caminho, "version"], capture_output=True, text=True, timeout=15,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        achou = re.search(r"(\d+)\.(\d+)\.(\d+)", saida)
        return tuple(int(n) for n in achou.groups()) if achou else ()
    except (OSError, subprocess.SubprocessError):
        return ()


def escolher_ngrok() -> tuple[str, tuple[int, ...]]:
    """Entre a cópia em ~/.openjarvis/bin e o ngrok do PATH (winget), usa o mais novo."""
    candidatos = []
    for caminho in (os.path.join(PASTA, "bin", "ngrok.exe"), shutil.which("ngrok")):
        if caminho and os.path.exists(caminho) and caminho not in [c for c, _ in candidatos]:
            candidatos.append((caminho, versao_ngrok(caminho)))
    if not candidatos:
        return "", ()
    return max(candidatos, key=lambda cv: cv[1])


def iniciar_tunel():
    """Liga o ngrok apontando só para a porta da Alexa (se estiver configurado)."""
    try:
        with open(os.path.join(PASTA, "connectors", "alexa.json"), encoding="utf-8-sig") as arq:
            dominio = json.load(arq).get("ngrok_dominio", "").strip()
    except (OSError, ValueError):
        dominio = ""
    ngrok, versao = escolher_ngrok()
    if not dominio or not ngrok:
        print("Túnel desligado (falta ngrok_dominio no alexa.json ou o ngrok).", flush=True)
        return None
    texto_versao = ".".join(map(str, versao)) or "desconhecida"
    if versao and versao[:2] < VERSAO_MINIMA_NGROK:
        print(f"ATENÇÃO: ngrok {texto_versao} é antigo demais (precisa de 3.16 ou mais nova). "
              "Rode scripts\\atualizar-ngrok.bat e reinicie o JARVIS.", flush=True)
    log = open(os.path.join(PASTA, "ngrok.log"), "w", encoding="utf-8")
    proc = subprocess.Popen(
        [ngrok, "http", str(PORTA_ALEXA), f"--url=https://{dominio}", "--log=stdout"],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    atexit.register(proc.terminate)
    print(f"Túnel: https://{dominio}/alexa -> 127.0.0.1:{PORTA_ALEXA} (ngrok {texto_versao}: {ngrok})", flush=True)
    return proc


async def rodar() -> None:
    from hub import despertar, voz

    voz.preparar_em_segundo_plano()  # carrega o Whisper antes do primeiro "M"
    despertar.iniciar()              # "Hey Jarvis" (hub/despertar.py)
    hub = uvicorn.Server(uvicorn.Config("hub.app:app", host=HOST, port=PORTA, log_level="info"))
    alexa = uvicorn.Server(uvicorn.Config("hub.alexa:app", host=HOST, port=PORTA_ALEXA, log_level="info"))
    await asyncio.gather(hub.serve(), alexa.serve())


if __name__ == "__main__":
    if "--sem-tunel" not in sys.argv:
        iniciar_tunel()
    if "--sem-navegador" not in sys.argv:
        threading.Timer(3, abrir_tela).start()
    asyncio.run(rodar())
