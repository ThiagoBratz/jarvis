"""Entende um comando falado no PC (microfone da tela) e diz o que fazer.

A tela manda o texto reconhecido para POST /api/comando. Aqui só se decide a
AÇÃO; quem monta a fala com os números é a tela (dados reais, sem IA). Só a
ação "pergunta" usa a IA local.

Ações: briefing, clima, agenda, noticias, email, hora, data, parar, inicio, pergunta.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from hub import tarefa_texto
# "Lembrete" e "me lembra" não são agenda nem comando pronto: quem resolve é o cérebro na nuvem
from hub.lembrete_texto import eh_lembrete as fala_de_lembrete


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acento e sem o "jarvis" do começo."""
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^\w\s-]", " ", texto)
    texto = re.sub(r"^\s*(ei |e ai |oi |ok |hey )?(jarvis|jarbas|jarves)[\s,]*", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


# A ordem importa: a primeira regra que bater ganha.
REGRAS: list[tuple[str, re.Pattern]] = [
    ("parar", re.compile(r"^(para|pare|parar|chega|silencio|cala a boca|cancela|stop)\b")),
    # Hora e data: vêm do relógio do PC, nunca da IA (ela não sabe que horas são)
    ("hora", re.compile(r"\b(que horas?( sao| e|$)|qual (a|e a) hora|me (diz|fala) (as|a) horas?|horas agora|hora certa)\b")),
    ("data", re.compile(r"\b(que dia (e|eh) hoje|qual (a|e a) data|data de hoje|dia de hoje|em que dia estamos|que dia da semana)\b")),
    ("inicio", re.compile(r"^(volta|voltar|tela inicial|inicio|fecha( isso)?)\b")),
    ("briefing", re.compile(r"\b(bom dia|boa tarde|boa noite|briefing|resumo do dia|meu dia)\b")),
    ("email", re.compile(r"\b(e[\s-]?mails?|imeios?|caixa de entrada|correio|gmail|nao lidos?)\b")),
    ("noticias", re.compile(r"\b(noticias?|manchetes?|novidades|o que (esta|ta) acontecendo)\b")),
    ("agenda", re.compile(r"\b(agenda|compromissos?|tenho (hoje|amanha|pra fazer)|o que eu tenho|proximo compromisso)\b")),
    # "tempo" só com artigo ("como tá o tempo"), para "quanto tempo..." ir para a IA
    ("clima", re.compile(r"\b(clima|(o|do) tempo|previsao|temperatura|chover|chuva|frio|calor|guarda-?chuva|graus)\b")),
]


def sobre_memoria(texto: str) -> bool:
    """"lembra que...", "esquece que...", "o que você sabe sobre mim", lembretes, o "sim"/"não" de uma
    confirmação e as tarefas que dependem da conversa ("coloca isso no notion")."""
    t = _normalizar(texto)
    return bool(fala_de_lembrete(texto)
                or tarefa_texto.vai_para_a_nuvem(texto)
                or re.match(r"(lembra|lembre|guarda|guarde|grava|memoriza|esquece|esqueca)( ai)?( de)? que \w", t)
                or re.search(r"\b(sabe|lembra) (sobre|de) mim\b", t)
                or re.fullmatch(r"sim|nao|pode|pode sim|confirma|confirmo|isso|claro|melhor nao|deixa pra la", t))


def classificar(texto: str) -> str:
    normal = _normalizar(texto)
    if not normal:
        return "vazio"
    if fala_de_lembrete(texto):      # "cancela o lembrete" não é "parar de falar"
        return "pergunta"
    for acao, regra in REGRAS:
        if regra.search(normal):
            # Só "minha agenda", "o que eu tenho amanhã"... Semana, mês, "quando é", "tô livre": a IA entende
            return "pergunta" if acao == "agenda" and not agenda_simples(normal) else acao
    return "pergunta"


_ENFEITE = set("a o as os e que eu tenho tem na no da do de pra para em meu minha meus minhas quais qual sao me mostra "
               "mostrar ve ver diz fala como ta esta agenda compromisso compromissos marcado marcada algum alguma "
               "fazer dia feira hoje amanha depois por favor quero".split())


def agenda_simples(texto: str) -> bool:
    """A frase pede um dia só, sem mais nada? Aí a regra resolve sem gastar a IA."""
    return all(p in _ENFEITE or p in DIAS_SEMANA or p.isdigit() for p in re.split(r"[\s-]+", _normalizar(texto)) if p)


def fala_de_agenda(texto: str) -> bool:
    return bool(dict(REGRAS)["agenda"].search(_normalizar(texto)))


DIAS_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}


