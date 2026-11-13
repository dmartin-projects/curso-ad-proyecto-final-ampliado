# usuarios/application/avisar_acceso_concedido_use_case/dtos/avisar_acceso_concedido_input_dto.py (módulo 92)
from dataclasses import dataclass


@dataclass(frozen=True)
class AvisarAccesoConcedidoInputDTO:
    usuario_id: int
    aplicacion: str  # su nombre, tal como lo vio en la pantalla de consentimiento
