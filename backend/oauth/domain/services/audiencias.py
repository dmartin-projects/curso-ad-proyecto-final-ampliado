# oauth/domain/services/audiencias.py — para qué servicios puede pedir tokens un cliente de servicio (módulo 119)
#
# Una audiencia es el identificador de un resource server (RFC 8707 §2: una URI absoluta) y acaba en el `aud` del JWT:
# el servicio que lo recibe comprueba que es el suyo. Una URL y no un `urn:`: django-oauth-toolkit 3.4.1 solo admite
# `resource` con esquema y host (_validate_resource_uris), así que un `urn:gastos:maquetador` sería invalid_target.
# No hace falta que la URL se pueda abrir: es un nombre (https://maquetador.gastos.internal), no a dónde se llama.
from urllib.parse import urlsplit

from oauth.domain.exceptions.audiencia_no_valida_exception import AudienciaNoValidaException

PUERTOS = {"http": 80, "https": 443}


def canonica(uri: str) -> str:
    """Esquema y host en minúsculas, sin el puerto por defecto ni la barra final (RFC 3986 §6.2.2-6.2.3). El resto,
    tal cual. Para comparar lo que pide un cliente con lo que tiene registrado."""
    partes = urlsplit(uri.strip())
    esquema, host = partes.scheme.lower(), (partes.hostname or "")
    try:
        puerto = partes.port
    except ValueError:
        return uri
    netloc = host if puerto in (None, PUERTOS.get(esquema)) else f"{host}:{puerto}"
    ruta = partes.path.rstrip("/")
    return f"{esquema}://{netloc}{ruta}" + (f"?{partes.query}" if partes.query else "")


def validar_audiencia(uri: str) -> str:
    """La audiencia en su forma canónica, o AudienciaNoValidaException."""
    try:
        partes = urlsplit(uri)
        partes.port  # noqa: B018 — un puerto que no es un número lanza ValueError
    except ValueError:
        raise AudienciaNoValidaException() from None
    if partes.scheme.lower() not in PUERTOS or not partes.hostname or partes.fragment or "#" in uri:
        raise AudienciaNoValidaException()
    if partes.username is not None or partes.password is not None:
        raise AudienciaNoValidaException()
    return canonica(uri)
