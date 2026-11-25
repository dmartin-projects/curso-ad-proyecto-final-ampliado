# oauth/infrastructure/web/views/introspeccion_view.py — POST /api/oauth/introspect/ (RFC 7662), ejercicio 1 del
# módulo 119
#
# Un resource server pregunta al servidor «¿este token sigue vivo?». Para las operaciones de alto riesgo: un JWT de
# servicio se comprueba en local y no se entera de una revocación hasta que caduca (5 min); preguntando, sí.
# El de django-oauth-toolkit (IntrospectTokenView) con un cambio: deja preguntar a CUALQUIER cliente confidencial que
# se autentique (y RFC 7662 §4 pide limitar quién puede, porque la respuesta dice de quién es el token y para qué
# vale). Aquí, solo a los clientes registrados con el scope `introspection`.
from oauth2_provider.oauth2_backends import get_oauthlib_core
from oauth2_provider.views import IntrospectTokenView
from oauthlib.common import Request as OauthlibRequest

from oauth.infrastructure.database.models.cliente_oauth_model import ClienteOAuth as ClienteOAuthModel

SCOPE = "introspection"


class IntrospeccionView(IntrospectTokenView):
    def authenticate_client(self, request) -> bool:
        """El cliente se autentica como en el token endpoint (secreto o private_key_jwt: ValidadorGastos) y, además,
        tiene que poder preguntar. Sin eso, DOT prueba con un Bearer que tenga el scope `introspection`."""
        core = get_oauthlib_core()
        uri, metodo, cuerpo, cabeceras = core._extract_params(request)  # (DOT 3.4, fijado en pyproject.toml)
        peticion = OauthlibRequest(uri, metodo, cuerpo, cabeceras)
        if not core.server.request_validator.authenticate_client(peticion):
            return False
        scopes = ClienteOAuthModel.objects.filter(aplicacion=peticion.client).values_list("scopes", flat=True).first()
        return SCOPE in (scopes or [])
