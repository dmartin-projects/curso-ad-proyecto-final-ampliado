# oauth/infrastructure/server/tokens_de_servicio.py — el access token de un servicio: un JWT (RFC 9068) (módulo 119)
#
# Para los resource servers que NO son Django (el maquetador, estadísticas): lo comprueban en local, con la clave
# pública del JWKS del servidor, sin preguntar a nadie. Los demás tokens siguen siendo opacos (gst_at_…): la API de
# Django los busca en su propia base de datos. El formato depende de quién lo va a leer, como en Auth0 o Keycloak.
#
# Se firma con la clave de los ID tokens (OIDC_RSA_PRIVATE_KEY, con su rotación del módulo 90) y se publica en el mismo
# JWKS. Lo que impide confundir un ID token con un access token es la cabecera `typ: at+jwt` (RFC 9068 §2.1), que el
# resource server exige (§4).
import time
import uuid
from functools import lru_cache

import jwt
from oauth2_provider.settings import oauth2_settings
from oauth2_provider.utils import jwk_from_pem

from oauth.infrastructure.server.certificado_del_cliente import huella_del_certificado

TYP = "at+jwt"


@lru_cache(maxsize=4)
def _kid(pem: str) -> str:
    return jwk_from_pem(pem).thumbprint()  # el mismo kid que publica el JWKS de DOT (RFC 7638)


def firmar(request) -> str:
    """El JWT para `request.audiencia_de_servicio`, ya validada y normalizada (ValidadorGastos.validate_scopes)."""
    pem = oauth2_settings.OIDC_RSA_PRIVATE_KEY
    ahora = int(time.time())
    cliente = request.client.client_id
    claims = {  # RFC 9068 §2.2
        "iss": oauth2_settings.OIDC_ISS_ENDPOINT,  # el issuer público, aunque el token se pida por la red interna
        "sub": cliente,  # sin usuario: el sujeto es el propio cliente
        "client_id": cliente,
        "aud": request.audiencia_de_servicio,  # UNA: un token por audiencia, que no sirve en otro servicio
        "scope": " ".join(request.scopes),
        "iat": ahora,
        "exp": ahora + request.expires_in,  # la vida que ha decidido el servidor (ServidorGastos): 300 s
        "jti": uuid.uuid4().hex,  # para los logs y, si un servicio quiere, para no aceptarlo dos veces
    }
    # Ejercicio 1 del 120 (RFC 8705): si el cliente llegó con mTLS a través del proxy, el token queda ligado a SU
    # certificado. Un resource server que lo comprueba no lo acepta por otra conexión, aunque alguien lo robe
    if huella := huella_del_certificado(request.headers):
        claims["cnf"] = {"x5t#S256": huella}
    return jwt.encode(claims, pem, algorithm="RS256", headers={"typ": TYP, "kid": _kid(pem)})
