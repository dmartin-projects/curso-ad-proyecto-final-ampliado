# informes/application/recibir_maquetacion_use_case/i_recibir_maquetacion_use_case.py (módulo 122)
from abc import ABC, abstractmethod

from informes.application.recibir_maquetacion_use_case.dtos.respuesta_de_maquetacion_input_dto import (
    RespuestaDeMaquetacionInputDTO,
)
from informes.application.recibir_maquetacion_use_case.dtos.resultado_de_recepcion import ResultadoDeRecepcion


class IRecibirMaquetacionUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: RespuestaDeMaquetacionInputDTO) -> ResultadoDeRecepcion: ...
