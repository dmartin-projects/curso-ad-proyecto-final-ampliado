# asistente/domain/repositories/i_documento_command_repository.py — los documentos del hogar (módulo 100b)
from abc import ABC, abstractmethod

from asistente.domain.bo.documento_del_hogar import DocumentoDelHogar


class IDocumentoCommandRepository(ABC):
    @abstractmethod
    def obtener(self, hogar_id: int, documento_id: int, bloquear: bool = False) -> DocumentoDelHogar:
        """DocumentoNoEncontradoException si no es de ese hogar. Ver si la persona puede verlo es del use case.

        `bloquear` (dentro de una transacción): SELECT … FOR UPDATE. Lo usan indexar y cambiar, para que un cambio de
        visibilidad no se cuele entre leer el documento y guardar sus trozos (que se guardarían con el permiso viejo)."""

    @abstractmethod
    def con_huella(self, hogar_id: int, huella: str, usuario_id: int) -> DocumentoDelHogar | None:
        """El mismo archivo, ya subido en este hogar y que esa persona puede ver (el de todos o uno suyo), o None."""

    @abstractmethod
    def guardar(self, documento: DocumentoDelHogar) -> None:
        """Inserta o actualiza; si es nuevo, le pone el id."""

    @abstractmethod
    def eliminar(self, documento: DocumentoDelHogar) -> None: ...

    @abstractmethod
    def contar(self, hogar_id: int) -> int:
        """Ejercicio 2: los del hogar, de todos (los privados también ocupan)."""

    @abstractmethod
    def todos(self) -> list[tuple[int, int]]:
        """(hogar_id, documento_id) de todos: para reindexar."""

    @abstractmethod
    def privados_de(self, usuario_id: int) -> list[DocumentoDelHogar]:
        """Los privados que subió esa persona, en todos sus hogares (al salir de uno o borrar su cuenta)."""
