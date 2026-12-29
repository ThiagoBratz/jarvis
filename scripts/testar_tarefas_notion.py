"""Tarefas no Notion falando de qualquer jeito (issue #15).

Notion, Gemini e memória são de mentira: nada é gravado de verdade.

    python scripts/testar_tarefas_notion.py
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import Future
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.append(str(RAIZ / "alexa_nuvem" / "lambda"))

from cerebro import especialistas, nucleo  # noqa: E402
import gemini  # noqa: E402
import lambda_function  # noqa: E402
from hub import comandos, comandos_pc, notion_tarefas, nuvem, tarefa_texto  # noqa: E402

falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


class MemoriaFalsa:
    configurada = True

    def __init__(self):
        self.pendencias, self.historico_falso = {}, []

    def fatos(self):
        return []

    def ultimas(self):
        return list(self.historico_falso)

    def anotar(self, *a):
        pass

    def registrar(self, *a):
        pass

    def pedir_confirmacao(self, aparelho, acao, dados):
        self.pendencias[aparelho] = {"acao": acao, "dados": dados}

    def retirar_pendencia(self, aparelho):
        return self.pendencias.pop(aparelho, None)


mem = MemoriaFalsa()
nucleo.memoria = lambda s: mem
especialistas.preparar = lambda s: None
criadas: list[str] = []
notion_tarefas.configurado = lambda: True
notion_tarefas.listar = lambda: {"tarefas": []}
notion_tarefas.criar = lambda titulo, status="": (criadas.append(titulo), {"id": "1", "titulo": titulo})[1]
ia = {"chamada": None, "texto": "", "vezes": 0}


def gemini_falso(*a, **k):
    ia["vezes"] += 1
    return {"texto": ia["texto"], "chamada": ia["chamada"]}


gemini.conversar = gemini_falso


def falar(frase: str, aparelho: str = "iphone", ferramenta: str = "", texto: str = "", **args) -> dict:
    ia.update(chamada={"nome": ferramenta, "args": args} if ferramenta else None, texto=texto)
    return nucleo.conversar({"gemini": {}}, frase, aparelho)


def limpar() -> None:
    criadas.clear()
    mem.pendencias.clear()
    mem.historico_falso.clear()


FRASES = {
    "adiciona comprar pão no notion": "Comprar pão",
    "adiciona a tarefa comprar pão no notion": "Comprar pão",
    "anota no notion que preciso limpar o notebook": "Limpar o notebook",
    "coloca comprar pão no notion": "Comprar pão",
    "bota limpar notebook nas minhas tarefas": "Limpar notebook",
    "adiciona a tarefa limpar o notebook": "Limpar o notebook",
    "adiciona a tarefa pagar boleto amanhã no notion": "Pagar boleto amanhã",
    "cria uma tarefa no notion pra atualizar a Alexa": "Atualizar a Alexa",
    "Jarvis, põe ligar pro João na lista de tarefas": "Ligar pro João",
    "salva revisar o código no notion, por favor": "Revisar o código",
    "joga estudar Python nas tarefas": "Estudar Python",
    "registra a tarefa trocar a lâmpada": "Trocar a lâmpada",
    "crie a tarefa marcar dentista": "Marcar dentista",
    "insere comprar pão no notion": "Comprar pão",
    "inclui estudar inglês no notion": "Estudar inglês",
    "lança pagar a luz no notion": "Pagar a luz",
    "coloca na tabela de tarefas limpar teclado": "Limpar teclado",
    "coloca no notion pra eu arrumar o README": "Arrumar o README",
}

print("Cria a tarefa no PC, no iPhone e na Alexa")
for frase, titulo in FRASES.items():
    pc = comandos_pc.classificar(frase)
    confere(f"PC: {frase}", pc == {"acao": "tarefa_criar", "titulo": titulo}, pc)
    for aparelho in ("iphone", "alexa"):
        limpar()
        r = falar(frase, aparelho)
        confere(f"{aparelho}: {frase}", criadas == [titulo] and r["fala"] == f"Anotei a tarefa {titulo}.", (criadas, r["fala"]))

print("\n'isso' vem do histórico")
for frase in ("coloca isso no notion", "adiciona essa tarefa no notion", "adiciona tarefa isso",
              "coloca isso na minha lista"):
    confere(f"PC manda para a nuvem: {frase}", comandos_pc.classificar(frase) is None and comandos.sobre_memoria(frase))
    limpar()
    mem.historico_falso.append({"papel": "thiago", "texto": "preciso renovar o RG"})
    r = falar(frase, ferramenta="tarefa_criar", titulo="Renovar o RG")
    confere(f"com histórico: {frase}", criadas == ["Renovar o RG"] and "Renovar o RG" in r["fala"], (criadas, r["fala"]))

limpar()
mem.historico_falso.append({"papel": "thiago", "texto": "oi"})
r = falar("coloca isso no notion", ferramenta="tarefa_criar", titulo="Isso")
confere("nunca cria uma tarefa chamada 'Isso'", not criadas and r["fala"] == "Qual é a tarefa?", (criadas, r["fala"]))
limpar()
mem.historico_falso.append({"papel": "thiago", "texto": "oi"})
r = falar("coloca isso no notion", texto="Anotei!")
confere("IA diz que anotou sem gravar: não repassa", not criadas and r["fala"] == "Qual é a tarefa?", r["fala"])

print("\nSem contexto: pergunta, e a resposta vira a tarefa")
for aparelho in ("iphone", "pc", "alexa"):
    limpar()
    antes = ia["vezes"]
    r = falar("coloca isso no notion", aparelho)
    confere(f"{aparelho}: pergunta sem gastar a IA", r["fala"] == "Qual é a tarefa?" and r["aguarda"] == "tarefa"
            and ia["vezes"] == antes and not criadas, r)
    confere(f"{aparelho}: só a Alexa deixa o microfone aberto", r["confirmar"] == (aparelho == "alexa"), r)
    falar("bota o lixo pra fora" if aparelho != "alexa" else "adiciona tarefa bota o lixo pra fora", aparelho)
    confere(f"{aparelho}: a resposta vira a tarefa", len(criadas) == 1 and "lixo pra fora" in criadas[0].lower(),
            (criadas, mem.pendencias))

limpar()
falar("cria uma tarefa")
falar("comprar café")
confere("'cria uma tarefa' + 'comprar café'", criadas == ["Comprar café"], criadas)
limpar()
falar("cria uma tarefa")
falar("a tarefa é comprar pão")
confere("'a tarefa é X' grava só o X", criadas == ["Comprar pão"], criadas)
limpar()
falar("cria uma tarefa")
falar("que horas são")
confere("outra pergunta não vira tarefa", not criadas and not mem.pendencias, criadas)

print("\nDesistir ou pedir outra coisa não cria tarefa")
for aparelho in ("iphone", "pc", "alexa"):
    for frase in ("não", "nada não", "não, esquece", "obrigado", "valeu", "nenhuma", "cancela isso", "não precisa",
                  "não sei", "continua a música", "desliga a música"):
        limpar()
        falar("cria uma tarefa", aparelho)
        falar(frase, aparelho)
        confere(f"{aparelho}: {frase}", not criadas and not mem.pendencias, (criadas, mem.pendencias))
for frase in ("troca a lâmpada", "cancela a assinatura", "não esquecer o guarda-chuva"):
    confere(f"continua sendo tarefa: {frase}", tarefa_texto.titulo_da_resposta(frase), frase)

print("\nO PC manda a resposta para a nuvem")
nuvem.pedir = lambda acao, **k: {"fala": "Qual é a tarefa?", "aguarda": "tarefa"}
nuvem.conversar("coloca isso no notion")
confere("resposta vai para a nuvem, não para a música", comandos.sobre_memoria("bota o lixo pra fora"))
confere("desistência também vai para a nuvem", comandos.sobre_memoria("nada não"))
confere("'toca Djavan' continua no PC", not comandos.sobre_memoria("toca Djavan"))
tarefa_texto.aguardar(False)
confere("sem pergunta pendente, nada muda", not comandos.sobre_memoria("bota o lixo pra fora"))

print("\nO que continua como antes")
for frase in ("minhas tarefas", "o que tem no notion"):
    confere(f"lista: {frase}", comandos_pc.classificar(frase) == {"acao": "tarefas"}, comandos_pc.classificar(frase))
for frase in ("coloca Djavan", "coloca uma música"):
    pc = comandos_pc.classificar(frase)
    confere(f"música: {frase}", pc and pc["acao"] == "musica", pc)
for frase in ("coloca reunião amanhã às 10", "agenda tarefa da escola amanhã às 10", "coloca na agenda tarefa amanhã",
              "adiciona na agenda apresentar o projeto no notion amanhã às 10"):
    pc = comandos_pc.classificar(frase)
    confere(f"agenda: {frase}", pc and pc["acao"] == "agenda_criar", pc)
for frase in ("me lembra da tarefa amanhã às 9", "cria um lembrete no notion", "coloca a tarefa do relatório como concluída",
              "coloca a tarefa do relatório como concluída no notion", "bota a tarefa do relatório como pronta",
              "coloca leite na minha lista de compras", "coloca Djavan na minha playlist"):
    confere(f"não cria tarefa: {frase}", tarefa_texto.interpretar(frase) is None, tarefa_texto.interpretar(frase))

print("\nAlexa: frases novas no modelo e como responder")
modelo = json.loads((RAIZ / "alexa" / "modelo-interacao.json").read_text(encoding="utf-8"))
amostras = next(i["samples"] for i in modelo["interactionModel"]["languageModel"]["intents"] if i["name"] == "TarefaIntent")
confere("'no notion' na TarefaIntent", "coloca no notion {pergunta}" in amostras and "adiciona no notion {pergunta}" in amostras)
futuro: Future = Future()
futuro.set_result({"fala": "Qual é a tarefa?", "aguarda": "tarefa", "confirmar": True})
r = lambda_function._esperar_resposta("s1", "adiciona tarefa isso", futuro)
confere("a Alexa ensina a dizer 'a tarefa é'", "a tarefa é" in r["response"]["outputSpeech"]["text"]
        and r["response"]["shouldEndSession"] is False, r)

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
