"""JARVIS na Alexa, rodando na nuvem (função Python da Vercel, plano grátis).

Segue o formato de uma AWS Lambda (lambda_handler(evento, contexto)): na
Vercel quem chama é api/alexa.py, depois de conferir a assinatura da Amazon.
Se um dia for para uma Lambda própria, este arquivo vai sem mudança.

É a versão "sem PC" do hub/alexa.py: as mesmas intenções, as mesmas frases
(hub/frases.py) e a mesma regra de "o que é dado e o que é pergunta"
(hub/comandos.py). O que muda:

- os dados vêm direto da internet (fontes.py) em vez do Hub no PC
- a pergunta livre vai para o Gemini (gemini.py) em vez do qwen local
- o monitor é opcional: se o PC estiver ligado, a ponte (ponte.py) acende a
  cena na tela; se estiver desligado, a Alexa responde sozinha

Segurança: api/alexa.py só chama esta função depois de conferir a assinatura
da Amazon (hub/verificacao.py). Aqui ainda se confere o ID da skill e o seu ID
de usuário, gravados nos segredos.

Princípio do projeto mantido: número, data e horário vêm dos dados, nunca da
IA. O Gemini só responde perguntas livres e resume os assuntos dos e-mails.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Atrasou  # no Python 3.10 ou antes não é o TimeoutError comum
from datetime import date, datetime, timedelta
import sys
from pathlib import Path
from typing import Any

# A Lambda roda em UTC. Fuso de Brasília (UTC-3, sem horário de verão desde 2019)
# escrito no formato POSIX, que funciona mesmo sem o banco de fusos instalado.
# Precisa vir antes de qualquer datetime.now(): hora, saudação e agenda dependem dele.
os.environ["TZ"] = "<-03>3"
if hasattr(time, "tzset"):  # não existe no Windows (nos testes do PC o fuso já é o local)
    time.tzset()

sys.path.append(str(Path(__file__).resolve().parents[2]))   # raiz do repositório (hub/ e cerebro/)

import fontes  # noqa: E402
import gemini  # noqa: E402
import ponte  # noqa: E402
from cerebro import nucleo  # noqa: E402  (o cérebro único: memória e especialistas)
from hub import comandos, correio, frases, ia  # noqa: E402  (os mesmos arquivos do Hub)

log = logging.getLogger()
log.setLevel(logging.INFO)

LIMITE_DADOS = 4.0      # a Alexa desiste se a resposta inteira demorar mais de ~8 s
LIMITE_IA = 5.5
LIMITE_PONTE = 1.5
TITULO_CARD = "J.A.R.V.I.S."

_grupo = ThreadPoolExecutor(max_workers=12)   # buscas em paralelo (reaproveitado na Lambda quente)
_segredos: dict | None = None
_recados: list = []                           # avisos para o PC deste pedido
_pendentes: dict[str, tuple[str, Any]] = {}   # sessão -> (pergunta, resposta da IA em andamento)


def segredos() -> dict:
    """Chaves e links (clima, agenda, e-mail, Gemini, ponte). O arquivo é montado
    no PC por scripts/empacotar_alexa_nuvem.py e NUNCA vai para o GitHub."""
    global _segredos
    if _segredos is None:
        # Na Vercel: o próprio JSON na variável de ambiente JARVIS_SEGREDOS.
        # Nos testes: o caminho de um arquivo (ou segredos.json ao lado deste).
        valor = os.environ.get("JARVIS_SEGREDOS", "").strip()
        try:
            if valor.startswith("{"):
                _segredos = json.loads(valor)
            else:
                caminho = valor or Path(__file__).with_name("segredos.json")
                _segredos = json.loads(Path(caminho).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.error("segredos não encontrados ou inválidos (JARVIS_SEGREDOS)")
            _segredos = {}
    return _segredos


# ------------------------------------------------------------- respostas
def resposta(texto: str, fim: bool = True, reprompt: str | None = None, card: bool = True,
             titulo: str = TITULO_CARD) -> dict:
    """Formato de resposta da Alexa. O Echo Spot (2024) mostra só o TÍTULO do
    card na tela redonda, então o título leva o resumo."""
    corpo: dict[str, Any] = {
        "outputSpeech": {"type": "PlainText", "text": texto},
        "shouldEndSession": fim,
    }
    if card:
        corpo["card"] = {"type": "Simple", "title": titulo[:40], "content": texto}
    if reprompt:
        corpo["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return {"version": "1.0", "response": corpo}


def _esperar(futuro, limite: float):
    """Espera um resultado por até `limite` segundos; erro ou demora viram None."""
    try:
        return futuro.result(timeout=max(0.05, limite))
    except Exception as erro:  # noqa: BLE001
        log.warning("dado indisponível: %s %s", type(erro).__name__, erro)
        return None


def buscar(fonte: str, limite: float = LIMITE_DADOS):
    funcao = getattr(fontes, fonte)
    return _esperar(_grupo.submit(funcao, segredos().get(fonte, {})), limite)


def mostrar_no_monitor(cena: str, **dados) -> None:
    """Se o PC estiver ligado, a tela mostra a cena enquanto a Alexa fala."""
    _recados.append(_grupo.submit(ponte.enviar, segredos().get("ponte", {}), "cena", nome=cena, **dados))


def _terminar_recados(limite: float = LIMITE_PONTE) -> None:
    """A Lambda "congela" depois de responder: espera os recados saírem (rápido se o PC estiver desligado)."""
    prazo = time.monotonic() + limite
    for futuro in _recados:
        _esperar(futuro, prazo - time.monotonic())
    _recados.clear()


def _valor_slot(intent: dict, nome: str) -> str:
    return str(((intent.get("slots") or {}).get(nome) or {}).get("value") or "").strip()


def _id_sessao(evento: dict) -> str:
    return str((evento.get("session") or {}).get("sessionId", ""))


# ----------------------------------------------------------- intenções
def _dia_do_slot(valor: str) -> str:
    """O slot "dia" é AMAZON.DATE ("2026-12-20", ou "2026-W51-WE" para fim de semana)."""
    valor = (valor or "").strip()
    hoje = date.today()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        alvo = date.fromisoformat(valor)
    elif valor.endswith("-WE"):
        alvo = hoje + timedelta(days=(5 - hoje.weekday()) % 7)
    elif valor:
        return comandos.dia_pedido(valor)
    else:
        return "hoje"
    if alvo <= hoje:
        return "hoje"
    return "amanha" if alvo == hoje + timedelta(days=1) else alvo.isoformat()


def agenda(intent: dict, evento: dict) -> dict:
    dia = _dia_do_slot(_valor_slot(intent, "dia"))
    dados = buscar("agenda")
    if not dados:
        return resposta("Não consegui abrir sua agenda agora. Tenta de novo daqui a pouco.")
    if not dados.get("configurado"):
        return resposta("A agenda ainda não está configurada no JARVIS.")
    mostrar_no_monitor("agenda", dia=dia)
    return resposta(frases.frase_agenda(dados, dia), titulo=frases.titulo_agenda(dados, dia))


def clima(intent: dict, evento: dict) -> dict:
    dados = buscar("clima")
    if not dados:
        return resposta("Não consegui ver o clima agora. Tenta de novo daqui a pouco.")
    if not dados.get("configurado"):
        return resposta("O clima ainda não está configurado no JARVIS.")
    mostrar_no_monitor("clima")
    return resposta(frases.frase_clima(dados), titulo=frases.titulo_clima(dados))


def hora(intent: dict, evento: dict) -> dict:
    texto = frases.frase_hora()   # relógio (fuso de Brasília), nunca a IA
    mostrar_no_monitor("resposta", pergunta="Que horas são?", texto=texto)
    return resposta(texto, titulo=datetime.now().strftime("%H:%M"))


def data(intent: dict, evento: dict) -> dict:
    texto = frases.frase_data()
    mostrar_no_monitor("resposta", pergunta="Que dia é hoje?", texto=texto)
    return resposta(texto, titulo=datetime.now().strftime("%d/%m/%Y"))


def _resumir_emails(dados: dict, limite: float) -> None:
    """Pede ao Gemini uma frase sobre os assuntos (a contagem continua vindo dos dados)."""
    mensagens = dados.get("mensagens") or []
    if not mensagens or limite < 0.8:
        return
    lista = "\n".join(f"- {m['remetente']}: {m['assunto']}" for m in mensagens[:12])
    prompt = correio.PROMPT_RESUMO.format(lista=lista)
    texto = _esperar(_grupo.submit(gemini.perguntar, segredos().get("gemini", {}), prompt, 120, 0.3, limite), limite)
    if texto:
        dados["resumo"] = ia.limpar(texto, 260)


def email(intent: dict, evento: dict) -> dict:
    inicio = time.monotonic()
    dados = buscar("email", 4.5)
    if not dados:
        return resposta("Não consegui abrir seu e-mail agora. Tenta de novo daqui a pouco.")
    if not dados.get("configurado"):
        return resposta("O e-mail ainda não está configurado no JARVIS.")
    dados = dict(dados)
    _resumir_emails(dados, min(2.5, 6.5 - (time.monotonic() - inicio)))
    mostrar_no_monitor("email")
    return resposta(frases.frase_email(dados), titulo=frases.titulo_email(dados))


def noticias(intent: dict, evento: dict) -> dict:
    dados = buscar("noticias", 5.0)
    lista = (dados or {}).get("noticias", [])
    if not lista:
        return resposta("Não consegui buscar as notícias agora.")
    mostrar_no_monitor("noticias")
    return resposta(frases.frase_noticias(lista, 3), titulo=frases.titulo_noticias(lista))


def _buscar_tudo() -> dict:
    """Começa as 4 buscas ao mesmo tempo (e não uma depois da outra)."""
    s = segredos()
    return {nome: _grupo.submit(getattr(fontes, nome), s.get(nome, {}))
            for nome in ("clima", "agenda", "email", "noticias")}


def resumo_do_dia(intent: dict, evento: dict, buscas: dict | None = None, inicio: float | None = None) -> dict:
    inicio = inicio or time.monotonic()
    buscas = buscas or _buscar_tudo()
    prazo = inicio + LIMITE_DADOS
    r = {nome: _esperar(f, prazo - time.monotonic()) for nome, f in buscas.items()}
    c, a, e, n = r["clima"], r["agenda"], r["email"], r["noticias"]
    partes = [f"{frases.saudacao()}, Thiago."]
    if c and c.get("configurado"):
        partes.append(frases.frase_clima(c))
    if a and a.get("configurado"):
        partes.append(frases.frase_agenda(a, "hoje"))
    if e and e.get("configurado"):
        e = dict(e)
        _resumir_emails(e, min(2.0, 6.5 - (time.monotonic() - inicio)))
        partes.append(frases.frase_email(e))
    if n:
        partes.append(frases.frase_noticias(n.get("noticias", [])))
    titulo = frases.titulo_clima(c) if c and c.get("configurado") else TITULO_CARD
    return resposta(" ".join(p for p in partes if p), titulo=titulo)


def bom_dia(intent: dict, evento: dict) -> dict:
    """PC ligado: o briefing acontece no monitor (orbe + voz da tela).
    PC desligado: a própria Alexa fala o resumo do dia."""
    inicio = time.monotonic()
    buscas = _buscar_tudo()   # já começa a buscar, caso o PC não responda
    pc = _esperar(_grupo.submit(ponte.enviar, segredos().get("ponte", {}), "bom_dia", 2.0), 2.2)
    if pc:
        texto = "Começando o briefing no monitor." if pc.get("tela_aberta") else "Abrindo o JARVIS no monitor."
        return resposta(f"{frases.saudacao()}, Thiago! {texto}", titulo="Briefing no monitor")
    return resumo_do_dia(intent, evento, buscas, inicio)


# --- pergunta livre e pedidos (cerebro/nucleo.py: Gemini, memória e especialistas)
# A Alexa entrega só o que vem DEPOIS da palavra de entrada ("marca {dentista
# amanhã}"), então a palavra é recolocada na frente.
PALAVRA_DO_PEDIDO = {
    "MarcarIntent": "marca", "DesmarcarIntent": "desmarca", "TarefaIntent": "adiciona tarefa",
    "LembrarIntent": "lembra que", "PesquisarIntent": "pesquisa", "EuIntent": "eu", "VoceIntent": "você",
}
PALAVRA_DA_PERGUNTA = {
    "PerguntaQuemIntent": "quem", "PerguntaOQueIntent": "o que", "PerguntaQualIntent": "qual",
    "PerguntaQuandoIntent": "quando", "PerguntaOndeIntent": "onde", "PerguntaComoIntent": "como",
    "PerguntaPorQueIntent": "por que", "PerguntaQuantoIntent": "quanto",
}


# A Alexa às vezes escolhe a intenção vizinha: o destino que ele falou é que vale
FALOU_AGENDA = re.compile(r"^(?:na|pra) (?:minha )?agenda\b|\b(?:na|pra) (?:minha )?agenda$", re.I)
FALOU_NOTION = re.compile(r"^no (?:meu )?notion\b|\bno (?:meu )?notion$", re.I)


def _palavra_do_pedido(intencao: str, texto: str) -> str | None:
    if intencao == "TarefaIntent" and FALOU_AGENDA.search(texto):
        intencao = "MarcarIntent"
    elif intencao == "MarcarIntent" and FALOU_NOTION.search(texto):
        intencao = "TarefaIntent"
    return PALAVRA_DO_PEDIDO.get(intencao)


def _perguntar_ia(pergunta_feita: str):
    return _grupo.submit(nucleo.conversar, segredos(), pergunta_feita, "alexa", LIMITE_IA)


def _esperar_resposta(sessao: str, pergunta_feita: str, futuro) -> dict:
    try:
        r = futuro.result(timeout=LIMITE_IA)
    except Atrasou:
        _pendentes[sessao] = (pergunta_feita, futuro)
        corpo = resposta("Ainda tô pensando. Quer que eu fale quando terminar?", fim=False,
                         reprompt="Quer a resposta? É só dizer sim.", card=False)
        corpo["sessionAttributes"] = {"pendente": pergunta_feita}
        return corpo
    except gemini.ErroGemini as erro:
        _pendentes.pop(sessao, None)
        log.warning("Gemini: %s", erro)
        if "429" in str(erro):
            return resposta("A cota grátis da IA acabou por agora. Tenta de novo mais tarde.")
        return resposta("A IA não respondeu agora. Tenta de novo daqui a pouco.")
    except Exception as erro:  # noqa: BLE001
        _pendentes.pop(sessao, None)
        log.warning("IA: %s", erro)
        return resposta("A IA não respondeu agora. Tenta de novo daqui a pouco.")
    _pendentes.pop(sessao, None)
    texto = ia.limpar(r["fala"], 600)
    if r.get("aguarda") == "tarefa":
        # A Alexa só entende frases do modelo: ensina a responder "a tarefa é ..."
        dica = "Diga: a tarefa é, e o nome."
        corpo = resposta(f"{texto} {dica}", fim=False, reprompt=dica, titulo="Qual é a tarefa?")
        corpo["sessionAttributes"] = {"confirmar": True}   # "não" chega ao cérebro e desiste
        return corpo
    if r.get("confirmar"):
        corpo = resposta(texto, fim=False, reprompt="É só dizer sim ou não.", titulo="Confirma?")
        corpo["sessionAttributes"] = {"confirmar": True}
        return corpo
    if r.get("cena"):
        nome, dados = r["cena"]
        mostrar_no_monitor(nome, **dados)
    else:
        mostrar_no_monitor("resposta", pergunta=pergunta_feita, texto=texto)
    return resposta(texto, titulo=pergunta_feita[:40])


def pergunta(intent: dict, evento: dict) -> dict:
    texto = _valor_slot(intent, "pergunta")
    pedido = _palavra_do_pedido(intent.get("name", ""), texto)
    if texto and pedido:
        texto = f"{pedido} {texto}"
        return _esperar_resposta(_id_sessao(evento), texto, _perguntar_ia(texto))
    palavra = PALAVRA_DA_PERGUNTA.get(intent.get("name", ""))
    if texto and palavra:
        texto = f"{palavra} {texto}"
    # Agenda, clima, e-mail e notícias vêm dos dados, nunca da IA (mesma regra da tela)
    if texto:
        acao = comandos.classificar(texto)
        if acao in ("hora", "data", "clima", "email", "noticias"):
            return INTENCOES[{"hora": "HoraIntent", "data": "DataIntent", "clima": "ClimaIntent",
                              "email": "EmailIntent", "noticias": "NoticiasIntent"}[acao]](intent, evento)
        if acao == "agenda":
            return agenda({"slots": {"dia": {"value": comandos.dia_pedido(texto)}}}, evento)
    if not texto:
        return resposta("Qual é a pergunta?", fim=False, reprompt="Pode perguntar.", card=False)
    return _esperar_resposta(_id_sessao(evento), texto, _perguntar_ia(texto))


def resposta_pendente(intent: dict, evento: dict) -> dict:
    sessao = _id_sessao(evento)
    if sessao in _pendentes:   # mesma Lambda: a resposta pode já estar pronta
        pergunta_feita, futuro = _pendentes[sessao]
        return _esperar_resposta(sessao, pergunta_feita, futuro)
    atributos = (evento.get("session") or {}).get("attributes") or {}
    if atributos.get("confirmar"):
        return _esperar_resposta(sessao, "sim", _perguntar_ia("sim"))
    pergunta_feita = atributos.get("pendente")
    if not pergunta_feita:
        return resposta("Não tenho nenhuma resposta esperando.")
    # Outra cópia da função pode já ter terminado e guardado a resposta: não faz o pedido duas vezes
    mem = nucleo.memoria(segredos())
    pronta = _esperar(_grupo.submit(mem.resposta_recente, "alexa", pergunta_feita), 2.0) if mem.configurada else None
    if pronta:
        return resposta(ia.limpar(pronta, 600), titulo=pergunta_feita[:40])
    return _esperar_resposta(sessao, pergunta_feita, _perguntar_ia(pergunta_feita))


def nao(intent: dict, evento: dict) -> dict:
    _pendentes.pop(_id_sessao(evento), None)
    if ((evento.get("session") or {}).get("attributes") or {}).get("confirmar"):
        return _esperar_resposta(_id_sessao(evento), "não", _perguntar_ia("não"))
    return resposta("Beleza.", card=False)


def ajuda(intent: dict, evento: dict) -> dict:
    return resposta(
        "Você pode pedir: o que eu tenho hoje, como tá o tempo, meus e-mails, as notícias, "
        "marca um compromisso, adiciona tarefa, lembra que, ou fazer uma pergunta começando com "
        "quem, o que, qual, como ou me diz. O que vai ser?", fim=False, reprompt="O que você quer saber?")


def parar(intent: dict, evento: dict) -> dict:
    return resposta("Falou!", card=False)


def nao_entendi(intent: dict, evento: dict) -> dict:
    return resposta("Não peguei direito. Pode repetir a pergunta?", fim=False,
                    reprompt="Pode falar a pergunta.", card=False)


INTENCOES = {
    "AgendaIntent": agenda,
    "ClimaIntent": clima,
    "ResumoIntent": resumo_do_dia,
    "EmailIntent": email,
    "HoraIntent": hora,
    "DataIntent": data,
    "NoticiasIntent": noticias,
    "BomDiaIntent": bom_dia,
    "PerguntaIntent": pergunta,
    **{nome: pergunta for nome in (*PALAVRA_DA_PERGUNTA, *PALAVRA_DO_PEDIDO)},
    "RespostaPendenteIntent": resposta_pendente,
    "AMAZON.YesIntent": resposta_pendente,
    "AMAZON.NoIntent": nao,
    "AMAZON.HelpIntent": ajuda,
    "AMAZON.StopIntent": parar,
    "AMAZON.CancelIntent": parar,
    "AMAZON.NavigateHomeIntent": parar,
    "AMAZON.FallbackIntent": nao_entendi,
}

# Intenções prontas (sem cérebro): o que você pediu, para a memória compartilhada
PEDIDO_FALADO = {
    "AgendaIntent": "O que eu tenho na agenda?", "ClimaIntent": "Como tá o tempo?", "EmailIntent": "Tenho e-mail novo?",
    "NoticiasIntent": "Quais são as notícias?", "ResumoIntent": "Me dá o resumo do dia.", "BomDiaIntent": "Bom dia!",
}

ENCERRAM = {"AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent"}


def chamar_jarvis() -> dict:
    """ "Alexa, abre o Jarvis": modo conversa (e o orbe acende no monitor, se o PC estiver ligado)."""
    mostrar_no_monitor("chamado")
    corpo = resposta("Pois não, Thiago?", fim=False, card=True, titulo="Jarvis ouvindo",
                     reprompt="Pode pedir: agenda, clima, e-mails, notícias ou uma pergunta.")
    corpo["sessionAttributes"] = {"conversa": True}
    return corpo


def responder(evento: dict) -> dict:
    pedido = evento.get("request", {})
    tipo = pedido.get("type")
    if tipo == "LaunchRequest":
        return chamar_jarvis()
    if tipo == "IntentRequest":
        intent = pedido.get("intent", {})
        nome = intent.get("name")
        log.info("Alexa: %s", nome)
        corpo = INTENCOES.get(nome, nao_entendi)(intent, evento)
        if nome in PEDIDO_FALADO:
            fala = corpo["response"].get("outputSpeech", {}).get("text", "")
            _recados.append(_grupo.submit(nucleo.anotar_depois, segredos(), "alexa", PEDIDO_FALADO[nome], fala))
        atributos = (evento.get("session") or {}).get("attributes") or {}
        if atributos.get("conversa") and nome not in ENCERRAM:
            corpo["response"]["shouldEndSession"] = False
            corpo["sessionAttributes"] = {**corpo.get("sessionAttributes", {}), "conversa": True}
        elif nome in ENCERRAM:
            _recados.append(_grupo.submit(ponte.enviar, segredos().get("ponte", {}), "cena", nome="inicio"))
        return corpo
    return {"version": "1.0", "response": {}}   # SessionEndedRequest e outros


def _ids(evento: dict) -> tuple[str, str]:
    sistema = (evento.get("context") or {}).get("System", {})
    sessao = evento.get("session") or {}
    app_id = sistema.get("application", {}).get("applicationId") or sessao.get("application", {}).get("applicationId", "")
    usuario = sistema.get("user", {}).get("userId") or sessao.get("user", {}).get("userId", "")
    return app_id, usuario


def lambda_handler(evento: dict, contexto=None) -> dict:
    """Ponto de entrada: a Alexa chama esta função a cada pedido."""
    sessao = evento.get("session") or {}
    if sessao.get("sessionId") == "alexa-lambda-availability":   # teste automático da Amazon
        return {"version": "1.0", "response": {}}
    s = segredos()
    app_id, usuario = _ids(evento)
    if s.get("skill_id") and app_id != s["skill_id"]:
        log.warning("skill desconhecida recusada (%s)", app_id[-12:])
        raise PermissionError("Skill não autorizada")
    if s.get("user_id") and usuario != s["user_id"]:
        log.warning("usuário desconhecido recusado")
        return resposta("Desculpa, esse JARVIS é pessoal.")
    try:
        return responder(evento)
    finally:
        _terminar_recados()
