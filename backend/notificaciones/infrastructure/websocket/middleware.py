# notificaciones/infrastructure/websocket/middleware.py — el ticket de un solo uso que autentica el WebSocket (módulos 76, 88 y 92)
import secrets
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache

from usuarios.infrastructure.api.sessions.peticion import sesion_cerrada

DURACION_TICKET = 30  # segundos


def crear_ticket(usuario, sid: str | None = None) -> str:
    """Un ticket de un solo uso y 30 s de vida para abrir el WebSocket (en vez del JWT en la URL). Módulo 92: con el
    sid de la sesión que lo pide, para cerrar el socket cuando se cierre la sesión."""
    ticket = secrets.token_urlsafe(32)
    cache.set(f"ws-ticket:{ticket}", {"usuario": usuario.pk, "sid": sid}, timeout=DURACION_TICKET)
    return ticket


async def _consumir_ticket(ticket: str) -> dict | None:
    clave = f"ws-ticket:{ticket}"
    datos = await cache.aget(clave)
    if datos is not None and await cache.adelete(clave):  # adelete devuelve False si otro lo consumió antes
        return datos
    return None


@database_sync_to_async
def _usuario(usuario_id: int):
    return get_user_model().objects.filter(pk=usuario_id, is_active=True).first() or AnonymousUser()


class TicketAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        ticket = parse_qs(scope["query_string"].decode()).get("ticket", [""])[0]
        datos = await _consumir_ticket(ticket) if ticket else None
        sid = datos["sid"] if datos else None
        # Módulo 92: la sesión se pudo cerrar en los 30 s entre pedir el ticket y conectar (el aviso a su grupo
        # llegaría antes de que el socket esté en él): se comprueba aquí
        if datos is None or (sid and await database_sync_to_async(sesion_cerrada)(sid)):
            scope["user"], scope["sid"] = AnonymousUser(), None
        else:
            scope["user"], scope["sid"] = await _usuario(datos["usuario"]), sid
        return await super().__call__(scope, receive, send)
