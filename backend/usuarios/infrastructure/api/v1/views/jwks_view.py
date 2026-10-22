# usuarios/infrastructure/api/v1/views/jwks_view.py — las claves públicas de los JWT de la SPA (módulo 90)
from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from core.infrastructure.security.claves_jwt import jwk_de
from usuarios.infrastructure.api.v1.views.vista_publica_auth import VistaPublicaAuth


@extend_schema(exclude=True)  # para otros servicios, no para la SPA: fuera del esquema OpenAPI (y de sus tipos)
class JwksView(VistaPublicaAuth):
    """GET /api/v1/auth/jwks/: la clave pública con la que se comprueban los JWT que firma Django, con su `kid`.

    Al rotar la clave (runbook), el `kid` cambia: quien verifica ve uno que no conoce y vuelve a pedir este JWKS."""

    def get(self, request, **kwargs):
        respuesta = Response({"keys": [jwk_de(settings.SIMPLE_JWT["VERIFYING_KEY"])]})
        respuesta["Cache-Control"] = "public, max-age=300"  # lo mismo que la guarda el servicio de estadísticas
        return respuesta
