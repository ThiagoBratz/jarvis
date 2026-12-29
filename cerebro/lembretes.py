"""Lembretes: criar, listar, adiar e cancelar. Nunca mexem no Google Agenda.

A IA entende o pedido e escolhe a ferramenta. Dia e hora são conferidos por
regras: quando as regras não entendem, o JARVIS pergunta antes de guardar.
A notificação (parte 2) ainda não existe, e nenhuma frase daqui a promete.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone

from hub import agenda_texto, lembrete_texto

SP = timezone(timedelta(hours=-3))      # São Paulo (sem horário de verão desde 2019)
SEM_AVISO = "Ainda não consigo te avisar por notificação."
SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lembretes (
    id BIGSERIAL PRIMARY KEY, criado TIMESTAMPTZ NOT NULL DEFAULT now(),
    aparelho TEXT NOT NULL, titulo TEXT NOT NULL, quando TIMESTAMPTZ NOT NULL,
    situacao TEXT NOT NULL DEFAULT 'pendente' CHECK (situacao IN ('pendente', 'enviado', 'cancelado')))
"""


def agora() -> datetime:
    return datetime.now(SP)


# ------------------------------------------------------------------ banco
class Guarda:
    """A tabela de lembretes, na mesma conexão da memória."""

    def __init__(self, memoria):
        self._m = memoria

    def _sql(self, comando: str, valores: tuple = ()) -> list[dict]:
        if not getattr(self._m, "_tem_lembretes", False):
            self._m._sql(ESQUEMA)
            self._m._tem_lembretes = True
        return self._m._sql(comando, valores)

    def criar(self, aparelho: str, titulo: str, quando: datetime) -> None:
        # O mesmo pedido repetido (a Alexa faz isso) não vira dois lembretes
        self._sql("INSERT INTO lembretes (aparelho, titulo, quando) SELECT %s, %s, %s WHERE NOT EXISTS "
                  "(SELECT 1 FROM lembretes WHERE situacao = 'pendente' AND lower(titulo) = lower(%s) AND quando = %s)",
                  (aparelho, titulo, quando, titulo, quando))

    def pendentes(self) -> list[dict]:
        return self._sql("SELECT id, titulo, quando FROM lembretes WHERE situacao = 'pendente' ORDER BY quando")

    def adiar(self, id_lembrete: int, quando: datetime) -> bool:
        return bool(self._sql("UPDATE lembretes SET quando = %s WHERE id = %s AND situacao = 'pendente' RETURNING id",
                              (quando, id_lembrete)))

    def cancelar(self, id_lembrete: int) -> bool:
        return bool(self._sql("UPDATE lembretes SET situacao = 'cancelado' WHERE id = %s AND situacao = 'pendente' "
                              "RETURNING id", (id_lembrete,)))


def guarda(s: dict) -> Guarda:
    return Guarda(s["_memoria"])


# ------------------------------------------------------------ dia e hora
NUM = (r"(\d+|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|quinze|vinte|trinta|"
       r"quarenta|cinquenta|sessenta|meia)")
UNIDADE = r"(minutos?|mins?|horas?|hs?(?![a-z])|dias?)"
RESTO = r"(?:\s*(?:e\s+)?(meia|\d{1,2})(?![\d/])(?:\s*(?:minutos?|min)\b)?)?"
DAQUI = re.compile(rf"\b(?:daqui(?:\s+a)?|em|dentro de)\s+{NUM}\s*{UNIDADE}{RESTO}")
DURACAO = re.compile(rf"\b(?:(daqui(?:\s+a)?|em|mais|por)\s+)?{NUM}\s*{UNIDADE}{RESTO}")
VALORES = {"quinze": 15, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "meia": 0.5}
# "ir a uma festa", "dar uma olhada": não é 1 hora da manhã
ARTIGO = re.compile(r"\b(?:a|da) (?:um|uma|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze)\b"
                    r"(?!\s*(?:e meia|e quinze|e trinta|horas?\b|hs?\b|da (?:manha|tarde|noite|madrugada)))")
# Sem hora entendida: só aceita a da IA (com "sim") se a frase falou algo de horário
DICA_DE_HORA = re.compile(r"\d|\b(?:meio|meia|manha|tarde|noite|cedo|daqui)\b")


def _tempo(numero: str, unidade: str, resto: str | None) -> timedelta:
    n = int(numero) if numero.isdigit() else VALORES.get(numero, agenda_texto.NUMEROS.get(numero, 0))
    n = min(n, 1000)
    if unidade.startswith("d"):
        return timedelta(days=n)
    if unidade.startswith("m"):
        return timedelta(minutes=n)
    extra = 30 if resto == "meia" else int(resto or 0)
    return timedelta(hours=n, minutes=extra)


