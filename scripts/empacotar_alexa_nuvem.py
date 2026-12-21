"""Prepara os segredos da Alexa na nuvem (Vercel): dist/JARVIS_SEGREDOS.txt

O código vai para a Vercel pelo GitHub (a cada git push). As chaves NÃO vão:
este script junta as de ~/.openjarvis/connectors (clima, agenda, e-mail,
Gemini, ponte) num JSON de uma linha só, para colar na variável de ambiente
JARVIS_SEGREDOS do projeto na Vercel. O arquivo fica em dist/, que o
.gitignore ignora, e o .bat ainda copia o valor para a área de transferência.

Também escolhe o modelo do Gemini: pergunta à API quais modelos a sua chave
pode usar, testa o escolhido e grava o nome em segredos.json.

Uso:  scripts\\empacotar-alexa-nuvem.bat (ou preparar-etapa32.bat)
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import unquote

RAIZ = Path(__file__).resolve().parent.parent
CONECTORES = Path.home() / ".openjarvis" / "connectors"
PASTA_LAMBDA = RAIZ / "alexa_nuvem" / "lambda"
DESTINO = RAIZ / "dist" / "JARVIS_SEGREDOS.txt"
API_GEMINI = "https://generativelanguage.googleapis.com/v1beta"


def ler(nome: str) -> dict:
    caminho = CONECTORES / nome
    if not caminho.exists():
        return {}
    try:
        return json.loads(caminho.read_text(encoding="utf-8-sig"))
    except ValueError:
        print(f"  ATENÇÃO: {caminho} não é um JSON válido")
        return {}


def _preenchido(valor) -> bool:
    texto = str(valor or "").strip()
    return bool(texto) and "COLE" not in texto.upper()


# ---------------------------------------------------------------- Gemini
def _pedir(caminho: str, chave: str, corpo: dict | None = None, timeout: float = 20):
    pedido = urllib.request.Request(
        f"{API_GEMINI}/{caminho}", data=json.dumps(corpo).encode() if corpo else None,
        method="POST" if corpo else "GET",
        headers={"Content-Type": "application/json", "x-goog-api-key": chave},
    )
    with urllib.request.urlopen(pedido, timeout=timeout) as resp:
        return json.loads(resp.read())


def _nota(nome: str) -> tuple:
    """Ordem de preferência: alias "latest" do flash-lite, depois a versão mais nova."""
    versao = tuple(int(n) for n in re.findall(r"\d+", nome.split("-flash")[0])) or (0,)
    return (nome == "gemini-flash-lite-latest", "lite" in nome, nome == "gemini-flash-latest", versao)


def modelos_disponiveis(chave: str) -> list[str]:
    dados = _pedir("models?pageSize=200", chave)
    nomes = []
    for m in dados.get("models", []):
        nome = m.get("name", "").removeprefix("models/")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if "flash" not in nome or re.search(r"image|tts|live|audio|embed|exp|preview|thinking|8b", nome):
            continue
        nomes.append(nome)
    return sorted(nomes, key=_nota, reverse=True)


def escolher_modelo(chave: str) -> dict:
    """Testa os candidatos até um responder. Devolve {"modelo", "pensar", "segundos"}."""
    sys.path.insert(0, str(PASTA_LAMBDA))
    import gemini  # alexa_nuvem/lambda/gemini.py

    try:
        candidatos = modelos_disponiveis(chave)
    except Exception as erro:  # noqa: BLE001
        raise SystemExit(f"  ERRO: não consegui listar os modelos do Gemini ({type(erro).__name__}: "
                         f"{getattr(erro, 'code', '')}). Confira a chave com configurar-gemini.bat.") from None
    if not candidatos:
        raise SystemExit("  ERRO: a sua chave não tem nenhum modelo Flash disponível.")
    print(f"  Modelos Flash disponíveis: {', '.join(candidatos[:6])}")
    for modelo in candidatos[:5]:
        gemini._funcionou.clear()
        inicio = time.monotonic()
        try:
            texto = gemini.perguntar({"api_key": chave, "modelo": modelo}, "Responda só com a palavra: pronto",
                                     max_tokens=20, timeout=15)
        except gemini.ErroGemini as erro:
            print(f"  {modelo}: não deu ({erro})")
            continue
        segundos = time.monotonic() - inicio
        if gemini._funcionou.get("modelo") != modelo:
            continue
        print(f"  Escolhido: {modelo} (respondeu \"{texto[:30]}\" em {segundos:.1f} s)")
        return {"modelo": modelo, "pensar": gemini._funcionou.get("pensar", "level"), "segundos": round(segundos, 2)}
    raise SystemExit("  ERRO: nenhum modelo do Gemini respondeu. Veja a mensagem acima.")


# -------------------------------------------------------------- segredos
def montar_segredos(testar_gemini: bool = True) -> tuple[dict, list[str]]:
    avisos: list[str] = []
    s: dict = {}

    alexa = ler("alexa.json")
    if not alexa.get("ponte_token"):           # token novo da ponte nuvem -> PC
        alexa["ponte_token"] = secrets.token_urlsafe(32)
        caminho = CONECTORES / "alexa.json"
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(alexa, ensure_ascii=False, indent=2), encoding="utf-8")
        avisos.append("token da ponte criado no alexa.json (reinicie o JARVIS no PC para valer)")
    s["skill_id"] = alexa.get("skill_id", "")
    s["user_id"] = alexa.get("user_id", "")
    if not s["skill_id"]:
        avisos.append("FALTA skill_id no alexa.json")
    dominio = str(alexa.get("ngrok_dominio", "")).strip()
    s["ponte"] = {"url": f"https://{dominio}/ponte" if dominio else "", "token": alexa["ponte_token"]}
    if not dominio:
        avisos.append("sem ngrok_dominio: a ponte com o monitor fica desligada")

    g = ler("gemini.json")
    chave = str(g.get("api_key", "")).strip()
    if not _preenchido(chave):
        raise SystemExit("  ERRO: falta a chave do Gemini. Rode scripts\\configurar-gemini.bat primeiro.")
    s["gemini"] = {"api_key": chave}
    if testar_gemini:
        s["gemini"].update(escolher_modelo(chave))
    elif g.get("modelo"):
        s["gemini"]["modelo"] = g["modelo"]

    clima = ler("weather.json")
    if _preenchido(clima.get("api_key")):
        s["clima"] = {"api_key": clima["api_key"], "location": clima.get("location", "Porto Alegre,BR")}
    else:
        avisos.append("sem chave do clima (weather.json)")

    agenda = ler("agenda.json")
    if str(agenda.get("ics_url", "")).startswith("https://"):
        s["agenda"] = {"ics_url": agenda["ics_url"]}
    else:
        avisos.append("sem link da agenda (agenda.json)")

    email = ler("email.json")
    if _preenchido(email.get("usuario")) and _preenchido(email.get("senha_app")):
        s["email"] = {k: email[k] for k in ("usuario", "senha_app", "filtro", "max") if k in email}
    else:
        avisos.append("sem e-mail (email.json): a Alexa vai dizer que não está configurado")

    # Etapa 5: cérebro único (memória, app do iPhone, agenda com escrita e Notion)
    memoria = ler("memoria.json")
    if str(memoria.get("url", "")).startswith(("postgres://", "postgresql://")):
        s["memoria"] = {"url": memoria["url"]}
    else:
        avisos.append("sem memória (memoria.json): rode etapa5.bat")
    token_pc = str(ler("nuvem.json").get("token", ""))
    if token_pc:                               # na nuvem fica só o hash, nunca a chave do PC
        s["nuvem"] = {"pc_hash": hashlib.sha256(token_pc.encode()).hexdigest()}
    servico = ler("google_servico.json")
    if servico.get("private_key"):
        achou = re.search(r"/calendar/ical/([^/]+)/", str(agenda.get("ics_url", "")))
        calendario = agenda.get("calendar_id") or (unquote(achou.group(1)) if achou else "")
        s["google"] = {"calendar_id": calendario, "servico": {k: servico[k] for k in ("client_email", "private_key")}}
        if not calendario:
            avisos.append("não achei o id da agenda no agenda.json")
    else:
        avisos.append("sem conta de serviço do Google: pelo celular e pela Alexa a agenda fica só para leitura")
    notion = ler("notion.json")
    if _preenchido(notion.get("token")):
        s["notion"] = {k: notion[k] for k in ("token", "database_id") if k in notion}
    else:
        avisos.append("sem Notion (notion.json)")

    feeds = ler("news_rss.json") or json.loads((RAIZ / "config" / "news_rss.json").read_text(encoding="utf-8"))
    s["noticias"] = {"feeds": feeds.get("feeds", [])}
    return s, avisos


def empacotar(s: dict) -> Path:
    """Grava o JSON numa linha só, só com caracteres ASCII (cola sem estragar acentos)."""
    DESTINO.parent.mkdir(exist_ok=True)
    DESTINO.write_text(json.dumps(s, ensure_ascii=True, separators=(",", ":")), encoding="ascii")
    return DESTINO


def main() -> None:
    print("=== Preparando os segredos da Alexa na nuvem ===\n")
    s, avisos = montar_segredos()
    destino = empacotar(s)
    print("\nConfigurado:")
    for nome in ("clima", "agenda", "email", "noticias", "gemini", "memoria", "nuvem", "google", "notion"):
        print(f"  {'OK ' if s.get(nome) else '-- '} {nome}")
    print(f"  {'OK ' if s['ponte']['url'] else '-- '} ponte com o monitor")
    for aviso in avisos:
        print(f"  ! {aviso}")
    print(f"\nSegredos prontos: {destino}  ({destino.stat().st_size} bytes, NÃO vai para o GitHub)")
    print("Na Vercel: Settings > Environment Variables > nome JARVIS_SEGREDOS > cole o valor > Save > Redeploy.")


if __name__ == "__main__":
    main()
