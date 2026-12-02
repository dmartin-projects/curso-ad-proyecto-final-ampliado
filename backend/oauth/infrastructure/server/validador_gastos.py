# oauth/infrastructure/server/validador_gastos.py — las reglas de Gastos dentro de oauthlib (OAUTH2_VALIDATOR_CLASS,
# módulos 90 y 92): sin scopes por defecto, cuentas desactivadas fuera, claims del usuario y, desde el 92, amr, acr y
# auth_time de la autenticación real; desde el 104, ningún recurso (RFC 8707) que no se concediera; desde el 119, la
# audiencia de los tokens de servicio y private_key_jwt
import hashlib
import logging
from datetime import UTC, datetime

from oauth2_provider.models import AbstractApplication, get_device_grant_model, get_grant_model
from oauth2_provider.oauth2_validators import OAuth2Validator
from oauth2_provider.settings import oauth2_settings
from oauthlib.oauth2.rfc6749 import errors
from oauthlib.oauth2.rfc8628.grant_types.device_code import DeviceCodeGrant

from oauth.domain.services.audiencias import canonica
from oauth.infrastructure.database.models.autenticacion_de_concesion_model import (
    AutenticacionDeConcesion as AutenticacionDeConcesionModel,
)
from oauth.infrastructure.database.models.cliente_oauth_model import ClienteOAuth as ClienteOAuthModel
from oauth.infrastructure.server import asercion_de_cliente

logger = logging.getLogger(__name__)


