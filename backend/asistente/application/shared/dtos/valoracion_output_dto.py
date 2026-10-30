# asistente/application/shared/dtos/valoracion_output_dto.py (módulo 103)
from dataclasses import dataclass

from asistente.domain.bo.valoracion import Valoracion


@dataclass(frozen=True, slots=True)
class ValoracionOutputDTO:
    valor: str
    comentario: str

    @classmethod
    def desde_bo(cls, v: Valoracion) -> "ValoracionOutputDTO":
        return cls(str(v.valor), v.comentario)