def resolver_dia(texto: str, hoje: date | None = None) -> date:
    """"domingo" -> próximo domingo; "dia 20" -> dia 20 (deste mês ou do próximo);
    "depois de amanhã", "amanhã", "hoje". Sem dia no texto: hoje."""
    hoje = hoje or date.today()
    t = _normalizar(texto)
    if re.search(r"\bdepois de amanha\b", t):
        return hoje + timedelta(days=2)
    if re.search(r"\bamanha\b", t):
        return hoje + timedelta(days=1)
    for nome, numero in DIAS_SEMANA.items():
        if re.search(rf"\b{nome}\b", t):
            dias = (numero - hoje.weekday()) % 7
            if dias == 0 and re.search(r"\b(que vem|proxim[oa])\b", t):
                dias = 7
            return hoje + timedelta(days=dias)
    if re.search(r"\bfim de semana\b", t):
        return hoje + timedelta(days=(5 - hoje.weekday()) % 7)
    achou = re.search(r"\bdia (\d{1,2})\b", t)
    if achou:
        dia = int(achou.group(1))
        for mes in range(0, 3):  # este mês ou os próximos
            ano, m = hoje.year + (hoje.month - 1 + mes) // 12, (hoje.month - 1 + mes) % 12 + 1
            try:
                alvo = date(ano, m, dia)
            except ValueError:
                continue
            if alvo >= hoje:
                return alvo
    return hoje


_MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro"]


def _mes(ano: int, mes: int) -> tuple[date, date]:
    """Primeiro e último dia do mês (mes pode passar de 12: vira o ano)."""
    ano, mes = ano + (mes - 1) // 12, (mes - 1) % 12 + 1
    return date(ano, mes, 1), date(ano + mes // 12, mes % 12 + 1, 1) - timedelta(days=1)


def periodos(hoje: date | None = None) -> dict[str, tuple[date, date]]:
    """Datas prontas dos períodos que a gente fala. A conta é feita aqui, nunca pela IA."""
    hoje = hoje or date.today()
    segunda = hoje - timedelta(days=hoje.weekday())
    dias = lambda a, b: (segunda + timedelta(days=a), segunda + timedelta(days=b))  # noqa: E731
    return {
        "esta semana": (hoje, dias(0, 6)[1]), "semana que vem": dias(7, 13), "semana passada": dias(-7, -1),
        "este fim de semana": (max(hoje, dias(5, 6)[0]), dias(5, 6)[1]),
        "este mês": (hoje, _mes(hoje.year, hoje.month)[1]), "mês que vem": _mes(hoje.year, hoje.month + 1),
        "este ano": (hoje, date(hoje.year, 12, 31)), "ano que vem": (date(hoje.year + 1, 1, 1), date(hoje.year + 1, 12, 31)),
    }


def periodo_pedido(texto: str, hoje: date | None = None) -> tuple[date, date]:
    """Reserva para quando a IA não responde ou não diz o período. Sem período na frase: próximos 7 dias."""
    hoje = hoje or date.today()
    t, p = _normalizar(texto), periodos(hoje)
    vem = r"(que vem|proxim[oa]|seguinte)"
    if re.search(r"\b(fim|final) de semana\b", t):
        return p["este fim de semana"]
    for nome, chave in (("semana", "semana que vem"), ("mes", "mês que vem"), ("ano", "ano que vem")):
        if re.search(rf"\b({nome} {vem}|{vem} {nome})\b", t):
            return p[chave]
    if re.search(r"\bsemana passada\b", t):
        return p["semana passada"]
    achou = re.search(r"\bproximos (\d{1,3}) dias\b", t)
    if achou:
        return hoje, hoje + timedelta(days=int(achou.group(1)))
    achou = re.search(rf"\b(?:dia )?(?:(\d{{1,2}}) de )?({'|'.join(_MESES)})\b", t)
    if achou:
        mes = _MESES.index(achou.group(2)) + 1
        inicio, fim = _mes(hoje.year + (mes < hoje.month), mes)
        if achou.group(1) and 1 <= int(achou.group(1)) <= fim.day:
            return (inicio.replace(day=int(achou.group(1))),) * 2
        return max(inicio, hoje), fim
    for nome, chave in (("semana", "esta semana"), ("mes", "este mês"), ("ano", "este ano")):
        if re.search(rf"\b{nome}\b", t):
            return p[chave]
    if re.search(rf"\b(hoje|amanha|dia \d|{'|'.join(DIAS_SEMANA)})\b", t):
        return (resolver_dia(texto, hoje),) * 2
    return hoje, hoje + timedelta(days=6)


def dia_pedido(texto: str, hoje: date | None = None) -> str:
    """"hoje", "amanha" ou a data ("2026-12-20") de outro dia."""
    hoje = hoje or date.today()
    alvo = resolver_dia(texto, hoje)
    if alvo == hoje:
        return "hoje"
    if alvo == hoje + timedelta(days=1):
        return "amanha"
    return alvo.isoformat()