def horario(texto: str, base: datetime) -> tuple[date | None, time | None, datetime | None, bool]:
    """(dia, hora, momento exato de "daqui a...", o dia veio do nome da semana). Só regras."""
    n = agenda_texto.normalizar(texto)
    n = ARTIGO.sub(lambda m: " " * len(m.group(0)), n)
    pedido = agenda_texto.Pedido("criar")
    m = DAQUI.search(n)
    if m:
        delta = _tempo(*m.groups())
        if not m.group(2).startswith("d"):
            return None, None, (base + delta).replace(second=0, microsecond=0), False
        n = n[:m.start()] + " " * len(m.group(0)) + n[m.end():]
        pedido.dia = base.date() + delta
    agenda_texto._achar_horario(n, pedido)
    if pedido.dia is None:
        agenda_texto._achar_dia(n, pedido, base.date())
    return pedido.dia, pedido.inicio, None, pedido.dia_semana


def combinar(dia: date | None, hora: time, base: datetime, dia_semana: bool = False) -> datetime | None:
    """Sem dia: hoje, ou amanhã se a hora já passou. Dia dito que já passou: None."""
    quando = datetime.combine(dia or base.date(), hora, tzinfo=SP)
    if quando > base:
        return quando
    if dia is None:
        return quando + timedelta(days=1)
    if dia_semana and dia == base.date():
        return quando + timedelta(days=7)
    return None


def falar_quando(quando: datetime) -> str:
    q = quando.astimezone(SP)
    hoje = agora().date()
    if q.date() == hoje:
        dia = "hoje"
    elif q.date() == hoje + timedelta(days=1):
        dia = "amanhã"
    else:
        dia = f"{SEMANA[q.weekday()]}, {q:%d/%m}" + (f"/{q.year}" if q.year != hoje.year else "")
    return f"{dia} às {q.hour}h" + (f"{q.minute:02d}" if q.minute else "")


def _hora_ia(valor) -> time | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(valor or "").strip())
    return time(int(m[1]), int(m[2])) if m and int(m[1]) < 24 and int(m[2]) < 60 else None


def _dia_ia(valor, base: datetime) -> date | None:
    try:
        d = date.fromisoformat(str(valor or ""))
    except ValueError:
        return None
    return d if d >= base.date() else None


# ------------------------------------------------------------ ferramentas
def _salvar(s: dict, titulo: str, quando: datetime) -> dict:
    guarda(s).criar(s["_aparelho"], titulo, quando)     # se falhar, levanta erro: nada é confirmado
    alvo = f"{titulo}, {falar_quando(quando)}"
    return {"fala": f"Guardei: {alvo}. {SEM_AVISO}", "feito": ("guardou lembrete", alvo)}


def _perguntar_hora(titulo: str, dia: date | None, fala: str) -> dict:
    return {"fala": fala, "aguardar": ("lembrete_hora", {"titulo": titulo, "dia": dia.isoformat() if dia else None})}


def _confirmar_criar(titulo: str, quando: datetime) -> dict:
    return {"fala": f"Guardo o lembrete {titulo}, {falar_quando(quando)}?",
            "confirmar": ("lembrete_criar", {"titulo": titulo, "quando": quando.isoformat()})}


def criar(s: dict, args: dict, original: str) -> dict:
    titulo = str(args.get("titulo") or args.get("fato") or "").strip(" .")[:200]
    if not titulo:
        return {"fala": "Lembrar de quê? Me diz o que é e o horário."}
    base = agora()
    dia, hora, exato, dia_semana = horario(original, base)
    if exato:
        return _salvar(s, titulo, exato)
    dia_ia = _dia_ia(args.get("data"), base)
    if hora:
        quando = combinar(dia, hora, base, dia_semana)
        if not quando:
            return _perguntar_hora(titulo, None, f"Esse horário já passou. Pra quando guardo {titulo}?")
        # "semana que vem às 9": as regras não entendem o dia, então confere o da IA
        if dia is None and dia_ia and dia_ia > base.date() + timedelta(days=1):
            return _confirmar_criar(titulo, datetime.combine(dia_ia, hora, tzinfo=SP))
        return _salvar(s, titulo, quando)
    hora_ia = _hora_ia(args.get("hora"))
    if hora_ia and DICA_DE_HORA.search(agenda_texto.normalizar(original)):
        quando = combinar(dia or dia_ia, hora_ia, base)
        if quando:
            return _confirmar_criar(titulo, quando)
    return _perguntar_hora(titulo, dia or dia_ia, f"Que horas te lembro de {titulo}?")


