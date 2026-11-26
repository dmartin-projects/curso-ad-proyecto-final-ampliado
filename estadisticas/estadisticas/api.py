# estadisticas/api.py — punto de entrada de la API: `uvicorn estadisticas.api:app` (el CMD del Dockerfile, módulo 85)
#
# El código está en infrastructure/api (módulo 89). Este archivo solo existe para que el comando no cambie.

from estadisticas.infrastructure.api.app import crear_app
from estadisticas.infrastructure.telemetry.registro import configurar_logs

# Los logs del servicio. uvicorn configura solo los suyos (uvicorn, uvicorn.access, sin propagar): sin esto, un INFO de
# estadisticas.* no saldría por ningún sitio. Antes de crear la app, que ya escribe alguno ("OpenTelemetry activo")
configurar_logs()  # módulo 124: texto o JSON (LOG_FORMAT), con el trace_id
app = crear_app()
