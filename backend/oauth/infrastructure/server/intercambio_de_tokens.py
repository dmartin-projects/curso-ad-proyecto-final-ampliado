# oauth/infrastructure/server/intercambio_de_tokens.py — el grant de token exchange (RFC 8693) (módulo 123)
#
# Ni django-oauth-toolkit 3.4.1 ni oauthlib 4.0 lo traen: es un grant de oauthlib (GrantTypeBase) que ServidorGastos
# registra con su grant_type. El token endpoint de DOT no cambia: oauthlib elige el grant por `grant_type`.
#
#   POST /api/oauth/token/
#     grant_type=urn:ietf:params:oauth:grant-type:token-exchange
#     client_assertion_type=…jwt-bearer & client_assertion=…      el ACTOR: el cliente autenticado (private_key_jwt)
#     subject_token=<el token de la persona> & subject_token_type=urn:ietf:params:oauth:token-type:jwt|access_token
#     resource=https://estadisticas.gastos.internal (o audience=…)  UNA audiencia
#     scope=gastos:leer                                             igual o menos que el token de la persona
#     requested_token_type=urn:ietf:params:oauth:token-type:access_token   (opcional; es el único que se emite)
#   → 200 {"access_token": "<JWT>", "issued_token_type": "…:access_token", "token_type": "Bearer", "expires_in": 300,
#          "scope": "gastos:leer"}
#
# Sin actor_token: el actor es quien se autentica en el token endpoint, y eso ya está probado con su aserción. Un
# actor_token añadiría otro token que validar (y un camino más para colar a otro actor) sin decir nada nuevo.
#
# Las reglas, en orden (y un test de ataque por cada una):
#   1. el cliente se autentica (invalid_client);
#   2. la petición está completa y es de lo que se admite (invalid_request): subject_token y su tipo, de los dos
#      admitidos; requested_token_type, si viene, access_token; sin actor_token;
#   3. una sola audiencia, y la política del cliente la permite (unauthorized_client si no puede cambiar tokens;
#      invalid_target si no para ese servicio). Hasta aquí no se ha mirado el token de la persona;
#   4. el token de la persona vale (invalid_request; sujeto_del_intercambio.py);
#   5. los scopes caben en la política y en lo que tenía la persona (invalid_scope);
#   6. se emite un JWT (tokens_de_servicio.firmar_en_nombre_de) que no vive más de 5 minutos ni más que el de
#      partida, se guarda como cualquier token (su hash, con la persona y el cliente) y queda en la auditoría.
import hashlib
import json
import logging
import time

from django.conf import settings
from oauth2_provider.models import get_access_token_model
from oauthlib.oauth2.rfc6749 import errors
from oauthlib.oauth2.rfc6749.grant_types.base import GrantTypeBase

from core.domain.enums.tipo_de_token import TipoDeToken
from oauth.domain.exceptions.intercambio_denegado_exception import IntercambioDenegadoException
from oauth.domain.services.audiencias import canonica
from oauth.domain.services.intercambio import exigir_audiencia, scopes_concedidos, scopes_del_sujeto
from oauth.infrastructure.database.models.cliente_oauth_model import ClienteOAuth as ClienteOAuthModel
from oauth.infrastructure.database.models.intercambio_de_token_model import IntercambioDeToken
from oauth.infrastructure.server import sujeto_del_intercambio, tokens_de_servicio

GRANT = "urn:ietf:params:oauth:grant-type:token-exchange"
auditoria = logging.getLogger("oauth.auditoria")


