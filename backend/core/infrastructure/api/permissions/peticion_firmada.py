# core/infrastructure/api/permissions/peticion_firmada.py — solo peticiones firmadas con el secreto (módulo 86b)
from django.conf import settings
from rest_framework.permissions import BasePermission

from core.infrastructure.security.firma_de_peticiones import es_valida


class PeticionFirmada(BasePermission):
    """Para las vistas que llama otro servicio (la Lambda de los tickets): firma HMAC de la ruta y el cuerpo con
    `secreto_ajuste` (el nombre del ajuste que guarda el secreto). Sin firma válida, 403."""

    secreto_ajuste = "TICKETS_LAMBDA_SECRETO"

    def has_permission(self, request, view):
        secreto = getattr(settings, getattr(view, "secreto_ajuste", self.secreto_ajuste), "")
        return es_valida(
            secreto,
            request.headers.get("X-Firma-Momento", ""),
            request.headers.get("X-Firma", ""),
            request.method,
            request.get_full_path(),
            request.body,
        )
