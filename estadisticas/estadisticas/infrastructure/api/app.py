# estadisticas/infrastructure/api/app.py — la aplicación FastAPI: el router principal (módulos 85 y 89)
#
# Como config/api_v1.py en el monolito, solo MONTA: la telemetría, cada versión de la API con su prefijo y los
# exception handlers. Ni un endpoint.
from fastapi import FastAPI

from estadisticas.ajustes import ajustes
from estadisticas.domain.exceptions.mes_mal_formado_exception import MesMalFormadoException
from estadisticas.infrastructure.api.exceptions.mes_mal_formado_handler import mes_mal_formado
from estadisticas.infrastructure.api.v1.router import router as v1
from estadisticas.infrastructure.api.v2.router import router as v2
from estadisticas.infrastructure.metrics.retraso_consumidor import registrar_metrica
from estadisticas.infrastructure.telemetry import telemetria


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
    )
    # El mismo prefijo en desarrollo y detrás de Caddy: sin reescribir rutas
    app.include_router(v1, prefix="/estadisticas/v1")
    app.include_router(v2, prefix="/estadisticas/v2")  # ejercicio 2: la v2 convive con la v1, que no cambia
    app.add_exception_handler(MesMalFormadoException, mes_mal_formado)
    telemetria.instrumentar_api(app)
    return app
