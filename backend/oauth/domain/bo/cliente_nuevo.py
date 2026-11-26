# oauth/domain/bo/cliente_nuevo.py — una aplicación cliente que se registra en el authorization server (módulos 90, 119 y
# 123)
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.domain.exceptions.audiencia_no_valida_exception import AudienciaNoValidaException
from oauth.domain.exceptions.client_id_no_valido_exception import ClientIdNoValidoException
from oauth.domain.exceptions.nombre_obligatorio_exception import NombreObligatorioException
from oauth.domain.exceptions.redirect_uri_no_valida_exception import RedirectUriNoValidaException
from oauth.domain.exceptions.scopes_no_validos_exception import ScopesNoValidosException
from oauth.domain.services.audiencias import validar_audiencia
from oauth.domain.services.intercambio import validar_politica
from oauth.domain.services.jwks import validar_jwks
from oauth.domain.services.redirect_uris import validar_redirect_uri

CLIENT_ID = re.compile(r"[A-Za-z0-9._-]{3,100}")


@dataclass(frozen=True)
class ClienteNuevo:
    """Lo que se registra de un cliente. Se valida al construirse: no existe un cliente nuevo inválido."""

    nombre: str
    tipo: TipoCliente
    scopes: frozenset[str]  # los de Scope (un StrEnum: "gastos:leer" == Scope.GASTOS_LEER)
    redirect_uris: tuple[str, ...] = ()
    client_id: str | None = None  # None: lo genera el servidor (uno aleatorio)
    # Módulo 119, solo los de SERVICIO: para qué servicios pide tokens (el `resource` → el `aud` del JWT) y, de cada
    # uno, qué scopes. Sin audiencias, sus tokens son para la API de Django (opacos), como el del monitor
    audiencias: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # Módulo 119, solo los de SERVICIO: sus claves PÚBLICAS (private_key_jwt, RFC 7523). Con ellas, ni secreto
    jwks: dict | None = None
    # Módulo 123, solo los de SERVICIO: para qué servicios puede pedir un token EN NOMBRE de una persona (token
    # exchange) y con qué scopes de la API. Vacío: ninguno (denegado por defecto)
    intercambios: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def __post_init__(self):
        if not self.nombre.strip():
            raise NombreObligatorioException()
        if self.client_id is not None and not CLIENT_ID.fullmatch(self.client_id):
            raise ClientIdNoValidoException()
        permitidos = self.tipo.scopes_permitidos
        if not self.scopes or not self.scopes <= permitidos:
            raise ScopesNoValidosException(f"Un cliente {self.tipo} puede pedir: {', '.join(sorted(permitidos))}.")
        if not self.tipo.con_redirect and self.redirect_uris:
            raise RedirectUriNoValidaException(
                f"Un cliente {self.tipo} no tiene redirect URIs: no vuelve por el navegador."
            )
        if self.tipo.con_redirect and not self.redirect_uris:
            raise RedirectUriNoValidaException("Hace falta al menos una redirect URI.")
        for uri in self.redirect_uris:
            validar_redirect_uri(uri)
        if (self.audiencias or self.jwks is not None or self.intercambios) and self.tipo is not TipoCliente.SERVICIO:
            raise ScopesNoValidosException("Solo un cliente de servicio tiene audiencias, claves e intercambios.")
        canonicas = {}
        for audiencia, scopes in self.audiencias.items():
            if not scopes or not scopes <= self.scopes:  # los de cada audiencia, de entre los del cliente
                raise AudienciaNoValidaException(f"{audiencia}: sus scopes tienen que ser del cliente.")
            canonicas[validar_audiencia(audiencia)] = frozenset(scopes)
        if len(canonicas) != len(self.audiencias):
            raise AudienciaNoValidaException("Dos audiencias que son la misma URL.")
        object.__setattr__(self, "audiencias", canonicas)  # frozen: se guardan ya en su forma canónica
        if self.jwks is not None:
            object.__setattr__(self, "jwks", validar_jwks(self.jwks))
        object.__setattr__(self, "intercambios", validar_politica(self.intercambios))

    @property
    def con_claves(self) -> bool:
        """Se autentica con private_key_jwt: sin secreto."""
        return self.jwks is not None
