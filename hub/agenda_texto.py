"""Entende pedidos de agenda falados ou digitados, sem IA.

    "marca dentista amanhã às 15h"            -> criar  "Dentista", amanhã 15:00-16:00
    "agenda jantar amanhã às 20:00"           -> criar  "Jantar", amanhã 20:00-21:00
    "adiciona reunião com Pedro sexta das 14 às 16" -> criar  14:00-16:00
    "coloca na agenda aniversário da Ana dia 25"    -> criar  dia todo
    "desmarca o dentista de amanhã"           -> remover (procura "dentista" amanhã)

Princípio do projeto: data e horário vêm de regras, nunca da IA (ela erra
número). Por isso este arquivo é só expressão regular e calendário.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}
NUMEROS = {"uma": 1, "um": 1, "duas": 2, "dois": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
           "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14,
           "catorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
           "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "primeiro": 1}
# A Alexa costuma entregar o número por extenso: "vinte e uma", "quarenta e cinco"
NUMEROS |= {f"{d} e {u}": NUMEROS[d] + NUMEROS[u] for d in ("vinte", "trinta", "quarenta", "cinquenta")
            for u in ("uma", "um", "duas", "dois", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove")}


def _por_extenso(de: int, ate: int, fora: tuple = ()) -> str:
    """Alternativas de regex, da mais longa para a mais curta ("dezoito" antes de "dez")."""
    return "|".join(sorted((p for p, v in NUMEROS.items() if de <= v <= ate and p not in fora), key=len, reverse=True))


def _sem_acento(c: str) -> str:
    base = unicodedata.normalize("NFD", c)[0]
    return base.lower() if base.isalpha() else c.lower()


def normalizar(texto: str) -> str:
    """Minúsculas e sem acento, MESMO tamanho do original (letra a letra), para
    que uma posição achada no texto normalizado sirva no texto original."""
    return "".join(_sem_acento(c) for c in texto)


VERBO_CRIAR = re.compile(r"^\s*(?:ei |ok )?(?:jarvis[\s,]+)?(?:por favor\s+)?(?:me\s+)?"
                         r"(marca|marcar|marque|agendar|agende|agenda um|agenda uma|adiciona|adicionar|adicione|"
                         r"coloca|colocar|coloque|cria|criar|crie|bota|botar|anota|anotar|anote|salva|salvar)\b")
# "agenda jantar...": "agenda" também é o nome da agenda, então não vale quando o
# que vem depois é pergunta ("agenda de amanhã", "agenda da semana").
VERBO_AGENDA = re.compile(r"^\s*(?:ei |ok )?(?:jarvis[\s,]+)?(?:por favor\s+)?(?:me\s+)?(agenda)\b"
                          r"(?![\s,:]*(?:de|do|da|dos|das|na|no|pra|para|hoje|amanha|depois|semana|cheia|livre|"
                          r"tem|ta|esta|como|o que|qual|quais|quando)\b)")
# Por voz a pergunta costuma chegar sem "?": com "agenda ...", estas palavras em
# qualquer ponto da frase indicam consulta ("agenda sexta tem algo às 15h")
JEITO_DE_PERGUNTA = re.compile(r"\b(?:tem|tenho|o que|qual|quais|quando|que horas|livre)\b")
VERBO_REMOVER = re.compile(r"^\s*(?:ei |ok )?(?:jarvis[\s,]+)?(?:por favor\s+)?"
                           r"(remove|remover|remova|apaga|apagar|apague|desmarca|desmarcar|desmarque|exclui|excluir|"
                           r"exclua|deleta|deletar|delete|tira|tirar|tire|cancela|cancelar|cancele)\b")
ENCHIMENTO = re.compile(
    r"\b(?:na|da|pra|para|a|minha|no|do|meu)?\s*(?:minha\s+)?(?:agenda|calendario)\b"
    r"|\b(?:um|uma|o|a)\s+(?:novo\s+|nova\s+)?(?:evento|compromisso|lembrete)\b(?:\s+de\b|\s+chamado\b)?"
    r"|\b(?:evento|compromisso|lembrete)\b(?:\s+de\b)?"
    r"|\bpra mim\b|\bpara mim\b|\bpor favor\b|\bai\b")


@dataclass
class Pedido:
    acao: str                    # "criar" ou "remover"
    titulo: str = ""
    dia: date | None = None
    inicio: time | None = None
    fim: time | None = None
    dia_explicito: bool = False
    dia_semana: bool = False     # o dia veio do nome ("sexta")
    trechos: list = field(default_factory=list)   # (ini, fim) já usados no texto

    @property
    def dia_todo(self) -> bool:
        return self.inicio is None

    def para_dict(self) -> dict:
        return {
            "acao": self.acao, "titulo": self.titulo,
            "data": self.dia.isoformat() if self.dia else None,
            "inicio": self.inicio.strftime("%H:%M") if self.inicio else "",
            "fim": self.fim.strftime("%H:%M") if self.fim else "",
            "dia_todo": self.dia_todo,
        }


def _numero(txt: str | None) -> int | None:
    if txt is None:
        return None
    return int(txt) if txt.isdigit() else NUMEROS.get(txt)


def _ajustar_periodo(h: int, periodo: str | None) -> int:
    if periodo in ("tarde", "noite") and h < 12:
        return h + 12
    if periodo == "madrugada" and h == 12:
        return 0
    return h


HORA = rf"(\d{{1,2}}|(?:{_por_extenso(1, 23, ('um', 'dois', 'primeiro', 'vinte e um', 'vinte e dois'))})\b)"
MIN = rf"(?:(?:\s*[:h]\s*|(?:\s+horas?)?\s+e\s+)(\d{{2}}|(?:meia|{_por_extenso(5, 59)})\b)(?:\s+minutos\b)?)?"
SUF = r"(?:\s*(?:h|hs|horas?)\b)?"
PERIODO = r"(?:\s+(?:da|de)\s+(manha|tarde|noite|madrugada))?"


def _minutos(txt: str | None) -> int:
    if not txt:
        return 0
    return 30 if txt == "meia" else _numero(txt) or 0


def _achar_horario(n: str, pedido: Pedido) -> None:
    # intervalo: "das 14 às 16", "de 9h30 até 11h", "14h-16h"
    m = re.search(rf"\b(?:das|de|da)\s+{HORA}{MIN}{SUF}{PERIODO}\s+(?:as|a|ate)\s+{HORA}{MIN}{SUF}{PERIODO}", n) \
        or re.search(rf"\b(\d{{1,2}}){MIN}{SUF}()\s*-\s*(\d{{1,2}}){MIN}{SUF}()", n)
    if m:
        h1, m1, p1, h2, m2, p2 = m.groups()
        a, b = _numero(h1), _numero(h2)
        if a is not None and b is not None and a < 24 and b < 24:
            p2 = p2 or None
            p1 = p1 or p2
            a, b = _ajustar_periodo(a, p1), _ajustar_periodo(b, p2)
            if b < a and b < 12:
                b += 12          # "das 10 às 2" -> 14h
            pedido.inicio, pedido.fim = time(a, _minutos(m1)), time(b % 24, _minutos(m2))
            pedido.trechos.append(m.span())
            return
    if re.search(r"\b(?:ao\s+)?meio[\s-]dia\b", n):
        m = re.search(r"\b(?:as\s+|ao\s+)?meio[\s-]dia(?:\s+e\s+meia)?\b", n)
        pedido.inicio = time(12, 30 if "meia" in m.group(0)[-5:] else 0)
        pedido.trechos.append(m.span())
    elif re.search(r"\bmeia[\s-]noite\b", n):
        m = re.search(r"\b(?:a\s+)?meia[\s-]noite\b", n)
        pedido.inicio = time(0, 0)
        pedido.trechos.append(m.span())
    else:
        m = re.search(rf"\b(?:as|a|pras|para as|pelas|umas|das|da)\s+{HORA}{MIN}{SUF}{PERIODO}", n) \
            or re.search(rf"\b(\d{{1,2}})(?:\s*[:h]\s*(\d{{2}})|\s*(?:h|hs|horas)\b)()(?:\s+(?:da|de)\s+(manha|tarde|noite|madrugada))?", n)
        if m:
            g = m.groups()
            h, mm, periodo = _numero(g[0]), g[1], g[-1]
            if h is not None and h < 24:
                pedido.inicio = time(_ajustar_periodo(h, periodo or None), _minutos(mm))
                pedido.trechos.append(m.span())
    if pedido.inicio and not pedido.fim:
        dur = timedelta(hours=1)
        m = re.search(r"\b(?:por|durante)\s+(?:(\d+|uma|duas|tres|quatro)\s+(horas?|minutos?)|(meia hora))(?:\s+e\s+meia)?\b", n)
        if m:
            if m.group(3):
                dur = timedelta(minutes=30)
            else:
                q = _numero(m.group(1)) or 1
                dur = timedelta(hours=q) if m.group(2).startswith("hora") else timedelta(minutes=q)
                if m.group(0).endswith("e meia"):
                    dur += timedelta(minutes=30)
            pedido.trechos.append(m.span())
        fim = datetime.combine(date.today(), pedido.inicio) + dur
        pedido.fim = fim.time() if fim.date() == date.today() else time(23, 59)


def _achar_dia(n: str, pedido: Pedido, hoje: date) -> None:
    regras = [
        (r"\b(?:pra |para |de )?depois de amanha\b", lambda m: hoje + timedelta(days=2)),
        (r"\b(?:pra |para |de )?amanha\b", lambda m: hoje + timedelta(days=1)),
        (r"\b(?:pra |para |de )?hoje\b(?:\s+a\s+noite)?", lambda m: hoje),
        (r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", None),
        (r"\b(?:(?:no|na|pro|pra|para o|para a|de)\s+)?dia\s+(\d{1,2}|(?:" + _por_extenso(1, 31)
         + r")\b)(?:\s+de\s+(" + "|".join(MESES) + r"))?\b", None),
        (r"\b(?:(?:no|na|nesta|neste|nessa|nesse|esta|este|essa|esse|pra|para|de)\s+)?(?:(proxim[oa])\s+)?"
         r"(segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:[\s-]feira)?(?:\s+(que vem))?\b", None),
    ]
    for padrao, fazer in regras:
        m = re.search(padrao, n)
        if not m:
            continue
        alvo = None
        if fazer:
            alvo = fazer(m)
        elif "/" in m.group(0):
            d, mes, ano = int(m.group(1)), int(m.group(2)), m.group(3)
            ano = (int(ano) + (2000 if len(ano) == 2 else 0)) if ano else hoje.year
            try:
                alvo = date(ano, mes, d)
                if not m.group(3) and alvo < hoje:
                    alvo = date(ano + 1, mes, d)
            except ValueError:
                alvo = None
        elif "dia" in m.group(0) and _numero(m.group(1)):
            d = _numero(m.group(1))
            if m.lastindex and m.lastindex >= 2 and m.group(2):
                mes = MESES[m.group(2)]
                try:
                    alvo = date(hoje.year, mes, d)
                    if alvo < hoje:
                        alvo = date(hoje.year + 1, mes, d)
                except ValueError:
                    alvo = None
            else:
                for soma in range(3):
                    ano, mes = hoje.year + (hoje.month - 1 + soma) // 12, (hoje.month - 1 + soma) % 12 + 1
                    try:
                        cand = date(ano, mes, d)
                    except ValueError:
                        continue
                    if cand >= hoje:
                        alvo = cand
                        break
        else:
            g = m.groups()
            numero = SEMANA[g[1]]
            dias = (numero - hoje.weekday()) % 7
            if dias == 0 and (g[0] or g[2]):
                dias = 7
            alvo = hoje + timedelta(days=dias)
            pedido.dia_semana = True
        if alvo:
            pedido.dia, pedido.dia_explicito = alvo, True
            pedido.trechos.append(m.span())
            return


def _titulo(original: str, n: str, pedido: Pedido, verbo_fim: int) -> str:
    marcas = [False] * len(n)
    for a, b in [(0, verbo_fim)] + pedido.trechos:
        for i in range(a, b):
            marcas[i] = True
    for m in ENCHIMENTO.finditer(n):
        for i in range(*m.span()):
            marcas[i] = True
    texto = "".join(" " if marcas[i] else c for i, c in enumerate(original))
    texto = re.sub(r"\s+", " ", texto).strip(" ,.;:-")
    # sobras de ligação no começo/fim ("de", "pra", "o", "às")
    pontas = r"(?:de|do|da|pra|para|o|a|os|as|às|no|na|em|que|e|um|uma|com)"
    texto = re.sub(rf"^(?:{pontas}\s+)+", "", texto, flags=re.I)
    texto = re.sub(rf"(?:\s+{pontas})+$", "", texto, flags=re.I).strip(" ,.;:-")
    return texto[:1].upper() + texto[1:] if texto else ""


def interpretar(texto: str, agora: datetime | None = None) -> Pedido | None:
    """Devolve um Pedido de criar/remover evento, ou None se não for pedido de agenda."""
    agora = agora or datetime.now()
    hoje = agora.date()
    # "... e me avisa" não faz parte do nome do compromisso
    original = re.sub(r"[\s,]+e (?:depois )?me (?:(?:re)?lembr|avis)(?:a|e|ar)\b.*$", "", texto.strip(), flags=re.I | re.S)
    n = normalizar(original)
    m_criar, m_remover = VERBO_CRIAR.search(n), VERBO_REMOVER.search(n)
    m_agenda = None if m_criar or m_remover or original.endswith("?") or JEITO_DE_PERGUNTA.search(n) \
        else VERBO_AGENDA.search(n)
    m = m_criar or m_remover or m_agenda
    if not m:
        return None
    pedido = Pedido("remover" if m is m_remover else "criar")
    resto = n[m.end():]
    if pedido.acao == "remover":
        # "cancela" / "para" sozinhos são "parar a fala", não apagar evento
        if not re.search(r"[a-z0-9]{3,}", resto) or re.fullmatch(r"\s*(isso|tudo|ai|agora|por favor)?\s*", resto):
            return None
        if m.group(1).startswith("cancel") and not re.search(
                r"\b(evento|compromisso|reuniao|consulta|aula|agenda|calendario|amanha|hoje|dia \d|segunda|terca|quarta|quinta|sexta|sabado|domingo)\b", resto):
            return None
    elif m.group(1) in ("salva", "salvar", "anota", "anotar", "anote", "coloca", "colocar", "coloque", "bota", "botar") \
            and not re.search(r"\b(agenda|calendario|evento|compromisso|lembrete|amanha|hoje|dia \d|\d{1,2}\s*(h|:)|as \d|segunda|terca|quarta|quinta|sexta|sabado|domingo)\b", resto):
        return None   # "coloca uma música" não é agenda
    _achar_horario(n, pedido)
    # "agenda ..." só cria quando tem horário: sem ele, pode ser só uma consulta
    if m_agenda and pedido.inicio is None:
        return None
    _achar_dia(n, pedido, hoje)
    pedido.titulo = _titulo(original, n, pedido, m.end())
    if pedido.acao == "criar":
        if not pedido.titulo:
            return None
        # "sexta às 9" falado numa sexta depois das 9: é a sexta que vem
        if pedido.dia_semana and pedido.dia == hoje and pedido.inicio \
                and datetime.combine(hoje, pedido.inicio) < agora - timedelta(minutes=5):
            pedido.dia = hoje + timedelta(days=7)
        if pedido.dia is None:
            pedido.dia = hoje
            # horário que já passou hoje, sem dia falado: entende como amanhã
            if pedido.inicio and datetime.combine(hoje, pedido.inicio) < agora - timedelta(minutes=5):
                pedido.dia = hoje + timedelta(days=1)
    return pedido


# -------------------------------------------------------------- procurar
def _palavras(texto: str) -> set[str]:
    return {p for p in re.findall(r"[a-z0-9]+", normalizar(texto)) if len(p) > 2 or p.isdigit()}


def procurar_evento(pedido: Pedido, agenda: dict) -> list[dict]:
    """Eventos da agenda (formato de /api/agenda) que combinam com o pedido de
    remoção. Mais parecidos primeiro; só eventos com id (vindos da API do Google)."""
    alvo = _palavras(pedido.titulo)
    candidatos = []
    for dia in agenda.get("dias", []):
        if pedido.dia and dia["data"] != pedido.dia.isoformat():
            continue
        for ev in dia["eventos"]:
            if not ev.get("id"):
                continue
            palavras = _palavras(ev["titulo"])
            comuns = len(alvo & palavras)
            # "dentista" bate com "Consulta dentista"; aceita pedaço de palavra ("reuni" ~ "reuniao")
            parcial = sum(1 for a in alvo for p in palavras if a != p and (a in p or p in a) and min(len(a), len(p)) >= 4)
            nota = comuns * 2 + parcial
            if pedido.inicio and ev.get("inicio") == pedido.inicio.strftime("%H:%M"):
                nota += 2
            if not alvo and pedido.inicio:
                nota = 2 if ev.get("inicio") == pedido.inicio.strftime("%H:%M") else 0
            if nota > 0:
                candidatos.append((nota, dia["data"], {**ev, "data": dia["data"]}))
    candidatos.sort(key=lambda c: (-c[0], c[1], c[2].get("inicio", "")))
    return [c[2] for c in candidatos]
