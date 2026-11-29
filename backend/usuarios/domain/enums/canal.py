# usuarios/domain/enums/canal.py — dónde se abre una sesión (ejercicio 3 del módulo 91 y cuerpo del 92)
from enum import StrEnum


class Canal(StrEnum):
    """Dónde se abre la sesión. La SPA recibe sus tokens; las páginas del authorization server (módulo 90: login y
    consentimiento) usan la sesión de Django. Las dos pasan por IniciarSesionUseCase."""

    SPA = "spa"
    AUTORIZACION = "autorizacion"
