"""Lâmpadas do quarto pela nuvem da Tuya (app Smart Life).

As chaves vêm só das variáveis de ambiente da Vercel: TUYA_CLIENT_ID,
TUYA_CLIENT_SECRET e, se preciso, TUYA_URL (padrão: Western America).
Nada de chave, token ou id de lâmpada vai para o log.

O jeito de assinar segue o código oficial da Tuya (tuya/tuya-connector-python):
HMAC-SHA256 de client_id + token + hora em ms + texto do pedido, em maiúsculas.
"""

from __future__ import annotations

import colorsys
import hashlib
import hmac
import json
import logging
import os
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

log = logging.getLogger("cerebro")

URL_PADRAO = "https://openapi.tuyaus.com"
PRAZO = 4                     # segundos por chamada
TOKEN_VENCIDO = "1010"
CATEGORIAS = {"dj", "xdd", "fwd", "dd", "dc"}      # o que a Tuya chama de lâmpada
MUDANCAS = ("ligar", "brilho", "cor", "temp")
BRILHO = ("bright_value_v2", "bright_value")
COR = ("colour_data_v2", "colour_data")
TEMPERATURA = ("temp_value_v2", "temp_value")
FAIXAS = {"bright_value": (25, 255), "bright_value_v2": (10, 1000), "temp_value": (0, 255), "temp_value_v2": (0, 1000)}

_guardado: tuple | None = None      # (conta, token, vence em)


class PedidoInvalido(Exception):
    pass


class ErroTuya(Exception):
    def __init__(self, codigo=None):
        self.codigo = re.sub(r"\D", "", str(codigo or ""))[:12]
        super().__init__(f"A Tuya recusou o pedido (código {self.codigo})." if self.codigo else "A Tuya não respondeu.")


def _env(nome: str) -> str:
    return os.environ.get(nome, "").strip()


def configurado() -> bool:
    return bool(_env("TUYA_CLIENT_ID") and _env("TUYA_CLIENT_SECRET"))


def _base() -> str:
    return (_env("TUYA_URL") or URL_PADRAO).rstrip("/")


# ------------------------------------------------------------- conversa com a Tuya
def _http(metodo: str, caminho: str, corpo: dict | None, token: str) -> dict:
    base = _base()
    if not base.startswith("https://"):
        raise ErroTuya()
    cliente, agora = _env("TUYA_CLIENT_ID"), str(int(time.time() * 1000))
    dados = json.dumps(corpo).encode() if corpo is not None else b""
    texto = f"{metodo}\n{hashlib.sha256(dados).hexdigest()}\n\n{caminho}"
    assinatura = hmac.new(_env("TUYA_CLIENT_SECRET").encode(), f"{cliente}{token}{agora}{texto}".encode(),
                          hashlib.sha256).hexdigest().upper()
    cabecalhos = {"client_id": cliente, "sign": assinatura, "sign_method": "HMAC-SHA256", "t": agora,
                  "Content-Type": "application/json"}
    if token:
        cabecalhos["access_token"] = token
    pedido = urllib.request.Request(base + caminho, data=dados or None, method=metodo, headers=cabecalhos)
    try:
        with urllib.request.urlopen(pedido, timeout=PRAZO) as resposta:
            r = json.loads(resposta.read())
        if not isinstance(r, dict):
            raise ValueError
    except Exception as erro:  # noqa: BLE001 - nunca registra o pedido (tem chave)
        log.warning("tuya: %s %s", type(erro).__name__, getattr(erro, "code", ""))
        raise ErroTuya() from None
    return r


def _token() -> str:
    global _guardado
    conta = (_base(), _env("TUYA_CLIENT_ID"), _env("TUYA_CLIENT_SECRET"))
    guardado = _guardado
    if guardado and guardado[0] == conta and time.time() < guardado[2]:
        return guardado[1]
    r = _http("GET", "/v1.0/token?grant_type=1", None, "")
    try:
        if not r.get("success"):
            raise ErroTuya(r.get("code"))
        token = str(r["result"]["access_token"])
        validade = int(r["result"]["expire_time"])
    except (KeyError, TypeError, ValueError):
        raise ErroTuya() from None
    _guardado = (conta, token, time.time() + validade - 60)
    return token


def _chamar(metodo: str, caminho: str, corpo: dict | None = None):
    global _guardado
    for tentativa in (1, 2):
        r = _http(metodo, caminho, corpo, _token())
        if r.get("success"):
            return r.get("result")
        if str(r.get("code")) != TOKEN_VENCIDO or tentativa == 2:
            break
        _guardado = None        # pede um token novo e tenta mais uma vez
    log.warning("tuya: código %s", ErroTuya(r.get("code")).codigo)
    raise ErroTuya(r.get("code"))


