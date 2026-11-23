# notificaciones/infrastructure/websocket/origenes.py — qué páginas pueden abrir el WebSocket (módulos 86 y 88)
"""El OriginValidator de Channels con la lista de páginas de Gastos (core/infrastructure/security/origenes.py): la
web de producción o de staging y sus previews de Vercel, o, sin configurar, el host del Origin en ALLOWED_HOSTS."""

from channels.security.websocket import OriginValidator

from core.infrastructure.security.origenes import es_de_gastos


class ValidadorOrigen(OriginValidator):
    def __init__(self, application):
        super().__init__(application, allowed_origins=[])

    def valid_origin(self, parsed_origin):
        return parsed_origin is not None and es_de_gastos(parsed_origin)  # sin cabecera Origin: no es un navegador
