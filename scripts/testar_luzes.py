"""Luzes Tuya (issue #19). A Tuya é de mentira: não precisa de internet nem de chaves.

    python scripts/testar_luzes.py
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cerebro import luzes, nucleo, porta  # noqa: E402

ID, SEGREDO = "cliente-de-teste", "segredo-de-teste"
falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


# ----------------------------------------------------------- Tuya de mentira
def funcoes(sufixo: str, brilho: tuple, cheio: int) -> list[dict]:
    faixa = lambda lo, hi: {"min": lo, "max": hi}  # noqa: E731
    valores = {"switch_led": {}, "work_mode": {"range": ["white", "colour"]},
               f"bright_value{sufixo}": faixa(*brilho), f"temp_value{sufixo}": faixa(0, cheio),
               f"colour_data{sufixo}": {"h": faixa(0, 360), "s": faixa(0, cheio), "v": faixa(0, cheio)}}
    return [{"code": c, "values": json.dumps(v)} for c, v in valores.items()]


APARELHOS = [{"id": "a", "name": "Quarto 1", "category": "dj", "online": True},
             {"id": "b", "name": "Quarto 2", "category": "dj", "online": True},
             {"id": "c", "name": "Quarto 3", "category": "dj", "online": False},
             {"id": "t", "name": "Tomada", "category": "cz", "online": True}]
FUNCOES = {"a": funcoes("_v2", (10, 1000), 1000), "b": funcoes("", (25, 255), 255)}
STATUS = {"a": {"switch_led": True, "work_mode": "white", "bright_value_v2": 1000},
          "b": {"switch_led": False, "work_mode": "colour", "bright_value": 25,
                "colour_data": json.dumps({"h": 0, "s": 255, "v": 255})}}
chamadas, comandos, tokens, recusar = [], [], [], {}


class Resposta:
    def __init__(self, dados):
        self.dados = dados

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.dados).encode()


def tuya(pedido, timeout=0):
    url = urlsplit(pedido.full_url)
    caminho = url.path + (f"?{url.query}" if url.query else "")
    metodo, corpo = pedido.get_method(), pedido.data or b""
    token = pedido.get_header("Access_token") or ""
    chamadas.append((metodo, url.path, timeout, url.netloc))
    texto = f"{metodo}\n{hashlib.sha256(corpo).hexdigest()}\n\n{caminho}"
    esperado = hmac.new(SEGREDO.encode(), f"{ID}{token}{pedido.get_header('T')}{texto}".encode(),
                        hashlib.sha256).hexdigest().upper()
    if pedido.get_header("Client_id") != ID or pedido.get_header("Sign") != esperado:
        return Resposta({"success": False, "code": 1004})
    ok = lambda r: Resposta({"success": True, "result": r})  # noqa: E731
    if url.path == "/v1.0/token":
        tokens.append(f"token-{len(tokens) + 1}")
        return ok({"access_token": tokens[-1], "expire_time": 7200})
    if not tokens or token != tokens[-1]:
        return Resposta({"success": False, "code": 1010})
    if url.path.endswith("/associated-users/devices"):
        return ok({"devices": APARELHOS, "has_more": False})
    i, o_que = url.path.split("/")[-2:]
    if o_que == "functions":
        return ok({"category": "dj", "functions": FUNCOES[i]})
    if o_que == "status":
        return ok([{"code": c, "value": v} for c, v in STATUS[i].items()])
    if i in recusar:
        return Resposta(recusar[i])
    comandos.append((i, {c["code"]: c["value"] for c in json.loads(corpo)["commands"]}))
    return ok(True)


urllib.request.urlopen = tuya
for nome in ("TUYA_CLIENT_ID", "TUYA_CLIENT_SECRET", "TUYA_URL"):
    os.environ.pop(nome, None)


def mudar(ids, **mudanca):
    comandos.clear()
    return luzes.mudar({"ids": ids, **mudanca}), dict(comandos)


print("Sem configuração")
confere("avisa que falta conectar", luzes.ver() == {"configurado": False, "lampadas": []})
confere("não chama a Tuya", not chamadas, chamadas)
os.environ.update(TUYA_CLIENT_ID=ID, TUYA_CLIENT_SECRET=SEGREDO)

print("\nAssinatura e lista")
r = luzes.ver()
nomes = [x["nome"] for x in r["lampadas"]]
confere("assinatura aceita, só lâmpadas", nomes == ["Quarto 1", "Quarto 2", "Quarto 3"], r)
confere("data center padrão", chamadas[0][3] == "openapi.tuyaus.com", chamadas[0])
confere("todas as chamadas com prazo", all(0 < c[2] <= 5 for c in chamadas), chamadas)
a, b, c = r["lampadas"]
confere("estado da lâmpada nova", a["ligada"] and a["brilho"] == 100 and a["tem_cor"] and a["tem_branco"], a)
confere("estado da lâmpada antiga em cor", not b["ligada"] and b["brilho"] == 100 and b["cor"] == "#ff0000", b)
confere("offline aparece como offline", not c["online"] and "ligada" not in c, c)
confere("um token só", len(tokens) == 1, tokens)

print("\nComandos")
r, feito = mudar(["a", "b", "c"], ligar=False)
confere("as outras funcionam", feito == {"a": {"switch_led": False}, "b": {"switch_led": False}} and r["feitas"] == ["a", "b"], (r, feito))
confere("a offline aparece como falha", not r["ok"] and [f["nome"] for f in r["falhas"]] == ["Quarto 3"], r)
_, feito = mudar(["a"], brilho=1)
confere("1% na faixa nova", feito["a"] == {"switch_led": True, "bright_value_v2": 10}, feito)
_, feito = mudar(["b"], brilho=100)
confere("brilho no modo colorido muda o V da cor", feito["b"] == {"switch_led": True, "colour_data": {"h": 0, "s": 255, "v": 255}}, feito)
_, feito = mudar(["a", "b"], cor="#0000ff")
confere("cor na faixa nova", feito["a"]["colour_data_v2"] == {"h": 240, "s": 1000, "v": 1000} and feito["a"]["work_mode"] == "colour", feito)
confere("cor na faixa antiga", feito["b"]["colour_data"] == {"h": 240, "s": 255, "v": 255}, feito)
_, feito = mudar(["a", "b"], temp=100)
confere("branco frio nas duas faixas", feito["a"]["temp_value_v2"] == 1000 and feito["b"]["temp_value"] == 255
        and feito["b"]["work_mode"] == "white", feito)
recusar["a"] = {"success": False, "code": 2008}
r, _ = mudar(["a", "b"], ligar=True)
confere("recusa da Tuya vira falha", r["feitas"] == ["b"] and "2008" in r["falhas"][0]["motivo"], r)
recusar["a"] = {"success": True, "result": False}
r, _ = mudar(["a"], ligar=True)
confere("sem confirmação não diz que mudou", not r["ok"] and not r["feitas"], r)
recusar.clear()

print("\nToken vencido")
tokens.append("token-trocado-pela-tuya")
r, _ = mudar(["a"], ligar=True)
confere("erro 1010: pede outro e repete", r["ok"] and len(tokens) == 3, (r, tokens))
luzes._guardado = (luzes._guardado[0], luzes._guardado[1], 0)
luzes.ver()
confere("prazo no fim: pede outro antes", len(tokens) == 4, tokens)

print("\nValores inválidos")
invalidos = [{"ids": ["a"], "brilho": 0}, {"ids": ["a"], "brilho": 101}, {"ids": ["a"], "brilho": True},
             {"ids": ["a"], "brilho": "50"}, {"ids": ["a"], "cor": "azul"}, {"ids": ["a"], "temp": -1},
             {"ids": ["a"], "ligar": 1}, {"ids": [], "ligar": True}, {"ids": "a", "ligar": True},
             {"ids": ["a"]}, {"ids": ["a"], "ligar": True, "brilho": 5},
             {"ids": ["t"], "ligar": True}, {"ids": ["a", "outra"], "ligar": True}]
comandos.clear()
for pedido in invalidos:
    try:
        luzes.mudar(pedido)
        confere("recusa", False, pedido)
    except luzes.PedidoInvalido:
        confere(f"recusa {pedido}", True)
confere("nenhum comando enviado", not comandos, comandos)

print("\nPorta")


class Memoria:
    def reconhecer(self, chave):
        tipo = {"chave-iphone": "iphone", "chave-siri": "siri"}.get(chave)
        return {"id": 1, "nome": tipo, "tipo": tipo} if tipo else None


nucleo.memoria = lambda s: Memoria()
antes = len(chamadas)
for acao in ("luzes_ver", "luzes_mudar"):
    pedido = {"acao": acao, "ids": ["a"], "ligar": True}
    confere(f"{acao}: aparelho não conectado", porta.atender({}, pedido, "")[0] == 401
            and porta.atender({}, pedido, "chave-errada")[0] == 401)
    confere(f"{acao}: Siri não pode", porta.atender({}, pedido, "chave-siri")[0] == 403)
confere("nada chegou à Tuya", len(chamadas) == antes)
confere("iPhone vê", porta.atender({}, {"acao": "luzes_ver"}, "chave-iphone")[0] == 200)
confere("iPhone muda", porta.atender({}, {"acao": "luzes_mudar", "ids": ["a"], "ligar": True}, "chave-iphone")[1]["ok"])
confere("valor inválido vira 400", porta.atender({}, {"acao": "luzes_mudar", "ids": ["a"], "brilho": 500}, "chave-iphone")[0] == 400)
os.environ["TUYA_CLIENT_SECRET"] = "errado"
codigo, corpo, _ = porta.atender({}, {"acao": "luzes_ver"}, "chave-iphone")
confere("chave errada vira 502 sem mostrar a chave", codigo == 502 and "errado" not in corpo["erro"], (codigo, corpo))

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
