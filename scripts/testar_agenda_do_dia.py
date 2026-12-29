"""O aviso das 9h com a agenda do dia. Banco, QStash, Google e Apple são de mentira.

    python scripts/testar_agenda_do_dia.py

Para conferir também o SQL, defina TESTE_POSTGRES com um banco DESCARTÁVEL (nunca o do JARVIS).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cerebro import agenda_do_dia as manha, avisos  # noqa: E402
from hub import google_agenda  # noqa: E402

URL = "https://jarvis.exemplo/api/disparo"
os.environ.update(JARVIS_URL="https://jarvis.exemplo", QSTASH_URL="https://qstash.exemplo", QSTASH_TOKEN="t",
                  QSTASH_CURRENT_SIGNING_KEY="atual", QSTASH_NEXT_SIGNING_KEY="proxima", VAPID_PUBLIC_KEY="p",
                  VAPID_PRIVATE_KEY="p", VAPID_SUBJECT="mailto:teste@exemplo.com", CRON_SECRET="segredo")
falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


class MemoriaFalsa:
    def __init__(self):
        self.dias, self.chat = {}, []

    def inscricoes(self):
        return [{"endpoint": "https://web.push.apple.com/a", "p256dh": "p", "auth": "a"}]

    def lembretes_a_programar(self, ate):
        return []

    def registrar_aviso_do_dia(self, dia, texto):
        if self.dias.get(dia) == "enviado":
            return False
        if dia not in self.dias:
            self.chat.append(texto)
        self.dias[dia] = "enviado"
        return True

    def reabrir_aviso_do_dia(self, dia):
        self.dias[dia] = "falhou"


def b64(d: bytes) -> str:
    return base64.urlsafe_b64encode(d).decode().rstrip("=")


def disparo(mem, dia, tentativa=0, chave="atual"):
    corpo = json.dumps({"tipo": "agenda", "dia": dia.isoformat() if isinstance(dia, date) else dia}).encode()
    t = int(time.time())
    base = b64(b'{"alg":"HS256"}') + "." + b64(json.dumps({"iss": "Upstash", "sub": URL, "nbf": t - 5, "exp": t + 300,
                                                          "body": b64(hashlib.sha256(corpo).digest())}).encode())
    selo = b64(hmac.new(chave.encode(), base.encode(), hashlib.sha256).digest())
    return avisos.disparar(mem, corpo, f"{base}.{selo}", {}, tentativa)


def ev(titulo, inicio="", data="2026-12-30"):
    return {"titulo": titulo, "inicio": inicio, "dia_todo": not inicio, "data": data}


DIA = date(2026, 12, 30)
print("Texto")
chat, curto = manha.montar([], DIA)
confere("dia livre", "Seu dia está livre" in chat and "quarta-feira, 30/12" in chat and "Quer adicionar" in chat, chat)
chat, curto = manha.montar([ev("Aula", "18:30"), ev("Dentista", "15:00"), ev("Aniversário")], DIA)
confere("lista em ordem", chat.index("Aniversário") < chat.index("**15h:** Dentista") < chat.index("**18h30:** Aula"), chat)
confere("notificação sem markdown", curto == "Você tem 3 compromissos: Aniversário (dia todo), 15h Dentista, 18h30 Aula.", curto)
confere("um só, no singular", "1 compromisso:" in manha.montar([ev("Prova", "08:00")], DIA)[1])
print(chat)

print("\nRotina da madrugada")
pedidos = []


class Ok:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b"{}"


urllib.request.urlopen = lambda p, timeout=0: pedidos.append(p) or Ok()
mem = MemoriaFalsa()
avisos.agora = lambda: datetime(2026, 12, 30, 6, 20, tzinfo=manha.FUSO)
r = avisos.diario(mem, "Bearer segredo")
confere("programa para as 9h em ponto", r[1]["agenda"] and pedidos[-1].get_header("Upstash-not-before")
        == str(int(datetime(2026, 12, 30, 9, tzinfo=manha.FUSO).timestamp())), r)
confere("com o dia certo", json.loads(pedidos[-1].data) == {"tipo": "agenda", "dia": "2026-12-30"}, pedidos[-1].data)
avisos.agora = lambda: datetime(2026, 12, 30, 9, 30, tzinfo=manha.FUSO)
confere("depois das 9h não programa", avisos.diario(mem, "Bearer segredo")[1]["agenda"] is False)
confere("sem a senha: recusado", avisos.diario(mem, "Bearer x")[0] == 401)

print("\nDisparo")
google_agenda.configurado = lambda: True
google_agenda.ler_periodo = lambda de, ate: [ev("Dentista", "15:00"), ev("Festa de ontem", "23:00", "2026-12-29")]
enviados, codigo = [], [0]
avisos._empurrar = lambda i, d: enviados.append(d) or codigo[0]
avisos.agora = lambda: datetime(2026, 12, 30, 9, 0, 5, tzinfo=manha.FUSO)
confere("assinatura errada", disparo(mem, DIA, chave="outra")[0] == 401 and not enviados)
r = disparo(mem, DIA)
confere("envia no celular e no chat", r == (200, {"enviados": 1}) and "15h Dentista" in enviados[0]["texto"] and len(mem.chat) == 1, (r, enviados))
confere("evento que começou ontem não entra", "ontem" not in mem.chat[0], mem.chat)
confere("repetido não envia de novo", disparo(mem, DIA)[1] == {"ignorado": True} and len(enviados) == 1)
confere("aviso de outro dia é ignorado", disparo(mem, DIA - timedelta(days=1))[1] == {"ignorado": True})
confere("dia inválido", disparo(mem, "xx")[0] == 400)
mem = MemoriaFalsa()
codigo[0] = 503
confere("Apple recusou: tenta de novo", disparo(mem, DIA)[0] == 503)
codigo[0] = 0
confere("na nova tentativa envia, sem repetir o chat", disparo(mem, DIA, 1) == (200, {"enviados": 1}) and len(mem.chat) == 1, mem.chat)


def fora(de, ate):
    raise RuntimeError("fora do ar")


mem, google_agenda.ler_periodo = MemoriaFalsa(), fora
confere("Google fora do ar: tenta de novo, não diz que está livre", disparo(mem, DIA)[0] == 503 and not mem.chat)
r = disparo(mem, DIA, 2)
confere("na última tentativa, avisa que não conseguiu ler", r[0] == 200 and "Não consegui ler" in mem.chat[0] and "livre" not in mem.chat[0], mem.chat)

if os.environ.get("TESTE_POSTGRES"):
    print("\nPostgreSQL de verdade")
    from cerebro.memoria import Memoria
    real, d = Memoria(os.environ["TESTE_POSTGRES"]), date(2000, 1, 1)
    conta = lambda: real._sql("SELECT count(*) AS n FROM conversas WHERE texto = 'teste-manha'")[0]["n"]  # noqa: E731
    confere("primeira vez", real.registrar_aviso_do_dia(d, "teste-manha") and conta() == 1)
    confere("só uma vez por dia", not real.registrar_aviso_do_dia(d, "teste-manha") and conta() == 1)
    real.reabrir_aviso_do_dia(d)
    confere("nova tentativa sem repetir o chat", real.registrar_aviso_do_dia(d, "teste-manha") and conta() == 1, conta())
    confere("e volta a valer uma vez", not real.registrar_aviso_do_dia(d, "teste-manha"))
    real._sql("DELETE FROM avisos_do_dia WHERE dia = %s", (d,))
    real._sql("DELETE FROM conversas WHERE texto = 'teste-manha'")

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
