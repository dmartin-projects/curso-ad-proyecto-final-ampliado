# finanzas/domain/exceptions/demasiados_movimientos_exception.py (módulo 87)
from core.domain.exceptions.validacion_exception import ValidacionException


class DemasiadosMovimientosException(ValidacionException):
    campo = "ids"
    mensaje = "Como mucho 1.000 movimientos de una vez."
