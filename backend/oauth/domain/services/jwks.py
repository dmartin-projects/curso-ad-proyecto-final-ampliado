# oauth/domain/services/jwks.py — las claves públicas con las que un cliente firma sus aserciones (módulo 119)
#
# private_key_jwt (RFC 7523): el servidor no guarda un secreto del cliente, solo su JWKS (RFC 7517). Aquí se mira la
# FORMA (qué campos tiene cada clave): que la clave sea de verdad una clave lo comprueba el adapter al verificar.
from oauth.domain.exceptions.jwks_no_valido_exception import JwksNoValidoException

# Las partes privadas de una JWK (RFC 7518 §6.2.2 y §6.3.2): si llegan, alguien ha exportado la clave entera
PRIVADAS = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth", "k"})
TIPOS = frozenset({"RSA", "EC"})


def validar_jwks(jwks: dict) -> dict:
    """El JWKS tal cual si vale: {"keys": [...]}, al menos una, cada una pública, RSA o EC, con su kid y sin repetir."""
    claves = jwks.get("keys") if isinstance(jwks, dict) else None
    if not isinstance(claves, list) or not claves:
        raise JwksNoValidoException()
    kids = set()
    for clave in claves:
        if not isinstance(clave, dict) or clave.get("kty") not in TIPOS or PRIVADAS & set(clave):
            raise JwksNoValidoException()
        kid = clave.get("kid")
        if not isinstance(kid, str) or not kid or kid in kids:  # el kid elige la clave: sin él, o repetido, no se sabe
            raise JwksNoValidoException()
        kids.add(kid)
    return {"keys": claves}
