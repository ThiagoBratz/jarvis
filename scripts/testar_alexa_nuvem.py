"""Testes da Alexa na nuvem (alexa_nuvem/lambda), sem precisar da Amazon.

Parte 1 (sempre): dados falsos, Gemini falso, ponte falsa. Confere todas as
intenções, o modo conversa, o "bom dia" com PC ligado e desligado, a pergunta
que demora, a segurança (skill e usuário) e a leitura de RSS e iCal.

Parte 2 (com --real, no PC): monta os segredos de verdade a partir de
~/.openjarvis/connectors e chama clima, agenda, notícias, e-mail e Gemini de
verdade, medindo o tempo (a Alexa desiste depois de ~8 s). Se o JARVIS
estiver ligado, testa também a ponte até o monitor.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from concurrent.futures import Future
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "alexa_nuvem" / "lambda"), str(RAIZ)]

SKILL, USUARIO = "amzn1.ask.skill.teste", "amzn1.ask.account.thiago"
falsos = {"skill_id": SKILL, "user_id": USUARIO, "gemini": {"api_key": "x"},
          "ponte": {"url": "https://exemplo.ngrok-free.dev/ponte", "token": "t"}}
arq = Path(tempfile.mkdtemp()) / "segredos.json"
arq.write_text(json.dumps(falsos), encoding="utf-8")
os.environ["JARVIS_SEGREDOS"] = str(arq)

import lambda_function as lf  # noqa: E402
import fontes  # noqa: E402
import gemini  # noqa: E402
import ponte  # noqa: E402

ok = falhas = 0


def confere(nome: str, condicao: bool, detalhe: str = "") -> None:
    global ok, falhas
    if condicao:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas += 1
        print(f"  FALHA {nome}  {detalhe}")


def evento(tipo="IntentRequest", intent=None, slots=None, atributos=None, skill=SKILL, usuario=USUARIO, sessao="s1"):
    pedido = {"type": tipo, "timestamp": "2026-12-18T10:00:00Z"}
    if intent:
        pedido["intent"] = {"name": intent, "slots": {k: {"name": k, "value": v} for k, v in (slots or {}).items()}}
    return {"version": "1.0",
            "session": {"sessionId": sessao, "application": {"applicationId": skill},
                        "user": {"userId": usuario}, "attributes": atributos or {}},
            "context": {"System": {"application": {"applicationId": skill}, "user": {"userId": usuario}}},
            "request": pedido}


def fala(r: dict) -> str:
    return r.get("response", {}).get("outputSpeech", {}).get("text", "")


def titulo(r: dict) -> str:
    return r.get("response", {}).get("card", {}).get("title", "")


# ------------------------------------------------------------- parte 1
def parte_1() -> None:
    print("=== Parte 1: dados falsos ===")
    clima = {"configurado": True, "cidade": "Porto Alegre", "temperatura": 30, "descricao": "nuvens dispersas",
             "previsao": [{"temperatura": 28, "chuva": 10}, {"temperatura": 31, "chuva": 40}]}
    agenda = {"configurado": True,
              "hoje": [{"titulo": "Corrida", "inicio": "07:00", "fim": "08:00", "dia_todo": False, "agora": False}],
              "amanha": [{"titulo": "Aula", "inicio": "14:00", "fim": "15:00", "dia_todo": False, "agora": False}],
              "dias": []}
    email = {"configurado": True, "total_nao_lidos": 2,
             "mensagens": [{"remetente": "Nubank", "assunto": "Fatura", "hora": "09:00"},
                           {"remetente": "Alura", "assunto": "Curso novo", "hora": "08:00"}]}
    noticias = {"noticias": [{"titulo": f"Manchete {i}", "fonte": "X", "hora": "10:00"} for i in range(5)]}
    fontes.clima = lambda cfg: clima
    fontes.agenda = lambda cfg: agenda
    fontes.email = lambda cfg: email
    fontes.noticias = lambda cfg: noticias

    recados: list = []
    pc = {"ligado": False, "tela": True}

    def ponte_falsa(cfg, tipo, timeout=1.5, **dados):
        recados.append((tipo, dados))
        return {"ok": True, "tela_aberta": pc["tela"]} if pc["ligado"] else None
    ponte.enviar = ponte_falsa

    respostas_ia = {"atraso": 0.0, "erro": None}

    def gemini_falso(cfg, prompt, max_tokens=200, temperatura=0.4, timeout=5.5):
        time.sleep(respostas_ia["atraso"])
        if respostas_ia["erro"]:
            raise gemini.ErroGemini(respostas_ia["erro"])
        if "e-mails" in prompt:
            return "Tem fatura do banco e curso novo."
        return "**A Mona Lisa** foi pintada por Leonardo da Vinci."
    gemini.perguntar = gemini_falso
    # a pergunta livre passa pelo cérebro, que conversa com histórico e ferramentas
    gemini.conversar = lambda cfg, sistema, mensagens, ferramentas, max_tokens=400, timeout=5.5: {
        "texto": gemini_falso(cfg, mensagens[-1]["texto"]), "chamada": None}

    r = lf.lambda_handler(evento("LaunchRequest"))
    confere("abrir o Jarvis: modo conversa", r["response"]["shouldEndSession"] is False and r["sessionAttributes"]["conversa"])
    confere("abrir o Jarvis: avisa o monitor", recados and recados[-1] == ("cena", {"nome": "chamado"}))

    r = lf.lambda_handler(evento(intent="ClimaIntent"))
    confere("clima: frase com dados", "30 graus em Porto Alegre" in fala(r) and "40% de chance" in fala(r), fala(r))
    confere("clima: título do card", titulo(r) == "30° · nuvens dispersas", titulo(r))

    r = lf.lambda_handler(evento(intent="AgendaIntent"))
    confere("agenda hoje", "Corrida às 7h" in fala(r), fala(r))
    from datetime import date, timedelta
    amanha = (date.today() + timedelta(days=1)).isoformat()
    r = lf.lambda_handler(evento(intent="AgendaIntent", slots={"dia": amanha}))
    confere("agenda amanhã (slot de data)", "Amanhã você tem Aula às 14h" in fala(r), fala(r))

    r = lf.lambda_handler(evento(intent="EmailIntent"))
    confere("e-mail: contagem dos dados + resumo do Gemini",
            "2 e-mails não lidos" in fala(r) and "fatura do banco" in fala(r), fala(r))

    r = lf.lambda_handler(evento(intent="NoticiasIntent"))
    confere("notícias: 3 manchetes", "Manchete 2" in fala(r) and "Manchete 3" not in fala(r), fala(r))

    r = lf.lambda_handler(evento(intent="HoraIntent"))
    from datetime import datetime, timezone
    hora_brasilia = (datetime.now(timezone.utc) - timedelta(hours=3)).hour
    confere("hora no fuso de Brasília", f"{hora_brasilia} hora" in fala(r) or "meia-noite" in fala(r) or "meio-dia" in fala(r), fala(r))

    r = lf.lambda_handler(evento(intent="ResumoIntent"))
    t = fala(r)
    confere("resumo do dia: saudação, clima, agenda, e-mail e notícias",
            all(x in t for x in ("Thiago", "30 graus", "Corrida", "2 e-mails", "Manchete 0")), t)

    pc["ligado"] = False
    recados.clear()
    r = lf.lambda_handler(evento(intent="BomDiaIntent"))
    confere("bom dia com PC DESLIGADO: Alexa fala o briefing", "30 graus" in fala(r) and "Corrida" in fala(r), fala(r))
    confere("bom dia: tentou a ponte", recados and recados[0][0] == "bom_dia")

    pc["ligado"], pc["tela"] = True, False
    r = lf.lambda_handler(evento(intent="BomDiaIntent"))
    confere("bom dia com PC LIGADO e tela fechada: abre no monitor", "Abrindo o JARVIS no monitor" in fala(r), fala(r))
    pc["tela"] = True
    r = lf.lambda_handler(evento(intent="BomDiaIntent"))
    confere("bom dia com PC LIGADO e tela aberta", "briefing no monitor" in fala(r), fala(r))
    pc["ligado"] = False

    r = lf.lambda_handler(evento(intent="PerguntaQuemIntent", slots={"pergunta": "pintou a Mona Lisa"}))
    confere("pergunta livre vai pro Gemini (sem markdown)", fala(r) == "A Mona Lisa foi pintada por Leonardo da Vinci.", fala(r))
    confere("pergunta livre: aparece no monitor", any(d.get("nome") == "resposta" and d.get("pergunta") == "quem pintou a Mona Lisa"
                                                     for _, d in recados), str(recados[-1:]))

    r = lf.lambda_handler(evento(intent="PerguntaIntent", slots={"pergunta": "como tá o tempo"}))
    confere("pergunta sobre clima vai pros dados, não pra IA", "30 graus" in fala(r), fala(r))
    r = lf.lambda_handler(evento(intent="PerguntaIntent", slots={"pergunta": "o que eu tenho amanhã"}))
    confere("pergunta sobre agenda vai pros dados", "Aula" in fala(r), fala(r))
    r = lf.lambda_handler(evento(intent="PerguntaIntent", slots={"pergunta": "que horas são"}))
    confere("pergunta de hora vai pro relógio", fala(r).startswith("Agora"), fala(r))

    lf.LIMITE_IA = 0.3
    respostas_ia["atraso"] = 0.6
    r = lf.lambda_handler(evento(intent="PerguntaIntent", slots={"pergunta": "qual a capital da Mongólia"}, sessao="s9"))
    confere("pergunta demorada: 'ainda tô pensando'", "Ainda tô pensando" in fala(r) and r["response"]["shouldEndSession"] is False, fala(r))
    confere("pergunta demorada: guarda a pergunta na sessão", r.get("sessionAttributes", {}).get("pendente") == "qual a capital da Mongólia")
    time.sleep(0.5)
    r = lf.lambda_handler(evento(intent="AMAZON.YesIntent", sessao="s9", atributos=r["sessionAttributes"]))
    confere("'sim' entrega a resposta (mesma Lambda)", "Leonardo" in fala(r), fala(r))
    lf._pendentes.clear()
    respostas_ia["atraso"] = 0.0
    r = lf.lambda_handler(evento(intent="AMAZON.YesIntent", sessao="s10", atributos={"pendente": "qual a capital"}))
    confere("'sim' em outra Lambda pergunta de novo", "Leonardo" in fala(r), fala(r))
    lf.LIMITE_IA = 5.0

    respostas_ia["erro"] = "HTTP 429"
    r = lf.lambda_handler(evento(intent="PerguntaIntent", slots={"pergunta": "me conta uma piada"}))
    confere("cota do Gemini acabou: avisa", "cota grátis" in fala(r), fala(r))
    respostas_ia["erro"] = None

    r = lf.lambda_handler(evento(intent="ClimaIntent", atributos={"conversa": True}))
    confere("modo conversa: sessão continua aberta", r["response"]["shouldEndSession"] is False and r["sessionAttributes"]["conversa"])
    recados.clear()
    r = lf.lambda_handler(evento(intent="AMAZON.StopIntent", atributos={"conversa": True}))
    confere("parar: encerra e volta a tela pro início", r["response"]["shouldEndSession"] is True
            and ("cena", {"nome": "inicio"}) in recados)

    r = lf.lambda_handler(evento(intent="IntentQueNaoExiste"))
    confere("intenção desconhecida: pede pra repetir", "repetir" in fala(r))

    try:
        lf.lambda_handler(evento(intent="ClimaIntent", skill="amzn1.ask.skill.outra"))
        confere("skill estranha é recusada", False)
    except PermissionError:
        confere("skill estranha é recusada", True)
    r = lf.lambda_handler(evento(intent="ClimaIntent", usuario="amzn1.ask.account.outro"))
    confere("usuário estranho é recusado", "pessoal" in fala(r), fala(r))
    r = lf.lambda_handler({"session": {"sessionId": "alexa-lambda-availability"}, "request": {"type": "LaunchRequest"}})
    confere("teste de disponibilidade da Amazon", r == {"version": "1.0", "response": {}})

    # fonte fora do ar
    def quebra(cfg):
        raise fontes.FonteIndisponivel("HTTP 500")
    fontes.agenda = quebra
    r = lf.lambda_handler(evento(intent="AgendaIntent"))
    confere("agenda fora do ar: mensagem amigável", "Não consegui abrir sua agenda" in fala(r), fala(r))
    r = lf.lambda_handler(evento(intent="ResumoIntent"))
    confere("resumo do dia sem agenda: fala o resto", "30 graus" in fala(r) and "Corrida" not in fala(r), fala(r))

    # leitura de RSS de verdade (formato da Agência Brasil / Tecnoblog)
    import importlib
    importlib.reload(fontes)
    agora = datetime.now(timezone.utc)
    from email.utils import format_datetime
    rss = f"""<?xml version="1.0"?><rss><channel>
      <item><title>Notícia nova</title><pubDate>{format_datetime(agora)}</pubDate></item>
      <item><title>Notícia velha</title><pubDate>{format_datetime(agora - timedelta(days=3))}</pubDate></item>
    </channel></rss>""".encode()
    itens = fontes.ler_feed(rss, "Teste")
    confere("RSS: lê títulos e datas", [i["titulo"] for i in itens] == ["Notícia nova", "Notícia velha"])
    atom = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom ok</title>
      <updated>{agora.strftime('%Y-%m-%dT%H:%M:%SZ')}</updated></entry></feed>""".encode()
    confere("Atom: lê também", fontes.ler_feed(atom, "A")[0]["titulo"] == "Atom ok")
    fontes._baixar = lambda url, timeout=4.0: rss
    n = fontes.noticias({"feeds": [{"name": "Teste", "url": "https://x"}]})
    confere("notícias: só as das últimas 24 h", [i["titulo"] for i in n["noticias"]] == ["Notícia nova"], str(n))

    # iCal com evento recorrente (a mesma função do Hub)
    from hub import agenda_ics
    hoje = datetime.now().astimezone()
    ics = f"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:1
