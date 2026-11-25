# oauth/domain/exceptions/jwks_no_valido_exception.py (módulo 119)
from core.domain.exceptions.validacion_exception import ValidacionException


class JwksNoValidoException(ValidacionException):
    campo = "jwks"
    mensaje = "JWKS no válido: claves públicas RSA o EC, cada una con su kid distinto."