# ------------------------------------------------------------- leitura
def _objeto(valor) -> dict:
    """A Tuya manda alguns valores como texto JSON."""
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except ValueError:
            return {}
    return valor if isinstance(valor, dict) else {}


def _listar() -> list[dict]:
    r = _chamar("GET", "/v1.0/iot-01/associated-users/devices?size=100")
    try:
        return [{"id": str(d["id"]), "nome": str(d.get("name") or "Lâmpada")[:40], "online": bool(d.get("online"))}
                for d in r["devices"] if d.get("category") in CATEGORIAS]
    except (KeyError, TypeError, AttributeError):
        raise ErroTuya() from None


def _funcoes(i: str) -> dict:
    r = _chamar("GET", f"/v1.0/devices/{quote(i, safe='')}/functions")
    try:
        return {str(f["code"]): _objeto(f.get("values")) for f in r["functions"]}
    except (KeyError, TypeError, AttributeError):
        raise ErroTuya() from None


def _estado(i: str) -> dict:
    r = _chamar("GET", f"/v1.0/devices/{quote(i, safe='')}/status")
    try:
        return {str(x["code"]): x.get("value") for x in r}
    except (KeyError, TypeError):
        raise ErroTuya() from None


def _qual(funcoes: dict, nomes: tuple) -> str:
    return next((n for n in nomes if n in funcoes), "")


def _faixa(funcoes: dict, codigo: str) -> tuple[int, int]:
    lo, hi = FAIXAS[codigo]
    v = funcoes.get(codigo) or {}
    return int(v.get("min", lo)), int(v.get("max", hi))


def _faixa_cor(funcoes: dict, codigo: str) -> tuple[int, int, int, int]:
    """(maior H, maior S, menor V, maior V). O menor V evita que 1% vire apagado."""
    cheio = 1000 if codigo.endswith("_v2") else 255
    spec = funcoes.get(codigo) or {}
    h, s, v = (spec.get(k) or {} for k in "hsv")
    v_max = int(v.get("max", cheio))
    return int(h.get("max", 360)), int(s.get("max", cheio)), max(int(v.get("min", 0)), round(v_max / 100)), v_max


def _para_valor(pct: int, lo: int, hi: int) -> int:
    return round(lo + (pct - 1) / 99 * (hi - lo))


def _para_pct(valor, lo: int, hi: int) -> int:
    return max(1, min(100, round(1 + (float(valor) - lo) / max(1, hi - lo) * 99)))


def _brilho_atual(funcoes: dict, estado: dict) -> int | None:
    cor, branco = _qual(funcoes, COR), _qual(funcoes, BRILHO)
    atual = _objeto(estado.get(cor))
    if cor and estado.get("work_mode") == "colour" and "v" in atual:
        return _para_pct(atual["v"], *_faixa_cor(funcoes, cor)[2:])
    if branco and branco in estado:
        return _para_pct(estado[branco], *_faixa(funcoes, branco))
    return None


def _detalhar(lampada: dict) -> dict:
    if not lampada["online"]:
        return lampada
    try:
        funcoes, estado = _funcoes(lampada["id"]), _estado(lampada["id"])
        cor, temp = _qual(funcoes, COR), _qual(funcoes, TEMPERATURA)
        r = {**lampada, "ligada": bool(estado.get("switch_led")), "modo": str(estado.get("work_mode") or "white"),
             "brilho": _brilho_atual(funcoes, estado), "tem_brilho": bool(cor or _qual(funcoes, BRILHO)),
             "tem_cor": bool(cor), "tem_branco": bool(temp), "cor": "#ffffff"}
        atual = _objeto(estado.get(cor))
        if "h" in atual and "s" in atual:
            h_max, s_max, _, _ = _faixa_cor(funcoes, cor)
            rgb = colorsys.hsv_to_rgb(float(atual["h"]) / h_max, float(atual["s"]) / s_max, 1)
            r["cor"] = "#" + "".join(f"{round(x * 255):02x}" for x in rgb)
        return r
    except ErroTuya as erro:
        return {**lampada, "erro": str(erro)}
    except (TypeError, ValueError, ZeroDivisionError, AttributeError):
        return {**lampada, "erro": "Não entendi a resposta desta lâmpada."}


def ver() -> dict:
    if not configurado():
        return {"configurado": False, "lampadas": []}
    lampadas = sorted(_listar(), key=lambda x: x["nome"].lower())
    with ThreadPoolExecutor(max_workers=4) as grupo:
        return {"configurado": True, "lampadas": list(grupo.map(_detalhar, lampadas))}