SUMMARY:Treino
DTSTART:{(hoje + timedelta(days=1)).strftime('%Y%m%d')}T190000
DTEND:{(hoje + timedelta(days=1)).strftime('%Y%m%d')}T200000
RRULE:FREQ=DAILY;COUNT=3
END:VEVENT
END:VCALENDAR
"""
    dias = agenda_ics.eventos_do_ics(ics)
    confere("iCal: evento recorrente amanhã às 19h", dias["amanha"] and dias["amanha"][0]["inicio"] == "19:00", str(dias["amanha"]))


# ------------------------------------------------------------- parte 2
def parte_2() -> None:
    print("\n=== Parte 2: de verdade (internet) ===")
    sys.path.insert(0, str(RAIZ / "scripts"))
    import importlib

    # a parte 1 trocou funções por versões falsas: recarrega os módulos de verdade antes
    for modulo in ("fontes", "gemini", "ponte"):
        importlib.reload(sys.modules[modulo])
    import empacotar_alexa_nuvem as emp
    s, avisos = emp.montar_segredos(testar_gemini=True)
    for aviso in avisos:
        print(f"  ! {aviso}")
    arq.write_text(json.dumps(s), encoding="utf-8")
    for modulo in ("fontes", "gemini", "ponte", "lambda_function"):
        importlib.reload(sys.modules[modulo])
    lf2 = sys.modules["lambda_function"]
    lf2._segredos = None
    usuario = s.get("user_id") or USUARIO

    def chamar(nome, intent, slots=None, limite=7.0):
        inicio = time.monotonic()
        r = lf2.lambda_handler(evento(intent=intent, slots=slots, skill=s.get("skill_id") or SKILL, usuario=usuario))
        seg = time.monotonic() - inicio
        confere(f"{nome} em {seg:.1f} s", seg < limite and fala(r) != "", fala(r))
        print(f"         \"{fala(r)[:200]}\"  [card: {titulo(r)}]")
        return r

    chamar("clima", "ClimaIntent")
    chamar("agenda hoje", "AgendaIntent")
    chamar("notícias", "NoticiasIntent")
    chamar("e-mail", "EmailIntent")
    chamar("resumo do dia", "ResumoIntent")
    chamar("pergunta livre (Gemini)", "PerguntaQuemIntent", {"pergunta": "descobriu o Brasil"})
    chamar("pergunta livre 2 (Gemini quente)", "PerguntaPorQueIntent", {"pergunta": "o céu é azul"})

    url = s.get("ponte", {}).get("url")
    if url:
        local = dict(s["ponte"], url="http://127.0.0.1:8081/ponte")
        r = sys.modules["ponte"].enviar(local, "cena", nome="inicio")
        if r is None:
            print("  --   ponte local: o JARVIS não está ligado (ou reinicie para ler o token novo)")
        else:
            confere("ponte local (127.0.0.1:8081) aceita o token", r.get("ok") is True, str(r))
        r = sys.modules["ponte"].enviar(dict(s["ponte"], token="errado"), "cena", nome="inicio", timeout=5)
        confere("ponte pelo túnel recusa token errado", r is None)


# ------------------------------------------------------------- parte 3
def parte_3() -> None:
    """A porta HTTP da Vercel (api/alexa.py) num servidor local de verdade."""
    print("\n=== Parte 3: porta da Vercel (api/alexa.py) ===")
    import importlib
    import threading
    import urllib.error
    import urllib.request
    from http.server import HTTPServer

    sys.path.insert(0, str(RAIZ / "api"))
    import alexa as porta
    lf3 = sys.modules["lambda_function"]
    importlib.reload(sys.modules["fontes"])
    fontes_ = sys.modules["fontes"]
    fontes_.clima = lambda cfg: {"configurado": True, "cidade": "Porto Alegre", "temperatura": 25,
                                 "descricao": "céu limpo", "previsao": []}
    sys.modules["ponte"].enviar = lambda *a, **k: None
    lf3._segredos = dict(falsos)

    servidor = HTTPServer(("127.0.0.1", 0), porta.handler)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{servidor.server_port}/api/alexa"

    def post(corpo: bytes, cabecalhos: dict | None = None):
        pedido = urllib.request.Request(url, data=corpo, method="POST", headers=cabecalhos or {})
        try:
            with urllib.request.urlopen(pedido, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as erro:
            return erro.code, {}

    with urllib.request.urlopen(url, timeout=5) as r:
        confere("GET mostra que está no ar (sem segredos)", json.loads(r.read()) == {"jarvis": "online", "configurado": True})
    corpo = json.dumps(evento(intent="ClimaIntent")).encode()
    codigo, _ = post(corpo)
    confere("pedido sem assinatura da Amazon é recusado (400)", codigo == 400, str(codigo))
    codigo, _ = post(corpo, {"SignatureCertChainUrl": "https://evil.com/echo.api/cert.pem", "Signature-256": "abc"})
    confere("certificado fora da Amazon é recusado (400)", codigo == 400, str(codigo))
    codigo, _ = post(b"x" * 70000)
    confere("pedido gigante é recusado (413)", codigo == 413, str(codigo))

    porta.VERIFICAR_ASSINATURA = False   # simula que a assinatura passou
    codigo, r = post(corpo)
    confere("pedido válido responde o clima", codigo == 200 and "25 graus" in fala(r), f"{codigo} {fala(r)}")
    codigo, _ = post(json.dumps(evento(intent="ClimaIntent", skill="amzn1.ask.skill.outra")).encode())
    confere("skill estranha é recusada (403)", codigo == 403, str(codigo))
    codigo, _ = post(b"isso nao e json")
    confere("corpo inválido é recusado (400)", codigo == 400, str(codigo))
    porta.VERIFICAR_ASSINATURA = True
    servidor.shutdown()

    os.environ["JARVIS_SEGREDOS"] = json.dumps({"skill_id": "abc"})
    lf3._segredos = None
    confere("segredos lidos direto da variável de ambiente (Vercel)", lf3.segredos() == {"skill_id": "abc"})
    os.environ["JARVIS_SEGREDOS"] = str(arq)
    lf3._segredos = None


if __name__ == "__main__":
    parte_1()
    parte_3()
    if "--real" in sys.argv:
        try:
            parte_2()
        except SystemExit as erro:
            print(f"\n{erro}")
            falhas += 1
    print(f"\nResultado: {ok} OK, {falhas} falha(s)")
    sys.exit(1 if falhas else 0)
