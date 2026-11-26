# maquetador/application/atender_encargo_use_case/i_atender_encargo_use_case.py (módulo 122)
from abc import ABC, abstractmethod

from maquetador.application.atender_encargo_use_case.dtos.atender_encargo_input_dto import AtenderEncargoInputDTO
from maquetador.application.atender_encargo_use_case.dtos.entregado_output_dto import EntregadoOutputDTO


class IAtenderEncargoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: AtenderEncargoInputDTO) -> EntregadoOutputDTO: ...
