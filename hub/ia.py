"""A IA do PC. Principal: Gemini. Reserva: a IA local (qwen no Ollama, via
OpenJarvis), quando faltar internet, cota ou chave.

- conversar(): perguntas da tela. Vai para o cérebro único na nuvem, que tem a
  memória compartilhada com o iPhone e a Alexa
- perguntar(): textos avulsos (resumo dos e-mails). Vai direto para o Gemini

A GPU é pequena (GTX 1050 Ti, 4 GB), então só uma pergunta roda por vez: quem
chegar depois espera na fila (_trava).
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
from pathlib import Path

log = logging.getLogger("uvicorn.error")
ARQ_GEMINI = Path(os.path.expanduser("~")) / ".openjarvis" / "connectors" / "gemini.json"
_jarvis = None
_trava = threading.Lock()


def _gemini(prompt: str, max_tokens: int, temperatura: float) -> str:
    pasta = str(Path(__file__).resolve().parent.parent / "alexa_nuvem" / "lambda")
    if pasta not in sys.path:
        sys.path.append(pasta)
    import gemini

    return gemini.perguntar(json.loads(ARQ_GEMINI.read_text(encoding="utf-8-sig")), prompt, max_tokens, temperatura, 12)


def perguntar(prompt: str, max_tokens: int = 160, temperatura: float = 0.4) -> str:
    """Texto entra, texto sai, sem ferramentas. Gemini primeiro; se não der, a IA local."""
    try:
        resposta = _gemini(prompt, max_tokens, temperatura)
        if resposta:
            return resposta
    except Exception as erro:  # noqa: BLE001 - sem chave, sem internet, cota...
        log.info("Gemini indisponível (%s): usando a IA local", type(erro).__name__)
    return perguntar_local(prompt, max_tokens, temperatura)


def perguntar_local(prompt: str, max_tokens: int = 160, temperatura: float = 0.4) -> str:
    """Manda o texto para a IA local em modo direto (sem ferramentas) e devolve a resposta crua."""
    global _jarvis
    with _trava:
        if _jarvis is None:
            from openjarvis.sdk import Jarvis

            _jarvis = Jarvis()
        # Sem "agent" = modo direto: a IA só responde texto, não usa ferramentas.
        return _jarvis.ask(prompt, context=False, max_tokens=max_tokens, temperature=temperatura)


def limpar(texto: str, limite: int = 500, formatado: bool = False) -> str:
    """Tira o raciocínio (<think>), markdown e espaços sobrando; corta no fim de uma frase.

    Com formatado=True (tela do celular), mantém o **negrito** e as linhas das listas.
    """
    texto = re.sub(r"<think>.*?</think>", " ", texto or "", flags=re.S)
    texto = re.sub(r"<think>.*", " ", texto, flags=re.S)  # raciocínio cortado no meio
    if formatado:
        return _limpar_tela(texto, limite)
    texto = re.sub(r"[*#`_>|]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    texto = re.sub(r"\s+([,.!?;:])", r"\1", texto)
    if len(texto) > limite:
        corte = texto[:limite]
        texto = corte[: corte.rfind(".") + 1] or corte
    return texto


def _limpar_tela(texto: str, limite: int) -> str:
    texto = re.sub(r"^[ \t]*[*•][ \t]+", "- ", texto, flags=re.M)   # marcadores de lista viram "- "
    texto = re.sub(r"(?<!\*)\*(?!\*)|\*{3,}|[#`_>|]", " ", texto)    # sobra só o ** do negrito
    texto = re.sub(r"[^\S\n]+", " ", texto)
    texto = re.sub(r" ?\n ?", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    texto = re.sub(r" +([,.!?;:])", r"\1", texto)
    if len(texto) > limite:
        corte = texto[:limite]
        # fim de linha ou de frase (o ponto de "2." numa lista não conta)
        fins = [m.end() for m in re.finditer(r"\n|(?<!\d)[.!?](?=\s)", corte)]
        if fins:
            corte = corte[: fins[-1]]
        if corte.count("**") % 2:      # negrito cortado no meio
            i = corte.rfind("**")
            corte = corte[:i] + corte[i + 2:]
        texto = corte.strip()
    return texto


PROMPT_PERGUNTA = (
    "Você é o JARVIS, assistente pessoal do Thiago. Responda em português do Brasil, "
    "de forma informal e direta, em no máximo duas frases curtas. Responda só o que foi "
    "perguntado, sem comentar outros assuntos e sem terminar com perguntas ou ofertas de "
    "ajuda. Sem listas, sem markdown e sem emojis, "
    "porque a resposta vai ser falada. Se não souber a resposta, diga que não sabe em vez "
    "de inventar.\n\nPergunta: {pergunta}"
)


def conversar(texto: str) -> dict:
    """Pergunta da tela. {"fala", "confirmar", "atualizar", "origem": "nuvem" | "local"}"""
    from hub import nuvem

    try:
        return {**nuvem.conversar(texto), "origem": "nuvem"}
    except nuvem.SemNuvem as erro:
        log.info("Cérebro na nuvem indisponível (%s)", erro)
    from hub import comandos, lembrete_texto

    if lembrete_texto.eh_lembrete(texto):   # a IA local prometeria um lembrete que não foi guardado
        return {"fala": "Tô sem acesso à nuvem agora, então não guardei nem mudei nenhum lembrete.",
                "confirmar": False, "atualizar": "", "origem": "local"}
    if comandos.sobre_memoria(texto):     # a IA local diria "vou lembrar" sem ter onde guardar
        return {"fala": "Tô sem acesso à memória agora. Me fala de novo daqui a pouco.", "confirmar": False, "atualizar": "", "origem": "local"}
    fala = limpar(perguntar(PROMPT_PERGUNTA.format(pergunta=texto))) or "Fiquei sem resposta pra essa."
    nuvem.anotar(texto, fala)      # entra na memória quando a nuvem voltar
    return {"fala": fala, "confirmar": False, "atualizar": "", "origem": "local"}
