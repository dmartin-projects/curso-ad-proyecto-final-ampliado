# asistente/application/ports/i_almacen_de_archivos.py — dónde se guardan adjuntos y exportaciones (módulo 97)
from abc import ABC, abstractmethod
from datetime import datetime


class IAlmacenDeArchivos(ABC):
    """El almacenamiento de la app (S3/R2 en producción, el disco en desarrollo), visto desde el asistente."""

    @abstractmethod
    def guardar(self, carpeta: str, contenido: bytes) -> str:
        """Con un nombre nuevo (nunca el que manda el cliente) dentro de `carpeta`; devuelve la ruta."""

    @abstractmethod
    def leer(self, ruta: str) -> bytes:
        """Módulo 100b: el contenido (el worker que lee e indexa un documento del hogar)."""

    @abstractmethod
    def url(self, ruta: str) -> str:
        """Una URL para descargarlo (en producción, firmada y con caducidad)."""

    @abstractmethod
    def borrar(self, ruta: str) -> None:
        """Si no existe, nada: borrar dos veces no es un error."""

    @abstractmethod
    def listar(self, carpeta: str) -> list[tuple[str, datetime]]:
        """Módulo 107: todos los archivos bajo `carpeta` (en sus subcarpetas también), con su última modificación. Para
        el barrido de lo que ya no señala ninguna fila (BarrerArchivosUseCase)."""
