# core/infrastructure/identidad/claves_de_servicio.py — la pareja de claves de un cliente de servicio (módulo 119)
#
# La privada se queda en el cliente (GASTOS_BACKEND_CLAVE_OAUTH, en SSM); la pública, en el authorization server
# (crear_cliente_oauth --jwks). Una pública, en JWK (RFC 7517) con su kid = huella (RFC 7638): el mismo kid que el
# cliente pone en la cabecera de cada aserción (tokens_de_servicio_oauth.py).
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwcrypto import jwk


def nueva_clave_de_servicio() -> str:
    """Una clave RSA de 2048 bits en PEM (PKCS#8), como las del servidor (RS256)."""
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return clave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def jwk_publica(pem: str) -> dict:
    """La parte pública, con kid, alg y use: lo que se registra en el servidor."""
    clave = jwk.JWK.from_pem(pem.encode())
    publica = json.loads(clave.export_public())
    alg = "ES256" if publica["kty"] == "EC" else "RS256"
    return publica | {"kid": clave.thumbprint(), "alg": alg, "use": "sig"}
