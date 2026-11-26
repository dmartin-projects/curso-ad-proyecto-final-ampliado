# core/domain/vo/credencial_de_persona.py — el token con el que una PERSONA ha llamado a Django (módulo 123)
from dataclasses import dataclass, field

from core.domain.enums.tipo_de_token import TipoDeToken


@dataclass(frozen=True, slots=True)
class CredencialDePersona:
    """El access token de la petición (el JWT de la SPA o un gst_at_ de una aplicación) y su tipo: lo que Django
    presenta como `subject_token` para conseguir un token EN NOMBRE de esa persona para otro servicio.

    Vive lo que dura la petición: nunca se guarda ni viaja en un mensaje de cola (caducaría antes de procesarse y
    quedaría guardado en el broker). En lo asíncrono, la identidad viaja como datos del encargo (el hogar y quién lo
    pidió), con la confianza que da el broker autenticado."""

    token: str = field(repr=False)  # ni en un log ni en una traza: repr() no lo enseña
    tipo: TipoDeToken
