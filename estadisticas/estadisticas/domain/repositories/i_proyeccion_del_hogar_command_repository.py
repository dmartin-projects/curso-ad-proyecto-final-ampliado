# estadisticas/domain/repositories/i_proyeccion_del_hogar_command_repository.py — todo lo de un hogar (ejercicio 1 del
# módulo 119)
from abc import ABC, abstractmethod


class IProyeccionDelHogarCommandRepository(ABC):
    @abstractmethod
    async def borrar(self, hogar_id: int) -> tuple[int, int]:
        """Borra sus movimientos y sus membresías de la proyección. Devuelve cuántos de cada uno."""
