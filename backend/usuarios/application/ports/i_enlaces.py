# usuarios/application/ports/i_enlaces.py (módulo 88)
from abc import ABC, abstractmethod


class IEnlaces(ABC):
    """Los enlaces de un solo uso de los emails de cuenta (completar el registro, elegir otra contraseña): de quién es
    uno que vuelve. Los crea la task que manda el email (infrastructure/auth/enlaces_django.py), nunca un use case:
    lo que publica un use case acaba en la tabla de la cola."""

    @abstractmethod
    def usuario_de(self, uid: str, token: str) -> int | None: ...
