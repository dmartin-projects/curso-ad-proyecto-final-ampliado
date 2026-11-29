# estadisticas/infrastructure/api/app.py — las aplicaciones FastAPI: los routers montados (módulos 85, 89 y 120)
#
# Como config/api_v1.py en el monolito, solo MONTAN: la telemetría, cada versión de la API con su prefijo y los
# exception handlers. Ni un endpoint. Dos aplicaciones, cada una en su proceso y su puerto:
# - crear_app: la API pública (la de Angular, detrás de Caddy), con el JWT de la SPA;
# - crear_app_interna (módulo 120): los endpoints para otros servicios, solo con mTLS (python -m estadisticas.interno).
#   En la pública ni existen: una ruta que no está no se puede publicar por error.
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request

from estadisticas.ajustes import ajustes
from estadisticas.domain.exceptions.mes_mal_formado_exception import MesMalFormadoException
from estadisticas.infrastructure.api.dependencies.cliente_con_certificado import cliente_con_certificado
from estadisticas.infrastructure.api.exceptions.mes_mal_formado_handler import mes_mal_formado
from estadisticas.infrastructure.api.v1.router import router as v1
from estadisticas.infrastructure.api.v1.routers import interno_router
from estadisticas.infrastructure.api.v2.router import router as v2
from estadisticas.infrastructure.database.sql import sqlalchemy_setup
from estadisticas.infrastructure.metrics import caducidad
from estadisticas.infrastructure.metrics.retraso_consumidor import registrar_metrica
from estadisticas.infrastructure.telemetry import red, telemetria


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
    """El motor asíncrono nace con la aplicación, dentro de su event loop, y se cierra con ella (las dos aplicaciones,
    cada una en su proceso)."""
    sqlalchemy_setup.iniciar()
    yield
    await sqlalchemy_setup.cerrar()


def crear_app() -> FastAPI:
    if telemetria.configurar("estadisticas-api"):
        registrar_metrica()  # módulo 85, ejercicio 2: el retraso del consumidor, medido desde la API
    app = FastAPI(
        title="Estadísticas de Gastos",
        version="1.0",
        # En producción, sin documentación ni esquema públicos (Django tampoco publica el suyo)
        docs_url="/estadisticas/docs" if ajustes().publicar_docs else None,
        openapi_url="/estadisticas/openapi.json" if ajustes().publicar_docs else None,
        redoc_url=None,
        lifespan=ciclo_de_vida,
    )
    # El mismo prefijo en desarrollo y detrás de Caddy: sin reescribir rutas
    app.include_router(v1, prefix="/estadisticas/v1")
    app.include_router(v2, prefix="/estadisticas/v2")  # ejercicio 2: la v2 convive con la v1, que no cambia
    app.add_exception_handler(MesMalFormadoException, mes_mal_formado)
    telemetria.instrumentar_api(app)
    return app


async def medir_camino(request: Request, call_next):
    """Módulo 124: el RED de los endpoints internos, del lado del servidor. El camino lo pone la dependencia que sabe
    quién llama (rest-m2m o rest-obo); si la petición no llega a ella (sin certificado, sin token), «rest». Un 4xx
    también cuenta como error: entre servicios propios, un 401 o un 403 es una mala configuración o un ataque."""
    inicio = time.perf_counter()
    estado, error = 500, None
    try:
        respuesta = await call_next(request)
        estado = respuesta.status_code
        return respuesta
    except Exception as e:
        error = type(e).__name__
        raise
    finally:
        ruta = request.scope.get("route")
        red.registrar(
            red.SERVIDOR,
            getattr(request.state, "camino", "rest"),
            getattr(ruta, "path", "sin-ruta"),
            time.perf_counter() - inicio,
            error=error or (str(estado) if estado >= 400 else None),
        )


def crear_app_interna() -> FastAPI:
    """Los endpoints internos (/estadisticas/v1/interno/…): cada petición, de una conexión con el certificado de un
    cliente permitido (la dependencia del router) y con su token de servicio (la de cada endpoint)."""
    if telemetria.configurar("estadisticas-interno") and ajustes().interno_tls_dir:
        caducidad.registrar(ajustes().interno_tls_dir)  # los días que le quedan a su certificado (alerta a 14)
    app = FastAPI(
        title="Estadísticas de Gastos (interno)",
        version="1.0",
        docs_url=None,
        openapi_url=None,
        redoc_url=None,
        lifespan=ciclo_de_vida,
    )
    app.include_router(
        interno_router.router, prefix="/estadisticas/v1", dependencies=[Depends(cliente_con_certificado)]
    )
    app.add_exception_handler(MesMalFormadoException, mes_mal_formado)
    app.middleware("http")(medir_camino)
    telemetria.instrumentar_api(app)
    return app
