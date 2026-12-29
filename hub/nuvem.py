"""O PC conversando com o cérebro único (cerebro/, na Vercel).

~/.openjarvis/connectors/nuvem.json (fora do repositório):
    {"url": "https://<projeto>.vercel.app", "token": "..."}

- conversar(): pergunta para a nuvem (Gemini + memória compartilhada)
- anotar(): guarda na memória o que o PC respondeu sozinho. Sem internet, fica
  numa fila (memoria-pendente.jsonl) e vai na próxima vez
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

import httpx

from hub import tarefa_texto

PASTA = Path(os.path.expanduser("~")) / ".openjarvis"
ARQ = PASTA / "connectors" / "nuvem.json"
FILA = PASTA / "memoria-pendente.jsonl"
log = logging.getLogger("uvicorn.error")
_trava = threading.Lock()


class SemNuvem(Exception):
    pass


def _cfg() -> dict:
    try:
        cfg = json.loads(ARQ.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise SemNuvem("nuvem.json não encontrado (rode scripts\\etapa5.bat)") from None
    if not str(cfg.get("url", "")).startswith("https://") or not cfg.get("token"):
        raise SemNuvem("nuvem.json incompleto")
    return cfg


def configurada() -> bool:
    try:
        _cfg()
        return True
    except SemNuvem:
        return False


def pedir(acao: str, timeout: float = 14, **dados) -> dict:
    cfg = _cfg()
    try:
        resp = httpx.post(cfg["url"].rstrip("/") + "/api/jarvis", json={"acao": acao, **dados}, timeout=timeout,
                          headers={"Authorization": f"Bearer {cfg['token']}"})
    except httpx.HTTPError as erro:
        raise SemNuvem(type(erro).__name__) from None
    try:
        corpo = resp.json()
    except ValueError:        # página de erro da própria Vercel, não a resposta do JARVIS
        raise SemNuvem(f"{resp.status_code} {resp.headers.get('x-vercel-error', 'resposta sem JSON')}") from None
    if resp.status_code != 200:
        raise SemNuvem(f"{resp.status_code}: {corpo.get('erro', '')}")
    return corpo


def conversar(texto: str) -> dict:
    r = pedir("conversar", texto=texto)
    tarefa_texto.aguardar(r.get("aguarda") == "tarefa")     # perguntou "Qual é a tarefa?"
    return r


def _mandar(novo: dict | None) -> None:
    with _trava:
        try:
            linhas = FILA.read_text(encoding="utf-8").splitlines() if FILA.exists() else []
        except OSError:
            linhas = []
        if novo:
            linhas.append(json.dumps(novo, ensure_ascii=False))
        restantes = linhas[-200:]
        try:
            while restantes:
                pedir("anotar", timeout=8, **json.loads(restantes[0]))
                restantes.pop(0)
        except (SemNuvem, ValueError) as erro:
            log.info("Memória: %d conversa(s) esperando a internet (%s)", len(restantes), erro)
        try:
            if restantes:
                FILA.write_text("\n".join(restantes) + "\n", encoding="utf-8")
            else:
                FILA.unlink(missing_ok=True)
        except OSError:
            pass


def anotar(pergunta: str, resposta: str) -> None:
    """Em segundo plano: a tela nunca espera por isso."""
    if configurada():
        threading.Thread(target=_mandar, args=({"pergunta": pergunta, "resposta": resposta},), daemon=True).start()


if __name__ == "__main__":
    import sys
    if "--codigo" in sys.argv:
        c = pedir("codigo")["codigo"]
        print(f"\n   Código para conectar o celular:   {c[:4]}-{c[4:]}\n\n   Vale por 10 minutos e só uma vez.")
        print(f"   No iPhone, abra no Safari:        {_cfg()['url']}\n")
    else:
        print("Nuvem:", pedir("quem"))
