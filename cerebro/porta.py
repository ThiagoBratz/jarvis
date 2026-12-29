"""Quem pode falar com o JARVIS e o que cada um pode pedir.

A API é pública na internet, então todo pedido (menos "entrar") leva uma chave:
- iPhone: cookie HttpOnly, que o JavaScript da página não consegue ler
- PC e Atalho da Siri: cabeçalho "Authorization: Bearer <chave>"

O celular entra com um código de uso único de 8 letras, criado no PC, que vale
10 minutos. Depois de 10 códigos errados em 10 minutos, ninguém entra até o
prazo passar. No banco e nos segredos ficam só os hashes das chaves.
"""

from __future__ import annotations

import base64
import binascii
import hmac

import gemini
from cerebro import avisos, luzes, nucleo
from cerebro.memoria import SemMemoria, resumo_hash

COOKIE = "jarvis"
UM_ANO = 365 * 24 * 3600
AUDIO_MAXIMO = 3_000_000      # base64 (~70 s de voz em 16 kHz)

SO_O_PC = {"codigo", "anotar"}
SO_FALAR = {"conversar"}      # tudo o que o Atalho da Siri pode fazer


def _bom(dados: dict, **cookies) -> tuple[int, dict, str | None]:
    return 200, dados, cookies.get("cookie")


def _erro(codigo: int, texto: str) -> tuple[int, dict, None]:
    return codigo, {"erro": texto}, None


def _cookie(chave: str, duracao: int) -> str:
    return f"{COOKIE}={chave}; Path=/api/jarvis; Max-Age={duracao}; HttpOnly; Secure; SameSite=Strict"


def _quem_e(s: dict, chave: str) -> dict | None:
    if not chave or len(chave) > 200:
        return None
    pc = str((s.get("nuvem") or {}).get("pc_hash", ""))
    if pc and hmac.compare_digest(resumo_hash(chave), pc):
        return {"id": 0, "nome": "PC", "tipo": "pc"}
    return nucleo.memoria(s).reconhecer(chave)


def _entrar(s: dict, dados: dict) -> tuple[int, dict, str | None]:
    mem = nucleo.memoria(s)
    if mem.tentativas_erradas() >= 10:
        return _erro(429, "Muitos códigos errados. Espera 10 minutos e cria outro no PC.")
    if not mem.usar_codigo(str(dados.get("codigo", ""))[:40]):
        mem.errou_codigo()
        return _erro(401, "Código errado ou vencido. Cria outro no PC.")
    nome = str(dados.get("nome") or "iPhone").strip()[:40] or "iPhone"
    chave = mem.criar_aparelho(nome, "iphone")
    mem.registrar("iphone", "conectou aparelho", nome)
    return _bom({"ok": True}, cookie=_cookie(chave, UM_ANO))


def _numero(valor) -> int | None:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _linhas(itens: list[dict]) -> list[dict]:
    """Datas viram texto ISO para caber no JSON."""
    return [{k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in i.items()} for i in itens]


def atender(s: dict, dados: dict, chave: str) -> tuple[int, dict, str | None]:
    """Devolve (código HTTP, resposta, cookie ou None)."""
    acao = str(dados.get("acao", ""))
    try:
        if acao == "entrar":
            return _entrar(s, dados)
        quem = _quem_e(s, chave)
        if not quem:
            return _erro(401, "Este aparelho não está conectado.")
        tipo = quem["tipo"]
        if (tipo == "siri" and acao not in SO_FALAR) or (acao in SO_O_PC and tipo != "pc"):
            return _erro(403, "Este aparelho não pode fazer isso.")
        return _acoes(s, acao, dados, quem)
    except SemMemoria:
        return _erro(503, "A memória do JARVIS está fora do ar.")
    except gemini.ErroGemini as erro:
        if "429" in str(erro):
            return _erro(429, "A cota grátis da IA acabou por agora.")
        return _erro(502, "A IA não respondeu agora. Tenta de novo.")


def _acoes(s: dict, acao: str, dados: dict, quem: dict) -> tuple[int, dict, str | None]:
    mem, aparelho = nucleo.memoria(s), quem["tipo"]
    if acao == "conversar":
        r = nucleo.conversar(s, str(dados.get("texto", "")), aparelho)
        r.pop("cena", None)
        return _bom(r)
    if acao == "ouvir":
        audio = str(dados.get("audio", ""))
        if not audio or len(audio) > AUDIO_MAXIMO:
            return _erro(413, "Áudio vazio ou longo demais.")
        try:
            if base64.b64decode(audio, validate=True)[:4] != b"RIFF":
                raise ValueError
        except (binascii.Error, ValueError):
            return _erro(400, "Áudio em formato inválido.")
        texto = gemini.transcrever(s.get("gemini", {}), audio).strip()
        return _bom({"texto": "" if not texto or "[vazio]" in texto.lower() else texto[:1500]})
    if acao == "anotar":
        nucleo.anotar_depois(s, aparelho, str(dados.get("pergunta", "")), str(dados.get("resposta", "")))
        return _bom({"ok": True})
    if acao == "historico":
        return _bom({"conversas": _linhas(mem.historico(_numero(dados.get("antes_de"))))})
    if acao == "memoria":
        return _bom({"fatos": _linhas(mem.fatos()), "registro": _linhas(mem.registros()),
                     "aparelhos": [{**a, "este": a["id"] == quem["id"]} for a in _linhas(mem.aparelhos())]})
    if acao == "fato_apagar":
        return _bom({"ok": mem.esquecer(_numero(dados.get("id")) or 0)})
    if acao == "conversas_apagar":
        mem.apagar_conversas()
        mem.registrar(aparelho, "apagou as conversas", "todas")
        return _bom({"ok": True})
    if acao == "aparelho_remover":
        return _bom({"ok": mem.remover_aparelho(_numero(dados.get("id")) or 0)})
    if acao == "push_chave":     # a chave pública pode ir para o app
        return _bom({"chave": avisos.chave_publica() if avisos.configurado() else ""})
    if acao == "push_inscrever":
        if aparelho != "iphone":
            return _erro(403, "Este aparelho não pode fazer isso.")
        if not avisos.inscrever(mem, quem["id"], dados.get("inscricao")):
            return _erro(400, "Inscrição de notificação inválida.")
        return _bom({"ok": True, "programados": avisos.programar_pendentes(mem)})
    if acao in ("luzes_ver", "luzes_mudar"):
        try:
            return _bom(luzes.ver() if acao == "luzes_ver" else luzes.mudar(dados))
        except luzes.PedidoInvalido as erro:
            return _erro(400, str(erro))
        except luzes.ErroTuya as erro:
            return _erro(502, str(erro))
    if acao == "chave_siri":
        mem.registrar(aparelho, "criou chave", "Atalho da Siri")
        return _bom({"chave": mem.criar_aparelho("Atalho da Siri", "siri")})
    if acao == "codigo":
        return _bom({"codigo": mem.criar_codigo()})
    if acao == "sair":
        mem.remover_aparelho(quem["id"])
        return _bom({"ok": True}, cookie=_cookie("", 0))
    if acao == "quem":
        return _bom({"nome": quem["nome"], "tipo": aparelho})
    return _erro(400, "Ação desconhecida.")
