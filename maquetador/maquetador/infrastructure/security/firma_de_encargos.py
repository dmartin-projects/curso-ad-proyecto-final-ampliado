# maquetador/infrastructure/security/firma_de_encargos.py — ejercicio 1 del 122: comprobar la firma de un encargo
#
# El JWS de la cabecera x-firma (lo pone Django: backend/informes/infrastructure/cola/firma.py), comprobado con el JWKS
# de quien encarga (MAQUETADOR_FIRMANTES: las claves PÚBLICAS de gastos-backend, el gastos-backend.jwks.json del 119).
# No sustituye a lo que comprueba el broker (el user_id): lo completa. Una firma vale fuera del broker y después de él.
import hashlib
import json
from pathlib import Path

import jwt

TIPO = "gastos-encargo+jwt"
CABECERA = "x-firma"


class FirmaNoValidaException(ValueError):
    """Sin firma (si se exige), con una que no es de un firmante conocido o que no es de ESTE mensaje: a la DLQ."""


def canonico(cuerpo: bytes) -> bytes:
    """La misma forma que firma Django: claves ordenadas, sin espacios (el orden de los bytes publicados no importa)."""
    return json.dumps(json.loads(cuerpo), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class VerificadorDeFirmas:
    def __init__(self, jwks: dict, *, emisores: frozenset[str]):
        self.claves = {k.key_id: k for k in jwt.PyJWKSet.from_dict(jwks).keys}
        self.emisores = emisores

    @classmethod
    def desde_archivo(cls, ruta: Path, *, emisores: frozenset[str]) -> "VerificadorDeFirmas":
        return cls(json.loads(ruta.read_text()), emisores=emisores)

    def comprobar(self, firma: str | None, cuerpo: bytes, *, tipo: str, correlation_id: str, message_id: str):
        """La caducidad (`exp`) la comprueba PyJWT con el reloj de la máquina, con 5 s de margen."""
        if not firma:
            raise FirmaNoValidaException("sin firma")
        try:
            cabecera = jwt.get_unverified_header(firma)
            if cabecera.get("typ") != TIPO:
                raise FirmaNoValidaException(f"typ {cabecera.get('typ')!r}")
            clave = self.claves.get(cabecera.get("kid"))
            if clave is None:
                raise FirmaNoValidaException(f"kid {cabecera.get('kid')!r} desconocido")
            claims = jwt.decode(
                firma, clave.key, algorithms=["RS256"], options={"require": ["iss", "sub", "mid", "sha256", "exp"]},
                leeway=5,
            )  # fmt: skip
        except jwt.PyJWTError as e:
            raise FirmaNoValidaException(type(e).__name__) from None
        if claims["iss"] not in self.emisores:
            raise FirmaNoValidaException(f"emisor {claims['iss']!r}")
        # Que sea la firma de ESTE mensaje: un JWS bueno copiado a otro encargo (otro trabajo, otro cuerpo) no vale
        if (claims["sub"], claims["mid"], claims.get("typ")) != (correlation_id, message_id, tipo):
            raise FirmaNoValidaException("la firma es de otro mensaje")
        if claims["sha256"] != hashlib.sha256(canonico(cuerpo)).hexdigest():
            raise FirmaNoValidaException("el cuerpo no es el que se firmó")