def completar(s: dict, dados: dict, texto: str) -> dict | None:
    """A resposta ao "que horas?". None: era outro assunto."""
    n = agenda_texto.normalizar(texto).strip(" .!?,")
    if (len(n.split()) > 8 or lembrete_texto.eh_lembrete(texto) or agenda_texto.JEITO_DE_PERGUNTA.search(n)
            or agenda_texto.interpretar(texto)):
        return None
    if re.fullmatch(r"\d{1,2}(?::\d{2})?", n):
        n = f"as {n}"
    base = agora()
    dia, hora, exato, dia_semana = horario(n, base)
    if exato:
        return _salvar(s, dados["titulo"], exato)
    if not hora:
        return None
    if dia is None and dados.get("dia"):
        dia = date.fromisoformat(dados["dia"])
    quando = combinar(dia, hora, base, dia_semana)
    if not quando:
        return _perguntar_hora(dados["titulo"], None, f"Esse horário já passou. Pra quando guardo {dados['titulo']}?")
    return _salvar(s, dados["titulo"], quando)


def listar(s: dict, args: dict, original: str) -> dict:
    limite = agora() - timedelta(days=1)
    itens = [l for l in guarda(s).pendentes() if l["quando"] >= limite]
    if not itens:
        return {"fala": "Você não tem nenhum lembrete guardado."}
    linhas = [f"{l['titulo']}, {falar_quando(l['quando'])}" + (" (já passou)" if l["quando"] <= agora() else "")
              for l in itens[:10]]
    if s.get("_formatado"):
        return {"fala": "Seus lembretes:\n" + "\n".join(f"- {x}" for x in linhas)}
    return {"fala": "Seus lembretes: " + "; ".join(linhas) + "."}


GENERICAS = {"lembrete", "lembretes", "cancela", "cancelar", "adia", "adiar", "apaga", "para", "pra", "hoje",
             "amanha", "das", "dos"}


def _achar(s: dict, args: dict, hora: time | None) -> tuple[dict | None, str]:
    """Qual lembrete ele quis dizer? Na dúvida, pergunta."""
    itens = guarda(s).pendentes()
    if not itens:
        return None, "Você não tem nenhum lembrete guardado."
    alvo = agenda_texto._palavras(str(args.get("titulo") or "")) - GENERICAS
    notas = []
    for l in itens:
        q = l["quando"].astimezone(SP)
        nota = 2 * len(alvo & agenda_texto._palavras(l["titulo"]))
        if hora and (q.hour, q.minute) == (hora.hour, hora.minute):
            nota += 1
        notas.append((nota, l))
    maior = max(nota for nota, _ in notas)
    melhores = [l for nota, l in notas if nota == maior]
    if len(melhores) == 1 and (maior > 0 or (not alvo and not hora)):
        return melhores[0], ""
    opcoes = "; ".join(f"{l['titulo']}, {falar_quando(l['quando'])}" for l in (melhores if maior else itens)[:5])
    return None, f"Qual lembrete? Tenho: {opcoes}."


def cancelar(s: dict, args: dict, original: str) -> dict:
    hora = _hora_ia(args.get("hora_atual")) or horario(original, agora())[1]
    achado, fala = _achar(s, args, hora)
    if not achado:
        return {"fala": fala}
    alvo = f"{achado['titulo']}, {falar_quando(achado['quando'])}"
    return {"fala": f"Cancelo o lembrete {alvo}?", "confirmar": ("lembrete_cancelar", {"id": achado["id"], "alvo": alvo})}


def _novo_horario(original: str, antigo: datetime, base: datetime) -> tuple[datetime | None, bool]:
    """(novo momento pelas regras, se o que ele pediu já passou)."""
    n = agenda_texto.normalizar(original)
    # "adia o das 9 PARA as 10": vale o que vem depois do último "para" que tenha dia ou hora
    for m in reversed(list(re.finditer(r"\b(?:para|pra|pro)\b", n))):
        dia, hora, exato, dia_semana = horario(n[m.start():], base)
        if exato:
            return exato, False
        if dia or hora:
            quando = combinar(dia or (antigo.date() if antigo.date() >= base.date() else None),
                              hora or antigo.time(), base, dia_semana)
            if not quando and not dia:
                quando = combinar(None, hora or antigo.time(), base)
            return quando, quando is None
    for m in reversed(list(DURACAO.finditer(n))):
        prefixo, numero, unidade, resto = m.groups()
        if re.search(r"\b(?:das|as|de|da)\s*$", n[:m.start()]) or (not prefixo and unidade in ("h", "hs")):
            continue
        partida = base if prefixo and prefixo.startswith(("daqui", "em")) else max(antigo, base)
        if unidade.startswith("d"):
            partida = antigo if antigo > base else datetime.combine(base.date(), antigo.time(), tzinfo=SP)
        return (partida + _tempo(numero, unidade, resto)).replace(second=0, microsecond=0), False
    return None, False


