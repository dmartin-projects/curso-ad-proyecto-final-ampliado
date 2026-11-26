# estadisticas/api.py — punto de entrada de la API: `uvicorn estadisticas.api:app` (el CMD del Dockerfile, módulo 85)
#
# El código está en infrastructure/api (módulo 89). Este archivo solo existe para que el comando no cambie.
import logging

from estadisticas.infrastructure.api.app import crear_app

# Los logs del servicio. uvicorn configura solo los suyos (uvicorn, uvicorn.access, sin propagar): sin esto, un INFO de
# estadisticas.* no saldría por ningún sitio. Antes de crear la app, que ya escribe alguno ("OpenTelemetry activo")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = crear_app()
