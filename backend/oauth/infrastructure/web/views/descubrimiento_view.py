# oauth/infrastructure/web/views/descubrimiento_view.py — /.well-known/openid-configuration (módulos 90, 92, 119 y 123)
import json

from oauth2_provider.settings import oauth2_settings
from oauth2_provider.views import ConnectDiscoveryInfoView

from oauth.infrastructure.server.asercion_de_cliente import ALGORITMOS
from usuarios.domain.services.factores import ACR_MULTIFACTOR, ACR_UN_FACTOR


class DescubrimientoView(ConnectDiscoveryInfoView):
    """/.well-known/openid-configuration de django-oauth-toolkit, con dos retoques:

    - Solo RS256: DOT anuncia también HS256, y Gastos firma todos sus ID tokens con RS256. Anunciar lo que no se usa
      invita a un cliente a aceptarlo.
    - El revocation_endpoint (RFC 7009, un metadato del RFC 8414 que OIDC Discovery admite): sin él, un cliente no
      sabe dónde revocar sus tokens al cerrar sesión. (Ejercicio 3: y el device_authorization_endpoint, RFC 8628.)
    """

    def get(self, request, *args, **kwargs):
        respuesta = super().get(request, *args, **kwargs)
        datos = json.loads(respuesta.content)
        datos["id_token_signing_alg_values_supported"] = ["RS256"]
        # Módulo 92: los ID tokens dicen cómo se autenticó la persona
        datos["acr_values_supported"] = [ACR_UN_FACTOR, ACR_MULTIFACTOR]
        datos["claims_supported"] = sorted({*datos.get("claims_supported", []), "amr", "acr", "auth_time"})
        datos["revocation_endpoint"] = self._get_endpoint_url(request, "revoke-token", required=True)
        # Ejercicio 3: dónde pide su código un dispositivo (RFC 8628 §4)
        datos["device_authorization_endpoint"] = self._get_endpoint_url(request, "device-authorization", required=True)
        # Módulo 119: con qué algoritmos puede firmar un cliente su aserción (private_key_jwt, RFC 8414 §2)
        datos["token_endpoint_auth_signing_alg_values_supported"] = list(ALGORITMOS)
        # Ejercicio 1 del 119: dónde pregunta un resource server si un token sigue vivo (RFC 7662, RFC 8414 §2)
        datos["introspection_endpoint"] = self._get_endpoint_url(request, "introspect", required=True)
        # Módulo 123: los grants que admite el token endpoint (RFC 8414 §2), con el token exchange (RFC 8693). Sin
        # esto, un cliente no sabría que existe (el discovery de OIDC de DOT no lo publica)
        datos["grant_types_supported"] = list(oauth2_settings.OAUTH2_GRANT_TYPES_SUPPORTED)
        respuesta.content = json.dumps(datos)
        return respuesta
