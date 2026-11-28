# oauth/infrastructure/server/asercion_de_cliente.py — private_key_jwt: el cliente se autentica con un JWT que firma
# con SU clave privada (RFC 7523 §2.2 y §3, con lo que añade el RFC 10070, que lo actualiza) (módulo 119)
#
# django-oauth-toolkit 3.4.1 no lo trae (está en el «Unreleased» de su changelog) y oauthlib 4.0 solo tiene el lado
# del cliente: ValidadorGastos.authenticate_client llama a esto. Cuando una versión de DOT lo incluya, se cambia por el
# suyo. Cada regla tiene su test de ataque (oauth/tests/infrastructure/web/test_private_key_jwt.py).
#
# Lo que viaja ya no es un secreto que vale hasta que se rota: es una aserción que caduca en segundos, que no se puede
# usar dos veces (`jti`) y que solo vale para este servidor (`aud` = su issuer). El servidor guarda solo la clave
# PÚBLICA: quien lea su base de datos no puede hacerse pasar por el cliente.
import hashlib
import time
from collections.abc import Callable

import jwt
from django.core.cache import cache

TIPO = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"  # client_assertion_type (RFC 7523 §2.2)
TYP = "client-authentication+jwt"  # RFC 10070: el tipo explícito (SHOULD), para no confundirla con otro JWT
ALGORITMOS = ("RS256", "ES256")  # lista blanca: nunca el que diga la cabecera (ni "none", ni HS256 con la pública)
VIDA_MAXIMA = 60  # segundos: una aserción es para el momento, no para guardarla
MARGEN = 5  # segundos de diferencia de reloj que se toleran entre las dos máquinas


class AsercionNoValida(Exception):  # noqa: N818 — el nombre dice lo que es; el motivo va a los logs, no al cliente
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def verificar(
    asercion: str,
    *,
    emisor: str,
    client_id: str | None,
    claves_de: Callable[[str], dict | None],
    ahora: float | None = None,
) -> str:
    """El client_id de la aserción, si vale. `claves_de(client_id)`: su JWKS registrado (None si no tiene).

    AsercionNoValida con el motivo si no: la firma, el `aud`, la vida, el `jti` repetido…"""
    ahora = time.time() if ahora is None else ahora
    try:
        cabecera = jwt.get_unverified_header(asercion)
        sin_verificar = jwt.decode(asercion, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise AsercionNoValida("no es un JWT") from None
    if cabecera.get("typ") not in (None, "JWT", TYP):  # un at+jwt (o cualquier otro tipo) no es una aserción
        raise AsercionNoValida(f"typ {cabecera.get('typ')!r}")
    if (alg := cabecera.get("alg")) not in ALGORITMOS:
        raise AsercionNoValida(f"alg {alg!r}")
    iss, sub = sin_verificar.get("iss"), sin_verificar.get("sub")
    if not isinstance(iss, str) or not iss or sub != iss:  # §3: iss y sub son el client_id
        raise AsercionNoValida("iss y sub tienen que ser el client_id")
    if client_id is not None and client_id != iss:  # si además manda client_id, el mismo
        raise AsercionNoValida("client_id distinto de iss")

    clave = _clave(claves_de(iss), cabecera.get("kid"), alg)
    try:
        claims = jwt.decode(
            asercion,
            clave,
            algorithms=[alg],
            options={"require": ["iss", "sub", "aud", "exp", "jti"], "verify_aud": False},
            leeway=MARGEN,
        )
    except jwt.ExpiredSignatureError:
        raise AsercionNoValida("caducada") from None
    except jwt.PyJWTError as e:
        raise AsercionNoValida(f"firma o claims: {e}") from None

    # RFC 10070 §4: `aud` es el issuer del servidor, como ÚNICO valor. No la URL del token endpoint (el RFC 7523 la
    # dejaba usar; el 10070 la prohíbe): el cliente la lee de los metadatos, y un servidor malicioso puede anunciar como
    # suyo el token endpoint de otro, recibir una aserción con ese `aud` y presentarla allí (audience injection)
    aud = claims["aud"]
    if isinstance(aud, list):
        aud = aud[0] if len(aud) == 1 else None
    if aud != emisor:
        token_endpoint = aud is not None and str(aud).rstrip("/") == f"{emisor}/token"
        raise AsercionNoValida("aud es el token endpoint, no el issuer" if token_endpoint else f"aud {claims['aud']!r}")
    if claims["exp"] - ahora > VIDA_MAXIMA + MARGEN or claims["exp"] - claims.get("iat", ahora) > VIDA_MAXIMA:
        raise AsercionNoValida("vive más de 60 s")
    jti = claims["jti"]
    if not isinstance(jti, str) or not jti:
        raise AsercionNoValida("sin jti")
    # Un solo uso: el jti se guarda hasta que la aserción caduca (después, ya no vale por `exp`). cache.add es atómico
    # en Redis: de dos peticiones a la vez con la misma aserción, solo una entra
    clave_jti = f"oauth:jti:{hashlib.sha256(f'{iss}:{jti}'.encode()).hexdigest()}"
    if not cache.add(clave_jti, 1, timeout=max(1, int(claims["exp"] - ahora) + MARGEN)):
        raise AsercionNoValida("jti repetido")
    return iss


def _clave(jwks: dict | None, kid: str | None, alg: str):
    """La clave pública del kid de la cabecera, de entre las registradas. Sin kid, solo si hay una."""
    claves = (jwks or {}).get("keys") or []
    if kid is not None:
        claves = [c for c in claves if c.get("kid") == kid]
    if len(claves) != 1:
        raise AsercionNoValida("clave no registrada")
    try:
        return jwt.PyJWK(claves[0], algorithm=alg).key  # una clave RSA no vale con ES256 (ni al revés)
    except jwt.PyJWTError:
        raise AsercionNoValida("la clave no es de ese algoritmo") from None
