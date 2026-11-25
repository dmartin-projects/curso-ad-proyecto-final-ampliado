# core/domain/exceptions/token_de_servicio_no_disponible_exception.py (módulo 119)
from core.domain.exceptions.dominio_exception import DominioException


class TokenDeServicioNoDisponibleException(DominioException):
    """El servidor de autorización no contesta (o contesta un 5xx): ahora no hay token para llamar a otro servicio. Es
    transitorio: quien llama lo trata como «el otro servicio no está» (reintenta, abre su circuito o se degrada)."""

    codigo = "token_de_servicio_no_disponible"
    status = 503
    mensaje = "Ahora no se puede llamar a otro servicio: inténtalo dentro de un rato."
