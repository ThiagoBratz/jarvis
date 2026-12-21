"""Porta do app e do PC na Vercel: POST https://<projeto>.vercel.app/api/jarvis

Corpo JSON: {"acao": "conversar", "texto": "..."}. As ações e quem pode usar
cada uma estão em cerebro/porta.py.
"""

from __future__ import annotations

import json
import sys
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cerebro import porta  # noqa: E402  (também acerta o fuso e o caminho dos módulos)
import lambda_function as alexa  # noqa: E402  (leitura dos segredos)

TAMANHO_MAXIMO = 3_200_000


class handler(BaseHTTPRequestHandler):  # noqa: N801 - nome exigido pela Vercel
    def _responder(self, codigo: int, dados: dict, cookie: str | None = None) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(corpo)

    def _chave(self) -> str:
        autorizacao = self.headers.get("Authorization", "")
        if autorizacao.startswith("Bearer "):
            return autorizacao[7:].strip()
        try:
            item = SimpleCookie(self.headers.get("Cookie", "")).get(porta.COOKIE)
        except CookieError:
            return ""
        return item.value if item else ""

    def _descartar(self, tamanho: int) -> None:
        """Lê e joga fora o corpo grande demais antes de responder. Sem isso, o
        Windows derruba a conexão e quem mandou nem recebe o aviso de erro."""
        resta = min(max(tamanho, 0), 6_000_000)
        while resta > 0:
            pedaco = self.rfile.read(min(resta, 65536))
            if not pedaco:
                break
            resta -= len(pedaco)

    def do_GET(self) -> None:
        self._responder(200, {"jarvis": "online"})

    def do_POST(self) -> None:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho <= 0 or tamanho > TAMANHO_MAXIMO:
            self._descartar(tamanho)
            return self._responder(413 if tamanho > 0 else 400, {"erro": "Tamanho inválido."})
        corpo = self.rfile.read(tamanho)
        # Exigir JSON impede que um formulário de outro site mande pedidos no seu lugar
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self._responder(415, {"erro": "Mande JSON."})
        try:
            dados = json.loads(corpo)
            if not isinstance(dados, dict):
                raise ValueError
        except ValueError:
            return self._responder(400, {"erro": "Pedido inválido."})
        try:
            self._responder(*porta.atender(alexa.segredos(), dados, self._chave()))
        except Exception as erro:  # noqa: BLE001 - nunca mostra detalhes internos para fora
            alexa.log.exception("erro na API: %s", type(erro).__name__)
            self._responder(500, {"erro": "Deu erro aqui dentro. Tenta de novo."})

    def log_message(self, formato, *args) -> None:
        pass
