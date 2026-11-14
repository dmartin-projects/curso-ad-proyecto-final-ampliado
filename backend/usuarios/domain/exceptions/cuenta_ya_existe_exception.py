# usuarios/domain/exceptions/cuenta_ya_existe_exception.py (módulo 91)
from core.domain.exceptions.dominio_exception import DominioException


class CuentaYaExisteException(DominioException):
    codigo = "cuenta_existente"
    status = 409
    # El mismo para una cuenta con contraseña y para un registro sin completar: no se revela cuál es
    mensaje = (
        "Ya hay una cuenta con ese email: entra como siempre y vincula el proveedor desde «Métodos de acceso». "
        "Si no terminaste el registro, ábrelo desde el correo que te enviamos."
    )
