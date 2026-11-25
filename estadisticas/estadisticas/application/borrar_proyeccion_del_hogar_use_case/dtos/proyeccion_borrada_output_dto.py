# estadisticas/application/borrar_proyeccion_del_hogar_use_case/dtos/proyeccion_borrada_output_dto.py
# (ejercicio 1 del módulo 119)
from pydantic import BaseModel, ConfigDict


class ProyeccionBorradaOutputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    hogar_id: int
    movimientos: int
    membresias: int
