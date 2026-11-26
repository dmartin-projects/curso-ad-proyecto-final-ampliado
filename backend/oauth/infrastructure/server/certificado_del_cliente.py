# oauth/infrastructure/server/certificado_del_cliente.py — el certificado de mTLS del cliente, que llega del proxy
# (ejercicio 1 del módulo 120: RFC 8705 §3 y RFC 9440)
#
# Para ligar un token a un certificado (certificate-bound access token, `cnf: {"x5t#S256": …}`), el authorization
# server tiene que VER el certificado con el que se conectó el cliente. Django está detrás de un proxy que termina el
# TLS (el Caddy interno del ejercicio: infra/caddy/interno.caddy), así que el certificado le llega en una cabecera:
# `Client-Cert: :<DER en base64>:` (RFC 9440: un Byte Sequence de RFC 8941, entre dos puntos).
#
# Una cabecera la puede poner cualquiera que llegue a Django: solo vale si la petición viene del proxy
# (OAUTH_CLIENT_CERT_DESDE, las redes de las que se acepta; vacío, nunca). El proxy, además, la sustituye siempre: un
# cliente no puede colar la suya (RFC 9440 §5).
import base64
import hashlib
import ipaddress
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
    redes = [ipaddress.ip_network(r) for r in settings.OAUTH_CLIENT_CERT_DESDE]
    try:
        remoto = ipaddress.ip_address(cabeceras.get("REMOTE_ADDR", ""))
    except ValueError:
        remoto = None
    if remoto is None or not any(remoto in red for red in redes):
        logger.warning("Client-Cert desde %s, que no es el proxy de confianza: se ignora", cabeceras.get("REMOTE_ADDR"))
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