class IntercambioDeTokens(GrantTypeBase):
    def create_token_response(self, request, token_handler):
        headers = self._get_default_headers()
        request.auditoria = {"tipo_de_sujeto": str(getattr(request, "subject_token_type", "") or "")[:60]}
        try:
            self.validate_client_confidential(request)  # 1. el actor (si no, ni se audita: no sabemos quién es)
        except errors.OAuth2Error as e:
            headers.update(e.headers)
            return headers, e.json, e.status_code
        try:
            vida, jti, token = self._emitir(request)
        except errors.OAuth2Error as e:
            _auditar(request, e.error, e.description)
            headers.update(e.headers)
            return headers, e.json, e.status_code
        cuerpo = {
            "access_token": token,
            "issued_token_type": TipoDeToken.ACCESS_TOKEN.value,  # RFC 8693 §2.2.1: obligatorio
            "token_type": "Bearer",
            "expires_in": vida,
            "scope": " ".join(request.scopes),
        }
        self.request_validator.save_bearer_token(cuerpo, request)  # la fila de DOT: su hash, persona, cliente, aud
        _auditar(request, "concedido", "", jti=jti, token=token)
        return headers, json.dumps(cuerpo), 200

    def _emitir(self, request) -> tuple[int, str, str]:
        # 2. La forma de la petición
        if getattr(request, "actor_token", None) or getattr(request, "actor_token_type", None):
            raise _error("invalid_request", "Sin actor_token: el actor es el cliente autenticado.", request)
        token, tipo = getattr(request, "subject_token", None), getattr(request, "subject_token_type", None)
        if not token or not tipo:
            raise _error("invalid_request", "Faltan subject_token y subject_token_type.", request)
        try:
            tipo = TipoDeToken(tipo)
        except ValueError:
            raise _error("invalid_request", "subject_token_type no admitido.", request) from None
        pedido = getattr(request, "requested_token_type", None)
        if pedido not in (None, TipoDeToken.ACCESS_TOKEN):
            raise _error("invalid_request", "requested_token_type no admitido: solo access_token.", request)

        # 3. La audiencia y la política, antes de abrir el token de la persona
        audiencia = self._audiencia(request)
        request.auditoria["audiencia"] = audiencia
        request.auditoria["scopes"] = " ".join(sorted(request.scopes or []))[:200]
        politica = _politica(request.client)
        try:
            exigir_audiencia(politica, audiencia)
        except IntercambioDenegadoException as e:
            raise _error(e.error, e.mensaje, request) from None

        # 4. El token de la persona
        try:
            sujeto = sujeto_del_intercambio.validar(token, tipo)
        except sujeto_del_intercambio.SujetoNoValido as e:
            request.auditoria["motivo"] = e.motivo  # a la auditoría; al cliente, sin detalles
            raise _error("invalid_request", "El subject_token no vale.", request) from None
        request.auditoria |= {"usuario_id": sujeto.usuario.pk, "sid": sujeto.sid or ""}

        # 5. Los scopes: iguales o menos
        try:
            scopes = scopes_concedidos(
                politica, audiencia, frozenset(request.scopes or []), scopes_del_sujeto(sujeto.scopes)
            )
        except IntercambioDenegadoException as e:
            raise _error(e.error, e.mensaje, request) from None

        # 6. El token: no vive más que el de partida, ni más de 5 minutos
        vida = min(settings.OAUTH_TOKEN_DE_SERVICIO_SEGUNDOS, sujeto.caduca - int(time.time()))
        if vida <= 0:
            request.auditoria["motivo"] = "el subject_token caduca ya"
            raise _error("invalid_request", "El subject_token no vale.", request)
        request.user, request.scopes, request.resource = sujeto.usuario, sorted(scopes), [audiencia]
        token, jti = tokens_de_servicio.firmar_en_nombre_de(
            actor=request.client.client_id,
            persona=sujeto.usuario.pk,
            audiencia=audiencia,
            scopes=request.scopes,
            vida=vida,
            sid=sujeto.sid,
            # Ejercicio 1: suplantación en vez de delegación, solo para los clientes de este ajuste (ninguno)
            con_act=request.client.client_id not in settings.OAUTH_INTERCAMBIO_SUPLANTACION,
        )
        return vida, jti, token

    def _audiencia(self, request) -> str:
        """RFC 8693 deja pedir el destino como `resource` (una URI, RFC 8707) o como `audience` (un nombre). Aquí,
        los dos son la misma URL (la audiencia de la política), y una sola: un token por audiencia."""
        self.request_validator._check_and_set_request_resource(request)  # el de DOT: cada una, URI absoluta con host
        nombres = [v for k, v in (request.decoded_body or []) if k == "audience"]
        destinos = {canonica(d) for d in [*request.resource, *nombres]}
        if len(destinos) != 1:
            raise _error("invalid_target", "Una audiencia: pide un solo resource (o audience).", request)
        return destinos.pop()


def _politica(aplicacion) -> dict[str, frozenset[str]]:
    cliente = ClienteOAuthModel.objects.filter(aplicacion=aplicacion).first()
    return {a: frozenset(s) for a, s in ((cliente.intercambios if cliente else None) or {}).items()}


def _error(error: str, descripcion: str, request) -> errors.OAuth2Error:
    if error == "unauthorized_client":
        return errors.UnauthorizedClientError(description=descripcion, request=request)
    return errors.CustomOAuth2Error(error=error, description=descripcion, request=request)


def _auditar(request, resultado: str, descripcion: str, *, jti: str = "", token: str | None = None) -> None:
    """Cada decisión con un cliente autenticado: en la tabla (para consultarla) y en el log (para las alertas). Nunca
    un token: del emitido, su jti y la fila de DOT."""
    datos = request.auditoria
    motivo = (datos.get("motivo") or descripcion or "")[:200]
    access = None
    if token is not None:
        checksum = hashlib.sha256(token.encode()).hexdigest()
        access = get_access_token_model().objects.filter(token_checksum=checksum).first()
    IntercambioDeToken.objects.create(
        actor=request.client.client_id,
        usuario_id=datos.get("usuario_id"),
        audiencia=datos.get("audiencia", "")[:200],
        scopes=" ".join(request.scopes) if access else datos.get("scopes", ""),
        tipo_de_sujeto=datos["tipo_de_sujeto"],
        sid=datos.get("sid", ""),
        resultado=resultado,
        motivo=motivo,
        jti=jti,
        token=access,
    )
    auditoria.info(
        "token-exchange %s por usuario=%s → %s [%s]: %s%s",
        request.client.client_id,
        datos.get("usuario_id", "?"),
        datos.get("audiencia", "?"),
        " ".join(request.scopes or []),
        resultado,
        f" ({motivo})" if motivo else f" (jti {jti})",
        extra={"client_id": request.client.client_id, "resultado": resultado},
    )
