"""Google Agenda com escrita: criar e remover eventos (API oficial, grátis).

O link iCal (agenda.json) só deixa LER, e ainda demora para atualizar. Para
criar e apagar, o JARVIS usa a API do Google Agenda com OAuth:

1. Você cria um "app" no Google Cloud (grátis) e baixa o JSON do cliente para
   ~/.openjarvis/connectors/google_oauth.json
2. Roda scripts\\configurar-google-agenda.bat: abre o navegador, você autoriza
   e o token fica em ~/.openjarvis/connectors/google_token.json
   (os dois arquivos ficam FORA do repositório)

Com isso configurado, o /api/agenda passa a ler pela API (atualiza na hora),
e o link iCal continua servindo de reserva e para a Alexa na nuvem.

Etapa 5: "conta de serviço". A autorização acima vence a cada 7 dias enquanto o
app do Google Cloud estiver em modo teste. A conta de serviço é um "usuário
robô": você compartilha a agenda com o e-mail dele e a chave não vence. Fica em
~/.openjarvis/connectors/google_servico.json e, se existir, tem preferência. É
ela que a nuvem usa (scripts\\etapa5.bat).

Uso pela linha de comando (com o Python do venv do OpenJarvis):
    python -m hub.google_agenda --autorizar
    python -m hub.google_agenda --testar
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import webbrowser
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urlparse

import httpx

PASTA = Path(os.path.expanduser("~")) / ".openjarvis" / "connectors"
ARQ_CLIENTE = PASTA / "google_oauth.json"
ARQ_TOKEN = PASTA / "google_token.json"
ARQ_SERVICO = PASTA / "google_servico.json"
ESCOPO = "https://www.googleapis.com/auth/calendar.events"
API = "https://www.googleapis.com/calendar/v3"
DIAS = 15


CFG_NUVEM: dict | None = None   # na Vercel: {"servico": {...}, "calendar_id": "..."}, vindo dos segredos


class NaoConfigurado(Exception):
    pass


def _ler(caminho: Path) -> dict | None:
    try:
        return json.loads(caminho.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def cliente_oauth() -> dict | None:
    dados = _ler(ARQ_CLIENTE)
    if not dados:
        return None
    dados = dados.get("installed") or dados.get("web") or dados
    if not dados.get("client_id") or not dados.get("client_secret"):
        return None
    return dados


def conta_servico() -> dict | None:
    dados = (CFG_NUVEM or {}).get("servico") if CFG_NUVEM is not None else _ler(ARQ_SERVICO)
    return dados if dados and dados.get("client_email") and dados.get("private_key") else None


def configurado() -> bool:
    if conta_servico():
        return True
    if CFG_NUVEM is not None:
        return False
    tok = _ler(ARQ_TOKEN) or {}
    return bool(cliente_oauth() and tok.get("refresh_token"))


def id_da_agenda() -> str:
    """Usa a MESMA agenda do link iCal (o id está dentro do link). Sem link: a principal."""
    cfg = CFG_NUVEM if CFG_NUVEM is not None else _ler(PASTA / "agenda.json") or {}
    if cfg.get("calendar_id"):
        return str(cfg["calendar_id"])
    achou = re.search(r"/calendar/ical/([^/]+)/", str(cfg.get("ics_url", "")))
    return unquote(achou.group(1)) if achou else "primary"


# --------------------------------------------------------------- token
_trava = threading.Lock()
_token_servico: dict = {}


def _token_da_conta_de_servico(conta: dict) -> str:
    """Assina um pedido com a chave privada do robô (JWT) e troca por um token de 1 hora."""
    if _token_servico.get("expira", 0) > time.time() + 60:
        return _token_servico["token"]
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    def b64(dado) -> bytes:
        bruto = dado if isinstance(dado, bytes) else json.dumps(dado).encode()
        return base64.urlsafe_b64encode(bruto).rstrip(b"=")

    url, agora = "https://oauth2.googleapis.com/token", int(time.time())
    corpo = b64({"alg": "RS256", "typ": "JWT"}) + b"." + b64(
        {"iss": conta["client_email"], "scope": ESCOPO, "aud": url, "iat": agora, "exp": agora + 3600})
    chave = serialization.load_pem_private_key(conta["private_key"].encode(), password=None)
    assinatura = b64(chave.sign(corpo, padding.PKCS1v15(), hashes.SHA256()))
    resp = httpx.post(url, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                 "assertion": (corpo + b"." + assinatura).decode()}, timeout=10)
    if resp.status_code != 200:
        raise NaoConfigurado("O Google recusou a conta de serviço (rode scripts\\etapa5.bat de novo)")
    novo = resp.json()
    _token_servico.update(token=novo["access_token"], expira=time.time() + int(novo.get("expires_in", 3600)))
    return _token_servico["token"]


def token_de_acesso() -> str:
    """Devolve um access_token válido, renovando pelo refresh_token quando vence."""
    with _trava:
        conta = conta_servico()
        if conta:
            return _token_da_conta_de_servico(conta)
        cli, tok = cliente_oauth(), _ler(ARQ_TOKEN) or {}
        if not cli or not tok.get("refresh_token"):
            raise NaoConfigurado("Google Agenda sem autorização (rode scripts\\configurar-google-agenda.bat)")
        if tok.get("access_token") and tok.get("expira", 0) > time.time() + 60:
            return tok["access_token"]
        resp = httpx.post(cli.get("token_uri", "https://oauth2.googleapis.com/token"), data={
            "client_id": cli["client_id"], "client_secret": cli["client_secret"],
            "refresh_token": tok["refresh_token"], "grant_type": "refresh_token",
        }, timeout=20)
        if resp.status_code in (400, 401):
            raise NaoConfigurado("A autorização do Google expirou ou foi revogada: rode scripts\\configurar-google-agenda.bat de novo")
        resp.raise_for_status()
        novo = resp.json()
        tok.update(access_token=novo["access_token"], expira=time.time() + int(novo.get("expires_in", 3600)))
        ARQ_TOKEN.write_text(json.dumps(tok, indent=2), encoding="utf-8")
        return tok["access_token"]


def _pedir(metodo: str, caminho: str, **kw) -> httpx.Response:
    resp = httpx.request(metodo, f"{API}{caminho}", headers={"Authorization": f"Bearer {token_de_acesso()}"}, timeout=20, **kw)
    if resp.status_code == 401 and conta_servico():
        _token_servico.clear()
        resp = httpx.request(metodo, f"{API}{caminho}", headers={"Authorization": f"Bearer {token_de_acesso()}"}, timeout=20, **kw)
    elif resp.status_code == 401:   # token recusado: força renovar uma vez
        tok = _ler(ARQ_TOKEN) or {}
        tok["expira"] = 0
        ARQ_TOKEN.write_text(json.dumps(tok, indent=2), encoding="utf-8")
        resp = httpx.request(metodo, f"{API}{caminho}", headers={"Authorization": f"Bearer {token_de_acesso()}"}, timeout=20, **kw)
    return resp


def _erro(resp: httpx.Response) -> str:
    try:
        msg = resp.json().get("error", {}).get("message", "")
    except ValueError:
        msg = ""
    return f"Google Agenda respondeu {resp.status_code}{': ' + msg if msg else ''}"


# ---------------------------------------------------------------- ler
def _quando(campo: dict) -> tuple[datetime, bool]:
    if "dateTime" in campo:
        return datetime.fromisoformat(campo["dateTime"].replace("Z", "+00:00")).astimezone(), False
    d = date.fromisoformat(campo["date"])
    return datetime.combine(d, datetime.min.time()).astimezone(), True


def _baixar(inicio: datetime, fim: datetime) -> list[dict]:
    """Todos os eventos entre dois momentos, do jeito que o Google manda."""
    itens, pagina = [], None
    while True:
        params = {"timeMin": inicio.isoformat(), "timeMax": fim.isoformat(), "singleEvents": "true",
                  "orderBy": "startTime", "maxResults": 250}
        if pagina:
            params["pageToken"] = pagina
        resp = _pedir("GET", f"/calendars/{quote(id_da_agenda(), safe='')}/events", params=params)
        if resp.status_code != 200:
            raise RuntimeError(_erro(resp))
        dados = resp.json()
        itens += dados.get("items", [])
        pagina = dados.get("nextPageToken")
        if not pagina:
            break
    return itens


def ler_periodo(de: date, ate: date) -> list[dict]:
    """Eventos de um período qualquer (semana, mês, ano, passado ou futuro), em ordem."""
    meia_noite = datetime.min.time()
    agora = datetime.now().astimezone()
    eventos, vistos = [], set()
    for ev in _baixar(datetime.combine(de, meia_noite).astimezone(),
                      datetime.combine(ate + timedelta(days=1), meia_noite).astimezone()):
        if ev.get("status") == "cancelled":
            continue
        titulo = (ev.get("summary") or "Sem título").strip()
        ini, dia_todo = _quando(ev["start"])
        termino, _ = _quando(ev.get("end", ev["start"]))
        if (titulo, ini) in vistos:
            continue
        vistos.add((titulo, ini))
        ultimo = termino.date() - timedelta(days=1) if dia_todo else termino.date()   # no dia todo, o Google manda o dia seguinte
        eventos.append({"id": ev["id"], "titulo": titulo, "data": ini.date().isoformat(), "ate": max(ultimo, ini.date()).isoformat(),
                        "inicio": "" if dia_todo else ini.strftime("%H:%M"), "fim": "" if dia_todo else termino.strftime("%H:%M"),
                        "dia_todo": dia_todo, "terminou": termino <= agora})
    return sorted(eventos, key=lambda e: (e["data"], e["inicio"]))


def ler_agenda(agora: datetime | None = None) -> dict:
    """Mesmo formato do agenda_ics.eventos_do_ics (hoje, amanha, dias), mais o
    "id" de cada evento (para poder apagar)."""
    agora = (agora or datetime.now()).astimezone()
    inicio_hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    itens = _baixar(inicio_hoje, inicio_hoje + timedelta(days=DIAS))
    por_data = {(inicio_hoje + timedelta(days=i)).date(): [] for i in range(DIAS)}
    vistos = set()
    for ev in itens:
        if ev.get("status") == "cancelled":
            continue
        titulo = (ev.get("summary") or "Sem título").strip()
        ini, dia_todo = _quando(ev["start"])
        termino, _ = _quando(ev.get("end", ev["start"]))
        if (titulo, ini) in vistos:
            continue
        vistos.add((titulo, ini))
        data = max(ini.date(), agora.date())
        if data not in por_data:
            continue
        if data == agora.date() and termino < agora and not dia_todo:
            continue
        por_data[data].append({
            "id": ev["id"], "titulo": titulo,
            "inicio": "" if dia_todo else ini.strftime("%H:%M"),
            "fim": "" if dia_todo else termino.strftime("%H:%M"),
            "dia_todo": dia_todo,
            "agora": (not dia_todo) and ini <= agora <= termino,
            "recorrente": bool(ev.get("recurringEventId")),
            "_ordem": ini,
        })
    for lista in por_data.values():
        lista.sort(key=lambda e: e.pop("_ordem"))
    datas = sorted(por_data)
    return {"hoje": por_data[datas[0]], "amanha": por_data[datas[1]],
            "dias": [{"data": d.isoformat(), "eventos": por_data[d]} for d in datas], "escrita": True}


# ------------------------------------------------------- criar / apagar
def criar_evento(titulo: str, data: str, inicio: str = "", fim: str = "") -> dict:
    """data "AAAA-MM-DD"; inicio/fim "HH:MM" (vazios = dia todo)."""
    titulo = titulo.strip()[:200]
    if not titulo:
        raise ValueError("Falta o nome do evento")
    dia = date.fromisoformat(data)
    if inicio:
        fuso = datetime.now().astimezone().tzinfo
        h1 = datetime.combine(dia, datetime.strptime(inicio, "%H:%M").time()).replace(tzinfo=fuso)
        h2 = datetime.combine(dia, datetime.strptime(fim, "%H:%M").time()).replace(tzinfo=fuso) if fim else h1 + timedelta(hours=1)
        if h2 <= h1:
            h2 += timedelta(days=1)
        corpo = {"summary": titulo, "start": {"dateTime": h1.isoformat()}, "end": {"dateTime": h2.isoformat()}}
    else:
        corpo = {"summary": titulo, "start": {"date": dia.isoformat()}, "end": {"date": (dia + timedelta(days=1)).isoformat()}}
    resp = _pedir("POST", f"/calendars/{quote(id_da_agenda(), safe='')}/events", json=corpo)
    if resp.status_code not in (200, 201):
        raise RuntimeError(_erro(resp))
    ev = resp.json()
    return {"id": ev["id"], "titulo": titulo, "data": dia.isoformat(), "inicio": inicio, "fim": fim or (h2.strftime("%H:%M") if inicio else "")}


def remover_evento(id_evento: str) -> None:
    """Apaga só ESTE evento (num evento repetido, apaga só esta ocorrência)."""
    if not re.fullmatch(r"[A-Za-z0-9_\-@.]+", id_evento or ""):
        raise ValueError("id de evento inválido")
    resp = _pedir("DELETE", f"/calendars/{quote(id_da_agenda(), safe='')}/events/{quote(id_evento, safe='')}")
    if resp.status_code not in (200, 204, 410):   # 410 = já tinha sido apagado
        raise RuntimeError(_erro(resp))


# ------------------------------------------------------ autorizar (1x)
def autorizar() -> None:
    cli = cliente_oauth()
    if not cli:
        print(f"Não achei o JSON do cliente OAuth em {ARQ_CLIENTE}")
        print("Baixe em console.cloud.google.com > APIs e serviços > Credenciais (tipo: App para computador).")
        sys.exit(1)
    with socket.socket() as s:            # porta livre qualquer, só em 127.0.0.1
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    redirect = f"http://127.0.0.1:{porta}/"
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    estado = secrets.token_urlsafe(16)
    url = cli.get("auth_uri", "https://accounts.google.com/o/oauth2/auth") + "?" + urlencode({
        "client_id": cli["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": ESCOPO,
        "access_type": "offline", "prompt": "consent", "state": estado,
        "code_challenge": desafio, "code_challenge_method": "S256",
    })
    recebido: dict = {}

    class Resposta(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = parse_qs(urlparse(self.path).query)
            if "code" not in q and "error" not in q:
                self.send_response(404); self.end_headers(); return
            recebido.update({k: v[0] for k, v in q.items()})
            ok = "code" in q and q.get("state", [""])[0] == estado
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Pronto! O JARVIS já pode mexer na sua agenda. Pode fechar esta aba." if ok else "Não deu certo. Volte para a janela do JARVIS."
            self.wfile.write(f"<html><body style='background:#02060d;color:#8ff0ff;font:20px Segoe UI;padding:60px'>{msg}</body></html>".encode())

        def log_message(self, *a):
            pass

    servidor = HTTPServer(("127.0.0.1", porta), Resposta)
    print("Abrindo o navegador para você autorizar o JARVIS no Google Agenda...")
    print("Se não abrir, copie este endereço no navegador:\n" + url + "\n")
    webbrowser.open(url)
    servidor.timeout = 300
    while "code" not in recebido and "error" not in recebido:
        servidor.handle_request()
    servidor.server_close()
    if recebido.get("state") != estado or "code" not in recebido:
        print("Autorização cancelada ou inválida:", recebido.get("error", "estado diferente"))
        sys.exit(1)
    resp = httpx.post(cli.get("token_uri", "https://oauth2.googleapis.com/token"), data={
        "client_id": cli["client_id"], "client_secret": cli["client_secret"], "code": recebido["code"],
        "code_verifier": verificador, "grant_type": "authorization_code", "redirect_uri": redirect,
    }, timeout=30)
    if resp.status_code != 200:
        print("O Google recusou o código:", resp.text[:300])
        sys.exit(1)
    tok = resp.json()
    if not tok.get("refresh_token"):
        print("O Google não mandou o refresh_token. Remova o acesso do app em myaccount.google.com/permissions e rode de novo.")
        sys.exit(1)
    ARQ_TOKEN.write_text(json.dumps({"refresh_token": tok["refresh_token"], "access_token": tok["access_token"],
                                     "expira": time.time() + int(tok.get("expires_in", 3600))}, indent=2), encoding="utf-8")
    print(f"OK: autorização salva em {ARQ_TOKEN}")


def testar() -> None:
    print("Agenda:", id_da_agenda())
    dados = ler_agenda()
    print(f"OK: {len(dados['hoje'])} evento(s) hoje, {len(dados['amanha'])} amanhã (lendo pela API)")


if __name__ == "__main__":
    if "--autorizar" in sys.argv:
        autorizar()
        testar()
    elif "--testar" in sys.argv:
        testar()
    else:
        print(__doc__)
