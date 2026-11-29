# estadisticas/application/borrar_proyeccion_del_hogar_use_case/i_borrar_proyeccion_del_hogar_use_case.py
# (ejercicio 1 del módulo 119)
from abc import ABC, abstractmethod

from estadisticas.application.borrar_proyeccion_del_hogar_use_case.dtos.borrar_proyeccion_del_hogar_input_dto import (
    BorrarProyeccionDelHogarInputDTO,
)
from estadisticas.application.borrar_proyeccion_del_hogar_use_case.dtos.proyeccion_borrada_output_dto import (
    ProyeccionBorradaOutputDTO,
)


class IBorrarProyeccionDelHogarUseCase(ABC):
    @abstractmethod
    async def ejecutar(self, entrada: BorrarProyeccionDelHogarInputDTO) -> ProyeccionBorradaOutputDTO: ...
