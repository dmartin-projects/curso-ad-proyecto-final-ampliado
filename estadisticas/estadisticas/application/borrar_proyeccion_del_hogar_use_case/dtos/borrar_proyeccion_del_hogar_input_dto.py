# estadisticas/application/borrar_proyeccion_del_hogar_use_case/dtos/borrar_proyeccion_del_hogar_input_dto.py
# (ejercicio 1 del módulo 119)
from pydantic import BaseModel, ConfigDict


class BorrarProyeccionDelHogarInputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    hogar_id: int
    pedido_por: str  # el client_id del servicio que lo pide (va al log de auditoría)
