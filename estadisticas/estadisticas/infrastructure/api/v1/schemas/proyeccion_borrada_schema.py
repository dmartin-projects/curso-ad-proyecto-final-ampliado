# estadisticas/infrastructure/api/v1/schemas/proyeccion_borrada_schema.py (ejercicio 1 del módulo 119)
from pydantic import BaseModel


class ProyeccionBorrada(BaseModel):
    hogar_id: int
    movimientos: int
    membresias: int
