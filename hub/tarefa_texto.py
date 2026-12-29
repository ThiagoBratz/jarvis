"""Entende "adiciona X no Notion" e "coloca isso nas minhas tarefas", sem IA.

Vale no PC (hub/comandos_pc.py) e na nuvem (cerebro/nucleo.py), ANTES das regras
de música e de agenda. Precisa de um verbo de criar no começo e de "no notion",
"nas tarefas" (ou parecido) ou da palavra "tarefa" logo depois do verbo.
"agenda"/"marca" continuam na agenda e "lembrete"/"me lembra" nos lembretes.
"""

from __future__ import annotations

import re
import time

from hub.agenda_texto import normalizar
from hub.lembrete_texto import eh_lembrete

_VERBO = (r"(?:adicion(?:a|ar|e)|coloc(?:a|ar)|coloque|bota|botar|bote|poe|ponha|anot(?:a|ar|e)|cri(?:a|ar|e)"
          r"|salv(?:a|ar|e)|joga|jogar|jogue|registr(?:a|ar|e)|insere|inserir|insira|inclui|incluir|inclua"
          r"|lanca|lancar|lance)")
_INICIO = re.compile(
    r"^\s*(?:(?:ei|e ai|oi|ok|hey)\b[\s,]*)?(?:(?:jarvis|jarbas|jarves)\b[\s,!.:]*)?(?:(?:por favor|pfv|pf)\b[\s,]*)?"
    r"(?:(?:(?:eu )?(?:quero|preciso) que (?:voce |vc )?|(?:voce |vc )?(?:pode|consegue) |(?:eu )?quero |da pra )"
    r"(?:por favor )?)?"
    rf"(?:me )?(?:{_VERBO}|nov[ao](?= +tarefa\b))\b")

# "minha lista" sozinha é a de tarefas; "minha lista de compras" (ou de músicas) não
_DESTINO = (r"\b(?:la )?(?:(?:no|pro|para o|pra o|pra|ao|em) (?:meu )?notion(?: (?:da|de) tarefas)?"
            r"|(?:na|para a|pra|em) (?:minha )?(?:lista|tabela) (?:de|das) tarefas(?: (?:do|no) notion)?"
            r"|(?:nas|para as|pras|em) (?:minhas )?tarefas(?: (?:do|no) notion)?"
            r"|(?:na|para a|pra|em) minha lista(?! (?:de|das|do|da)\b)"
            r"|como (?:uma )?(?:nova )?tarefa)\b")

# "adiciona na agenda ..." é só da agenda, mesmo citando o Notion depois
_NA_AGENDA = r"(?:(?:ai|la) )?(?:na|no|pra|para a|para o|em) (?:minha |meu )?(?:agenda|calendario)\b"
# "coloca a tarefa X como concluída" muda uma tarefa, não cria
_MUDAR = r"\b(?:como (?:concluid|feit|pront)[ao]|em andamento)\W*$"

_EDUCADO = r"(?:ai|la|aqui|pra mim|para mim|por favor|pfv)"
_TAREFA = (r"(?:(?:uma|um|a|essa|esta|mais uma) )?(?:nova )?tarefa\b"
           r"(?: (?:de que|de|para|pra|chamada|que e|sobre)(?: eu)?\b)?")
# O que sobra na frente do título e não faz parte dele
_SOBRA = re.compile(
    rf"^(?:{_EDUCADO}\b|{_TAREFA}|(?:isso|isto)(?= *[:,])"
    r"|(?:de )?que (?:eu )?(?:preciso|tenho que|tenho de|devo)(?: de)?\b|(?:eu )?(?:preciso|tenho que)\b"
    r"|que\b|(?:pra|para)(?: eu)?\b)")

_REFERENCIA = re.compile(
    r"(?:(?:ess[ae]|est[ae]|aquel[ae]|a mesma)(?: (?:tarefa|coisa|negocio|item|ideia|parada))?"
    r"|(?:tudo )?(?:isso|isto|aquilo)|el[ae]|tal tarefa)"
    r"(?: que (?:eu )?(?:te )?(?:falei|disse))?(?: (?:ai|aqui|la|tambem|entao|pra mim|para mim|por favor))*")

_PONTAS = " \t,;:.!?-\"'"


def eh_referencia(titulo: str) -> bool:
    """"Isso", "essa tarefa"... não são nome de tarefa."""
    return bool(_REFERENCIA.fullmatch(normalizar(titulo.strip(_PONTAS))))


# Frase feita só destas palavras, com pelo menos uma das primeiras, é desistência
_DESISTE = {"nao", "nada", "nenhum", "nenhuma", "esquece", "obrigado", "obrigada", "valeu", "cancela", "deixa"}
_RECHEIO = {"ah", "ok", "entao", "jarvis", "isso", "mesmo", "muito", "precisa", "quero", "sei", "pra", "la", "quieto"}


def eh_desistencia(texto: str) -> bool:
    """"Nada não", "esquece", "obrigado"... não são nome de tarefa."""
    palavras = set(re.findall(r"[a-z0-9]+", normalizar(texto)))
    return bool(palavras & _DESISTE) and palavras <= _DESISTE | _RECHEIO


