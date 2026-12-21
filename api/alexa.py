"""Porta de entrada da Alexa na Vercel: POST https://<projeto>.vercel.app/api/alexa

Etapa 3.2: a Amazon parou de aceitar skills hospedadas por ela (Alexa-hosted)
em dezembro de 2026, então o núcleo da skill (alexa_nuvem/lambda) roda numa
função Python da Vercel, no plano grátis. A Vercel publica de novo sozinha a
cada `git push` no GitHub.

Como agora o endereço é público, cada pedido passa pela MESMA conferência da
Etapa 3 (hub/verificacao.py): assinatura da Amazon, certificado
echo-api.amazon.com e horário de no máximo 150 s. Depois o núcleo confere o ID
da skill e o seu ID de usuário. Pedido falso não chega na lógica.

As chaves (clima, agenda, e-mail, Gemini, ponte) ficam na variável de ambiente
JARVIS_SEGREDOS da Vercel, nunca no repositório.
"""

from __future__ import annotations

import asyncio
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "alexa_nuvem" / "lambda"), str(RAIZ)]

import lambda_function as nucleo  # noqa: E402
from hub import verificacao  # noqa: E402

TAMANHO_MAXIMO = 64 * 1024
VERIFICAR_ASSINATURA = True   # só os testes desligam


class handler(BaseHTTPRequestHandler):  # noqa: N801 - nome exigido pela Vercel
    def _responder(self, codigo: int, dados: dict) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _descartar(self, tamanho: int) -> None:
        """Lê e joga fora o corpo grande demais antes de responder. Sem isso, o
        Windows derruba a conexão e quem mandou nem recebe o aviso de erro."""
        resta = min(max(tamanho, 0), 6_000_000)
        while resta > 0:
            pedaco = self.rfile.read(min(resta, 65536))
            if not pedaco:
                break
            resta -= len(pedaco)

    def do_GET(self) -> None:  # para conferir no navegador se está no ar (não mostra nada secreto)
        self._responder(200, {"jarvis": "online", "configurado": bool(nucleo.segredos())})

    def do_POST(self) -> None:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho <= 0 or tamanho > TAMANHO_MAXIMO:
            self._descartar(tamanho)
            return self._responder(413 if tamanho else 400, {"erro": "tamanho inválido"})
        corpo = self.rfile.read(tamanho)
        try:
            dados = json.loads(corpo)
        except ValueError:
            return self._responder(400, {"erro": "pedido inválido"})
        if VERIFICAR_ASSINATURA:
            try:
                asyncio.run(verificacao.verificar_pedido(
                    self.headers, corpo, (dados.get("request") or {}).get("timestamp", "")))
            except verificacao.AssinaturaInvalida as erro:
                nucleo.log.warning("pedido recusado (%s)", erro)
                return self._responder(400, {"erro": "assinatura inválida"})
        try:
            resposta = nucleo.lambda_handler(dados)
        except PermissionError:
            return self._responder(403, {"erro": "skill não autorizada"})
        self._responder(200, resposta)

    def log_message(self, formato, *args) -> None:  # o log da Vercel já registra cada pedido
        pass
