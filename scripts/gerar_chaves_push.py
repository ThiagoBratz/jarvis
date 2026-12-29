"""Cria o par de chaves VAPID das notificações e mostra na tela. Nada é salvo.

    pip install cryptography
    python scripts/gerar_chaves_push.py

Cole cada valor direto na Vercel. Não mande em chat nem grave no projeto.
"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


chave = ec.generate_private_key(ec.SECP256R1())
privada = chave.private_numbers().private_value.to_bytes(32, "big")
publica = chave.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
print("VAPID_PUBLIC_KEY")
print(b64(publica))
print("\nVAPID_PRIVATE_KEY  (secreta)")
print(b64(privada))
