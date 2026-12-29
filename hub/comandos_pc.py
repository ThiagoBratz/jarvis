"""Comandos que só existem no PC (música, criar/apagar na agenda, tarefas do Notion).

Fica separado de hub/comandos.py porque aquele arquivo também roda na Alexa
na nuvem, e estas ações precisam do PC ligado (Spotify, Windows).
Devolve None quando o texto não é um destes comandos: aí vale o comandos.py.
"""

from __future__ import annotations

import re
import unicodedata

from hub import agenda_texto, lembrete_texto


def _n(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w\s-]", " ", t)
    t = re.sub(r"^\s*(ei |e ai |oi |ok |hey )?(jarvis|jarbas|jarves)[\s,]*", "", t)
    t = re.sub(r"^(por favor|pfv|pf)\s+", "", t)
    return re.sub(r"\s+", " ", t).strip()


VERBO_TOCAR = r"(?:toca|tocar|toque|bota|botar|coloca|colocar|coloque|poe|por(?! que\b)|ponha|solta|soltar|manda)"
GENERICO = r"(?:uma |um |alguma |algum )?(?:musica|musicas|som|sonzinho|spotify|playlist|algo|alguma coisa|uma ai|ai)(?: ai| ae| pra mim| pra gente)?"


def classificar(texto: str) -> dict | None:
    t = _n(texto)
    if not t or lembrete_texto.eh_lembrete(texto):   # lembrete: quem resolve é a nuvem (IA)
        return None
    # Agenda primeiro quando tem dia/horário ("coloca reunião amanhã às 10")
    pedido = agenda_texto.interpretar(texto)
    if pedido and (pedido.dia_explicito or pedido.inicio is not None
                   or re.search(r"\b(agenda|calendario|evento|compromisso|lembrete)\b", t)):
        return {"acao": f"agenda_{pedido.acao}", "pedido": pedido}

    # ----------------------------------------------------------- música
    if re.fullmatch(r"(?:pausa|pausar|pause|pausa a musica|para a musica|parar a musica|para de tocar|desliga a musica|"
                    r"para o spotify|pausa o spotify|silencia a musica)", t):
        return {"acao": "musica", "controle": "pausa"}
    if re.fullmatch(r"(?:proxima|proxima musica|proxima faixa|pula|pular|pula essa|pula a musica|pula essa musica|"
                    r"passa|passa essa|passa a musica|troca a musica|muda a musica|skip)", t):
        return {"acao": "musica", "controle": "proxima"}
    if re.fullmatch(r"(?:anterior|musica anterior|volta a musica|volta uma musica|faixa anterior|a anterior)", t):
        return {"acao": "musica", "controle": "anterior"}
    if re.fullmatch(r"(?:continua|continua a musica|despausa|volta a tocar|play|da play|solta o play)", t):
        return {"acao": "musica", "controle": "tocar", "termo": ""}
    m = re.match(rf"^{VERBO_TOCAR}\s+(.*)$", t)
    if m or re.fullmatch(r"(?:musica|quero (?:ouvir )?musica|bora de musica|abre o spotify)", t):
        resto = (m.group(1) if m else "").strip()
        resto = re.sub(r"\s*\b(?:no|do|pelo) spotify\b", "", resto).strip()
        if not resto or re.fullmatch(GENERICO, resto):
            return {"acao": "musica", "controle": "tocar", "termo": ""}
        # "coloca na agenda...", "bota uma tarefa..." não são música
        if not re.search(r"\b(agenda|calendario|evento|compromisso|lembrete|tarefa|alarme)\b", resto):
            termo = re.sub(r"^(?:a musica|a playlist|o album|o artista|musica de|musicas de|um pouco de|uma do|uma da|umas do|umas da|algo do|algo da)\s+", "", resto)
            termo = re.sub(r"^(?:o|a|os|as|um|uma)\s+", "", termo).strip()
            if termo:
                return {"acao": "musica", "controle": "tocar", "termo": termo}
    if re.search(r"\b(?:que musica (?:e essa|ta tocando|esta tocando)|o que (?:ta|esta) tocando|qual (?:e )?essa musica)\b", t):
        return {"acao": "musica", "controle": "info"}

    # --------------------------------------------------- tarefas (Notion)
    m = re.match(r"^(?:adiciona|adicionar|cria|criar|anota|anotar|coloca|bota|nova|novo)\s+(?:uma\s+)?(?:nova\s+)?tarefa\s+(?:de\s+|para\s+|pra\s+|chamada\s+)?(.+?)(?:\s+(?:no|na) (?:notion|lista(?: de tarefas)?))?$", t)
    if m:
        original = re.search(r"tarefa\s+(?:de\s+|para\s+|pra\s+|chamada\s+)?(.+)$", texto, flags=re.I)
        titulo = original.group(1) if original else m.group(1)
        titulo = re.sub(r"\s+(?:no|na) (?:Notion|lista(?: de tarefas)?)\s*[.!]?$", "", titulo, flags=re.I).strip(" .!")
        return {"acao": "tarefa_criar", "titulo": titulo[:1].upper() + titulo[1:]}
    if re.search(r"\b(?:minhas tarefas|lista de tarefas|tarefas do notion|o que (?:eu )?tenho (?:pra|para) fazer no notion|notion)\b", t) \
            or re.fullmatch(r"(?:tarefas|minhas tarefas|quais (?:sao )?(?:as )?(?:minhas )?tarefas)", t):
        return {"acao": "tarefas"}

    # ---------------------------------------------------- agenda (escrita)
    if pedido:
        return {"acao": f"agenda_{pedido.acao}", "pedido": pedido}
    return None
