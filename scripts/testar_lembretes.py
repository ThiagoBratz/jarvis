"""Lembretes (issue #11). Banco, Google e Gemini são de mentira: nada é gravado nem criado.

    python scripts/testar_lembretes.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cerebro import especialistas, lembretes, nucleo  # noqa: E402
import gemini  # noqa: E402
from hub import agenda_texto, comandos, computador, google_agenda  # noqa: E402

falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


class MemoriaFalsa:
    configurada = True

    def __init__(self):
        self.itens, self.pendencias, self.guardados = [], {}, []

    def fatos(self):
        return []

    def ultimas(self):
        return []

    def anotar(self, *a):
        pass

    def registrar(self, *a):
        pass

    def lembrar(self, aparelho, texto):
        self.guardados.append(texto)

    def pedir_confirmacao(self, aparelho, acao, dados):
        self.pendencias[aparelho] = {"acao": acao, "dados": dados}

    def retirar_pendencia(self, aparelho):
        return self.pendencias.pop(aparelho, None)

    def criar_lembrete(self, aparelho, titulo, quando):
        self.itens.append({"id": len(self.itens) + 1, "titulo": titulo, "quando": quando, "situacao": "pendente"})
        return len(self.itens)

    def lembretes_pendentes(self):
        return [dict(x) for x in self.itens if x["situacao"] == "pendente"]

    def adiar_lembrete(self, i, quando):
        self.itens[i - 1]["quando"] = quando
        return True

    def cancelar_lembrete(self, i):
        self.itens[i - 1]["situacao"] = "cancelado"
        return True


# Terça, 29/12/2026, 10h em São Paulo
AGORA = datetime(2026, 12, 29, 10, 0, tzinfo=lembretes.FUSO)
lembretes.agora = lambda: AGORA
mem = MemoriaFalsa()
nucleo.memoria = lambda s: mem
especialistas.preparar = lambda s: None
eventos = []
google_agenda.configurado = lambda: True
google_agenda.ler_agenda = lambda *a: {"dias": []}
google_agenda.criar_evento = lambda *a: eventos.append(a)
ia = {"chamada": None, "texto": ""}
gemini.conversar = lambda *a, **k: {"texto": ia["texto"], "chamada": ia["chamada"]}


def falar(frase: str, ferramenta: str = "", texto: str = "", **args) -> str:
    ia.update(chamada={"nome": ferramenta, "args": args} if ferramenta else None, texto=texto)
    return nucleo.conversar({"gemini": {}}, frase, "iphone")["fala"]


def limpar() -> None:
    mem.itens.clear()
    mem.pendencias.clear()


def em(dia: str, hora: str) -> datetime:
    return datetime.fromisoformat(f"{dia}T{hora}:00-03:00")


def ultimo():
    return mem.itens[-1]["quando"] if mem.itens else None


print("Cada jeito de pedir")
for frase, titulo, data, hora, esperado in [
    ("cria um lembrete às 21:00 para assistir vídeo", "assistir vídeo", "", "21:00", em("2026-12-29", "21:00")),
    ("lembrete às 21:00 para assistir vídeo", "assistir vídeo", "", "21:00", em("2026-12-29", "21:00")),
    ("me lembra de ligar pro João amanhã às 9h", "ligar pro João", "2026-12-30", "09:00", em("2026-12-30", "09:00")),
    ("lembre-me de pagar o boleto às 9h", "pagar o boleto", "2026-12-29", "09:00", em("2026-12-30", "09:00")),
    ("coloca um lembrete na agenda sexta às 15h de pagar a conta", "pagar a conta", "2027-01-01", "15:00", em("2027-01-01", "15:00")),
    ("bota um lembrete pro dia 5 às 14h30 de ir ao banco", "ir ao banco", "2027-01-05", "14:30", em("2027-01-05", "14:30")),
    ("me lembra daqui a 2 minutos de beber água", "beber água", "", "", em("2026-12-29", "10:02")),
    ("me lembra daqui a uma hora de tirar o bolo", "tirar o bolo", "", "", em("2026-12-29", "11:00")),
    ("me lembra que às 9 da noite tem jogo", "jogo", "", "21:00", em("2026-12-29", "21:00")),
]:
    limpar()
    r = falar(frase, "lembrete_criar", titulo=titulo, data=data, hora=hora)
    confere(frase, ultimo() == esperado and r.startswith("Guardei") and "Ainda não consigo te avisar" in r, (r, ultimo()))

print("\nLembrete nunca vira agenda")
limpar()
r = falar("cria um lembrete às 21:00 para assistir vídeo", "agenda_criar", titulo="assistir vídeo", inicio="21:00")
confere("IA escolheu a agenda: vira lembrete", ultimo() == em("2026-12-29", "21:00") and not eventos, (r, eventos))
confere("confirmação com título, dia e hora", "assistir vídeo, hoje às 21h." in r, r)
falar("cria um lembrete às 21:00 para assistir vídeo", "lembrete_criar", titulo="assistir vídeo", hora="21:00")
confere("pedido repetido não duplica", len(mem.itens) == 1, mem.itens)
falar("lembra que gosto de café")
confere("'lembra que' continua na memória", mem.guardados == ["Gosto de café"] and len(mem.itens) == 1, mem.guardados)
falar("marca dentista amanhã às 15h")
confere("'marca' continua indo para a agenda", len(eventos) == 1 and len(mem.itens) == 1, eventos)
r = falar("me lembra de ler amanhã às 8h", texto="Beleza, vou te lembrar!")
confere("IA prometeu sem guardar: não repassa", "vou te lembrar" not in r, r)

print("\nSem hora, ou sem certeza")
limpar()
r = falar("me lembra de ligar pro João amanhã", "lembrete_criar", titulo="ligar pro João", data="2026-12-30")
confere("sem hora: pergunta", "Que horas" in r and not mem.itens, r)
falar("às 9")
confere("'às 9' completa e mantém o dia", ultimo() == em("2026-12-30", "09:00"), ultimo())
limpar()
r = falar("me lembra de regar as plantas", "lembrete_criar", titulo="regar as plantas", hora="08:00")
confere("IA inventou a hora: pergunta", "Que horas" in r and not mem.itens, r)
falar("que horas são")
confere("outra pergunta não cria lembrete", not mem.itens, mem.itens)
frase = "me lembra no último dia do ano às 8h de ligar pra vó"
r = falar(frase, "lembrete_criar", titulo="ligar pra vó", data="2026-12-31", hora="08:00")
confere("dia que só a IA entendeu: pede sim", r.endswith("?") and not mem.itens, r)
falar("sim")
confere("depois do sim, guarda", ultimo() == em("2026-12-31", "08:00"), ultimo())

print("\nListar, adiar e cancelar")
limpar()
mem.criar_lembrete("iphone", "assistir vídeo", em("2026-12-29", "21:00"))
mem.criar_lembrete("iphone", "pagar boleto", em("2026-12-30", "09:00"))
r = falar("quais são meus lembretes?", "lembrete_listar")
confere("lista os dois", "assistir vídeo, hoje às 21h" in r and "pagar boleto, amanhã às 9h" in r, r)
falar("adia o lembrete do vídeo para as 22h", "lembrete_adiar", titulo="vídeo", hora="22:00")
confere("adia para outra hora", mem.itens[0]["quando"] == em("2026-12-29", "22:00"), mem.itens[0])
falar("adia o lembrete do vídeo 10 minutos", "lembrete_adiar", titulo="vídeo")
confere("adia 10 minutos", mem.itens[0]["quando"] == em("2026-12-29", "22:10"), mem.itens[0])
falar("adia o lembrete do vídeo pra amanhã", "lembrete_adiar", titulo="vídeo", data="2026-12-30")
confere("muda só o dia", mem.itens[0]["quando"] == em("2026-12-30", "22:10"), mem.itens[0])
r = falar("cancela o lembrete do vídeo", "lembrete_cancelar", titulo="vídeo")
confere("cancelar pergunta antes", r.startswith("Quer que eu cancele") and mem.itens[0]["situacao"] == "pendente", r)
falar("não")
confere("'não' mantém", mem.itens[0]["situacao"] == "pendente")
falar("cancela o lembrete do vídeo", "lembrete_cancelar", titulo="vídeo")
falar("sim")
confere("'sim' cancela só aquele", [x["situacao"] for x in mem.itens] == ["cancelado", "pendente"], mem.itens)
confere("no PC, 'cancela o lembrete' não é 'parar'", comandos.classificar("cancela o lembrete do vídeo") == "pergunta"
        and comandos.sobre_memoria("cria um lembrete às 21:00 para ler"))
confere("'para' sozinho continua parando", comandos.classificar("para") == "parar")

print("\nCasos da revisão")
for frase in ("marca dentista amanhã às 15h e me avisa", "agenda dentista amanhã às 15h e me lembra antes"):
    p = agenda_texto.interpretar(frase)
    confere(f"compromisso com aviso vai para a agenda: {frase}", not comandos.fala_de_lembrete(frase) and p and p.titulo == "Dentista", p)
for frase in ("marca um lembrete amanhã às 15h e me avisa", "me avisa às 15h", "me lembra de marcar dentista às 15h"):
    confere(f"continua lembrete: {frase}", comandos.fala_de_lembrete(frase))
limpar()
antes = list(mem.guardados)
falar("lembra de pagar a conta amanhã às 9h", "lembrar", fato="pagar a conta")
confere("IA escolheu a memória: vira lembrete", mem.itens and mem.itens[-1]["titulo"] == "pagar a conta" and mem.guardados == antes
        or "lembrete_criar" in str(mem.pendencias), (mem.itens, mem.pendencias))
confere("no PC, lembrete não mexe no volume", computador.classificar("bota um lembrete às 9 de testar o som") is None
        and computador.classificar("volume em 40") is not None)
limpar()
r = falar("me lembra às 18h de tirar o bolo em 10 minutos", "lembrete_criar", titulo="tirar o bolo em 10 minutos", hora="18:00")
confere("dois horários na frase: pergunta antes, com a hora pedida", "18h" in r and "lembrete_criar" in str(mem.pendencias) and not mem.itens, r)

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
