# asistente/tests/fakes/extractor_de_texto_fake.py (módulo 100b)
from asistente.application.ports.i_extractor_de_texto import IExtractorDeTexto
from asistente.domain.exceptions.documento_ilegible_exception import DocumentoIlegibleException
from asistente.domain.vo.pagina_de_texto import PaginaDeTexto


class ExtractorDeTextoFake(IExtractorDeTexto):
    """El contenido es el texto, con las páginas separadas por "\\f" (salto de página); b"roto" es ilegible."""

    def extraer(self, contenido, formato):
        if contenido == b"roto":
            raise DocumentoIlegibleException("El PDF está dañado o protegido con contraseña.")
        return [PaginaDeTexto(n, t) for n, t in enumerate(contenido.decode().split("\f"), start=1)]
