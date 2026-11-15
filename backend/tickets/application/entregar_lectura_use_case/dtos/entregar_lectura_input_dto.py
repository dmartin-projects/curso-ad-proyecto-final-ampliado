# tickets/application/entregar_lectura_use_case/dtos/entregar_lectura_input_dto.py (módulo 86b)
from dataclasses import dataclass

from tickets.domain.vo.datos_ticket import DatosTicket


@dataclass(frozen=True)
class EntregarLecturaInputDTO:
    """Una de tres: los datos leídos, por qué la IA no sacó nada útil (ilegible) o por qué falló sin remedio (fallo)."""

    ticket_id: int
    texto: str
    datos: DatosTicket | None = None
    ilegible: str = ""
    fallo: str = ""

    def __post_init__(self):
        if sum(map(bool, (self.datos, self.ilegible, self.fallo))) != 1:
            raise ValueError("Una lectura lleva datos, o ilegible, o fallo: exactamente uno")
