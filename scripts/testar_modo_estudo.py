"""Testes do "modo estudo". Nada é aberto e o volume não muda: o Windows é de mentira."""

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
for frase in ("modo estudo", "ativar modo estudo", "Jarvis, modo estudo.", "ativa o modo de estudo"):
    r = computador.classificar(frase)
    confere(f'"{frase}"', r == {"acao": "modo_estudo"}, r)
confere("frase comum não ativa", computador.classificar("o que é o modo estudo") is None)
r = computador.classificar("abre o VS Code")
confere('"abre o VS Code" continua', r == {"acao": "abrir", "nome": "vs code"}, r)
r = computador.classificar("volume em 40")
confere('"volume em 40" continua', r == {"acao": "volume", "nivel": 40}, r)

print("=== O que o modo estudo faz ===")
abertos: list[str] = []
volumes: list[int] = []


def mixer_falso(usar):
    def mudar(nivel):
        volumes.append(nivel)
        return nivel
    return usar(lambda: 50, mudar, lambda: False)


computador.os = SimpleNamespace(name="nt", path=os.path, startfile=lambda alvo: abertos.append(str(alvo)))
computador._mixer = mixer_falso
computador._menu_iniciar = lambda: {"visual studio code": Path("Visual Studio Code.lnk")}

fala = computador.executar({"acao": "modo_estudo"})
confere("abre o VS Code e a Alura", abertos == ["Visual Studio Code.lnk", "https://cursos.alura.com.br"], abertos)
confere("volume em 30", volumes == [30], volumes)
confere("responde 'Modo estudo ativado.'", fala == "Modo estudo ativado.", fala)

computador._menu_iniciar = lambda: {}
volumes.clear()
fala = computador.executar({"acao": "modo_estudo"})
confere("sem VS Code: avisa e faz o resto", "não consegui abrir o VS Code" in fala and volumes == [30], fala)

print(f"\nResultado: {ok} OK, {falhas} falha(s)")
sys.exit(1 if falhas else 0)
