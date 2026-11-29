# estadisticas/infrastructure/api/dependencies/acceso_al_resumen.py — quién puede leer el resumen del informe de un
# hogar, con cuál de sus dos identidades (módulos 119 y 123)
#
#   Servicio (client credentials)   gastos-backend en su propio nombre, sin persona detrás (el informe del día 1). Es
#                                   el trusted subsystem del 119: estadísticas se fía de que solo pide los hogares
#                                   que debe. Scope estadisticas:informes.
#   EnNombreDe (token exchange)     gastos-backend en nombre de la persona que espera la vista previa. Estadísticas no
#                                   se fía de Django: aplica la regla de siempre (la persona es miembro del hogar, si no
#                                   404, como hogar_permitido) y la sesión de la que salió no se ha cerrado. Scope
#                                   gastos:leer (el de leer sus datos), y el actor, de los permitidos.
#
# El control de acceso mira el actor ACTUAL (el `act` de fuera) y la persona; los `act` de dentro (quién actuó antes)
# solo van a la auditoría. RFC 8693 §4.1: los actores anteriores son informativos, no cuentan para decidir.
#
# Módulo 124: la identidad, también en la traza (atributos del span de la petición: client_id, la cadena de act y si
# es en nombre de alguien; nunca el token) y en las métricas RED (el camino, rest-m2m o rest-obo, en request.state).
import logging
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from opentelemetry import trace
from starlette.concurrency import run_in_threadpool

from estadisticas.ajustes import Ajustes, ajustes
from estadisticas.domain.repositories.i_membresia_query_service import IMembresiaQueryService
from estadisticas.domain.repositories.i_sesion_cerrada_query_service import ISesionCerradaQueryService
from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.dependencies.servicio_actual import (
    bearer,
    exigir_scope,
    quien_llama,
    token_no_vale,
)
from estadisticas.infrastructure.security.token_de_servicio import EnNombreDe, ValidadorDeServicio
from estadisticas.infrastructure.telemetry import red

logger = logging.getLogger(__name__)
SCOPE_DE_SERVICIO = "estadisticas:informes"
SCOPE_EN_NOMBRE_DE = "gastos:leer"


@dataclass(frozen=True, slots=True)
class Acceso:
    """Quién lee, para la auditoría: «gastos-backend» o «gastos-backend por el usuario 7 (act …)»."""

    descripcion: str
    jti: str
    client_id: str
    persona: int | None = None


Membresias = Annotated[AbstractAsyncContextManager[IMembresiaQueryService], Depends(container.membresia_query_service)]


async def acceso_al_resumen(
    request: Request,
    hogar_id: int,
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    validador: Annotated[ValidadorDeServicio, Depends(container.validador_de_servicio)],
    a: Annotated[Ajustes, Depends(ajustes)],
    membresias: Annotated[
        AbstractAsyncContextManager[IMembresiaQueryService], Depends(container.membresia_query_service)
    ],
    sesiones: Annotated[
        AbstractAsyncContextManager[ISesionCerradaQueryService], Depends(container.sesion_cerrada_query_service)
    ],
) -> Acceso:
    # En el threadpool: validar puede descargar el JWKS del authorization server (urllib, síncrono)
    llamante = await run_in_threadpool(quien_llama, credenciales, validador)
    delegado = isinstance(llamante, EnNombreDe)
    request.state.camino = red.REST_OBO if delegado else red.REST_M2M
    span = trace.get_current_span()
    span.set_attribute("gastos.camino", request.state.camino)
    span.set_attribute("gastos.identidad.client_id", llamante.client_id)
    span.set_attribute("gastos.identidad.en_nombre_de", delegado)
    if delegado:
        span.set_attribute("gastos.identidad.act", llamante.cadena)
    if not delegado:
        exigir_scope(llamante.client_id, llamante.scopes, SCOPE_DE_SERVICIO)
        return Acceso(llamante.client_id, llamante.jti, llamante.client_id)
    # En nombre de una persona: el actor de ahora, y solo él
    if llamante.actor not in a.delegacion_actores:
        logger.warning("Actor %s no permitido (cadena %s)", llamante.actor, llamante.cadena)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ese servicio no puede pedir esto en nombre de nadie")
    exigir_scope(llamante.cadena, llamante.scopes, SCOPE_EN_NOMBRE_DE)
    if llamante.sid:  # 92b: una sesión cerrada en Gastos, llega por gastos.sesiones
        async with sesiones as s:
            cerrada = await s.cerrada(llamante.sid)
        if cerrada:
            logger.info("Token de %s en nombre de %s: su sesión se ha cerrado", llamante.actor, llamante.persona)
            raise token_no_vale()
    async with membresias as m:
        es_miembro = await m.es_miembro(hogar_id, llamante.persona)
    if not es_miembro:  # 404 y no 403: no revelar que el hogar existe
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No encontrado")
    descripcion = f"{llamante.actor} por el usuario {llamante.persona} (act {llamante.cadena})"
    return Acceso(descripcion, llamante.jti, llamante.client_id, llamante.persona)
