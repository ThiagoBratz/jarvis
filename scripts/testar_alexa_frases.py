"""Alexa: muitas formas de pedir compromisso (agenda) e tarefa (Notion).

Confere o modelo de interação e o que o código entende de cada frase. Nada é
gravado de verdade e a Amazon não é chamada.

    python scripts/testar_alexa_frases.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "alexa_nuvem" / "lambda")]

import lambda_function as lf  # noqa: E402
from hub import agenda_texto, tarefa_texto  # noqa: E402

falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


modelo = json.loads((RAIZ / "alexa" / "modelo-interacao.json").read_text(encoding="utf-8"))
intencoes = {i["name"]: i for i in modelo["interactionModel"]["languageModel"]["intents"]}
frases = [(n, s) for n, i in intencoes.items() for s in i.get("samples", [])]

print("Modelo")
repetidas = [s for s, v in Counter(s.lower() for _, s in frases).items() if v > 1]
confere("nenhuma frase em duas intenções", not repetidas, repetidas)
ruins = [s for _, s in frases if re.search(r"[^\w\s{}.'-]", s) or s.count("{") > 1 or s.strip() == "{pergunta}"]
confere("frases no formato que a Amazon aceita", not ruins, ruins)
falta = [(n, c) for n, s in frases for c in re.findall(r"{(\w+)}", s) if c not in {x["name"] for x in intencoes[n].get("slots", [])}]
confere("todo {campo} existe na intenção", not falta, falta)


def intencao_de(fala: str) -> tuple[str, str]:
    """Imita a Alexa: a frase do modelo com mais palavras fixas ganha."""
    melhor = ("", "", -1)
    for nome, s in frases:
        if "{pergunta}" not in s:
            continue
        m = re.fullmatch(re.escape(s).replace(r"\{pergunta\}", "(.+)"), fala, flags=re.I)
        if m and len(s) > melhor[2]:
            melhor = (nome, m.group(1), len(s))
    return melhor[:2]


AGORA = datetime(2026, 12, 29, 10)      # terça-feira
AGENDA = {
    "agenda dentista amanhã às quinze horas": ("Dentista", "2026-12-30", "15:00"),
    "marca dentista amanhã às 15:00": ("Dentista", "2026-12-30", "15:00"),
    "marca reunião com o Pedro sexta às dez": ("Reunião com o Pedro", "2027-01-01", "10:00"),
    "coloca na agenda jantar hoje às vinte e uma horas": ("Jantar", "2026-12-29", "21:00"),
    "coloca prova dia dez às oito e meia na minha agenda": ("Prova", "2027-01-10", "08:30"),
    "adiciona academia amanhã às dezoito e trinta na agenda": ("Academia", "2026-12-30", "18:30"),
    "cria um compromisso consulta dia vinte e cinco às quatorze horas": ("Consulta", "2027-01-25", "14:00"),
    "quero marcar corrida amanhã às sete da manhã": ("Corrida", "2026-12-30", "07:00"),
    "bota no calendário aniversário da mãe sábado": ("Aniversário da mãe", "2027-01-02", ""),
    "anota na agenda aula amanhã das quatorze às dezesseis": ("Aula", "2026-12-30", "14:00"),
}
print("\nCompromissos vão para a agenda, com dia e hora")
for fala, (titulo, dia, hora) in AGENDA.items():
    nome, resto = intencao_de(fala)
    p = agenda_texto.interpretar(f"{lf._palavra_do_pedido(nome, resto)} {resto}", AGORA) if nome else None
    d = p.para_dict() if p else {}
    confere(fala, nome == "MarcarIntent" and (d.get("titulo"), d.get("data"), d.get("inicio")) == (titulo, dia, hora), (nome, resto, d))

TAREFAS = {
    "adiciona no notion comprar café": "Comprar café",
    "coloca comprar café no meu notion": "Comprar café",
    "anota limpar o notebook na lista de tarefas": "Limpar o notebook",
    "cria uma tarefa no notion atualizar o README": "Atualizar o README",
    "inclui nas minhas tarefas pagar boleto amanhã": "Pagar boleto amanhã",
    "adiciona estudar SQL como tarefa": "Estudar SQL",
    "preciso adicionar uma tarefa renovar o RG": "Renovar o RG",
    "a tarefa é levar o lixo": "Levar o lixo",
    "coloca isso no notion": "",
}
print("\nTarefas vão para o Notion")
for fala, titulo in TAREFAS.items():
    nome, resto = intencao_de(fala)
    t = tarefa_texto.interpretar(f"{lf._palavra_do_pedido(nome, resto)} {resto}") if nome else None
    confere(fala, nome == "TarefaIntent" and t and t["titulo"] == titulo, (nome, resto, t))

print("\nSe a Alexa trocar a intenção, vale o destino falado")
confere("'na agenda' que chegou como tarefa", lf._palavra_do_pedido("TarefaIntent", "na agenda dentista amanhã") == "marca")
confere("'no notion' que chegou como compromisso", lf._palavra_do_pedido("MarcarIntent", "comprar café no notion") == "adiciona tarefa")
confere("'comprar uma agenda' continua tarefa", lf._palavra_do_pedido("TarefaIntent", "comprar uma agenda") == "adiciona tarefa")

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
