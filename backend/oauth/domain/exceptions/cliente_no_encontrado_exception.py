# oauth/domain/exceptions/cliente_no_encontrado_exception.py (ejercicio 2 del módulo 119; módulo 123, intercambios_de_cliente)
from core.domain.exceptions.no_encontrado_exception import NoEncontradoException


class ClienteNoEncontradoException(NoEncontradoException):
    mensaje = "No hay ningún cliente con ese client_id."
