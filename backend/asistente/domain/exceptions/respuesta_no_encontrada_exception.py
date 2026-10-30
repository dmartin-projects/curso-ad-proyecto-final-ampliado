# asistente/domain/exceptions/respuesta_no_encontrada_exception.py (módulo 103)
from core.domain.exceptions.no_encontrado_exception import NoEncontradoException


class RespuestaNoEncontradaException(NoEncontradoException):
    """No es una respuesta completa del asistente en una conversación de quien pide (no existe, es de otra persona, es
    una pregunta o se quedó a medias): para quien pide, no existe."""

    mensaje = "Esa respuesta no existe."
