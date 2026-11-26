# estadisticas/infrastructure/security/token_de_servicio.py — un JWT de servicio (RFC 9068) del authorization server de
# Gastos: quién llama cuando no es una persona (módulo 119), o un servicio EN NOMBRE de una persona (módulo 123)
#
# Las comprobaciones de RFC 9068 §4, en local, con la pública del JWKS del servidor (ClavesDeDjango, la misma clase que
# para los JWT de la SPA, con otra URL: son otras claves y otro emisor). `typ` = at+jwt es lo que impide que un ID token
# (firmado con la misma clave) pase por un access token; `aud`, que un token del maquetador valga aquí.
#
# Módulo 123: los dos tipos de token que emite el servidor para estadísticas, con las mismas comprobaciones:
#   sin `act`  un servicio en su propio nombre (client credentials): Servicio
#   con `act`  un token exchange (RFC 8693): `sub` es la PERSONA y `act.sub`, el servicio que actúa por ella: EnNombreDe
# Un `act` puede llevar dentro otro `act` (A actúa por B, que actuaba por la persona). RFC 8693 §4.1: el de fuera es el
# actor ACTUAL; los de dentro son historia, para la auditoría, y no cuentan para el control de acceso.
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


@dataclass(frozen=True, slots=True)
class EnNombreDe:
    """Un servicio (`actor`, el `act.sub` de fuera) en nombre de una persona (`persona`, el `sub`)."""

    persona: int
    actor: str
    client_id: str
    scopes: frozenset[str]
    jti: str
    sid: str | None  # la sesión de la SPA de la que salió (si salió de una): cerrada, el token ya no vale
    anteriores: tuple[str, ...]  # los actores de los `act` de dentro, del más reciente al primero: solo auditoría

    @property
    def cadena(self) -> str:
        """Para el log: «gastos-backend» o «informes ← gastos-backend» (el actual primero)."""
        return " ← ".join((self.actor, *self.anteriores))


class ValidadorDeServicio:
    def __init__(self, claves: jwt.PyJWKClient, *, emisor: str, audiencia: str):
        self.claves, self.emisor, self.audiencia = claves, emisor, audiencia

    def validar(self, token: str) -> Servicio | EnNombreDe:
        """Quién llama, o TokenNoValido. PyJWKClientConnectionError sube: no se sabe (503)."""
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
        scopes = frozenset(str(claims.get("scope", "")).split())
        if "act" not in claims:
            return Servicio(str(claims["client_id"]), scopes, str(claims["jti"]))
        actores = _actores(claims["act"])
        if not str(claims["sub"]).isdigit():
            raise TokenNoValido("act sin una persona en sub")
        sid = claims.get("sid")
        return EnNombreDe(
            persona=int(claims["sub"]),
            actor=actores[0],
            client_id=str(claims["client_id"]),
            scopes=scopes,
            jti=str(claims["jti"]),
            sid=str(sid) if sid else None,
            anteriores=tuple(actores[1:]),
        )


def _actores(act) -> list[str]:
    """Los `sub` de la cadena de `act`, de fuera adentro. Cada uno, un objeto con `sub` (RFC 8693 §4.1)."""
    actores = []
    while act is not None:
        if not isinstance(act, dict) or not isinstance(act.get("sub"), str) or not act["sub"]:
            raise TokenNoValido("act mal formado")
        actores.append(act["sub"])
        act = act.get("act")
        if len(actores) > 8:
            raise TokenNoValido("act demasiado anidado")
    return actores
