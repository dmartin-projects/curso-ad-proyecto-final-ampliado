# oauth/domain/exceptions/intercambio_no_valido_exception.py (módulo 123)
from core.domain.exceptions.validacion_exception import ValidacionException


class IntercambioNoValidoException(ValidacionException):
    campo = "intercambios"
    mensaje = "Intercambio no válido: una audiencia (https://servicio…) y scopes de la API de una persona."
