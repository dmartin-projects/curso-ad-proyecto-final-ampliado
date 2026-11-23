# core/infrastructure/security/origenes.py — qué páginas son de Gastos (módulo 86)
"""Con el frontend en Vercel, la página vive en https://gastos.tudominio.com (o en una preview) y la API en
https://api.gastos.tudominio.com: el Origin ya no coincide con ALLOWED_HOSTS (el host de la API). Lo usan el
WebSocket (notificaciones/infrastructure/websocket/origenes.py) y el refresh y el logout de la cookie
(usuarios/infrastructure/api/permissions/desde_la_web.py). Se permite:

- WS_ORIGENES: orígenes exactos (la web de producción o la de staging);
- las previews de UN proyecto y UN equipo de Vercel, con el formato de sus URLs generadas
  (<proyecto>-<9 letras o cifras>-<equipo>.vercel.app). Nunca "*.vercel.app": cualquiera puede publicar ahí.

Sin nada configurado (desarrollo, E2E, tests), lo de siempre: el host del Origin tiene que estar en
ALLOWED_HOSTS. Los ajustes se leen en cada llamada (no al importar): override_settings funciona.
"""

import re
from urllib.parse import ParseResult

from channels.security.websocket import OriginValidator
from django.conf import settings


def patron_previews() -> re.Pattern | None:
    proyecto, equipo = settings.VERCEL_PREVIEW_PROYECTO, settings.VERCEL_PREVIEW_EQUIPO
    if not (proyecto and equipo):
        return None
    # re.escape: un "." sin escapar en el nombre aceptaría cualquier carácter
    return re.compile(rf"https://{re.escape(proyecto)}-[a-z0-9]{{9}}-{re.escape(equipo)}\.vercel\.app")


def origen_permitido(origen: str) -> bool:
    origen = origen.lower().rstrip("/")
    if origen in (o.lower().rstrip("/") for o in settings.WS_ORIGENES):
        return True
    patron = patron_previews()
    return bool(patron and patron.fullmatch(origen))  # fullmatch: ni prefijos ni sufijos de más


def es_de_gastos(origen: ParseResult) -> bool:
    """¿Viene de una página de Gastos? `origen`, el Origin (o un Referer) ya con urlparse."""
    if settings.WS_ORIGENES or patron_previews():
        return origen_permitido(f"{origen.scheme}://{origen.netloc}")
    # Sin configurar: como AllowedHostsOriginValidator (el patrón de Channels, con su "." de subdominios)
    return OriginValidator(None, settings.ALLOWED_HOSTS).validate_origin(origen)
