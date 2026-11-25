# oauth/domain/exceptions/audiencia_no_valida_exception.py (módulo 119)
from core.domain.exceptions.validacion_exception import ValidacionException


class AudienciaNoValidaException(ValidacionException):
    campo = "audiencias"
    mensaje = "Audiencia no válida: una URL absoluta (https://servicio…), con sus scopes."
