"""Widget do Notion: uma tabela de tarefas do Notion na tela.

Hoje: a "Table tasks/ ideas" da página Tasks (Status: Não iniciada / Em
andamento / Concluído, e Priority: High / Medium / Low). Também entende
listas com Fazer / Fazendo / Feito. Cada tarefa vira uma "etapa":
"fazer", "fazendo" ou "feito".

Configuração (fora do repositório):
    ~/.openjarvis/connectors/notion.json
    {"token": "ntn_...", "database_id": "4141b039b13080afb4ecf768b149725d"}

O token é de uma "integração interna" do Notion (notion.so/profile/integrations)
e a integração precisa ser CONVIDADA para a página da lista (••• > Conexões).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import httpx

ARQ = Path(os.path.expanduser("~")) / ".openjarvis" / "connectors" / "notion.json"
API = "https://api.notion.com/v1"
VERSAO = "2022-06-28"
LISTA_PADRAO = "4141b039b13080afb4ecf768b149725d"   # Table tasks/ ideas (página Tasks)
NOMES_FAZENDO = ("fazendo", "em andamento", "in progress", "doing")
NOMES_FEITO = ("feito", "concluído", "concluido", "done", "complete")
PRIORIDADE = {"high": 0, "alta": 0, "medium": 1, "média": 1, "media": 1, "low": 2, "baixa": 2}


CFG_NUVEM: dict | None = None   # na Vercel não existe o arquivo: cerebro/especialistas.py preenche com os segredos


class NaoConfigurado(Exception):
    pass


def _cfg() -> dict:
    if CFG_NUVEM is not None:
        cfg = CFG_NUVEM
    else:
        try:
            cfg = json.loads(ARQ.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            raise NaoConfigurado("notion.json não encontrado") from None
    token = str(cfg.get("token", "")).strip()
    banco = re.sub(r"[^0-9a-fA-F]", "", str(cfg.get("database_id", "") or LISTA_PADRAO))[-32:]
    if not token or "COLE" in token.upper() or len(banco) != 32:
        raise NaoConfigurado("Falta o token ou o database_id no notion.json")
    return {"token": token, "banco": banco}


def configurado() -> bool:
    try:
        _cfg()
        return True
    except NaoConfigurado:
        return False


def _cabecalho(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Notion-Version": VERSAO, "Content-Type": "application/json"}


def _erro(resp: httpx.Response) -> str:
    try:
        msg = resp.json().get("message", "")
    except ValueError:
        msg = ""
    if resp.status_code == 404:
        return "o Notion não achou a tabela (dê acesso à página Tasks para a integração Jarvis)"
    if resp.status_code == 401:
        return "o Notion recusou o token (confira o notion.json)"
    return f"Notion respondeu {resp.status_code}{': ' + msg if msg else ''}"


def _propriedades(token: str, banco: str) -> tuple[str, str, list[str], str, dict, str]:
    """Descobre o nome da coluna de título e da coluna de status (a sua tem um
    espaço no fim: "Status "), e as opções do status."""
    resp = httpx.get(f"{API}/databases/{banco}", headers=_cabecalho(token), timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(_erro(resp))
    props = resp.json().get("properties", {})
    titulo = next((n for n, p in props.items() if p.get("type") == "title"), "Name")
    status, opcoes, tipo, etapas = "", [], "select", {}
    for nome, p in props.items():
        if p.get("type") in ("select", "status") and nome.strip().lower() in ("status", "estado", "situação", "situacao"):
            status = nome
            cfg = p[p["type"]]
            opcoes = [o["name"] for o in cfg.get("options", [])]
            tipo = p["type"]
            # coluna do tipo "status" tem grupos: A fazer / Em andamento / Concluído
            ids = {o["id"]: o["name"] for o in cfg.get("options", []) if "id" in o}
            for g in cfg.get("groups", []):
                etapa = {"to_do": "fazer", "in_progress": "fazendo", "complete": "feito"}.get(
                    (g.get("name") or "").lower().replace(" ", "_"), None)
                if etapa is None:
                    nome_g = (g.get("name") or "").lower()
                    etapa = "feito" if "conclu" in nome_g or "complete" in nome_g else "fazendo" if "andamento" in nome_g or "progress" in nome_g else "fazer"
                for oid in g.get("option_ids", []):
                    if oid in ids:
                        etapas[ids[oid]] = etapa
            break
    prioridade = next((n for n, p in props.items() if p.get("type") == "select" and n.strip().lower() in ("priority", "prioridade")), "")
    return titulo, status, opcoes, tipo, etapas, prioridade


_esquema: dict = {}


def _esquema_do_banco(token: str, banco: str) -> dict:
    if banco not in _esquema:
        titulo, status, opcoes, tipo, etapas, prioridade = _propriedades(token, banco)
        _esquema[banco] = {"titulo": titulo, "status": status, "opcoes": opcoes, "tipo": tipo, "etapas": etapas, "prioridade": prioridade}
    return _esquema[banco]


def _texto_titulo(pagina: dict, coluna: str) -> str:
    partes = pagina.get("properties", {}).get(coluna, {}).get("title", [])
    return "".join(p.get("plain_text", "") for p in partes).strip() or "Sem título"


def _status(pagina: dict, coluna: str) -> str:
    p = pagina.get("properties", {}).get(coluna, {})
    valor = p.get(p.get("type", "select")) or {}
    return valor.get("name", "") if isinstance(valor, dict) else ""


def etapa_de(status: str, esq: dict) -> str:
    """"fazer", "fazendo" ou "feito" para um nome de status."""
    if status in esq.get("etapas", {}):
        return esq["etapas"][status]
    n = status.strip().lower()
    if n.startswith(NOMES_FEITO):
        return "feito"
    if n.startswith(NOMES_FAZENDO):
        return "fazendo"
    return "fazer"


def _opcao_da_etapa(etapa: str, esq: dict) -> str:
    return next((o for o in esq["opcoes"] if etapa_de(o, esq) == etapa), {"fazer": "Não iniciada", "fazendo": "Em andamento", "feito": "Concluído"}[etapa])


def listar() -> dict:
    cfg = _cfg()
    esq = _esquema_do_banco(cfg["token"], cfg["banco"])
    resp = httpx.post(f"{API}/databases/{cfg['banco']}/query", headers=_cabecalho(cfg["token"]),
                      json={"page_size": 100, "sorts": [{"timestamp": "created_time", "direction": "descending"}]}, timeout=20)
    if resp.status_code != 200:
        raise RuntimeError(_erro(resp))
    tarefas = []
    for pg in resp.json().get("results", []):
        if pg.get("archived") or pg.get("in_trash"):
            continue
        status = _status(pg, esq["status"]) if esq["status"] else ""
        prioridade = ""
        if esq.get("prioridade"):
            sel = pg.get("properties", {}).get(esq["prioridade"], {}).get("select") or {}
            prioridade = sel.get("name", "")
        tarefas.append({"id": pg["id"], "titulo": _texto_titulo(pg, esq["titulo"]), "status": status,
                        "etapa": etapa_de(status, esq), "prioridade": prioridade, "url": pg.get("url", "")})
    abertas = [t for t in tarefas if t["etapa"] != "feito"]
    # primeiro o que está em andamento, depois por prioridade (High > Medium > Low > sem)
    abertas.sort(key=lambda t: (t["etapa"] != "fazendo", PRIORIDADE.get(t["prioridade"].strip().lower(), 3)))
    return {
        "configurado": True,
        "tarefas": abertas,
        "contagem": {e: sum(1 for t in tarefas if t["etapa"] == e) for e in ("fazendo", "fazer", "feito")},
        "opcoes": esq["opcoes"],
    }


def proximo_status(atual: str, esq: dict) -> str:
    """A fazer -> Em andamento -> Concluído -> A fazer (com os nomes da sua tabela)."""
    seguinte = {"fazer": "fazendo", "fazendo": "feito", "feito": "fazer"}[etapa_de(atual, esq)]
    return _opcao_da_etapa(seguinte, esq)


def mudar_status(id_pagina: str, novo: str | None = None) -> dict:
    cfg = _cfg()
    if not re.fullmatch(r"[0-9a-fA-F-]{32,36}", id_pagina or ""):
        raise ValueError("id de tarefa inválido")
    esq = _esquema_do_banco(cfg["token"], cfg["banco"])
    if not esq["status"]:
        raise RuntimeError("A lista não tem uma coluna Status")
    if novo is None:
        resp = httpx.get(f"{API}/pages/{id_pagina}", headers=_cabecalho(cfg["token"]), timeout=15)
        if resp.status_code != 200:
            raise RuntimeError(_erro(resp))
        novo = proximo_status(_status(resp.json(), esq["status"]), esq)
    resp = httpx.patch(f"{API}/pages/{id_pagina}", headers=_cabecalho(cfg["token"]),
                       json={"properties": {esq["status"]: {esq["tipo"]: {"name": novo}}}}, timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(_erro(resp))
    return {"id": id_pagina, "status": novo, "etapa": etapa_de(novo, esq)}


def criar(titulo: str, status: str = "") -> dict:
    cfg = _cfg()
    titulo = titulo.strip()[:200]
    if not titulo:
        raise ValueError("Falta o nome da tarefa")
    esq = _esquema_do_banco(cfg["token"], cfg["banco"])
    props = {esq["titulo"]: {"title": [{"text": {"content": titulo}}]}}
    status = status or _opcao_da_etapa("fazer", esq)
    if esq["status"]:
        props[esq["status"]] = {esq["tipo"]: {"name": status}}
    resp = httpx.post(f"{API}/pages", headers=_cabecalho(cfg["token"]),
                      json={"parent": {"database_id": cfg["banco"]}, "properties": props}, timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(_erro(resp))
    return {"id": resp.json()["id"], "titulo": titulo, "status": status}


def diagnosticar() -> None:
    """Mostra o que a integração enxerga (sem mostrar o token)."""
    try:
        cfg = _cfg()
    except NaoConfigurado as erro:
        print("FALHA:", erro, f"({ARQ})")
        return
    cab = _cabecalho(cfg["token"])
    print(f"Token: {cfg['token'][:4]}…{cfg['token'][-3:]} ({len(cfg['token'])} caracteres)")
    print("database_id no notion.json:", cfg["banco"])
    r = httpx.get(f"{API}/users/me", headers=cab, timeout=15)
    print("1) Token válido?", "SIM" if r.status_code == 200 else f"NÃO ({r.status_code}: {r.text[:150]})")
    if r.status_code == 200:
        bot = r.json()
        print("   Integração:", bot.get("name"), "| workspace:", (bot.get("bot") or {}).get("workspace_name"))
    r = httpx.post(f"{API}/search", headers=cab, json={"page_size": 50}, timeout=20)
    if r.status_code == 200:
        itens = r.json().get("results", [])
        print(f"2) Páginas/bancos que a integração enxerga: {len(itens)}")
        for it in itens:
            if it.get("object") == "database":
                nome = "".join(t.get("plain_text", "") for t in it.get("title", []))
            else:
                props = it.get("properties", {})
                tit = next((p for p in props.values() if p.get("type") == "title"), {})
                nome = "".join(t.get("plain_text", "") for t in tit.get("title", []))
            print(f"   - {it.get('object'):9} {it['id'].replace('-', '')}  {nome or '(sem título)'}")
    else:
        print("2) Busca falhou:", r.status_code, r.text[:150])
    r = httpx.get(f"{API}/databases/{cfg['banco']}", headers=cab, timeout=15)
    print("3) Acessa a Lista de tarefas?", "SIM" if r.status_code == 200 else f"NÃO ({r.status_code}: {r.json().get('message', '')[:200]})")


if __name__ == "__main__":
    import sys
    if "--diagnosticar" in sys.argv:
        diagnosticar()
