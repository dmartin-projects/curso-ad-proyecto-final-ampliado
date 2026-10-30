# asistente/domain/exceptions/valoracion_no_encontrada_exception.py (módulo 103)
from core.domain.exceptions.no_encontrado_exception import NoEncontradoException


class ValoracionNoEncontradaException(NoEncontradoException):
    mensaje = "Esa valoración no existe."
