"""Negrito e listas só no app do celular, e o teclado. Não precisa de internet nem de chaves.

    python scripts\testar_formatacao.py
O Gemini é de mentira e a memória fica desligada: nada é criado nem apagado.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

try:
    import psycopg  # noqa: F401
except ImportError:      # sem a biblioteca do banco: aqui o banco não é usado
    falso, linhas = types.ModuleType("psycopg"), types.ModuleType("psycopg.rows")
    falso.Connection = falso.OperationalError = Exception
    linhas.dict_row = None
    sys.modules.update({"psycopg": falso, "psycopg.rows": linhas})

from cerebro import especialistas, nucleo  # noqa: E402
import gemini  # noqa: E402
from hub import ia  # noqa: E402

falhas = 0


def confere(nome: str, condicao, detalhe="") -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}" + ("" if condicao else f"  -> {detalhe!r}"))


BRUTO = "## Hoje\r\n* **dentista** às 14h\n\n\n\n*treino* às 18h\n1. água"
LIMPO = "Hoje\n- **dentista** às 14h\n\ntreino às 18h\n1. água"

confere("com tela: mantém negrito e listas", ia.limpar(BRUTO, 1200, formatado=True) == LIMPO, ia.limpar(BRUTO, 1200, formatado=True))
corrido = ia.limpar(BRUTO, 1200)
confere("sem tela: texto corrido, como antes", "*" not in corrido and "\n" not in corrido, corrido)
cortado = ia.limpar("**abc def ghi**", 10, formatado=True)
confere("corte não deixa negrito aberto", cortado == "abc def", cortado)
cortado = ia.limpar("Leve isto:\n1. água\n2. toalha", 22, formatado=True)
confere("corte não deixa número de lista solto", cortado == "Leve isto:\n1. água", cortado)

sistemas = []


def gemini_falso(cfg, sistema, *a, **k):
    sistemas.append(sistema)
    return {"texto": BRUTO, "chamada": None}


gemini.conversar = gemini_falso
especialistas.preparar = lambda s: None
SEGREDOS = {"gemini": {}, "memoria": {}}

for aparelho in ("iphone", "alexa", "siri", "pc"):
    fala = nucleo.conversar(SEGREDOS, "me conta uma piada", aparelho)["fala"]
    if aparelho == "iphone":
        confere("iphone: IA pode formatar", "**negrito**" in sistemas[-1] and "sem markdown" not in sistemas[-1])
        confere("iphone: resposta chega formatada", fala == LIMPO, fala)
    else:
        confere(f"{aparelho}: IA continua sem formatação", "sem markdown" in sistemas[-1])
        confere(f"{aparelho}: resposta em texto corrido", "*" not in fala and "\n" not in fala, fala)

publico = RAIZ / "public"
html, sw, previa = ((publico / n).read_text(encoding="utf-8") for n in ("index.html", "sw.js", "previa.js"))
confere("teclado.js carrega depois do app.js", 0 < html.find('src="/app.js"') < html.find('src="/teclado.js"'))
confere("teclado.js no cache e na prévia", '"/teclado.js"' in sw and '"/teclado.js"' in previa)

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
