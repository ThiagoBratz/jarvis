"""Lembretes: guardar, listar, adiar e cancelar. A notificação fica em cerebro/avisos.py.

"Lembrete" nunca vai para o Google Agenda. A IA entende o pedido e chama uma das
ferramentas daqui; o dia e a hora são conferidos por regras. Quando as regras não
conseguem conferir, o JARVIS pergunta antes de guardar.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone

from cerebro import avisos
from hub import agenda_texto, frases

FUSO = timezone(timedelta(hours=-3))      # São Paulo (sem horário de verão desde 2019)
SEM_AVISO = "Ainda não consigo te avisar por notificação."
SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

NUM = {**agenda_texto.NUMEROS, "quinze": 15, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50}
QTD = r"(\d{1,3}|" + "|".join(NUM) + r")"
DAQUI = re.compile(
    rf"\b(?:daqui(?:\s+(?:a|ha))?|dentro de|em)\s+(?:(meia hora)|{QTD}\s*(minutos?|mins?|horas?|h|dias?|semanas?)(?![a-z])"
    r"(\s+e\s+meia)?(?:\s*(?:e\s+)?(\d{1,2})\s*(?:min(?:utos?)?)?(?![\d:h/a-z]))?)")
# "adia 10 minutos": quantidade sem "daqui"
QUANTIA = re.compile(rf"\b(?:(meia hora)|{QTD}\s*(minutos?|mins?|horas?)(?![a-z]))")
# Só com um número na frase a hora que a IA achou merece ser perguntada (sem número, ela inventou)
TEM_NUMERO = re.compile(r"\d|\bmeio[\s-]dia\b|\bmeia[\s-]noite\b|\b(?:duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze)\b")
DATA_ESCRITA = re.compile(r"\bdia \d{1,2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?")
# Palavras que podem aparecer numa resposta a "que horas?"
RESPOSTA = set("a as o pode ser entao la pelas umas por volta das pra para pras de da do no na em hoje amanha depois "
               "coloca bota poe isso manha tarde noite madrugada hora horas h hs e meia meio dia quinze trinta "
               "uma um duas dois tres quatro cinco seis sete oito nove dez onze doze vinte minutos minuto daqui "
               "segunda terca quarta quinta sexta sabado domingo feira que vem".split())
IGNORAR = set("lembrete lembretes cancela cancelar cancele apaga apagar apague adia adiar adie remove remover tira "
              "desmarca das dos para pra hoje amanha meu minha".split())


def agora() -> datetime:
    return datetime.now(FUSO)


def _quando(q: datetime) -> str:
    q = q.astimezone(FUSO)
    hoje = agora().date()
    if q.date() == hoje:
        dia = "hoje"
    elif q.date() == hoje + timedelta(days=1):
        dia = "amanhã"
    else:
        ano = f"/{q.year}" if q.year != hoje.year else ""
        dia = f"{SEMANA[q.weekday()]}, {q:%d/%m}{ano},"
    return f"{dia} às {q.hour}h" + (f"{q.minute:02d}" if q.minute else "")


# ------------------------------------------------------- entender o horário
def ler(texto: str, hoje: date) -> tuple[timedelta | None, date | None, time | None, bool]:
    """(daqui a quanto tempo, dia falado, hora falada, o dia veio do nome da semana)."""
    n = agenda_texto.normalizar(texto)
    dias = None
    m = DAQUI.search(n)
    if m:
        meia, qtd, unidade, e_meia, extra = m.groups()
        if meia:
            return timedelta(minutes=30), None, None, False
        q = int(qtd) if qtd.isdigit() else NUM[qtd]
        if unidade.startswith("m"):
            return timedelta(minutes=q), None, None, False
        if unidade.startswith("h"):
            return timedelta(hours=q, minutes=30 if e_meia else int(extra or 0)), None, None, False
        dias = hoje + timedelta(days=q * (7 if unidade.startswith("s") else 1))
        n = n[:m.start()] + " " * (m.end(3) - m.start()) + n[m.end(3):]     # "a 3 dias" não é 3 horas
    p = agenda_texto.Pedido("criar")
    agenda_texto._achar_horario(n, p)
    agenda_texto._achar_dia(n, p, hoje)
    hora = p.inicio
    if hora and hora.hour < 12 and re.search(r"\b(?:a|de) (?:tarde|noite)\b", n):
        hora = hora.replace(hour=hora.hour + 12)
    return None, p.dia or dias, hora, p.dia_semana


def _hora_ia(valor) -> time | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(valor or "").strip())
    return time(int(m[1]), int(m[2])) if m and int(m[1]) < 24 and int(m[2]) < 60 else None


def _data_ia(valor, hoje: date) -> date | None:
    try:
        d = date.fromisoformat(str(valor or ""))
    except ValueError:
        return None
    return d if d >= hoje else None


def resolver(texto: str, args: dict, momento: datetime, base: datetime | None = None):
    """(quando, precisa do "sim"?, problema: "" | "hora" | "passou", dia já entendido).

    base é o horário atual do lembrete, quando está adiando."""
    hoje = momento.date()
    delta, dia, hora, semana = ler(texto, hoje)
    dois_horarios = False
    if delta:       # "às 18h de tirar o bolo em 10 minutos": são dois horários, então pergunta
        _, dia, hora, semana = ler(DAQUI.sub(" ", agenda_texto.normalizar(texto)), hoje)
        dois_horarios = bool(hora)
    if delta and not dois_horarios:
        return (momento + delta).replace(microsecond=0), False, "", None
    dia_ia, hora_ia = _data_ia(args.get("data"), hoje), _hora_ia(args.get("hora"))
    if hora:
        duvida = hora_ia != hora or dois_horarios
    elif hora_ia and TEM_NUMERO.search(DATA_ESCRITA.sub(" ", agenda_texto.normalizar(texto))):
        hora, duvida = hora_ia, True
    else:
        return None, False, "hora", dia or dia_ia
    if not dia:
        dia = base.date() if base and base.date() > hoje else hoje
        if datetime.combine(dia, hora, FUSO) <= momento:
            dia += timedelta(days=1)
        if dia_ia and dia_ia not in (hoje, dia):      # só a IA entendeu o dia: confere antes
            dia, duvida = dia_ia, True
    quando = datetime.combine(dia, hora, FUSO)
    if quando <= momento:
        if not semana:
            return None, False, "passou", None
        quando += timedelta(days=7)                   # "terça às 9" dito numa terça às 10
    return quando, duvida, "", dia


# ---------------------------------------------------------------- guardar
def _perguntar_hora(titulo: str, dia: date | None, problema: str, id_lembrete: int | None = None) -> dict:
    if problema == "passou":
        fala = f"Esse horário já passou. Pra quando é o lembrete {titulo}?"
    else:
        fala = f"Que horas eu coloco o lembrete {titulo}?"
    dados = {"titulo": titulo, "data": dia.isoformat() if dia else ""}
    if id_lembrete:
        dados["id"] = id_lembrete
    return {"fala": fala, "pendencia": ("lembrete_hora", dados)}


def _aviso(s: dict, id_lembrete: int, quando: datetime, programado: datetime | None = None) -> str:
    """Programa a notificação. Só deixa de avisar que não notifica se der tudo certo."""
    if avisos.garantir(s["_memoria"], id_lembrete, quando, programado):
        return ""
    return " O aviso fica programado quando faltar uma semana." if avisos.fica_para_depois(s["_memoria"], quando) else f" {SEM_AVISO}"


def _salvar(s: dict, titulo: str, quando: datetime) -> dict:
    if quando <= agora():
        return _perguntar_hora(titulo, None, "passou")
    mem = s["_memoria"]
    minuto = quando.replace(second=0, microsecond=0)
    for x in mem.lembretes_pendentes():     # a Alexa pode repetir um pedido que demorou
        if x["titulo"].lower() == titulo.lower() and x["quando"].replace(second=0, microsecond=0) == minuto:
            aviso = _aviso(s, x["id"], x["quando"], x.get("programado"))
            return {"fala": f"{titulo} já está guardado, {_quando(quando)}.{aviso}"}
    novo = mem.criar_lembrete(s["_aparelho"], titulo, quando)
    return {"fala": f"Guardei: {titulo}, {_quando(quando)}.{_aviso(s, novo, quando)}",
            "feito": ("guardou lembrete", f"{titulo}, {quando:%d/%m/%Y %H:%M}")}


def criar(s: dict, args: dict, original: str) -> dict:
    titulo = str(args.get("titulo") or "").strip(" .!")[:200]
    if not titulo:
        return {"fala": "O que é pra eu guardar no lembrete, e a que horas?"}
    quando, duvida, problema, dia = resolver(original, args, agora())
    if problema:
        return _perguntar_hora(titulo, dia, problema)
    if duvida:
        return {"fala": f"Guardo o lembrete {titulo}, {_quando(quando)}?",
                "confirmar": ("lembrete_criar", {"titulo": titulo, "quando": quando.isoformat()})}
    return _salvar(s, titulo, quando)


# ----------------------------------------------------- listar e escolher
def _lista(itens: list[dict], formatado: bool) -> str:
    linhas = [f"{x['titulo']}, {_quando(x['quando'])}" + (" (já passou)" if x["quando"] <= agora() else "") for x in itens]
    return "\n" + "\n".join(f"- {linha}" for linha in linhas) if formatado else " " + "; ".join(linhas) + "."


def _pendentes(s: dict) -> list[dict]:
    """Os que ainda vêm, mais os que passaram nas últimas 24 h."""
    limite = agora() - timedelta(days=1)
    return sorted((x for x in s["_memoria"].lembretes_pendentes() if x["quando"] >= limite), key=lambda x: x["quando"])


def listar(s: dict, args: dict, original: str) -> dict:
    itens = _pendentes(s)
    if not itens:
        return {"fala": "Você não tem lembretes guardados."}
    return {"fala": "Seus lembretes:" + _lista(itens[:15], bool(s.get("_formatado")))}


def _achar(s: dict, args: dict, original: str) -> tuple[dict | None, str]:
    """De qual lembrete ele está falando? Sem certeza, devolve a pergunta."""
    itens = _pendentes(s)
    if not itens:
        return None, "Você não tem lembretes guardados."
    n = agenda_texto.normalizar(original)
    partes = list(re.finditer(r"\b(?:para|pra|pro|pras)\b", n))
    antes = n[:partes[-1].start()] if partes else n      # o horário depois do "para" é o novo
    hora = re.search(r"\b(?:das|da|as)\s+(\d{1,2})(?:[:h](\d{2}))?", antes)
    alvo = agenda_texto._palavras(str(args.get("titulo") or "")) - IGNORAR

    def nota(x: dict) -> int:
        q = x["quando"].astimezone(FUSO)
        bate = bool(hora) and int(hora[1]) == q.hour and (not hora[2] or int(hora[2]) == q.minute)
        return 2 * len(alvo & agenda_texto._palavras(x["titulo"])) + int(bate)

    if alvo or hora:
        melhor = max(nota(x) for x in itens)
        achados = [x for x in itens if melhor and nota(x) == melhor]
    else:
        achados = itens
    if len(achados) == 1:
        return achados[0], ""
    formatado = bool(s.get("_formatado"))
    if achados:
        return None, "Qual deles?" + _lista(achados[:8], formatado)
    return None, "Não achei esse lembrete. Você tem:" + _lista(itens[:8], formatado)


def cancelar(s: dict, args: dict, original: str) -> dict:
    x, pergunta = _achar(s, args, original)
    if not x:
        return {"fala": pergunta}
    alvo = f"{x['titulo']}, {_quando(x['quando'])}"
    return {"fala": f"Quer que eu cancele o lembrete {alvo}?",
            "confirmar": ("lembrete_cancelar", {"id": x["id"], "alvo": alvo})}


def _mover(s: dict, id_lembrete: int, titulo: str, quando: datetime) -> dict:
    if quando <= agora():
        return _perguntar_hora(titulo, None, "passou", id_lembrete)
    if not s["_memoria"].adiar_lembrete(id_lembrete, quando):
        return {"fala": "Esse lembrete não está mais pendente."}
    return {"fala": f"Adiei: {titulo}, {_quando(quando)}.{_aviso(s, id_lembrete, quando)}",
            "feito": ("adiou lembrete", f"{titulo}, {quando:%d/%m/%Y %H:%M}")}


def adiar(s: dict, args: dict, original: str) -> dict:
    x, pergunta = _achar(s, args, original)
    if not x:
        return {"fala": pergunta}
    momento, base = agora(), x["quando"].astimezone(FUSO)
    n = agenda_texto.normalizar(original)
    partes = list(re.finditer(r"\b(?:para|pra|pro|pras)\b", n))
    if partes:
        trecho = n[partes[-1].start():]
    else:      # "adia o lembrete das 21h": essa hora é a velha, não a nova
        trecho = re.sub(r"\bd[ae]s?\s+\d{1,2}(?:[:h]\d{0,2})?(?:\s*horas?\b)?", " ", n)
    trecho = re.sub(r"^(?:para|pra|pro)\s+(?=\d)", "as ", trecho)
    quantia = QUANTIA.search(n)
    if quantia and not DAQUI.search(n) and not ler(trecho, momento.date())[2]:
        q = 30 if quantia[1] else (int(quantia[2]) if quantia[2].isdigit() else NUM[quantia[2]])
        passo = timedelta(hours=q) if (quantia[3] or "").startswith("h") else timedelta(minutes=q)
        return _mover(s, x["id"], x["titulo"], max(base, momento) + passo)
    quando, duvida, problema, dia = resolver(trecho, args, momento, base)
    if problema == "hora" and dia:          # só mudou o dia: mantém a hora
        quando, problema = datetime.combine(dia, base.time(), FUSO), ""
        duvida = ler(trecho, momento.date())[1] is None
    if problema:
        return _perguntar_hora(x["titulo"], None, problema, x["id"])
    if duvida:
        return {"fala": f"Adio o lembrete {x['titulo']} para {_quando(quando)}?",
                "confirmar": ("lembrete_adiar", {"id": x["id"], "titulo": x["titulo"], "quando": quando.isoformat()})}
    return _mover(s, x["id"], x["titulo"], quando)


# --------------------------------------------------- respostas pendentes
def completar_hora(s: dict, d: dict, texto: str) -> dict | None:
    """A resposta a "que horas?". None se a frase for outra coisa."""
    n = agenda_texto.normalizar(texto.strip())
    if len(n.split()) > 8 or any(p not in RESPOSTA for p in re.findall(r"[a-z]+", DAQUI.sub(" ", n))):
        return None
    momento = agora()
    delta, dia, hora, semana = ler(re.sub(r"^(?=\d)", "as ", n), momento.date())   # "9" vale como "às 9"
    if delta:
        quando = (momento + delta).replace(microsecond=0)
    elif hora:
        dia = dia or (date.fromisoformat(d["data"]) if d.get("data") else None)
        quando = datetime.combine(dia or momento.date(), hora, FUSO)
        if quando <= momento and (semana or not dia):
            quando += timedelta(days=7 if semana else 1)
    else:
        return None
    if d.get("id"):
        return _mover(s, int(d["id"]), d["titulo"], quando)
    return _salvar(s, d["titulo"], quando)


def executar_confirmada(s: dict, acao: str, d: dict) -> dict:
    if acao == "lembrete_criar":
        return _salvar(s, d["titulo"], datetime.fromisoformat(d["quando"]))
    if acao == "lembrete_adiar":
        return _mover(s, int(d["id"]), d["titulo"], datetime.fromisoformat(d["quando"]))
    if acao == "lembrete_cancelar":
        if not s["_memoria"].cancelar_lembrete(int(d["id"])):
            return {"fala": "Esse lembrete não está mais pendente."}
        return {"fala": f"Pronto, cancelei o lembrete {d['alvo']}.", "feito": ("cancelou lembrete", d["alvo"])}
    return {"fala": "Não sei mais o que era pra confirmar."}


# ------------------------------------------- o que o coordenador enxerga
def _f(nome: str, descricao: str, /, **campos: str) -> dict:
    f: dict = {"name": nome, "description": descricao}
    if campos:
        f["parameters"] = {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in campos.items()}}
    return f


DECLARACOES = [
    _f("lembrete_criar", "Guarda um lembrete. Use sempre que ele falar em lembrete ou pedir 'me lembra de', 'me avisa'. Nunca vai para a agenda.",
       titulo="o que lembrar, curto, com as palavras dele, ex.: assistir vídeo", data="AAAA-MM-DD, vazio se não disse o dia",
       hora="HH:MM, vazio se não disse a hora. Nunca invente"),
    _f("lembrete_listar", "Lista os lembretes guardados."),
    _f("lembrete_adiar", "Muda o dia ou a hora de um lembrete.", titulo="qual lembrete", data="novo dia AAAA-MM-DD, se disse",
       hora="nova hora HH:MM, se disse"),
    _f("lembrete_cancelar", "Cancela um lembrete.", titulo="qual lembrete"),
]
FERRAMENTAS = {"lembrete_criar": criar, "lembrete_listar": listar, "lembrete_adiar": adiar, "lembrete_cancelar": cancelar}
