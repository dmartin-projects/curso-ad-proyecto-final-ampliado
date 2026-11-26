# informes/application/recibir_maquetacion_use_case/dtos/respuesta_de_maquetacion_input_dto.py (módulo 122)
from dataclasses import dataclass


@dataclass(frozen=True)
class RespuestaDeMaquetacionInputDTO:
    """Lo que contesta el maquetador, ya leído del mensaje (InformeMaquetado o MaquetacionFallida)."""

    trabajo_id: str
    maquetado: bool
    clave: str = ""
    tamano: int = 0
    sha256: str = ""
    motivo: str = ""
    reintentable: bool = False
