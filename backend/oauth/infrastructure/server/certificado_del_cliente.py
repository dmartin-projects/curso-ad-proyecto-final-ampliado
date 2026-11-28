# oauth/infrastructure/server/certificado_del_cliente.py — el certificado de mTLS del cliente, que llega del proxy
# (ejercicio 1 del módulo 120: RFC 8705 §3 y RFC 9440)
#
# Para ligar un token a un certificado (certificate-bound access token, `cnf: {"x5t#S256": …}`), el authorization
# server tiene que VER el certificado con el que se conectó el cliente. Django está detrás de un proxy que termina el
# TLS (el Caddy interno del ejercicio: infra/caddy/interno.caddy), así que el certificado le llega en una cabecera:
# `Client-Cert: :<DER en base64>:` (RFC 9440: un Byte Sequence de RFC 8941, entre dos puntos).
#
# Una cabecera la puede poner cualquiera que llegue a Django: solo vale si la petición viene del proxy. Y eso no lo
# dice la IP: web corre con FORWARDED_ALLOW_IPS="*" (compose.prod.yaml, módulo 86), así que uvicorn pone en
# REMOTE_ADDR lo que diga X-Forwarded-For, y cualquier contenedor que llegue a web:8000 elige la suya. Lo dice un
# secreto que solo tienen el proxy y Django (OAUTH_CLIENT_CERT_SECRETO; vacío, nunca), en X-Proxy-Interno, como el
# X-Origen-Vercel del 86. El proxy, además, sustituye las dos cabeceras siempre: un cliente no puede colar las suyas
# (RFC 9440 §2.4).
import base64
import hashlib
import hmac
import logging

from cryptography import x509
from django.conf import settings

logger = logging.getLogger(__name__)


def huella_del_certificado(cabeceras: dict) -> str | None:
    """x5t#S256 (RFC 8705 §3.1: SHA-256 del DER, en base64url sin relleno) del certificado del proxy de confianza, o
    None si no hay (o no se puede fiar de quien lo manda, o no es un certificado)."""
    valor = (cabeceras.get("HTTP_CLIENT_CERT") or "").strip()
    if not valor:
        return None
    secreto = settings.OAUTH_CLIENT_CERT_SECRETO.encode()
    if not secreto or not hmac.compare_digest((cabeceras.get("HTTP_X_PROXY_INTERNO") or "").encode(), secreto):
        logger.warning(
            "Client-Cert sin el secreto del proxy de confianza (desde %s): se ignora", cabeceras.get("REMOTE_ADDR")
        )
        return None
    if not (len(valor) > 2 and valor[0] == valor[-1] == ":"):
        logger.warning("Client-Cert mal formada (RFC 9440: :base64:): se ignora")
        return None
    try:
        der = base64.b64decode(valor[1:-1], validate=True)
        x509.load_der_x509_certificate(der)
    except ValueError:
        logger.warning("Client-Cert no es un certificado: se ignora")
        return None
    return base64.urlsafe_b64encode(hashlib.sha256(der).digest()).rstrip(b"=").decode()
