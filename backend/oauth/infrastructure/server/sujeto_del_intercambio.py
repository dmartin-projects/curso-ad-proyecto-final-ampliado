# oauth/infrastructure/server/sujeto_del_intercambio.py — el `subject_token` del token exchange: de quién es y hasta
# cuándo vale (módulo 123)
#
# RFC 8693 §2.1: el servidor valida el subject_token según su tipo. Gastos admite dos, los dos con los que una persona
# llama a Django:
#   …:token-type:jwt           el access token de la SPA (simplejwt, RS256, 10 min). Lo comprueba la MISMA
#                              autenticación que la API (JWTConSesion): firma con la clave de la SPA y solo RS256 (un
#                              alg=none o un ID token del authorization server, firmado con otra clave y de otro
#                              emisor, no pasan), emisor, caducidad, que es un access y no un refresh, que su sesión no
#                              se ha cerrado (92b) y que la contraseña no ha cambiado. Además, su `aud` tiene que
#                              incluir la API de Django: es el token que la SPA le mandó a Django, no otro.
#   …:token-type:access_token  un gst_at_ de una aplicación (gastos-cli, el agente): opaco, se busca por su hash. Ni
#                              caducado ni revocado (DOT borra la fila al revocar), de una persona (uno de client
#                              credentials no tiene a nadie en cuyo nombre actuar) y para la API (sin `resource`: uno
#                              emitido para otro recurso, como el servidor MCP o un token ya intercambiado, no vale).
# Cualquier fallo es el mismo SujetoNoValido: el motivo va a la auditoría, no a quien pregunta.
import hashlib
from dataclasses import dataclass

from oauth2_provider.models import get_access_token_model
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import InvalidToken

from core.domain.enums.tipo_de_token import TipoDeToken
from oauth.infrastructure.server.generadores_de_tokens import PREFIJO_ACCESS
from usuarios.infrastructure.api.authentication.jwt_con_sesion import JWTConSesion

AUDIENCIA_DE_LA_API = "gastos-api"  # la de la API de Django en los JWT de la SPA (SIMPLE_JWT["AUDIENCE"])


class SujetoNoValido(Exception):  # noqa: N818 — el motivo va a la auditoría
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True, slots=True)
class Sujeto:
    usuario: object  # el User de Django
    scopes: frozenset[str] | None  # los del gst_at_; None: la sesión de la SPA (la persona misma, sin scopes)
    caduca: int  # epoch: el token emitido no puede vivir más
    sid: str | None  # la sesión de la SPA (92b); None con un gst_at_


def validar(token: str, tipo: TipoDeToken) -> Sujeto:
    if tipo is TipoDeToken.JWT:
        return _de_la_spa(token)
    return _de_una_aplicacion(token)


def _de_la_spa(token: str) -> Sujeto:
    if token.startswith(PREFIJO_ACCESS):
        raise SujetoNoValido("un gst_at_ con subject_token_type jwt")
    autenticacion = JWTConSesion()
    try:
        validado = autenticacion.get_validated_token(token.encode())
        usuario = autenticacion.get_user(validado)  # que existe, está activa y no ha cambiado la contraseña
    except InvalidToken as e:
        raise SujetoNoValido(f"JWT: {_mensaje(e)}") from None
    except AuthenticationFailed as e:  # la sesión cerrada (código sesion_cerrada), la cuenta, la contraseña…
        raise SujetoNoValido(f"JWT: {e.get_codes()}") from None
    aud = validado.get("aud")
    if AUDIENCIA_DE_LA_API not in ([aud] if isinstance(aud, str) else aud or []):
        raise SujetoNoValido(f"JWT para otra audiencia ({aud})")
    return Sujeto(usuario, None, int(validado["exp"]), str(validado["sid"]) if validado.get("sid") else None)


def _de_una_aplicacion(token: str) -> Sujeto:
    if not token.startswith(PREFIJO_ACCESS):
        raise SujetoNoValido("no es un gst_at_")
    checksum = hashlib.sha256(token.encode()).hexdigest()  # en la base de datos, solo el hash
    access = get_access_token_model().objects.select_related("user").filter(token_checksum=checksum).first()
    if access is None:
        raise SujetoNoValido("gst_at_ desconocido o revocado")
    if access.is_expired():
        raise SujetoNoValido("gst_at_ caducado")
    if access.user is None:
        raise SujetoNoValido("gst_at_ de un servicio: no hay persona")
    if not access.user.is_active:
        raise SujetoNoValido("cuenta desactivada")
    if access.resource:
        raise SujetoNoValido(f"gst_at_ para otro recurso ({', '.join(access.resource)})")
    return Sujeto(access.user, frozenset(access.scope.split()), int(access.expires.timestamp()), None)


def _mensaje(e: InvalidToken) -> str:
    detalle = e.detail if isinstance(e.detail, dict) else {}
    mensajes = detalle.get("messages") or []
    return str(mensajes[0].get("message")) if mensajes else str(detalle.get("detail", "no válido"))
