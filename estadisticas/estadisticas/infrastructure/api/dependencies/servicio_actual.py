# estadisticas/infrastructure/api/dependencies/servicio_actual.py — quién llama a los endpoints internos: un SERVICIO,
# con su JWT de client credentials (módulo 119)
#
# Los endpoints de /v1/interno/ no son para personas: el JWT de la SPA no vale (otro emisor, otra audiencia y sin
# `typ: at+jwt`), ni el de un servicio para otra audiencia. Un fallo de autenticación es 401 con `invalid_token` (RFC
# 6750 §3.1: el cliente sabe que debe pedir otro), y la falta de scope, 403 con `insufficient_scope`.
import logging
from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from estadisticas.infrastructure import container
from estadisticas.infrastructure.security.introspeccion import Introspeccion, IntrospeccionNoDisponible
from estadisticas.infrastructure.security.token_de_servicio import Servicio, TokenNoValido, ValidadorDeServicio

bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def servicio_con(scope: str) -> Callable[..., Servicio]:
    """La dependencia de un endpoint interno: el servicio que llama, si su token vale y tiene `scope`."""

    def servicio_actual(
        credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        validador: Annotated[ValidadorDeServicio, Depends(container.validador_de_servicio)],
    ) -> Servicio:
        if credenciales is None:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "Falta el token de servicio", {"WWW-Authenticate": "Bearer"}
            )
        try:
            servicio = validador.validar(credenciales.credentials)
        except TokenNoValido as e:
            logger.info("Token de servicio rechazado: %s", e.motivo)
            cabecera = {"WWW-Authenticate": 'Bearer error="invalid_token"'}
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "El token de servicio no vale", cabecera) from e
        except jwt.PyJWKClientConnectionError as e:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "No se pueden comprobar las credenciales ahora"
            ) from e
        if scope not in servicio.scopes:
            logger.info("%s sin el scope %s", servicio.client_id, scope)
            cabecera = {"WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{scope}"'}
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Falta el scope {scope}", cabecera)
        return servicio

    return servicio_actual


def servicio_con_introspeccion(scope: str) -> Callable[..., Servicio]:
    """Ejercicio 1 del 119: para una operación de alto riesgo, además de comprobar el JWT en local, se pregunta al
    authorization server si sigue vivo (RFC 7662). Un token revocado hace un minuto vale en local; aquí, no. Si el
    servidor no contesta, 503: la operación no se hace sin saberlo (fail closed)."""
    en_local = servicio_con(scope)

    def servicio_vivo(
        servicio: Annotated[Servicio, Depends(en_local)],
        credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        introspeccion: Annotated[Introspeccion, Depends(container.introspeccion)],
    ) -> Servicio:
        try:
            vivo = introspeccion.activo(credenciales.credentials)
        except IntrospeccionNoDisponible as e:
            logger.warning("Sin introspección (%s): no se hace la operación", e)
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No se puede comprobar el token ahora") from e
        if vivo is None:
            logger.info("Token de %s revocado (introspección)", servicio.client_id)
            cabecera = {"WWW-Authenticate": 'Bearer error="invalid_token"'}
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "El token de servicio no vale", cabecera)
        return servicio

    return servicio_vivo
