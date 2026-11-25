# core/domain/exceptions/token_de_servicio_rechazado_exception.py (módulo 119)
from core.domain.exceptions.dominio_exception import DominioException


class TokenDeServicioRechazadoException(DominioException):
    """El servidor de autorización ha dicho que no (invalid_client, invalid_target, invalid_scope…): la clave, la
    audiencia o los scopes no son los registrados. No se arregla reintentando: es un error de configuración."""

    codigo = "token_de_servicio_rechazado"
    status = 500
    mensaje = "Error de configuración al llamar a otro servicio."
