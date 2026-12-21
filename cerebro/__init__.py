"""O cérebro único do JARVIS (Etapa 5).

iPhone, Alexa e PC conversam com ESTE pacote, que roda na Vercel. Por isso
todos têm a mesma memória. Peças:

    nucleo.py         coordenador: entende o pedido e chama o especialista
    especialistas.py  agenda, e-mail, tarefas, pesquisa, clima e notícias, memória
    memoria.py        PostgreSQL (Neon): conversas, fatos, confirmações, aparelhos
    porta.py          a API usada pelo app e pelo PC: login e ações

Reaproveita o que a Alexa na nuvem já tinha (alexa_nuvem/lambda: fontes.py e
gemini.py) e as regras do Hub (hub/comandos.py, agenda_texto.py, frases.py).
"""

import os
import sys
import time
from pathlib import Path

_LAMBDA = str(Path(__file__).resolve().parent.parent / "alexa_nuvem" / "lambda")
if _LAMBDA not in sys.path:
    sys.path.insert(0, _LAMBDA)

# A Vercel roda em UTC: hora, saudação e agenda precisam do fuso de Brasília.
if hasattr(time, "tzset"):      # no Windows não existe, e lá o fuso do PC já é o certo
    os.environ["TZ"] = "<-03>3"
    time.tzset()
