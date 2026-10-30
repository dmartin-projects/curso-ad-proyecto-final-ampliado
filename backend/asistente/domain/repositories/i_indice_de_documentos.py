# asistente/domain/repositories/i_indice_de_documentos.py — los trozos de los documentos, indexados (módulo 100b)
from abc import ABC, abstractmethod
from collections.abc import Sequence

from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.read_models.pasaje_de_documento import PasajeDeDocumento
from asistente.domain.vo.lector import Lector
from asistente.domain.vo.trozo_de_documento import TrozoDeDocumento


class IIndiceDeDocumentos(ABC):
    """Como el de la ayuda (reconstruible: la verdad son los archivos), con una diferencia: los trozos NO son de todos.
    Cada uno lleva el hogar, la visibilidad y el propietario de su documento, y las dos búsquedas exigen un `Lector`
    y filtran por él EN LA CONSULTA: lo que no puede ver no sale de la base de datos, ni llega al modelo."""

    @abstractmethod
    def huellas(self, documento_id: int) -> dict[str, tuple[str, str]]:
        """{clave: (huella del texto, modelo de su vector o "")} de los trozos de ese documento."""

    @abstractmethod
    def guardar(
        self,
        hogar_id: int,
        visibilidad: VisibilidadDeDocumento,
        propietario_id: int | None,
        trozos: Sequence[TrozoDeDocumento],
        vectores: Sequence[list[float]] | None,
        modelo: str,
    ) -> None:
        """Crea o actualiza por clave."""

    @abstractmethod
    def borrar(self, claves: Sequence[str]) -> None: ...

    @abstractmethod
    def borrar_documento(self, documento_id: int) -> None: ...

    @abstractmethod
    def cambiar_permisos(
        self, documento_id: int, visibilidad: VisibilidadDeDocumento, propietario_id: int | None
    ) -> None:
        """Lo que cambia quién ve el documento cambia, a la vez, quién encuentra sus trozos (sin reindexar)."""

    @abstractmethod
    def hay(self, lector: Lector) -> bool:
        """Si ese lector tiene algún trozo que ver (para no ofrecer la tool en balde)."""

    @abstractmethod
    def buscar_por_texto(
        self, lector: Lector, consulta: str, limite: int, tipo: TipoDeDocumento | None = None
    ) -> list[PasajeDeDocumento]:
        """Con `tipo` (ejercicio 1), solo los trozos de los documentos de ese tipo."""

    @abstractmethod
    def buscar_por_vector(
        self, lector: Lector, vector: list[float], modelo: str, limite: int, tipo: TipoDeDocumento | None = None
    ) -> list[PasajeDeDocumento]: ...
