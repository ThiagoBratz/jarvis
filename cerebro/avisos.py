"""Notificação dos lembretes (parte 2).

O QStash (Upstash, plano grátis) chama /api/disparo na hora exata de cada lembrete,
e o JARVIS manda a notificação (Web Push) para os celulares inscritos. O plano grátis
só aceita programar até 7 dias à frente: o resto a rotina diária (/api/diario) programa.

As chaves vêm só das variáveis de ambiente da Vercel. Sem elas, nada é programado e
o JARVIS continua avisando que não consegue notificar.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

log = logging.getLogger("cerebro")

JANELA = timedelta(days=6, hours=23)      # um pouco menos que os 7 dias do QStash
# Só estes servidores de notificação: o endereço vem do aparelho e é o servidor que o chama
SERVIDORES = ("web.push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
NECESSARIAS = ("QSTASH_TOKEN", "QSTASH_CURRENT_SIGNING_KEY", "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT")


def agora() -> datetime:
    return datetime.now(timezone.utc)


def _env(nome: str) -> str:
    return os.environ.get(nome, "").strip()


def url_disparo() -> str:
    base = _env("JARVIS_URL") or _env("VERCEL_PROJECT_PRODUCTION_URL")
    if not base:
        return ""
    if not base.startswith("https://"):
        base = "https://" + base.removeprefix("http://")
    return base.rstrip("/") + "/api/disparo"


def configurado() -> bool:
    return all(_env(n) for n in NECESSARIAS) and bool(url_disparo())


def chave_publica() -> str:
    return _env("VAPID_PUBLIC_KEY")


# ------------------------------------------------------------- programar
def publicar(id_lembrete: int, quando: datetime) -> bool:
    """Pede ao QStash para chamar /api/disparo na hora do lembrete."""
    return _publicar({"id": id_lembrete, "quando": quando.isoformat()}, quando)


def _publicar(corpo: dict, quando: datetime) -> bool:
    base = (_env("QSTASH_URL") or "https://qstash.upstash.io").rstrip("/")
    pedido = urllib.request.Request(
        f"{base}/v2/publish/{url_disparo()}", method="POST",
        data=json.dumps(corpo).encode(),
        headers={"Authorization": f"Bearer {_env('QSTASH_TOKEN')}", "Content-Type": "application/json",
                 "Upstash-Not-Before": str(int(quando.timestamp())), "Upstash-Retries": "3"})
    try:
        with urllib.request.urlopen(pedido, timeout=4) as resposta:
            resposta.read()
        return True
    except Exception as erro:  # noqa: BLE001 - nunca registra o pedido (tem o token)
        log.warning("qstash: %s %s", type(erro).__name__, getattr(erro, "code", ""))
        return False


def garantir(mem, id_lembrete: int, quando: datetime, programado: datetime | None = None) -> bool:
    """Programa o disparo, se der. True só se o celular vai mesmo ser avisado."""
    try:
        if not configurado() or not agora() < quando <= agora() + JANELA:
            return False
        if programado != quando:
            if not publicar(id_lembrete, quando):
                return False
            mem.marcar_programado(id_lembrete, quando)
        return bool(mem.inscricoes())
    except Exception as erro:  # noqa: BLE001 - o lembrete já está guardado
        log.warning("avisos: %s", type(erro).__name__)
        return False


def fica_para_depois(mem, quando: datetime) -> bool:
    """Longe demais para o QStash, mas a rotina diária vai programar: dá para dizer isso."""
    try:
        return configurado() and bool(_env("CRON_SECRET")) and quando > agora() + JANELA and bool(mem.inscricoes())
    except Exception as erro:  # noqa: BLE001
        log.warning("avisos: %s", type(erro).__name__)
        return False


def programar_pendentes(mem) -> int:
    """Os lembretes dos próximos dias que ainda não têm disparo (inclui os da parte 1)."""
    if not configurado():
        return 0
    feitos = 0
    for x in mem.lembretes_a_programar(agora() + JANELA):
        if not publicar(x["id"], x["quando"]):
            break           # QStash fora do ar: a próxima rodada tenta de novo
        mem.marcar_programado(x["id"], x["quando"])
        feitos += 1
    return feitos


def programar_agenda() -> bool:
    """O aviso das 9h de hoje. Rodar duas vezes não duplica: o disparo só vale uma vez por dia."""
    from cerebro import agenda_do_dia as manha
    dia = agora().astimezone(manha.FUSO).date()
    quando = manha.horario(dia)
    if not configurado() or quando <= agora():
        return False
    corpo = {"tipo": "agenda", "dia": dia.isoformat()}
    return _publicar(corpo, quando) or _publicar(corpo, quando)


def inscrever(mem, id_aparelho: int, inscricao) -> bool:
    try:
        endereco = str(inscricao["endpoint"])
        p256dh, auth = str(inscricao["keys"]["p256dh"]), str(inscricao["keys"]["auth"])
        url = urlsplit(endereco)
        host = url.hostname or ""
    except (KeyError, TypeError, ValueError):
        return False
    conhecido = any(host == s or host.endswith("." + s) for s in SERVIDORES)
    # "\" e "@" fazem quem envia ler outro servidor que o conferido aqui
    if "\\" in endereco or "@" in url.netloc:
        return False
    if url.scheme != "https" or not conhecido or len(endereco) > 1000 or not 0 < len(p256dh) <= 200 or not 0 < len(auth) <= 100:
        return False
    mem.inscrever(id_aparelho, endereco, p256dh, auth)
    return True


# --------------------------------------------------------------- disparar
def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def assinatura_valida(corpo: bytes, assinatura: str, url: str) -> bool:
    """A assinatura do QStash é um JWT HS256, com o hash do corpo dentro."""
    try:
        cabecalho, conteudo, selo = assinatura.split(".")
        chaves = [c for c in (_env("QSTASH_CURRENT_SIGNING_KEY"), _env("QSTASH_NEXT_SIGNING_KEY")) if c]
        base = f"{cabecalho}.{conteudo}".encode()
        if not any(hmac.compare_digest(_b64(hmac.new(c.encode(), base, hashlib.sha256).digest()), selo.rstrip("="))
                   for c in chaves):
            return False
        d = json.loads(base64.urlsafe_b64decode(conteudo + "=" * (-len(conteudo) % 4)))
        momento = time.time()
        return (d["iss"] == "Upstash" and d["sub"] == url and d["nbf"] - 60 <= momento < d["exp"] + 60
                and str(d["body"]).rstrip("=") == _b64(hashlib.sha256(corpo).digest()))
    except (ValueError, KeyError, TypeError, binascii.Error):
        return False


def _empurrar(inscricao: dict, dados: dict) -> int:
    """Manda uma notificação. Devolve 0 se deu certo ou o código do erro (-1 sem código)."""
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        log.warning("avisos: pywebpush não instalado")
        return -1
    try:
        webpush(subscription_info={"endpoint": inscricao["endpoint"],
                                   "keys": {"p256dh": inscricao["p256dh"], "auth": inscricao["auth"]}},
                data=json.dumps(dados, ensure_ascii=False), vapid_private_key=_env("VAPID_PRIVATE_KEY"),
                vapid_claims={"sub": _env("VAPID_SUBJECT")}, ttl=12 * 3600, timeout=8, headers={"Urgency": "high"})
        return 0
    except WebPushException as erro:
        # "is not None": a resposta do requests vale False quando é um erro
        return erro.response.status_code if erro.response is not None else -1
    except Exception as erro:  # noqa: BLE001
        log.warning("avisos: %s", type(erro).__name__)
        return -1


def _avisar_todos(mem, inscricoes: list[dict], dados: dict) -> tuple[int, bool]:
    """(quantos celulares receberam, vale tentar de novo?)."""
    enviados = recusados = 0
    for i in inscricoes:
        codigo = _empurrar(i, dados)
        if codigo == 0:
            enviados += 1
        elif codigo in (404, 410):      # inscrição vencida
            try:
                mem.remover_inscricao(i["endpoint"])
            except Exception as erro:  # noqa: BLE001
                log.warning("avisos: %s", type(erro).__name__)
        else:
            recusados += codigo == 429 or codigo >= 500
            log.warning("avisos: notificação falhou (%s)", codigo)
    # O servidor da Apple recusou por excesso ou defeito: com certeza não chegou, então o QStash tenta de novo.
    # Sem resposta (-1) pode ter chegado: não repete.
    return enviados, bool(recusados and not enviados)


def _disparar_agenda(mem, segredos: dict, texto_dia: str, tentativa: int) -> tuple[int, dict]:
    """O aviso das 9h (cerebro/agenda_do_dia.py)."""
    from cerebro import agenda_do_dia as manha
    try:
        dia = date.fromisoformat(texto_dia)
    except ValueError:
        return 400, {"erro": "Pedido inválido."}
    momento = agora().astimezone(manha.FUSO)
    if momento.date() != dia or momento < manha.horario(dia) - timedelta(minutes=2):
        return 200, {"ignorado": True}
    inscricoes = mem.inscricoes()
    try:
        chat, curto = manha.montar(manha.eventos_de(segredos, dia), dia)
    except Exception as erro:  # noqa: BLE001 - Google fora do ar
        log.warning("agenda do dia: %s", type(erro).__name__)
        if tentativa < 2:
            return 503, {"erro": "Agenda fora do ar, tentar de novo."}
        chat, curto = manha.sem_leitura(dia)
    if not mem.registrar_aviso_do_dia(dia, chat):       # já enviado hoje
        return 200, {"ignorado": True}
    enviados, repetir = _avisar_todos(mem, inscricoes, {"titulo": "Bom dia, Thiago!", "texto": curto, "tag": f"agenda-{dia}"})
    if repetir:
        mem.reabrir_aviso_do_dia(dia)
        return 503, {"erro": "Notificação recusada, tentar de novo."}
    return 200, {"enviados": enviados}


def disparar(mem, corpo: bytes, assinatura: str, segredos: dict | None = None, tentativa: int = 0) -> tuple[int, dict]:
    url = url_disparo()
    if not url or not assinatura_valida(corpo, assinatura, url):
        return 401, {"erro": "Assinatura inválida."}
    try:
        d = json.loads(corpo)
        da_agenda = d.get("tipo") == "agenda"
        if not da_agenda:
            id_lembrete, quando = int(d["id"]), datetime.fromisoformat(d["quando"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return 400, {"erro": "Pedido inválido."}
    if da_agenda:
        return _disparar_agenda(mem, segredos or {}, str(d.get("dia")), tentativa)
    # Lê os aparelhos ANTES de marcar como enviado: se o banco falhar, o QStash tenta de novo
    inscricoes = mem.inscricoes()
    x = mem.disparar_lembrete(id_lembrete, quando)
    if not x:       # já enviado, cancelado ou adiado
        return 200, {"ignorado": True}
    dados = {"titulo": x["titulo"], "texto": f"Lembrete: {x['titulo']}", "tag": f"lembrete-{id_lembrete}"}
    enviados, repetir = _avisar_todos(mem, inscricoes, dados)
    if repetir and mem.reabrir_lembrete(id_lembrete, quando):
        return 503, {"erro": "Notificação recusada, tentar de novo."}
    return 200, {"enviados": enviados}


def diario(mem, autorizacao: str) -> tuple[int, dict]:
    segredo = _env("CRON_SECRET")
    if not segredo or not hmac.compare_digest(autorizacao.encode(), f"Bearer {segredo}".encode()):
        return 401, {"erro": "Não autorizado."}
    return 200, {"programados": programar_pendentes(mem), "agenda": programar_agenda()}
