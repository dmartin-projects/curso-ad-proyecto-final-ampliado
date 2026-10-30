# asistente/application/ports/i_extractor_de_texto.py — el texto de un PDF, un Word o un HTML (módulo 100b)
from abc import ABC, abstractmethod

from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.vo.pagina_de_texto import PaginaDeTexto


class IExtractorDeTexto(ABC):
    """Las páginas, con las tablas como bloques de filas `| … |`. Lanza DocumentoIlegibleException (con el motivo para
    la persona) si no hay forma de sacar texto: un PDF roto o cifrado, un .docx que no lo es, un escaneado en blanco."""

    @abstractmethod
    def extraer(self, contenido: bytes, formato: FormatoDeDocumento) -> list[PaginaDeTexto]: ...
