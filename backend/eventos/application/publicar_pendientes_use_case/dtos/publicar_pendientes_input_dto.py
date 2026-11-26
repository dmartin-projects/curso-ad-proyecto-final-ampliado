# eventos/application/publicar_pendientes_use_case/dtos/publicar_pendientes_input_dto.py (módulos 85, 88 y 122)
from dataclasses import dataclass

from eventos.domain.enums.destino import Destino


@dataclass(frozen=True)
class PublicarPendientesInputDTO:
    tamano: int = 500
    destino: Destino = Destino.KAFKA  # cada destino, con su broker y su lote: uno caído no frena al otro
