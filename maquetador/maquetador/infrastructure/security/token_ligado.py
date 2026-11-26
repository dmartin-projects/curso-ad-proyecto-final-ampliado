# maquetador/infrastructure/security/token_ligado.py — un token ligado a un certificado solo vale por ESA conexión
# (ejercicio 1 del módulo 120: RFC 8705 §3)
#
# Si el JWT trae `cnf: {"x5t#S256": …}` (el authorization server lo puso porque el cliente pidió el token con mTLS),
# la huella SHA-256 del certificado de esta conexión tiene que ser esa. Así, un token robado no sirve a quien no tenga
# también la clave privada de ese certificado: es un token «con dueño», no al portador. Con `exigir` (MAQUETADOR_
# EXIGIR_CNF), además, un token sin `cnf` no vale.
#
# El token ya lo ha validado token_de_servicio.py (firma, iss, aud…): aquí solo se lee su `cnf`. Si no vale, la
# respuesta será la de ese interceptor (este solo mira los que pasan).
import base64
import hashlib
import logging
import ssl

import grpc
import jwt

from maquetador.infrastructure.security.certificado_de_cliente import envolver
from maquetador.infrastructure.security.token_de_servicio import LIBRES

logger = logging.getLogger(__name__)


def huella(pem: bytes) -> str:
    der = ssl.PEM_cert_to_DER_cert(pem.decode())
    return base64.urlsafe_b64encode(hashlib.sha256(der).digest()).rstrip(b"=").decode()


class TokenLigado(grpc.aio.ServerInterceptor):
    def __init__(self, *, exigir: bool = False):
        self.exigir = exigir

    async def intercept_service(self, continuation, details: grpc.HandlerCallDetails):
        handler = await continuation(details)
        if handler is None or details.method in LIBRES:
            return handler
        return envolver(handler, lambda context: self._comprobar(context, details.method))

    def _comprobar(self, context: grpc.aio.ServicerContext, metodo: str) -> tuple[grpc.StatusCode, str] | None:
        _, _, token = dict(context.invocation_metadata() or ()).get("authorization", "").partition(" ")
        try:
            cnf = jwt.decode(token, options={"verify_signature": False}).get("cnf") or {}
        except jwt.PyJWTError:
            return None  # no es un JWT: lo rechaza token_de_servicio.py
        esperada = cnf.get("x5t#S256")
        if esperada is None:
            return (
                (grpc.StatusCode.UNAUTHENTICATED, "El token no está ligado a un certificado") if self.exigir else None
            )
        pem = (context.auth_context().get("x509_pem_cert") or [b""])[0]
        if not pem or huella(pem) != esperada:
            logger.warning("Token ligado a otro certificado en %s", metodo)
            return grpc.StatusCode.UNAUTHENTICATED, "El token está ligado a otro certificado"
        return None
