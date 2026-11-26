# estadisticas/infrastructure/api/dependencies/cliente_con_certificado.py — QUIÉN se conecta al listener interno: la
# identidad del certificado de cliente (módulo 120)
#
# El handshake (uvicorn, CERT_REQUIRED) ya ha comprobado que el certificado es de NUESTRA CA, está vigente y el cliente
# tiene su clave. Pero la CA firma los de todos los servicios: aquí se mira que sea uno de los permitidos (su SAN DNS,
# gastos-backend). Es la identidad de TRANSPORTE; el token de servicio (servicio_actual.py) sigue siendo la de
# APLICACIÓN. Un certificado válido de otro servicio: 403, sin llegar a mirar el token.
import logging
from typing import Annotated

from cryptography import x509
from fastapi import Depends, HTTPException, Request, status

from estadisticas.ajustes import Ajustes, ajustes

logger = logging.getLogger(__name__)


def identidades(pem: str) -> set[str]:
    certificado = x509.load_pem_x509_certificate(pem.encode())
    try:
        san = certificado.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return set()
    return set(san.get_values_for_type(x509.DNSName))


def cliente_con_certificado(request: Request, a: Annotated[Ajustes, Depends(ajustes)]) -> str:
    """La identidad (de entre las permitidas) del certificado con el que se conectó el cliente."""
    tls = request.scope.get("extensions", {}).get("tls") or {}
    cadena = tls.get("client_cert_chain") or []
    if not cadena:  # sin TLS o sin certificado: el listener interno no debería dejarlo llegar aquí
        logger.warning("Petición interna sin certificado de cliente: %s", request.url.path)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta el certificado de cliente")
    suyas = identidades(cadena[0])
    permitidas = suyas & a.interno_clientes
    if not permitidas:
        logger.warning("Certificado de %s en %s: no es un cliente permitido", sorted(suyas), request.url.path)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "El certificado no es de un cliente permitido")
    return min(permitidas)
