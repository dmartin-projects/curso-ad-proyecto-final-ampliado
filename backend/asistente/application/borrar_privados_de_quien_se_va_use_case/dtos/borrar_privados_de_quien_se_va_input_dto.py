# asistente/application/borrar_privados_de_quien_se_va_use_case/dtos/borrar_privados_de_quien_se_va_input_dto.py
from dataclasses import dataclass


@dataclass(frozen=True)
class BorrarPrivadosDeQuienSeVaInputDTO:
    usuario_id: int
    cuenta_borrada: bool = False  # True: todos sus privados; False: los de los hogares de los que ya no es miembro
