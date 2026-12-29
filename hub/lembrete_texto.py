""""lembrete" ou "me lembra" é lembrete; "agenda"/"agendar" é Google Agenda.

As regras rápidas (PC, app, Alexa) usam esta função para NÃO mexer num pedido de
lembrete: ele segue para a IA, que tem as ferramentas próprias (cerebro/lembretes.py).
"lembra que..." continua sendo memória.
"""

from __future__ import annotations

import re

from hub.agenda_texto import normalizar

LEMBRETE = re.compile(r"\blembretes?\b"
                      r"|\bme (?:(?:re)?lembr(?:a|e|ar)|avis(?:a|e|ar))\b"
                      r"|\blembr(?:a|e)[ -]me\b"
                      r"|\blembr(?:a|e) (?:de|pra|para) (?!que\b|mim\b)"
                      r"|\bnao (?:me )?deix(?:a|e) (?:eu )?esquecer\b")


def eh_lembrete(texto: str) -> bool:
    return bool(LEMBRETE.search(normalizar(texto)))
