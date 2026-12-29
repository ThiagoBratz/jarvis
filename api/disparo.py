"""O QStash chama aqui na hora de cada lembrete e do aviso das 9h: POST /api/disparo (assinado)."""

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

    def do_POST(self) -> None:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not 0 < tamanho <= 10_000:
            return self._responder(400, {"erro": "Tamanho inválido."})
        corpo = self.rfile.read(tamanho)
        try:
            segredos = alexa.segredos()
            mem = nucleo.memoria(segredos)
            tentativa = self.headers.get("Upstash-Retried", "0")
            self._responder(*avisos.disparar(mem, corpo, self.headers.get("Upstash-Signature", ""),
                                             segredos, int(tentativa) if tentativa.isdigit() else 0))
        except Exception as erro:  # noqa: BLE001 - 500 faz o QStash tentar de novo
            alexa.log.warning("disparo: %s", type(erro).__name__)
            self._responder(500, {"erro": "Deu erro aqui dentro."})

    def log_message(self, formato, *args) -> None:
        pass
