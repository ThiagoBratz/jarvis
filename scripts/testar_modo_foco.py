"""Testes do "modo foco". Nada é aberto e o som não muda: o Windows é de mentira."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hub import computador  # noqa: E402

ok = falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global ok, falhas
    ok, falhas = (ok + 1, falhas) if condicao else (ok, falhas + 1)
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe}"))


print("=== Frases ===")
for frase in ("modo foco", "ativar modo foco", "Jarvis, modo foco.", "ativa o modo de foco"):
    r = computador.classificar(frase)
    confere(f'"{frase}"', r == {"acao": "modo_foco"}, r)
confere("frase comum não ativa", computador.classificar("o que é o modo foco") is None)

print("=== O que o modo foco faz ===")
abertos: list[str] = []
som = {"mudo": False}


def mixer_falso(usar):
    def mudo():
        som["mudo"] = not som["mudo"]
        return som["mudo"]
    return usar(lambda: 50, lambda nivel: nivel, mudo)


computador.os = SimpleNamespace(name="nt", path=os.path, startfile=lambda alvo: abertos.append(str(alvo)))
computador._mixer = mixer_falso
computador._menu_iniciar = lambda: {"visual studio code": Path("Visual Studio Code.lnk")}
computador._vs_code_para_frente = lambda: None

fala = computador.executar({"acao": "modo_foco"})
confere("abre só o VS Code", abertos == ["Visual Studio Code.lnk"], abertos)
confere("som mudo", som["mudo"], som)
confere("responde 'Modo foco ativado.'", fala == "Modo foco ativado.", fala)

abertos.clear()
computador._vs_code_para_frente = lambda: True
fala = computador.executar({"acao": "modo_foco"})
confere("já aberto: não abre outra janela", abertos == [] and fala == "Modo foco ativado.", (abertos, fala))
confere("já mudo: continua mudo", som["mudo"], som)

computador._vs_code_para_frente = lambda: None
computador._menu_iniciar = lambda: {}
som["mudo"] = False
fala = computador.executar({"acao": "modo_foco"})
confere("sem VS Code: avisa e tira o som", "não consegui abrir o VS Code" in fala and som["mudo"], fala)

print(f"\nResultado: {ok} OK, {falhas} falha(s)")
sys.exit(1 if falhas else 0)
