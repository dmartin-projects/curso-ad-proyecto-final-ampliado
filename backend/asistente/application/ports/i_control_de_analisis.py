# asistente/application/ports/i_control_de_analisis.py — uno a la vez, y pararlo (ejercicios 1 y 3 del 105)
from abc import ABC, abstractmethod


class IControlDeAnalisis(ABC):
    """El estado de los análisis en marcha, compartido entre la API y los workers (ControlDeAnalisisEnCache: Redis)."""

    @abstractmethod
    def empezar(self, usuario_id: int, hogar_id: int, tarea: str) -> bool:
        """False si esa persona ya tiene OTRO en marcha en ese hogar (ejercicio 3); True si es esa misma tarea (un
        reintento del mismo POST: el id lo pone el navegador, es la clave de idempotencia). Caduca solo: un worker que
        muere no deja el análisis bloqueado para siempre."""

    @abstractmethod
    def renovar(self, usuario_id: int, hogar_id: int, tarea: str) -> None:
        """Al empezar la tarea: el cerrojo cuenta desde aquí, no desde la petición (la tarea pudo esperar en la cola)."""

    @abstractmethod
    def terminar(self, usuario_id: int, hogar_id: int, tarea: str) -> None:
        """Lo suelta solo si es de esa tarea: si caducó y otro análisis lo cogió, ese sigue con el suyo."""

    @abstractmethod
    def cancelar(self, usuario_id: int, tarea: str) -> None:
        """Ejercicio 1: la marca que el análisis mira entre especialista y especialista. Solo las de esa persona."""

    @abstractmethod
    def cancelado(self, usuario_id: int, tarea: str) -> bool: ...
