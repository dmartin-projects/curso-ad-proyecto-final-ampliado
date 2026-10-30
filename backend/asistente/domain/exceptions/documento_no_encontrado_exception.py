# asistente/domain/exceptions/documento_no_encontrado_exception.py (módulo 100b)
from core.domain.exceptions.no_encontrado_exception import NoEncontradoException


class DocumentoNoEncontradoException(NoEncontradoException):
    """También si existe pero es privado de otra persona, o de otro hogar: el mismo 404, sin decir que existe."""

    mensaje = "Ese documento no existe."
