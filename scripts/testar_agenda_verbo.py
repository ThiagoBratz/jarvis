"""Testes da issue #8: "agenda jantar amanhã às 20:00" cria o evento.

Roda com o Python do venv do OpenJarvis, de dentro da pasta do repo.
Não usa internet e não toca na sua agenda: o Google é de mentira.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hub import app as hub, comandos, comandos_pc, google_agenda  # noqa: E402
from hub.agenda_texto import interpretar  # noqa: E402

ok = falhas = 0


def checar(nome: str, condicao: bool, detalhe: str = "") -> None:
    global ok, falhas
    if condicao:
        ok += 1
        print(f"  OK    {nome}")
    else:
        falhas += 1
        print(f"  FALHA {nome} {detalhe}")


print("Entender o pedido")
agora = datetime(2026, 12, 28, 10, 0)   # segunda, 10h no horário de São Paulo
esperado = ("criar", "Jantar", "2026-12-29", "20:00", "21:00")   # sem duração: 1 hora
for texto in ["agenda jantar amanhã às 20:00", "agenda jantar amanhã ás 20:00", "agenda jantar amanhã 20h",
              "Jarvis, agenda jantar amanhã às 20h"]:
    p = interpretar(texto, agora)
    d = p.para_dict() if p else {}
    checar(f"cria: {texto!r}", bool(p) and (d["acao"], d["titulo"], d["data"], d["inicio"], d["fim"]) == esperado, str(d))

p = interpretar("agenda sexta jantar às 20h", agora)
d = p.para_dict() if p else {}
checar("cria com o dia antes do título: 'agenda sexta jantar às 20h'",
       (d.get("titulo"), d.get("data"), d.get("inicio")) == ("Jantar", "2027-01-01", "20:00"), str(d))

for texto in ["o que tem na agenda amanhã?", "minha agenda"]:
    checar(f"é consulta: {texto!r}", interpretar(texto, agora) is None and comandos_pc.classificar(texto) is None
           and comandos.classificar(texto) == "agenda")
for texto in ["agenda de amanhã", "agenda amanhã", "agenda da semana", "agenda de amanhã depois das 15h",
              "agenda cheia amanhã às 10h?", "agenda sexta tem algo às 15h", "agenda sexta, o que tenho às 15h"]:
    checar(f"não cria: {texto!r}", interpretar(texto, agora) is None)

print("\nPedido no PC até a resposta (Google de mentira)")


class Resposta:
    def __init__(self, codigo: int, dados: dict):
        self.status_code, self._dados = codigo, dados

    def json(self) -> dict:
        return self._dados


enviados: list[dict] = []


def aceita(metodo, caminho, **kw):
    enviados.append(kw["json"])
    return Resposta(200, {"id": "teste123"})


google_agenda.configurado = lambda: True
google_agenda.id_da_agenda = lambda: "teste"
google_agenda._pedir = aceita

frase = "agenda jantar amanhã às 20:00"
amanha = date.today() + timedelta(days=1)
dia = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"][amanha.weekday()]
r = asyncio.run(hub._comando_pc(frase, comandos_pc.classificar(frase)))
checar("manda um evento ao Google", len(enviados) == 1, str(enviados))
corpo = enviados[0] if enviados else {}
checar("20h às 21h de amanhã", corpo.get("start", {}).get("dateTime", "").startswith(f"{amanha}T20:00")
       and corpo.get("end", {}).get("dateTime", "").startswith(f"{amanha}T21:00"), str(corpo))
checar("resposta com título, dia da semana, data e horário",
       r.get("fala") == f"Pronto, marquei Jantar para {dia}, {amanha:%d/%m/%Y}, às 20h.", str(r.get("fala")))

google_agenda._pedir = lambda metodo, caminho, **kw: Resposta(403, {})
try:
    r = asyncio.run(hub._comando_pc(frase, comandos_pc.classificar(frase)))
    checar("Google recusou: não diz que marcou", False, str(r.get("fala")))
except hub.HTTPException:
    checar("Google recusou: não diz que marcou", True)

print(f"\nResultado: {ok} OK, {falhas} falha(s)")
sys.exit(1 if falhas else 0)