def _aparar(s: str) -> str:
    """Tira pontuação e "por favor" do começo e do fim."""
    while True:
        antes = s = s.strip(_PONTAS)
        n = normalizar(s)
        m = re.match(rf"{_EDUCADO}\b", n)
        if m:
            s = s[m.end():]
        else:
            m = re.search(r"\b(?:ai|pra mim|para mim|por favor|pfv)$", n)
            if m:
                s = s[:m.start()]
        if s == antes:
            return s


def _sem_destino(s: str) -> str:
    """Tira UM "no notion"/"nas tarefas": o do começo, senão o do fim, senão o do meio."""
    achados = list(re.finditer(_DESTINO, normalizar(s)))
    if not achados:
        return s
    m = next((a for a in achados if a.start() == 0), None) \
        or next((a for a in achados if a.end() == len(s)), achados[0])
    return re.sub(r"\s+", " ", s[:m.start()] + " " + s[m.end():])


def _titulo(s: str) -> str:
    return s[:1].upper() + s[1:]


def interpretar(texto: str) -> dict | None:
    """None: não é pedido de tarefa nova.

    {"titulo": "Comprar pão", "isso": False}
    {"titulo": "", "isso": True}    "coloca isso no notion": só a IA, com o histórico, sabe o que é
    {"titulo": "", "isso": False}   "cria uma tarefa": falta o nome
    """
    texto = re.sub(r"\s+", " ", texto or "").strip()
    if not texto or eh_lembrete(texto):
        return None
    n = normalizar(texto)
    verbo = _INICIO.match(n)
    if not verbo:
        return None
    resto = _aparar(texto[verbo.end():])
    if re.match(_NA_AGENDA, normalizar(resto)):
        return None
    if not (re.search(_DESTINO, normalizar(resto)) or re.match(_TAREFA, normalizar(resto))):
        return None
    resto = _aparar(_sem_destino(resto))
    if re.search(_MUDAR, normalizar(resto)):
        return None
    while resto:
        if eh_referencia(resto):
            return {"titulo": "", "isso": True}
        m = _SOBRA.match(normalizar(resto))
        if not m:
            break
        resto = _aparar(resto[m.end():])
    return {"titulo": _titulo(resto), "isso": False}


# ------------------------------------------ a resposta a "Qual é a tarefa?"
# Frases que são claramente outro pedido (ou desistência), e não o nome da tarefa.
# "bota o lixo pra fora" e "troca a lâmpada" são tarefa; "coloca Djavan" e "desliga a música" não.
_OUTRO = re.compile(
    r"^\s*(?:(?:ei|ok|hey)[\s,]+)?(?:jarvis[\s,]*)?(?:"
    r"(?:que|qual|quais|quando|como|quem|onde|quanto|quantos|o que|me (?:diz|fala|mostra|conta)|mostra|toca|toque"
    r"|(?:coloca|coloque|bota|poe)(?! (?:o|a|os|as) (?!(?:musica|som|playlist|volume|radio|album)\b))"
    r"|(?:cancela|continua|desliga|volta|passa|troca)"
    r"(?=\W*$| (?:isso|isto|tudo)\b| (?:(?:a|o|essa|esse|de|pra) )?(?:musica|som|faixa|video)\b)"
    r"|nao (?:precisa|sei|quero)|deixa (?:pra la|quieto)|esquece|despausa|play"
    r"|pausa|proxima|pula|abre|aumenta|abaixa|bloqueia|volume|marca|marque|agenda|desmarca|pare"
    r"|para de|bom dia|boa tarde|boa noite)\b"
    r"|(?:(?:o|a|os|as|meu|minha|meus|minhas) )?(?:clima|tempo|noticias|agenda|compromissos|e-?mails?|tarefas"
    r"|briefing|resumo)\b)")


def titulo_da_resposta(texto: str) -> str:
    """O título, se a frase responde "Qual é a tarefa?". Vazio: é outra conversa."""
    texto = re.sub(r"\s+", " ", texto or "").strip()
    n = normalizar(texto)
    if (not texto or texto.endswith("?") or eh_desistencia(texto) or _OUTRO.search(n) or eh_lembrete(texto)
            or interpretar(texto) is not None):
        return ""
    m = re.match(r"(?:a tarefa (?:é|e|eh)\b|(?:é|eh)\b)", texto.lower())
    resto = _aparar(_sem_destino(_aparar(texto[m.end():] if m else texto)))
    return "" if eh_referencia(resto) else _titulo(resto)


# ---------------------------------------------------------------- só no PC
# A nuvem perguntou "Qual é a tarefa?": a próxima resposta do PC precisa chegar lá
# (senão "bota o lixo pra fora" viraria música).
_esperando_ate = 0.0


def aguardar(sim: bool) -> None:
    global _esperando_ate
    _esperando_ate = time.monotonic() + 300 if sim else 0.0


def vai_para_a_nuvem(texto: str) -> bool:
    """Pedido de tarefa que o PC não resolve sozinho."""
    pedido = interpretar(texto)
    if pedido is not None:
        return not pedido["titulo"]
    # a desistência também sobe, para a nuvem parar de esperar o nome
    return time.monotonic() < _esperando_ate and (eh_desistencia(texto) or bool(titulo_da_resposta(texto)))
