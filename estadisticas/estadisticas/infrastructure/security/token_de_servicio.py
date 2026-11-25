# estadisticas/infrastructure/security/token_de_servicio.py — un JWT de servicio (RFC 9068) del authorization server de
# Gastos: quién llama cuando no es una persona (módulo 119)
#
# Las comprobaciones de RFC 9068 §4, en local, con la pública del JWKS del servidor (ClavesDeDjango, la misma clase que
# para los JWT de la SPA, con otra URL: son otras claves y otro emisor). `typ` = at+jwt es lo que impide que un ID token
# (firmado con la misma clave) pase por un access token; `aud`, que un token del maquetador valga aquí.
from dataclasses import dataclass

import jwt

TYPS = frozenset({"at+jwt", "application/at+jwt"})
ALGORITMOS = ["RS256"]
MARGEN = 5  # segundos


class TokenNoValido(Exception):  # noqa: N818 — el motivo va al log, no a quien llama
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True, slots=True)
class Servicio:
    client_id: str
    scopes: frozenset[str]
    jti: str


class ValidadorDeServicio:
    def __init__(self, claves: jwt.PyJWKClient, *, emisor: str, audiencia: str):
        self.claves, self.emisor, self.audiencia = claves, emisor, audiencia

    def validar(self, token: str) -> Servicio:
        """El servicio que llama, o TokenNoValido. PyJWKClientConnectionError sube: no se sabe (503)."""
        try:
            cabecera = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise TokenNoValido("no es un JWT") from None
        if str(cabecera.get("typ", "")).lower() not in TYPS:
            raise TokenNoValido(f"typ {cabecera.get('typ')!r}: no es un access token")
        if cabecera.get("alg") not in ALGORITMOS:
            raise TokenNoValido(f"alg {cabecera.get('alg')!r}")
        try:
            clave = self.claves.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientConnectionError:
            raise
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
            raise TokenNoValido(type(e).__name__) from None
        return Servicio(str(claims["client_id"]), frozenset(str(claims.get("scope", "")).split()), str(claims["jti"]))
