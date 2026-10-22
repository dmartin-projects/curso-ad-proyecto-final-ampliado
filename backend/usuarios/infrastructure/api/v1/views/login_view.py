# usuarios/infrastructure/api/v1/views/login_view.py — adapter de entrada HTTP (simplejwt) (módulos 35 y 88)
from django.contrib.auth.signals import user_logged_in
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from core.infrastructure.security.bloqueo_de_logins import respuesta_de_bloqueo
from usuarios.infrastructure.api.v1.views.cookie_refresh import poner_cookie_refresh
from usuarios.infrastructure.api.v1.views.vista_publica_auth import VistaPublicaAuth


class LoginView(VistaPublicaAuth):
    throttle_scope = "login"  # 5/min (DEFAULT_THROTTLE_RATES)

    def post(self, request, **kwargs):
        # campos: email (USERNAME_FIELD) y password. Con la request: django-axes cuenta los fallos (módulo 29)
        serializer = TokenObtainPairSerializer(data=request.data, context={"request": request})
        try:
            serializer.is_valid(raise_exception=True)  # credenciales malas → 401
        except AuthenticationFailed:
            # django-axes marca el bloqueo en ESTA request, la de DRF (envuelve la de Django): su middleware no lo
            # ve, así que el bloqueo lo responde la view
            if getattr(request, "axes_locked_out", False):
                return respuesta_de_bloqueo(request)
            raise
        # simplejwt no llama a login(): se avisa con su signal (django-axes pone a cero los fallos de este email e IP)
        user_logged_in.send(sender=type(serializer.user), request=request, user=serializer.user)
        tokens = serializer.validated_data
        response = Response({"access": tokens["access"]})
        poner_cookie_refresh(response, tokens["refresh"])
        return response
