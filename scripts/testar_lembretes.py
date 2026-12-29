"""Lembretes (issue #11). Banco, Gemini e Google são de mentira: nada de verdade é tocado.

    python scripts/testar_lembretes.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cerebro import especialistas, lembretes, nucleo  # noqa: E402
import gemini  # noqa: E402
from hub import comandos, comandos_pc, google_agenda, lembrete_texto  # noqa: E402

falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


# ------------------------------------------------------------- mundo falso
AGORA = datetime(2026, 12, 29, 10, 0, tzinfo=lembretes.SP)      # terça, 10h
lembretes.agora = lambda: AGORA
banco: list[dict] = []
google: list = []


class GuardaFalsa:
    def criar(self, aparelho, titulo, quando):
        if not any(l["titulo"].lower() == titulo.lower() and l["quando"] == quando and l["situacao"] == "pendente" for l in banco):
            banco.append({"id": len(banco) + 1, "titulo": titulo, "quando": quando, "situacao": "pendente"})

    def pendentes(self):
        return sorted((dict(l) for l in banco if l["situacao"] == "pendente"), key=lambda l: l["quando"])

    def _mudar(self, i, **novo):
        for l in banco:
            if l["id"] == i and l["situacao"] == "pendente":
                l.update(novo)
                return True
        return False

    def adiar(self, i, quando):
        return self._mudar(i, quando=quando)

    def cancelar(self, i):
        return self._mudar(i, situacao="cancelado")


class MemoriaFalsa:
    configurada = True

    def __init__(self):
        self.pendencias, self.fatos_guardados = {}, []

    def retirar_pendencia(self, ap):
        return self.pendencias.pop(ap, None)

    def pedir_confirmacao(self, ap, acao, dados):
        self.pendencias[ap] = {"acao": acao, "dados": dados}

    def lembrar(self, ap, texto):
        self.fatos_guardados.append(texto)

    def fatos(self):
        return []

    def ultimas(self):
        return []

    def registrar(self, *a):
        pass

    def anotar(self, *a):
        pass


mem = MemoriaFalsa()
lembretes.guarda = lambda s: GuardaFalsa()
nucleo.memoria = lambda s: mem
especialistas.preparar = lambda s: None
google_agenda.configurado = lambda: True
google_agenda.criar_evento = lambda *a: google.append(a)
ia = {"chamada": None, "texto": ""}
gemini.conversar = lambda *a, **k: dict(ia)
S = {"gemini": {}, "memoria": {}}


def falar(pedido: str, ferramenta: str | None = None, texto: str = "", aparelho: str = "iphone", **args) -> dict:
    ia.update(chamada={"nome": ferramenta, "args": args} if ferramenta else None, texto=texto)
    return nucleo.conversar(S, pedido, aparelho)


def limpar() -> None:
    banco.clear()
    google.clear()
    mem.pendencias.clear()


def em(dia: int, hora: int, minuto: int = 0) -> datetime:
    return datetime(2026, 12, dia, hora, minuto, tzinfo=lembretes.SP)


print("Lembrete não é agenda nem comando rápido")
for frase in ("cria um lembrete às 21:00 para assistir vídeo", "me lembra de pagar a conta amanhã às 9h",
              "lembrete às 21:00 para ver o clima", "cancela o lembrete do vídeo", "me avisa daqui a 2 minutos",
              "coloca um lembrete na agenda amanhã às 8", "não deixa eu esquecer do remédio às 22h"):
    confere(frase, lembrete_texto.eh_lembrete(frase) and comandos_pc.classificar(frase) is None
            and comandos.classificar(frase) == "pergunta" and nucleo._rapido(frase) is None)
for frase in ("lembra que minha sala é a 204", "marca dentista amanhã às 15h", "o que você lembra de mim?"):
    confere(f"não é lembrete: {frase}", not lembrete_texto.eh_lembrete(frase))

print("\nDia e hora")
for frase, esperado in [
    ("cria um lembrete às 21:00 para assistir vídeo", em(29, 21)),
    ("lembrete às 21:00 para assistir vídeo", em(29, 21)),
    ("me lembra de pagar a conta amanhã às 9h", em(30, 9)),
    ("me lembra às 9h de beber água", em(30, 9)),          # já passou hoje: amanhã
    ("me lembra daqui a 2 minutos de beber água", em(29, 10, 2)),
    ("me lembra em meia hora de sair", em(29, 10, 30)),
    ("me lembra daqui 1h30 de sair", em(29, 11, 30)),
    ("me lembra daqui a 2 dias às 8 de ligar", em(31, 8)),
    ("me lembra de ir a uma festa hoje às 8 da noite", em(29, 20)),
    ("me lembra sexta às 14h de entregar", datetime(2027, 1, 1, 14, tzinfo=lembretes.SP)),
]:
    limpar()
    r = falar(frase, "lembrete_criar", titulo="teste")
    confere(frase, [l["quando"] for l in banco] == [esperado] and not google, (r["fala"], banco))

print("\nConversa")
limpar()
r = falar("cria um lembrete às 21:00 para assistir vídeo", "agenda_criar", titulo="assistir vídeo")   # IA escolhe errado
confere("nunca vai para o Google, mesmo se a IA pedir a agenda", not google and len(banco) == 1, (r, google))
confere("confirma sem prometer aviso",
        r["fala"] == "Guardei: assistir vídeo, hoje às 21h. Ainda não consigo te avisar por notificação.", r["fala"])
falar("cria um lembrete às 21:00 para assistir vídeo", "lembrete_criar", titulo="assistir vídeo")
confere("pedido repetido não duplica", len(banco) == 1, banco)

limpar()
r = falar("me lembra de ligar para a Ana amanhã", "lembrete_criar", titulo="ligar para a Ana", hora="09:00")
confere("sem hora: pergunta e não guarda (nem a hora inventada pela IA)",
        not banco and "Que horas" in r["fala"] and not r["confirmar"], r)
r = falar("às 9")
confere("responder só 'às 9' guarda no dia que ele tinha dito", [l["quando"] for l in banco] == [em(30, 9)], (r, banco))

limpar()
r = falar("me lembra semana que vem às 9 de renovar", "lembrete_criar", titulo="renovar", data="2027-01-05")
confere("dia que as regras não entendem: pede sim antes", r["confirmar"] and not banco, r)
falar("sim")
confere("depois do sim, guarda", len(banco) == 1 and banco[0]["quando"].day == 5, banco)

limpar()
falar("lembrete às 21h de assistir vídeo", "lembrete_criar", titulo="assistir vídeo")
falar("lembrete amanhã às 9h de pagar a conta", "lembrete_criar", titulo="pagar a conta")
r = falar("meus lembretes", "lembrete_listar")
confere("lista os dois", "assistir vídeo, hoje às 21h" in r["fala"] and "pagar a conta, amanhã às 9h" in r["fala"], r)
r = falar("cancela o lembrete", "lembrete_cancelar")
confere("em dúvida: pergunta qual", "Qual lembrete" in r["fala"] and not r["confirmar"], r)
falar("adia o lembrete do vídeo para as 22h", "lembrete_adiar", titulo="vídeo")
confere("adia para as 22h", banco[0]["quando"] == em(29, 22), banco[0])
falar("adia o lembrete do vídeo 30 minutos", "lembrete_adiar", titulo="vídeo")
confere("adia 30 minutos", banco[0]["quando"] == em(29, 22, 30), banco[0])
falar("adia o lembrete da conta das 9 horas para as 10", "lembrete_adiar", titulo="conta")
confere("'das 9 para as 10' vale o 10", banco[1]["quando"] == em(30, 10), banco[1])
r = falar("cancela o lembrete do vídeo", "lembrete_cancelar", titulo="vídeo")
confere("cancelar pede sim antes", r["confirmar"] and banco[0]["situacao"] == "pendente", r)
falar("sim")
confere("depois do sim, fica cancelado", banco[0]["situacao"] == "cancelado" and banco[1]["situacao"] == "pendente", banco)

limpar()
r = falar("me lembra de regar as plantas", texto="Beleza, vou te lembrar!")
confere("IA diz que fez sem fazer: corrige", r["fala"] == lembretes.NAO_MEXI, r)
falar("lembra que minha sala é a 204")
confere("'lembra que' continua indo para a memória", mem.fatos_guardados and not banco, mem.fatos_guardados)

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
