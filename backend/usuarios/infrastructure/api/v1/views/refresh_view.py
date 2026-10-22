# usuarios/infrastructure/api/v1/views/refresh_view.py — adapter de entrada HTTP (simplejwt) (módulos 35 y 88)
from django.conf import settings
from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from usuarios.infrastructure.api.v1.views.cookie_refresh import poner_cookie_refresh
from usuarios.infrastructure.api.v1.views.vista_publica_auth import VistaPublicaAuth


def _bloquear(refresh: str) -> None:
    """SELECT … FOR UPDATE del token en la tabla de emitidos; el serializer lo valida después."""
    # Primero se verifica (firma y caducidad: un token inventado → TokenError → 401): ni una consulta con datos
    # sin firmar (un jti con un byte nulo sería un 500 de PostgreSQL). La lista negra la vuelve a mirar el
    # serializer, ya con la fila bloqueada. Con .get(): un token sin jti no tiene fila que bloquear
    jti = RefreshToken(refresh).get(api_settings.JTI_CLAIM)
    if jti:
        list(OutstandingToken.objects.select_for_update().filter(jti=jti))


class RefreshView(VistaPublicaAuth):
    def post(self, request, **kwargs):
        refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE["key"])
        if not refresh:
            return Response({"detail": "Sin sesión."}, status=status.HTTP_401_UNAUTHORIZED)
        serializer = TokenRefreshSerializer(data={"refresh": refresh})
        try:
            # Rotación atómica: dos requests con la misma cookie (dos pestañas, un robo) se ponen en fila
            # con el bloqueo, y la segunda ya ve el token en la lista negra → 401. Sin él, las dos rotan
            with transaction.atomic():
                _bloquear(refresh)
                serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc
        response = Response({"access": serializer.validated_data["access"]})
        poner_cookie_refresh(response, serializer.validated_data["refresh"])  # rotación
        return response
