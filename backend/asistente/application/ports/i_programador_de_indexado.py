# asistente/application/ports/i_programador_de_indexado.py — leer e indexar un documento, en segundo plano (100b)
from abc import ABC, abstractmethod


class IProgramadorDeIndexado(ABC):
    """El OCR de un escaneado de 30 páginas tarda minutos: no se hace en la petición que lo sube, sino en el worker de
    la cola "ocr" (la del módulo 74), cuando el documento ya está guardado."""

    @abstractmethod
    def programar(self, hogar_id: int, documento_id: int) -> None: ...
