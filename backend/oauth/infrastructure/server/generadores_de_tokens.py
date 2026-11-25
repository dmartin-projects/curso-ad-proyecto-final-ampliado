# oauth/infrastructure/server/generadores_de_tokens.py — los tokens que emite el servidor: opacos y con prefijo (módulo 90);
# desde el 119, un JWT para los servicios que llaman a otro servicio (tokens_de_servicio.py)
#
# django-oauth-toolkit (DOT) implementa los endpoints (authorize, token, revoke, userinfo, discovery, JWKS) sobre
# oauthlib. Lo que es de Gastos se enchufa en sus ajustes (OAUTH2_PROVIDER en config/settings/base.py), y vive en
# esta carpeta:
#   SCOPES_BACKEND_CLASS    ScopesPorCliente: cada cliente, solo los scopes con los que se registró.
#   OAUTH2_VALIDATOR_CLASS  ValidadorGastos: sin scopes por defecto, cuentas desactivadas fuera, claims del usuario.
#   ACCESS/REFRESH_TOKEN_GENERATOR  tokens opacos con prefijo (gst_at_, gst_rt_): este archivo.
#   OAUTH2_SERVER_CLASS     ServidorGastos (119): 5 minutos de vida para los tokens de servicio.
import secrets

from oauth.infrastructure.server import tokens_de_servicio

# Un prefijo dice qué es un token sin consultar nada: los escáneres de secretos (GitHub secret scanning, gitleaks) lo
# reconocen si se filtra en un repositorio o un log, y la API sabe a qué autenticación pasárselo
# (api/authentication/autenticacion_oauth.py).
PREFIJO_ACCESS, PREFIJO_REFRESH = "gst_at_", "gst_rt_"


def generar_access_token(request) -> str:
    # Módulo 119: un cliente de servicio que pide un `resource` suyo recibe un JWT para ese servicio. La audiencia ya
    # viene validada y normalizada: oauthlib llama al generador ANTES de que DOT normalice `resource` al guardar el
    # token (_save_bearer_token), así que ValidadorGastos.validate_scopes lo hace antes (y un test fija ese orden)
    if getattr(request, "audiencia_de_servicio", None):
        return tokens_de_servicio.firmar(request)
    return PREFIJO_ACCESS + secrets.token_urlsafe(32)  # 256 bits aleatorios: no se puede adivinar


def generar_refresh_token(request) -> str:
    return PREFIJO_REFRESH + secrets.token_urlsafe(32)
