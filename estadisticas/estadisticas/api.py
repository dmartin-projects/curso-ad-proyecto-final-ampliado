# estadisticas/api.py — punto de entrada de la API: `uvicorn estadisticas.api:app` (el CMD del Dockerfile, módulo 85)
#
# El código está en infrastructure/api (módulo 89). Este archivo solo existe para que el comando no cambie.
import logging

from estadisticas.infrastructure.api.app import crear_app

# Módulo 119: los logs del servicio (la auditoría de los endpoints internos es INFO). uvicorn configura solo los suyos
# (uvicorn, uvicorn.access, sin propagar): sin esto, un INFO de estadisticas.* no saldría por ningún sitio
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = crear_app()
