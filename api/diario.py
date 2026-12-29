"""Rotina diária da Vercel: programa o aviso das 9h e os lembretes dos próximos 7 dias."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cerebro import avisos, nucleo  # noqa: E402  (também acerta o fuso e o caminho dos módulos)
import lambda_function as alexa  # noqa: E402  (leitura dos segredos)


class handler(BaseHTTPRequestHandler):  # noqa: N801 - nome exigido pela Vercel
    def _responder(self, codigo: int, dados: dict) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self) -> None:
        try:
            mem = nucleo.memoria(alexa.segredos())
            self._responder(*avisos.diario(mem, self.headers.get("Authorization", "")))
        except Exception as erro:  # noqa: BLE001
            alexa.log.warning("diario: %s", type(erro).__name__)
            self._responder(500, {"erro": "Deu erro aqui dentro."})

    def log_message(self, formato, *args) -> None:
        pass
