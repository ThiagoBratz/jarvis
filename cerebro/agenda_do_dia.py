"""O aviso da manhã: todo dia às 9h, a agenda do dia no chat e na notificação.

A rotina diária (/api/diario, de madrugada) pede ao QStash para chamar /api/disparo
às 9h. A agenda só é lida nessa hora, então o que foi marcado de noite aparece.
O texto é montado aqui, sem IA: compromisso e horário vêm direto do Google.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from cerebro import especialistas
from hub import frases, google_agenda

FUSO = timezone(timedelta(hours=-3))      # São Paulo
HORA = time(9, 0)
MAXIMO = 15


def horario(dia: date) -> datetime:
    return datetime.combine(dia, HORA, FUSO)


def eventos_de(s: dict, dia: date) -> list[dict]:
    """Se a agenda não puder ser lida, dá erro: nunca vira "dia livre"."""
    especialistas.preparar(s)
    if google_agenda.configurado():
        # O que começou ontem à noite e virou o dia não é compromisso de hoje
        return [e for e in google_agenda.ler_periodo(dia, dia) if e["dia_todo"] or e["data"] == dia.isoformat()]
    dados = especialistas._ler_agenda(s)
    if not dados.get("configurado"):
        raise RuntimeError("agenda não configurada")
    return [e for d in dados.get("dias", []) if d["data"] == dia.isoformat() for e in d["eventos"]]


def montar(eventos: list[dict], dia: date) -> tuple[str, str]:
    """(mensagem do chat, texto da notificação)."""
    semana = frases.SEMANA[dia.weekday()] + ("-feira" if dia.weekday() < 5 else "")
    topo = f"Bom dia, Thiago! ☀️\n\n**Agenda de hoje: {semana}, {dia:%d/%m}**\n\n"
    if not eventos:
        return (topo + "Seu dia está livre, sem compromissos no Google Agenda.\n\nQuer adicionar algum compromisso para hoje?",
                "Seu dia está livre, sem compromissos na agenda.")
    eventos = sorted(eventos, key=lambda e: (not e["dia_todo"], e.get("inicio") or ""))
    linhas, curtos = [], []
    for e in eventos[:MAXIMO]:
        titulo = " ".join(str(e["titulo"]).split())[:120]
        if e["dia_todo"]:
            linhas.append(f"- **Dia todo:** {titulo}")
            curtos.append(f"{titulo} (dia todo)")
        else:
            linhas.append(f"- **{frases.hora_falada(e['inicio'])}:** {titulo}")
            curtos.append(f"{frases.hora_falada(e['inicio'])} {titulo}")
    sobra = len(eventos) - MAXIMO
    if sobra > 0:
        linhas.append(f"- e mais {sobra}")
    n = len(eventos)
    quantos = "Você tem 1 compromisso" if n == 1 else f"Você tem {n} compromissos"
    resto = f" e mais {n - 5}" if n > 5 else ""
    return topo + f"{quantos}:\n" + "\n".join(linhas), f"{quantos}: {', '.join(curtos[:5])}{resto}."


def sem_leitura(dia: date) -> tuple[str, str]:
    texto = "Não consegui ler sua agenda agora."
    return f"Bom dia, Thiago! ☀️\n\n{texto} Me pergunta daqui a pouco o que você tem hoje.", texto
