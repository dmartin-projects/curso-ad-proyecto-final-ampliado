# usuarios/infrastructure/api/permissions/desde_la_web.py — refresh y logout, solo desde Gastos (módulos 35 y 86)
from urllib.parse import urlparse

from rest_framework.permissions import BasePermission

from core.infrastructure.security.origenes import es_de_gastos


class DesdeLaWeb(BasePermission):
    """Las views que usan la cookie del refresh: solo desde una página de Gastos (Origin o, si falta, Referer), con
    la misma lista que el WebSocket. SameSite=Strict la frena desde otro *site*, pero otro subdominio del dominio
    (la tienda en www.tudominio.com) es el mismo *site*: su página podría cerrar la sesión o rotar el refresh. Sin
    Origin ni Referer, pasa: un navegador manda Origin en todo POST, así que no es una página ajena (es curl, un
    test…)."""

    message = "Origen no permitido."

    def has_permission(self, request, view):
        origen = request.headers.get("Origin") or request.headers.get("Referer")
        return origen is None or es_de_gastos(urlparse(origen))