class ValidadorGastos(OAuth2Validator):
    def validate_device_code(self, client_id, code, request, *args, **kwargs):
        """Device flow (RFC 8628 §3.5): en qué punto está el device_code, y solo para el cliente al que se dio.

        oauthlib lo pide desde la 4.0.1 al canjear el código, y django-oauth-toolkit 3.4 aún no lo trae. Además de dar
        el estado, rellena el usuario y los scopes del token con los de la concesión que la persona aprobó.
        Retirar cuando una versión de django-oauth-toolkit lo implemente (y quitar con él el pop("scope") de
        PedirCodigoView): el test de que otro cliente no canjea el código debe seguir pasando sin él.
        """
        concesion = get_device_grant_model().objects.filter(device_code=code, client_id=client_id).first()
        if concesion is None:
            return None  # desconocido, o de OTRO cliente: invalid_grant
        if concesion.status == concesion.AUTHORIZATION_PENDING and concesion.is_expired():
            return DeviceCodeGrant.DEVICE_CODE_EXPIRED
        estado = {
            concesion.AUTHORIZED: DeviceCodeGrant.DEVICE_CODE_AUTHORIZED,
            concesion.AUTHORIZATION_PENDING: DeviceCodeGrant.DEVICE_CODE_PENDING,
            concesion.DENIED: DeviceCodeGrant.DEVICE_CODE_DENIED,
            concesion.EXPIRED: DeviceCodeGrant.DEVICE_CODE_EXPIRED,
        }.get(concesion.status)
        if estado == DeviceCodeGrant.DEVICE_CODE_AUTHORIZED:
            request.user = concesion.user
            request.scopes = concesion.scope.split()
        return estado

    def validate_scopes(self, client_id, scopes, client, request, *args, **kwargs):
        # Sin `scope` no hay token (RFC 6749 §3.3 permite fallar con invalid_scope): un token "para nada" no sirve
        if not scopes or not super().validate_scopes(client_id, scopes, client, request, *args, **kwargs):
            return False
        if request.grant_type == "client_credentials":
            return self._audiencia_de_servicio(request, client, scopes)
        return True

    # ── Módulo 119: el token de un servicio para OTRO servicio (un JWT con `aud`) ──
    def _audiencia_de_servicio(self, request, client, scopes) -> bool:
        """El `resource` que pide un cliente de servicio, validado y normalizado AQUÍ, antes de generar el token.

        🔎 oauthlib llama al generador del token (BearerToken.create_token) antes de que DOT guarde el token, y DOT
        normaliza `request.resource` al guardarlo (_save_bearer_token → _check_and_set_request_resource). Dentro del
        generador, `resource` sería todavía el texto crudo del cuerpo (y, si se repite, oauthlib se queda con el
        último). Por eso la audiencia se decide en validate_scopes, que oauthlib llama antes (validate_token_request).

        Un cliente sin audiencias (el monitor) no puede pedir `resource`: sus tokens son para la API de Django. Uno con
        audiencias, una y solo una de las suyas, y para ella solo sus scopes."""
        cliente = ClienteOAuthModel.objects.filter(aplicacion=client).first()
        audiencias = (cliente.audiencias if cliente else None) or {}
        self._check_and_set_request_resource(request)  # el de DOT: la lista, y cada una una URI absoluta con host
        pedidos = request.resource
        if not audiencias:
            if pedidos:
                raise _invalid_target(request, "Este cliente no pide tokens para otros servicios.")
            return True
        if len(pedidos) != 1:
            raise _invalid_target(request, "Un token por audiencia: pide un solo resource.")
        audiencia = canonica(pedidos[0])
        if audiencia not in audiencias:
            raise _invalid_target(request, "Este cliente no puede pedir tokens para ese resource.")
        if not set(scopes) <= set(audiencias[audiencia]):
            return False  # invalid_scope: un scope suyo, pero de otro servicio
        request.resource = [audiencia]  # la que se guarda en el AccessToken (DOT la vuelve a validar, ya como lista)
        request.audiencia_de_servicio = audiencia  # la que leen el generador (el `aud`) y ServidorGastos (la vida)
        return True

    def authenticate_client(self, request, *args, **kwargs):
        """Módulo 119: private_key_jwt (RFC 7523) además de los secretos de DOT (Basic y en el cuerpo).

        Un cliente con claves registradas solo entra con una aserción: si alguien consiguiera su secreto (que existe
        en la base de datos porque DOT lo pide a un confidencial, pero no se ha enseñado nunca), tampoco valdría."""
        tipo = getattr(request, "client_assertion_type", None)
        asercion = getattr(request, "client_assertion", None)
        if tipo is not None or asercion is not None:
            return self._autenticar_con_asercion(request, tipo, asercion)
        if not super().authenticate_client(request, *args, **kwargs):
            return False
        if _jwks(request.client.client_id) is not None:
            logger.info("Cliente %s: tiene claves (private_key_jwt) y ha venido con secreto", request.client.client_id)
            return False
        return True

    def _autenticar_con_asercion(self, request, tipo, asercion) -> bool:
        if tipo != asercion_de_cliente.TIPO or not asercion:  # (repetidas, ni llegan aquí: TokenView)
            return False
        try:
            client_id = asercion_de_cliente.verificar(
                asercion, emisor=oauth2_settings.OIDC_ISS_ENDPOINT, client_id=request.client_id, claves_de=_jwks
            )
        except asercion_de_cliente.AsercionNoValida as e:
            # Al log, no al cliente (oauthlib responde invalid_client sin más): a quien prueba, no se le dice qué falla
            logger.info("Aserción de cliente rechazada (%s): %s", request.client_id or "sin client_id", e.motivo)
            return False
        if self._load_application(client_id, request) is None:
            return False
        return request.client.client_type == AbstractApplication.CLIENT_CONFIDENTIAL

    def validate_refresh_token(self, refresh_token, client, request, *args, **kwargs):
        valido = super().validate_refresh_token(refresh_token, client, request, *args, **kwargs)
        return valido and request.user.is_active  # una cuenta desactivada ya no renueva tokens

    def _check_and_set_request_resource(self, request):
        """Módulo 104 (RFC 8707 y MCP): `resource` va en la autorización Y en el canje. DOT ya impide pedir en el canje
        (o en el refresh) un recurso distinto del concedido, pero si lo concedido no tenía recurso, acepta cualquiera:
        una app conectada para la API conseguiría tokens del servidor MCP sin que la persona consintiera ese recurso al
        autorizar (la autorización no lo llevaba). Sin recurso concedido, pedir uno es invalid_target."""
        if request.grant_type == "authorization_code":
            concesion = get_grant_model().objects.filter(code=request.code, application=request.client).first()
            concedido = (concesion.resource or []) if concesion else []
        elif request.grant_type == "refresh_token":
            refresh = getattr(request, "refresh_token_instance", None)
            concedido = (refresh.resource or []) if refresh else []
        else:  # client credentials: no hay consentimiento de nadie (y el servidor MCP pide una persona)
            concedido = None
        super()._check_and_set_request_resource(request)
        if concedido == [] and request.resource:
            raise errors.CustomOAuth2Error(
                error="invalid_target",
                description="Ese recurso no se pidió al autorizar: la persona no lo ha consentido.",
                request=request,
            )

    def get_additional_claims(self):
        """Los claims del usuario. Cada uno sale solo con su scope (`oidc_claim_scope` de DOT: email → "email",
        name… → "profile"), en el ID token y en /userinfo. Sin el argumento `request`, DOT los anuncia además en el
        discovery (claims_supported)."""
        return {
            "email": lambda r: r.user.email,
            # Gastos activa una cuenta al confirmar su email (módulo 35): si está activa, el email es suyo
            "email_verified": lambda r: r.user.is_active,
            "name": lambda r: r.user.get_full_name(),
            "given_name": lambda r: r.user.nombre,
            "family_name": lambda r: r.user.apellidos,
            "locale": lambda r: r.user.idioma,
            "zoneinfo": lambda r: r.user.zona_horaria,
        }

    # ── Módulo 92: el ID token cuenta cómo se autenticó la persona (amr, acr) y cuándo (auth_time) ──
    # django-oauth-toolkit pone auth_time = last_login (el último login en cualquier sitio, también en la SPA) y no
    # emite amr ni acr. La autenticación real llega con el consentimiento (AutorizarView la añade a las credenciales),
    # se guarda con el code, pasa a la familia de refresh tokens al canjearlo y de ahí sale a cada ID token.

    def save_authorization_code(self, client_id, code, request, *args, **kwargs):
        super().save_authorization_code(client_id, code, request, *args, **kwargs)
        if datos := getattr(request, "autenticacion", None):
            AutenticacionDeConcesionModel.objects.create(
                codigo=_hash(code["code"]), amr=datos["amr"], acr=datos["acr"],
                auth_time=datetime.fromtimestamp(datos["auth_time"], UTC),
            )  # fmt: skip

    def validate_code(self, client_id, code, client, request, *args, **kwargs):
        valido = super().validate_code(client_id, code, client, request, *args, **kwargs)
        if valido:
            request.autenticacion = AutenticacionDeConcesionModel.objects.filter(codigo=_hash(code)).first()
        return valido

    def _create_refresh_token(self, request, refresh_token_code, access_token, previous_refresh_token):
        refresh = super()._create_refresh_token(request, refresh_token_code, access_token, previous_refresh_token)
        autenticacion = getattr(request, "autenticacion", None)
        if previous_refresh_token is None and autenticacion is not None:  # el primero de la familia: el del canje
            AutenticacionDeConcesionModel.objects.filter(pk=autenticacion.pk).update(
                codigo=None, familia=refresh.token_family
            )
        return refresh

    def get_id_token_dictionary(self, token, token_handler, request):
        claims, caduca = super().get_id_token_dictionary(token, token_handler, request)
        autenticacion = getattr(request, "autenticacion", None)
        if autenticacion is None and (refresh := getattr(request, "refresh_token_instance", None)):
            autenticacion = AutenticacionDeConcesionModel.objects.filter(familia=refresh.token_family).first()
        if autenticacion is not None:
            claims |= {
                "auth_time": int(autenticacion.auth_time.timestamp()),
                "amr": list(autenticacion.amr),
                "acr": autenticacion.acr,
            }
        return claims, caduca


def _jwks(client_id: str) -> dict | None:
    """Las claves públicas registradas de un cliente (ClienteOAuth.jwks); None si no tiene."""
    return ClienteOAuthModel.objects.filter(aplicacion__client_id=client_id).values_list("jwks", flat=True).first()


def _invalid_target(request, descripcion: str) -> errors.CustomOAuth2Error:
    return errors.CustomOAuth2Error(error="invalid_target", description=descripcion, request=request)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()  # como los tokens: el code, ni siquiera mientras vive
