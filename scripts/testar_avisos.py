"""Notificação dos lembretes (issue #13). Banco, QStash e Apple são de mentira.

    python scripts/testar_avisos.py

Para conferir também o SQL, defina TESTE_POSTGRES com o endereço de um banco
PostgreSQL DESCARTÁVEL (nunca o do JARVIS).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import types
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cerebro import avisos, lembretes  # noqa: E402

URL = "https://jarvis.exemplo/api/disparo"
os.environ.update(JARVIS_URL="https://jarvis.exemplo", QSTASH_URL="https://qstash.exemplo", QSTASH_TOKEN="token-de-teste",
                  QSTASH_CURRENT_SIGNING_KEY="atual-de-teste", QSTASH_NEXT_SIGNING_KEY="proxima-de-teste",
                  VAPID_PUBLIC_KEY="publica", VAPID_PRIVATE_KEY="privada", VAPID_SUBJECT="mailto:teste@exemplo.com",
                  CRON_SECRET="segredo-de-teste")
falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


# ---------------------------------------------------------- Apple de mentira
class Resposta:
    def __init__(self, codigo):
        self.status_code = codigo

    def __bool__(self):      # igual ao requests: erro vale False
        return self.status_code < 400


class WebPushException(Exception):
    def __init__(self, codigo):
        super().__init__("falhou")
        self.response = Resposta(codigo)


enviados, erros = [], {}


def webpush(subscription_info, data, **_):
    endereco = subscription_info["endpoint"]
    if endereco in erros:
        raise WebPushException(erros[endereco])
    enviados.append((endereco, json.loads(data)))


sys.modules["pywebpush"] = types.SimpleNamespace(webpush=webpush, WebPushException=WebPushException)


# ----------------------------------------------------------- banco de mentira
class MemoriaFalsa:
    def __init__(self):
        self.itens, self.aparelhos, self.chat = [], {}, []

    def criar_lembrete(self, aparelho, titulo, quando):
        self.itens.append({"id": len(self.itens) + 1, "titulo": titulo, "quando": quando,
                           "situacao": "pendente", "programado": None})
        return len(self.itens)

    def lembretes_pendentes(self):
        return [dict(x) for x in self.itens if x["situacao"] == "pendente"]

    def adiar_lembrete(self, i, quando):
        self.itens[i - 1]["quando"] = quando
        return True

    def cancelar_lembrete(self, i):
        self.itens[i - 1]["situacao"] = "cancelado"
        return True

    def lembretes_a_programar(self, ate):
        return [dict(x) for x in self.lembretes_pendentes()
                if avisos.agora() < x["quando"] <= ate and x["programado"] != x["quando"]]

    def marcar_programado(self, i, quando):
        self.itens[i - 1]["programado"] = quando

    def disparar_lembrete(self, i, quando):
        x = self.itens[i - 1]
        if x["situacao"] != "pendente" or x["quando"] != quando or quando > avisos.agora() + timedelta(minutes=2):
            return None
        x["situacao"] = "enviado"
        if not x.get("no_chat"):
            self.chat.append(f"Lembrete: {x['titulo']}")
        x["no_chat"] = True
        return {"id": i, "titulo": x["titulo"]}

    def reabrir_lembrete(self, i, quando):
        self.itens[i - 1]["situacao"] = "pendente"
        return True

    def inscrever(self, aparelho_id, endpoint, p256dh, auth):
        self.aparelhos[endpoint] = {"endpoint": endpoint, "p256dh": p256dh, "auth": auth}

    def inscricoes(self):
        return list(self.aparelhos.values())

    def remover_inscricao(self, endpoint):
        self.aparelhos.pop(endpoint, None)


def b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def assinar(corpo: bytes, chave="atual-de-teste", url=URL, validade=300) -> str:
    agora = int(time.time())
    cabecalho = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    conteudo = b64(json.dumps({"iss": "Upstash", "sub": url, "nbf": agora - 5, "exp": agora + validade,
                               "body": b64(hashlib.sha256(corpo).digest())}).encode())
    selo = b64(hmac.new(chave.encode(), f"{cabecalho}.{conteudo}".encode(), hashlib.sha256).digest())
    return f"{cabecalho}.{conteudo}.{selo}"


print("Pedido ao QStash")
pedidos = []


class Ok:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b"{}"


urllib.request.urlopen = lambda pedido, timeout=0: pedidos.append(pedido) or Ok()
AGORA = datetime(2026, 12, 29, 10, 0, tzinfo=lembretes.FUSO)
quando = AGORA + timedelta(hours=1)
confere("publica", avisos.publicar(7, quando))
p = pedidos[0]
confere("endereço do QStash", p.full_url == f"https://qstash.exemplo/v2/publish/{URL}", p.full_url)
confere("hora exata", p.get_header("Upstash-not-before") == str(int(quando.timestamp())), p.header_items())

publicados = []
avisos.publicar = lambda i, q: publicados.append((i, q)) or True
avisos.agora = lambda: AGORA
lembretes.agora = lambda: AGORA
mem = MemoriaFalsa()
s = {"_memoria": mem, "_aparelho": "iphone"}
iphone = {"endpoint": "https://web.push.apple.com/abc", "keys": {"p256dh": "p", "auth": "a"}}

print("\nFrase de aviso")
r = lembretes._salvar(s, "sem aparelho", AGORA + timedelta(hours=1))["fala"]
confere("sem celular inscrito: continua avisando que não notifica", lembretes.SEM_AVISO in r, r)
confere("recusa endereço desconhecido", not avisos.inscrever(mem, 1, {**iphone, "endpoint": "https://exemplo.com/x"}))
for disfarce in ("https://exemplo.com\\@web.push.apple.com/x", "https://usuario@web.push.apple.com/x"):
    confere("recusa endereço disfarçado", not avisos.inscrever(mem, 1, {**iphone, "endpoint": disfarce}), disfarce)
confere("inscreve o iPhone", avisos.inscrever(mem, 1, iphone))
r = lembretes._salvar(s, "beber água", AGORA + timedelta(minutes=2))["fala"]
confere("com celular e disparo programado: sem a frase", lembretes.SEM_AVISO not in r and publicados[-1][0] == 2, r)
total = len(publicados)
lembretes._salvar(s, "beber água", AGORA + timedelta(minutes=2))
confere("pedido repetido não programa de novo", len(publicados) == total, publicados)
disponivel, os.environ["QSTASH_TOKEN"] = os.environ["QSTASH_TOKEN"], ""
r = lembretes._salvar(s, "sem chave", AGORA + timedelta(hours=1))["fala"]
confere("sem as chaves: não promete", lembretes.SEM_AVISO in r, r)
os.environ["QSTASH_TOKEN"] = disponivel


def disparo(i: int, q: datetime, **k):
    corpo = json.dumps({"id": i, "quando": q.isoformat()}).encode()
    return avisos.disparar(mem, corpo, assinar(corpo, **k))


print("\nDisparo")
hora = AGORA + timedelta(minutes=2)
avisos.agora = lambda: hora
corpo = json.dumps({"id": 2, "quando": hora.isoformat()}).encode()
confere("assinatura errada", avisos.disparar(mem, corpo, assinar(corpo, chave="outra"))[0] == 401)
confere("sem assinatura", avisos.disparar(mem, corpo, "")[0] == 401)
confere("assinatura vencida", avisos.disparar(mem, corpo, assinar(corpo, validade=-600))[0] == 401)
confere("corpo trocado", avisos.disparar(mem, corpo + b" ", assinar(corpo))[0] == 401)
confere("outro endereço", avisos.disparar(mem, corpo, assinar(corpo, url="https://outro/api/disparo"))[0] == 401)
confere("nada foi enviado até aqui", not enviados and not mem.chat, enviados)
r = disparo(2, hora)
confere("envia", r == (200, {"enviados": 1}) and enviados[-1][1]["titulo"] == "beber água", (r, enviados))
confere("mensagem no chat", mem.chat == ["Lembrete: beber água"], mem.chat)
r = disparo(2, hora, chave="proxima-de-teste")
confere("repetido não envia de novo", r == (200, {"ignorado": True}) and len(enviados) == 1 and len(mem.chat) == 1, r)

print("\nCancelado e adiado")
avisos.agora = lambda: AGORA
q = AGORA + timedelta(minutes=30)
i = mem.criar_lembrete("iphone", "cancelado", q)
mem.cancelar_lembrete(i)
avisos.agora = lambda: q
confere("cancelado é ignorado", disparo(i, q)[1] == {"ignorado": True} and len(enviados) == 1)
avisos.agora = lambda: AGORA
i = mem.criar_lembrete("iphone", "adiado", q)
novo = q + timedelta(minutes=10)
lembretes._mover(s, i, "adiado", novo)
confere("adiar programa o horário novo", publicados[-1] == (i, novo), publicados[-1])
avisos.agora = lambda: q
confere("horário velho é ignorado", disparo(i, q)[1] == {"ignorado": True} and len(enviados) == 1)
avisos.agora = lambda: novo
confere("horário novo envia", disparo(i, novo)[1] == {"enviados": 1})

print("\nInscrição vencida")
for codigo in (404, 410, 500):
    endereco = f"https://web.push.apple.com/{codigo}"
    avisos.inscrever(mem, 1, {**iphone, "endpoint": endereco})
    erros[endereco] = codigo
i = mem.criar_lembrete("iphone", "vencida", novo)
confere("envia para o que está bom", disparo(i, novo)[1] == {"enviados": 1})
restam = sorted(mem.aparelhos)
confere("apaga 404 e 410, mantém o resto", restam == ["https://web.push.apple.com/500", iphone["endpoint"]], restam)

print("\nApple recusou")
guardados, mem.aparelhos = mem.aparelhos, {iphone["endpoint"]: mem.aparelhos[iphone["endpoint"]]}
i, conversa = mem.criar_lembrete("iphone", "nova tentativa", novo), len(mem.chat)
for codigo in (429, 503):
    erros[iphone["endpoint"]] = codigo
    confere(f"{codigo}: pede nova tentativa e volta a pendente", disparo(i, novo)[0] == 503 and mem.itens[i - 1]["situacao"] == "pendente")
del erros[iphone["endpoint"]]
confere("na nova tentativa, envia", disparo(i, novo) == (200, {"enviados": 1}))
confere("a mensagem do chat não se repete", len(mem.chat) == conversa + 1, mem.chat)
mem.aparelhos = guardados

print("\nMais de 7 dias")
avisos.agora = lambda: AGORA
longe = AGORA + timedelta(days=10)
total = len(publicados)
r = lembretes._salvar(s, "viagem", longe)["fala"]
confere("não programa ainda, e diz quando vai programar", len(publicados) == total and "faltar uma semana" in r, r)
disponivel, os.environ["CRON_SECRET"] = os.environ["CRON_SECRET"], ""
r = lembretes._salvar(s, "viagem 2", longe)["fala"]
confere("sem a rotina diária: não promete", lembretes.SEM_AVISO in r, r)
os.environ["CRON_SECRET"] = disponivel
mem.cancelar_lembrete(len(mem.itens))
confere("rotina sem senha é recusada", avisos.diario(mem, "Bearer errado")[0] == 401)
avisos.agora = lambda: AGORA + timedelta(days=4)
avisos.diario(mem, "Bearer segredo-de-teste")
confere("a rotina diária programa quando chega perto", publicados[-1][1] == longe, publicados[-1])
confere("a rotina não repete", avisos.diario(mem, "Bearer segredo-de-teste")[1] == {"programados": 0})

if os.environ.get("TESTE_POSTGRES"):
    print("\nPostgreSQL de verdade")
    from cerebro.memoria import Memoria
    real = Memoria(os.environ["TESTE_POSTGRES"])
    chave = real.criar_aparelho("teste-avisos", "iphone")
    aparelho = real.reconhecer(chave)["id"]
    real.inscrever(aparelho, "https://web.push.apple.com/teste-pg", "p", "a")
    passado = datetime.now(lembretes.FUSO).replace(microsecond=0) - timedelta(minutes=1)
    i = real.criar_lembrete("iphone", "teste-avisos", passado)
    confere("horário diferente não dispara", real.disparar_lembrete(i, passado - timedelta(minutes=1)) is None)
    confere("dispara uma vez", real.disparar_lembrete(i, passado) is not None)
    confere("só uma vez", real.disparar_lembrete(i, passado) is None)
    confere("reabre e dispara de novo", real.reabrir_lembrete(i, passado) and real.disparar_lembrete(i, passado) is not None)
    n = real._sql("SELECT count(*) AS n FROM conversas WHERE texto = 'Lembrete: teste-avisos'")[0]["n"]
    confere("uma mensagem só no chat", n == 1, n)
    j = real.criar_lembrete("iphone", "teste-avisos", passado + timedelta(days=1))
    confere("lista o que falta programar", j in [x["id"] for x in real.lembretes_a_programar(passado + timedelta(days=6))])
    real.marcar_programado(j, passado + timedelta(days=1))
    confere("programado sai da lista", j not in [x["id"] for x in real.lembretes_a_programar(passado + timedelta(days=6))])
    real.remover_aparelho(aparelho)
    confere("remover o aparelho apaga a inscrição",
            "https://web.push.apple.com/teste-pg" not in [x["endpoint"] for x in real.inscricoes()])
    real._sql("DELETE FROM lembretes WHERE titulo = 'teste-avisos'")
    real._sql("DELETE FROM conversas WHERE texto = 'Lembrete: teste-avisos'")

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
