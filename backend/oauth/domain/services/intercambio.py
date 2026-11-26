# oauth/domain/services/intercambio.py — la política de token exchange (RFC 8693): qué cliente puede pedir un token
# EN NOMBRE de una persona, para qué servicio y con qué scopes (módulo 123)
#
# RFC 8693 deja la política al servidor: cómo valida el token de partida y a quién deja cambiarlo por qué (§2.1, §5).
# La de Gastos, como una tabla por cliente (ClienteOAuth.intercambios):
#
#   gastos-backend → {"https://estadisticas.gastos.internal": {"gastos:leer"}}
#
# Denegado por defecto: un cliente sin entradas no cambia tokens (unauthorized_client), y uno con entradas, solo para
# esas audiencias (invalid_target) y esos scopes (invalid_scope). Es la alternativa a `may_act` (§4.4), que pondría la
# lista de actores DENTRO del token de la persona: los JWT de la SPA no lo llevan y los gst_at_ son opacos, así que
# aquí manda el servidor.
#
# Y el scope del token emitido nunca pasa de lo que la persona tenía: el de un gst_at_ es el suyo (con sus implicados:
# gastos:escribir incluye gastos:leer); la sesión de la SPA no lleva scopes (es la propia persona), así que puede los
# de la API. El rol en el hogar lo sigue decidiendo el servicio de destino con la persona.
from collections.abc import Iterable, Mapping

from oauth.domain.exceptions.audiencia_no_valida_exception import AudienciaNoValidaException
from oauth.domain.exceptions.intercambio_denegado_exception import IntercambioDenegadoException
from oauth.domain.exceptions.intercambio_no_valido_exception import IntercambioNoValidoException
from oauth.domain.services.audiencias import validar_audiencia
from oauth.domain.services.scopes import DE_LA_API, con_implicados

Politica = Mapping[str, frozenset[str]]


def validar_politica(intercambios: Mapping[str, Iterable[str]]) -> dict[str, frozenset[str]]:
    """La política en forma canónica (las audiencias como validar_audiencia), o IntercambioNoValidoException. Solo
    scopes de la API de una persona: un token en nombre de alguien no lleva scopes de servicio."""
    canonica = {}
    for audiencia, scopes in intercambios.items():
        scopes = frozenset(scopes)
        if not scopes or not scopes <= DE_LA_API:
            raise IntercambioNoValidoException(f"{audiencia}: solo scopes de la API ({', '.join(sorted(DE_LA_API))}).")
        try:
            canonica[validar_audiencia(audiencia)] = scopes
        except AudienciaNoValidaException as e:  # el mismo error, con el campo de esta tabla
            raise IntercambioNoValidoException(f"{audiencia}: no es una audiencia válida.") from e
    if len(canonica) != len(intercambios):
        raise IntercambioNoValidoException("Dos audiencias que son la misma URL.")
    return canonica


def exigir_audiencia(politica: Politica, audiencia: str) -> None:
    """Antes de mirar el token de la persona: si el cliente no puede, ni se abre."""
    if not politica:
        raise IntercambioDenegadoException("unauthorized_client", "Este cliente no puede actuar en nombre de nadie.")
    if audiencia not in politica:
        raise IntercambioDenegadoException("invalid_target", "Este cliente no puede pedir tokens para ese servicio.")


def scopes_del_sujeto(scopes: frozenset[str] | None) -> frozenset[str]:
    """Lo máximo que puede llevar un token en nombre de la persona. None: la sesión de la SPA (sin scopes)."""
    return DE_LA_API if scopes is None else frozenset(con_implicados(scopes)) & DE_LA_API


def scopes_concedidos(
    politica: Politica, audiencia: str, pedidos: frozenset[str], del_sujeto: frozenset[str]
) -> frozenset[str]:
    """Los scopes del token emitido: los pedidos, si caben en la política Y en lo que tenía la persona. Iguales o
    menos, nunca más: RFC 8693 deja a la política del servidor qué scopes concede (§2.1, §5), y la nuestra no deja
    ampliar (el token emitido no puede más que el de partida)."""
    exigir_audiencia(politica, audiencia)
    if not pedidos:
        raise IntercambioDenegadoException("invalid_scope", "Pide los scopes: sin scope no hay token.")
    if not pedidos <= politica[audiencia]:
        raise IntercambioDenegadoException("invalid_scope", "Un scope que la política no da para ese servicio.")
    if not pedidos <= del_sujeto:
        raise IntercambioDenegadoException("invalid_scope", "Más scopes que los del token de la persona.")
    return pedidos
