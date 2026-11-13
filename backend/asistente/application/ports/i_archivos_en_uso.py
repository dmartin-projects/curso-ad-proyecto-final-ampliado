# asistente/application/ports/i_archivos_en_uso.py — qué archivos del almacenamiento señala alguna fila (módulo 107)
from abc import ABC, abstractmethod


class IArchivosEnUso(ABC):
    @abstractmethod
    def del_hogar(self, hogar_id: int) -> set[str]:
        """Las rutas que guarda alguna fila de ese hogar: adjuntos y exportaciones de sus conversaciones (de todos sus
        miembros) y sus documentos. De un hogar borrado, ninguna: la cascada se llevó las filas, no los archivos."""