# ------------------------------------------------------------- comandos
def _validar(dados: dict) -> tuple[list[str], str, object]:
    ids = dados.get("ids")
    if not isinstance(ids, list) or not 0 < len(ids) <= 20 or not all(isinstance(i, str) and 0 < len(i) <= 64 for i in ids):
        raise PedidoInvalido("Escolha a lâmpada.")
    pedidas = [m for m in MUDANCAS if m in dados]
    if len(pedidas) != 1:
        raise PedidoInvalido("Peça uma mudança por vez.")
    nome, valor = pedidas[0], dados[pedidas[0]]
    inteiro = isinstance(valor, int) and not isinstance(valor, bool)
    valido = {"ligar": isinstance(valor, bool),
              "brilho": inteiro and 1 <= valor <= 100,
              "cor": isinstance(valor, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", valor) is not None,
              "temp": inteiro and 0 <= valor <= 100}[nome]
    if not valido:
        raise PedidoInvalido("Valor inválido.")
    return list(dict.fromkeys(ids)), nome, valor


def _comandos(funcoes: dict, estado: dict, nome: str, valor) -> list[dict]:
    """Lista vazia: a lâmpada não tem essa função."""
    liga = [{"code": "switch_led", "value": valor if nome == "ligar" else True}] if "switch_led" in funcoes else []
    if nome == "ligar":
        return liga
    cor, modo = _qual(funcoes, COR), str(estado.get("work_mode") or "white")

    def modo_para(novo: str) -> list[dict]:
        return [{"code": "work_mode", "value": novo}] if "work_mode" in funcoes else []

    if nome == "cor":
        if not cor:
            return []
        h_max, s_max, v_min, v_max = _faixa_cor(funcoes, cor)
        h, s, _ = colorsys.rgb_to_hsv(*(int(valor[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        v = _para_valor(_brilho_atual(funcoes, estado) or 100, v_min, v_max)
        return liga + modo_para("colour") + [{"code": cor, "value": {"h": round(h * h_max), "s": round(s * s_max), "v": v}}]
    if nome == "temp":
        temp = _qual(funcoes, TEMPERATURA)
        if not temp:
            return []
        lo, hi = _faixa(funcoes, temp)
        return liga + modo_para("white") + [{"code": temp, "value": round(lo + valor / 100 * (hi - lo))}]
    # brilho: no modo colorido, muda o brilho da própria cor
    atual = _objeto(estado.get(cor))
    if cor and modo == "colour" and "h" in atual and "s" in atual:
        v = _para_valor(valor, *_faixa_cor(funcoes, cor)[2:])
        return liga + [{"code": cor, "value": {"h": atual["h"], "s": atual["s"], "v": v}}]
    branco = _qual(funcoes, BRILHO)
    if not branco:
        return []
    troca = modo_para("white") if modo != "white" else []
    return liga + troca + [{"code": branco, "value": _para_valor(valor, *_faixa(funcoes, branco))}]


def _mudar_uma(lampada: dict, nome: str, valor) -> str:
    """Devolve "" só se a Tuya confirmou, ou o motivo da falha."""
    if not lampada["online"]:
        return "sem conexão"
    try:
        funcoes = _funcoes(lampada["id"])
        estado = _estado(lampada["id"]) if nome in ("brilho", "cor") else {}
        comandos = _comandos(funcoes, estado, nome, valor)
        if not comandos:
            return "não tem essa função"
        r = _chamar("POST", f"/v1.0/devices/{quote(lampada['id'], safe='')}/commands", {"commands": comandos})
        return "" if r is True else "a Tuya não confirmou"
    except ErroTuya as erro:
        return str(erro)
    except (TypeError, ValueError, ZeroDivisionError, AttributeError):
        return "não entendi a resposta desta lâmpada"


def mudar(dados: dict) -> dict:
    if not configurado():
        raise PedidoInvalido("As lâmpadas ainda não foram conectadas.")
    ids, nome, valor = _validar(dados)
    conhecidas = {x["id"]: x for x in _listar()}
    if any(i not in conhecidas for i in ids):
        raise PedidoInvalido("Lâmpada desconhecida.")
    alvos = [conhecidas[i] for i in ids]
    with ThreadPoolExecutor(max_workers=4) as grupo:
        motivos = list(grupo.map(lambda x: _mudar_uma(x, nome, valor), alvos))
    falhas = [{"id": x["id"], "nome": x["nome"], "motivo": m} for x, m in zip(alvos, motivos) if m]
    return {"ok": not falhas, "feitas": [x["id"] for x, m in zip(alvos, motivos) if not m], "falhas": falhas}