def adiar(s: dict, args: dict, original: str) -> dict:
    base = agora()
    achado, fala = _achar(s, args, _hora_ia(args.get("hora_atual")))
    if not achado:
        return {"fala": fala}
    titulo, antigo = achado["titulo"], achado["quando"].astimezone(SP)
    novo, passou = _novo_horario(original, antigo, base)
    if passou:
        return {"fala": f"Esse horário já passou. Pra quando eu adio {titulo}?"}
    if novo:
        return _adiar_de_verdade(s, achado["id"], titulo, novo)
    hora_ia, dia_ia = _hora_ia(args.get("hora")), _dia_ia(args.get("data"), base)
    if hora_ia or dia_ia:
        novo = combinar(dia_ia, hora_ia or antigo.time(), base)
        if novo:
            return {"fala": f"Adio {titulo} para {falar_quando(novo)}?",
                    "confirmar": ("lembrete_adiar", {"id": achado["id"], "titulo": titulo, "quando": novo.isoformat()})}
    return {"fala": f"Pra quando eu adio {titulo}?"}


def _adiar_de_verdade(s: dict, id_lembrete: int, titulo: str, quando: datetime) -> dict:
    if not guarda(s).adiar(id_lembrete, quando):
        return {"fala": "Esse lembrete não está mais pendente."}
    alvo = f"{titulo}, {falar_quando(quando)}"
    return {"fala": f"Adiei: {alvo}. {SEM_AVISO}", "feito": ("adiou lembrete", alvo)}


def executar_confirmada(s: dict, acao: str, d: dict) -> dict:
    if acao == "lembrete_cancelar":
        if not guarda(s).cancelar(int(d["id"])):
            return {"fala": "Esse lembrete não está mais pendente."}
        return {"fala": f"Pronto, cancelei o lembrete {d['alvo']}.", "feito": ("cancelou lembrete", d["alvo"])}
    quando = datetime.fromisoformat(d["quando"])
    if quando <= agora():
        return {"fala": f"Esse horário já passou. Me diz outro para {d['titulo']}."}
    if acao == "lembrete_adiar":
        return _adiar_de_verdade(s, int(d["id"]), d["titulo"], quando)
    return _salvar(s, d["titulo"], quando)


# ------------------------------------------- o que o coordenador enxerga
def _f(nome: str, descricao: str, /, **campos: str) -> dict:
    f: dict = {"name": nome, "description": descricao}
    if campos:
        f["parameters"] = {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in campos.items()}}
    return f


FERRAMENTAS = {
    "lembrete_criar": (criar, _f(
        "lembrete_criar", "Guarda um lembrete ('me lembra', 'lembrete', 'me avisa às', 'não me deixa esquecer'). Nunca é agenda "
        "nem tarefa. Chame mesmo sem horário.", titulo="o que lembrar, com as palavras dele, sem dia e hora",
        data="AAAA-MM-DD, se disse", hora="HH:MM, só se ele disse")),
    "lembrete_listar": (listar, _f("lembrete_listar", "Lista os lembretes guardados.")),
    "lembrete_adiar": (adiar, _f(
        "lembrete_adiar", "Muda o horário de um lembrete (adiar, empurrar, mudar para).", titulo="título do lembrete",
        hora_atual="HH:MM em que ele está hoje, se souber", data="nova data AAAA-MM-DD", hora="novo horário HH:MM")),
    "lembrete_cancelar": (cancelar, _f("lembrete_cancelar", "Cancela ou apaga um lembrete.", titulo="título do lembrete",
                                       hora_atual="HH:MM do lembrete, se souber")),
}
DECLARACOES = [declaracao for _, declaracao in FERRAMENTAS.values()]

# Pedido de lembrete nunca vira evento, tarefa ou fato, mesmo que a IA escolha errado
TROCA = {"agenda_criar": "lembrete_criar", "tarefa_criar": "lembrete_criar", "lembrar": "lembrete_criar",
         "agenda_apagar": "lembrete_cancelar", "agenda_consultar": "lembrete_listar", "agenda_ver": "lembrete_listar"}


def corrigir_ferramenta(nome: str, texto: str) -> str:
    if not lembrete_texto.eh_lembrete(texto):
        return nome
    if nome == "tarefa_criar" and "tarefa" in agenda_texto.normalizar(texto):
        return nome
    return TROCA.get(nome, nome)


# A IA dizendo que fez sem ter chamado ferramenta nenhuma
PROMETE = re.compile(r"\b(?:guardei|anotei|criei|marquei|agendei|cancelei|apaguei|adiei|salvei|vou (?:te )?(?:lembrar|avisar)|"
                     r"te (?:lembro|aviso))\b")
NAO_MEXI = "Ainda não mexi em nenhum lembrete. Me diz de novo o que lembrar e o horário."


def promessa_falsa(pedido: str, resposta: str) -> bool:
    return lembrete_texto.eh_lembrete(pedido) and bool(PROMETE.search(agenda_texto.normalizar(resposta)))
