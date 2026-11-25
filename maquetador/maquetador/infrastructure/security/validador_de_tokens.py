# maquetador/infrastructure/security/validador_de_tokens.py — las comprobaciones de un JWT de servicio (RFC 9068 §4)
# (módulo 119)
#
# Sin gRPC: lo usa el interceptor (token_de_servicio.py), y el composition root lo monta sin conocer gRPC.
# - `typ` = at+jwt: un ID token va firmado con la misma clave, y sin esto pasaría por un access token (token confusion);
# - el algoritmo, de una lista blanca (RS256): nunca el que diga la cabecera (ni "none", ni HS256 con la pública);
# - `iss` exacto, `aud` = el del maquetador (un token para estadísticas no vale aquí), `exp` con un margen pequeño.
from dataclasses import dataclass

import jwt

TYPS = frozenset({"at+jwt", "application/at+jwt"})  # RFC 9068 §4: los dos
ALGORITMOS = ["RS256"]
MARGEN = 5  # segundos de diferencia de reloj que se toleran


class TokenNoValido(Exception):  # noqa: N818 — el motivo va a los logs, no a quien llama
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True, slots=True)
class Llamante:
    client_id: str
    scopes: frozenset[str]
    jti: str


class ValidadorDeTokens:
    """Las comprobaciones de RFC 9068 §4. `claves.clave(token)`: la pública del kid del token (ClavesDelEmisor)."""

    def __init__(self, claves, *, emisor: str, audiencia: str):
        self.claves, self.emisor, self.audiencia = claves, emisor, audiencia

    def validar(self, token: str) -> Llamante:
        try:
            cabecera = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise TokenNoValido("no es un JWT") from None
        if str(cabecera.get("typ", "")).lower() not in TYPS:
            raise TokenNoValido(f"typ {cabecera.get('typ')!r}: no es un access token")
        if cabecera.get("alg") not in ALGORITMOS:
            raise TokenNoValido(f"alg {cabecera.get('alg')!r}")
        try:
            clave = self.claves.clave(token)
        except jwt.PyJWKClientConnectionError:
            raise  # no se sabe: que decida quien llama (UNAVAILABLE)
        except jwt.PyJWTError:
            raise TokenNoValido("kid desconocido") from None
        try:
            claims = jwt.decode(
                token,
                clave,
                algorithms=ALGORITMOS,
                audience=self.audiencia,
                issuer=self.emisor,
                leeway=MARGEN,
                options={"require": ["iss", "sub", "aud", "exp", "iat", "client_id", "jti"]},
            )
        except jwt.PyJWTError as e:
            raise TokenNoValido(type(e).__name__) from None  # ExpiredSignature, InvalidAudience, InvalidIssuer…
        return Llamante(str(claims["client_id"]), frozenset(str(claims.get("scope", "")).split()), str(claims["jti"]))
