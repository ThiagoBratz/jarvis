"""Confere os arquivos do app do celular (public/). Não precisa de internet nem de chaves.

É uma conferência do código, não da tela: a aparência se testa em public/previa.html.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
falhas = 0


def ler(nome: str) -> str:
    return (PUBLIC / nome).read_text(encoding="utf-8")


def confere(nome: str, condicao) -> None:
    global falhas
    falhas += 0 if condicao else 1
    print(f"  {'OK   ' if condicao else 'FALHA'} {nome}")


html, js, css, sw = ler("index.html"), ler("app.js"), ler("app.css"), ler("sw.js")
topo = html.split("<header>")[1].split("</header>")[0]
ids = set(re.findall(r'\bid="([\w-]+)"', html))
faltando = set(re.findall(r'\$\("([\w-]+)"\)', js)) - ids

confere("orbe no topo", 'id="orbe"' in topo)
confere(f"todo elemento usado no app.js existe na tela {faltando or ''}", not faltando)
confere("nenhum HTML montado a partir de texto", not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", js))
confere("separador de dia", '"Hoje"' in js and '"Ontem"' in js)
confere("balão de digitando", "digitando" in js and ".digitando" in css)
confere("botão de descer", "descer" in ids)
confere("sem tema claro", "prefers-color-scheme" not in css)
confere("versão do cache subiu", 'CACHE = "jarvis-6.1"' not in sw)

print(f"\nResultado: {falhas} falha(s)")
sys.exit(1 if falhas else 0)
