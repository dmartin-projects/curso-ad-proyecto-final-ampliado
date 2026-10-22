# core/infrastructure/security/claves_jwt.py — las claves de los JWT de la SPA (módulo 85)
#
# Sin Django: la usan los ajustes (la pública se deriva de la privada), los de tests y E2E (una clave nueva en cada
# arranque) y el comando generar_clave_jwt. Django firma con la privada; quien solo verifica (el servicio de
# estadísticas) tiene la pública, que no sirve para fabricar tokens.
import base64
import hashlib
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm


def nueva_clave_privada() -> str:
    """Una clave RSA de 2048 bits en PEM (PKCS#8): el mínimo de RS256 (RFC 7518 §3.3)."""
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return clave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def publica_de(privada: str) -> str:
    """La pública (PEM) de una privada. Vacía si no hay privada: `check` y `spectacular` arrancan sin clave."""
    if not privada:
        return ""
    clave = serialization.load_pem_private_key(privada.encode(), password=None)
    return (
        clave.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )


def jwk_de(publica: str) -> dict:
    """La clave pública como JWK, con su `kid`: la huella del RFC 7638 (la misma la calcule quien la calcule)."""
    jwk = RSAAlgorithm.to_jwk(serialization.load_pem_public_key(publica.encode()), as_dict=True)
    canonica = json.dumps({k: jwk[k] for k in ("e", "kty", "n")}, separators=(",", ":"), sort_keys=True)
    kid = base64.urlsafe_b64encode(hashlib.sha256(canonica.encode()).digest()).rstrip(b"=").decode()
    return {**jwk, "kid": kid, "alg": "RS256", "use": "sig"}
