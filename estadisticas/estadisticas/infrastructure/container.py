# estadisticas/infrastructure/container.py — composition root del servicio de estadísticas (módulo 89)
#
# El ÚNICO sitio que sabe qué implementación va detrás de cada interfaz y de dónde sale cada cosa (configuración,
# sesiones, reloj). Una función por use case, como en el monolito (módulo 87), con la interfaz como tipo de
# retorno. La usan los tres adapters de entrada:
#
# - la API, con Depends: `Depends(container.obtener_tendencia)`. Las funciones de los use cases de consulta piden a
#   su vez su reloj con Depends, así que FastAPI monta el use case de cada petición (y en un test se cambia una pieza
#   con app.dependency_overrides[container.reloj]);
# - el consumidor de Kafka, que pide container.procesar_lote() al arrancar;
# - el comando de reconstruir, que pide container.reconstruir_proyeccion().
#
# Cada use case recibe su unidad de trabajo (UnidadDeTrabajoSQL) con la lista de SUS repositories: al empezar la
# transacción, ella les da la sesión. Nada de sesiones por petición: la transacción es del use case.
#
# Funciones y no un framework de DI: montar un use case cuesta microsegundos y se lee de un vistazo. En un test con
# base de datos, una pieza se cambia con monkeypatch.setattr(container, "MovimientoCommandRepositorySQL", …).
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from estadisticas.ajustes import ajustes
from estadisticas.application.borrar_proyeccion_del_hogar_use_case.borrar_proyeccion_del_hogar_use_case import (
    BorrarProyeccionDelHogarUseCase,
)
from estadisticas.application.borrar_proyeccion_del_hogar_use_case.i_borrar_proyeccion_del_hogar_use_case import (
    IBorrarProyeccionDelHogarUseCase,
)
from estadisticas.application.obtener_dias_semana_use_case.i_obtener_dias_semana_use_case import (
    IObtenerDiasSemanaUseCase,
)
from estadisticas.application.obtener_dias_semana_use_case.obtener_dias_semana_use_case import (
    ObtenerDiasSemanaUseCase,
)
from estadisticas.application.obtener_resumen_informe_use_case.i_obtener_resumen_informe_use_case import (
    IObtenerResumenInformeUseCase,
)
from estadisticas.application.obtener_resumen_informe_use_case.obtener_resumen_informe_use_case import (
    ObtenerResumenInformeUseCase,
)
from estadisticas.application.obtener_sin_revisar_use_case.i_obtener_sin_revisar_use_case import (
    IObtenerSinRevisarUseCase,
)
from estadisticas.application.obtener_sin_revisar_use_case.obtener_sin_revisar_use_case import (
    ObtenerSinRevisarUseCase,
)
from estadisticas.application.obtener_tendencia_use_case.i_obtener_tendencia_use_case import IObtenerTendenciaUseCase
from estadisticas.application.obtener_tendencia_use_case.obtener_tendencia_use_case import ObtenerTendenciaUseCase
from estadisticas.application.ports.i_reloj import IReloj
from estadisticas.application.procesar_lote_use_case.i_procesar_lote_use_case import IProcesarLoteUseCase
from estadisticas.application.procesar_lote_use_case.procesar_lote_use_case import ProcesarLoteUseCase
from estadisticas.application.reconstruir_proyeccion_use_case.i_reconstruir_proyeccion_use_case import (
    IReconstruirProyeccionUseCase,
)
from estadisticas.application.reconstruir_proyeccion_use_case.reconstruir_proyeccion_use_case import (
    ReconstruirProyeccionUseCase,
)
from estadisticas.domain.enums.topic import Topic
from estadisticas.domain.repositories.i_membresia_query_service import IMembresiaQueryService
from estadisticas.domain.repositories.i_progreso_query_service import IProgresoQueryService
from estadisticas.domain.repositories.i_sesion_cerrada_query_service import ISesionCerradaQueryService
from estadisticas.infrastructure.clock.reloj_sistema import RelojSistema
from estadisticas.infrastructure.database.repositories.membresia_command_repository_sql import (
    MembresiaCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.membresia_query_service_sql import MembresiaQueryServiceSQL
from estadisticas.infrastructure.database.repositories.movimiento_command_repository_sql import (
    MovimientoCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.movimiento_query_service_sql import MovimientoQueryServiceSQL
from estadisticas.infrastructure.database.repositories.progreso_command_repository_sql import (
    ProgresoCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.progreso_query_service_sql import ProgresoQueryServiceSQL
from estadisticas.infrastructure.database.repositories.proyeccion_del_hogar_command_repository_sql import (
    ProyeccionDelHogarCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.sesion_cerrada_command_repository_sql import (
    SesionCerradaCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.sesion_cerrada_query_service_sql import (
    SesionCerradaQueryServiceSQL,
)
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL
from estadisticas.infrastructure.database.sql.unidad_de_trabajo_sql import UnidadDeTrabajoSQL
from estadisticas.infrastructure.kafka.conexion import config_kafka
from estadisticas.infrastructure.messaging.aparcados_kafka import AparcadosKafka
from estadisticas.infrastructure.messaging.grupo_kafka import GrupoKafka
from estadisticas.infrastructure.security.claves_de_django import ClavesDeDjango
from estadisticas.infrastructure.security.introspeccion import Introspeccion
from estadisticas.infrastructure.security.token_de_servicio import ValidadorDeServicio
from estadisticas.infrastructure.telemetry.trazas_otel import TrazasOTel


# ── Lo que viene de fuera (dependencias de FastAPI) ──
def reloj() -> IReloj:
    return RelojSistema(ajustes().zona_horaria)


Reloj = Annotated[IReloj, Depends(reloj)]


@lru_cache
def claves_jwt() -> ClavesDeDjango:
    """Una por proceso: la caché del JWKS vive en ella (módulo 90)."""
    return ClavesDeDjango(ajustes().jwt_jwks_url)


def emisor_jwt() -> str:
    return ajustes().jwt_issuer


@lru_cache
def claves_del_servidor_oauth() -> ClavesDeDjango:
    """Módulo 119: las del authorization server (/api/oauth/.well-known/jwks.json), no las de la SPA. Una por
    proceso."""
    return ClavesDeDjango(ajustes().oauth_jwks_url)


def validador_de_servicio() -> ValidadorDeServicio:
    a = ajustes()
    return ValidadorDeServicio(claves_del_servidor_oauth(), emisor=a.oauth_emisor, audiencia=a.oauth_audiencia)


# ── Query services que usa la API fuera de un use case (permisos, salud y sesiones cerradas) ──
@asynccontextmanager
async def _con_su_transaccion[T: IDatabaseRepositorySQL](servicio: T) -> AsyncIterator[T]:
    """El servicio, con una unidad de trabajo solo para él: quien lo usa la abre y la cierra con `async with`, y la
    transacción no se queda abierta el resto de la petición."""
    async with UnidadDeTrabajoSQL(servicio):
        yield servicio


def membresia_query_service() -> AbstractAsyncContextManager[IMembresiaQueryService]:
    return _con_su_transaccion(MembresiaQueryServiceSQL())


def progreso_query_service() -> AbstractAsyncContextManager[IProgresoQueryService]:
    return _con_su_transaccion(ProgresoQueryServiceSQL())


def sesion_cerrada_query_service() -> AbstractAsyncContextManager[ISesionCerradaQueryService]:
    """Módulo 92: la autenticación rechaza los access tokens de una sesión ya cerrada en Gastos."""
    return _con_su_transaccion(SesionCerradaQueryServiceSQL())


# ── Los use cases de consulta (la API) ──
def obtener_tendencia(r: Reloj) -> IObtenerTendenciaUseCase:
    movimientos, progreso = MovimientoQueryServiceSQL(), ProgresoQueryServiceSQL()
    return ObtenerTendenciaUseCase(
        uow=UnidadDeTrabajoSQL(movimientos, progreso), movimientos=movimientos, progreso=progreso, reloj=r
    )


def obtener_dias_semana(r: Reloj) -> IObtenerDiasSemanaUseCase:
    movimientos, progreso = MovimientoQueryServiceSQL(), ProgresoQueryServiceSQL()
    return ObtenerDiasSemanaUseCase(
        uow=UnidadDeTrabajoSQL(movimientos, progreso), movimientos=movimientos, progreso=progreso, reloj=r
    )


def obtener_sin_revisar(r: Reloj) -> IObtenerSinRevisarUseCase:
    movimientos, progreso = MovimientoQueryServiceSQL(), ProgresoQueryServiceSQL()
    return ObtenerSinRevisarUseCase(
        uow=UnidadDeTrabajoSQL(movimientos, progreso), movimientos=movimientos, progreso=progreso, reloj=r
    )


def obtener_resumen_informe(r: Reloj) -> IObtenerResumenInformeUseCase:
    """Módulo 119: para Django (el informe del día 1), por /v1/interno/."""
    movimientos, progreso = MovimientoQueryServiceSQL(), ProgresoQueryServiceSQL()
    return ObtenerResumenInformeUseCase(
        uow=UnidadDeTrabajoSQL(movimientos, progreso), movimientos=movimientos, progreso=progreso, reloj=r
    )


def introspeccion() -> Introspeccion:
    """Ejercicio 1 del 119: preguntar al authorization server por un token (operaciones de alto riesgo)."""
    a = ajustes()
    return Introspeccion(a.oauth_introspeccion_url, a.oauth_client_id, a.oauth_client_secret.get_secret_value())


def borrar_proyeccion_del_hogar() -> IBorrarProyeccionDelHogarUseCase:
    """Ejercicio 1 del 119: un use case de comando que pide la API, con su unidad de trabajo, como los demás."""
    proyeccion = ProyeccionDelHogarCommandRepositorySQL()
    return BorrarProyeccionDelHogarUseCase(uow=UnidadDeTrabajoSQL(proyeccion), proyeccion=proyeccion)


# ── Los use cases de comando (el consumidor y los comandos) ──
def procesar_lote() -> IProcesarLoteUseCase:
    a = ajustes()
    movimientos, membresias = MovimientoCommandRepositorySQL(), MembresiaCommandRepositorySQL()
    progreso, sesiones = ProgresoCommandRepositorySQL(), SesionCerradaCommandRepositorySQL()
    return ProcesarLoteUseCase(
        uow=UnidadDeTrabajoSQL(movimientos, membresias, progreso, sesiones),  # todos, en la misma transacción
        movimientos=movimientos,
        membresias=membresias,
        progreso=progreso,
        sesiones=sesiones,
        aparcados=AparcadosKafka(config_kafka(a), a.topic_dlq),  # módulo 121: su usuario, que puede escribir en su DLQ
        trazas=TrazasOTel(),
        topics={
            a.topic_movimientos: Topic.MOVIMIENTOS,
            a.topic_membresias: Topic.MEMBRESIAS,
            a.topic_sesiones: Topic.SESIONES,
        },
    )


def reconstruir_proyeccion() -> IReconstruirProyeccionUseCase:
    a = ajustes()
    movimientos, membresias = MovimientoCommandRepositorySQL(), MembresiaCommandRepositorySQL()
    progreso = ProgresoCommandRepositorySQL()
    return ReconstruirProyeccionUseCase(
        grupo=GrupoKafka(config_kafka(a), a.kafka_grupo),
        uow=UnidadDeTrabajoSQL(movimientos, membresias, progreso),
        movimientos=movimientos,
        membresias=membresias,
        progreso=progreso,
    )
