# informes/application/ports/i_encargos_de_maquetacion.py — encargar el PDF al maquetador por una cola (módulo 122)
from abc import ABC, abstractmethod

from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion


class IEncargosDeMaquetacion(ABC):
    """El lado asíncrono del maquetador. No es otro adapter de IMaquetador: un port síncrono (datos → PDF) no se vuelve
    asíncrono cambiando el adapter. Cambia el use case, que se parte en dos: EncargarInformeUseCase manda el encargo y
    RecibirMaquetacionUseCase procesa la respuesta, que llega otro día, en otro proceso.

    `encargar` va DENTRO de la transacción que guarda el encargo (el adapter lo escribe en el outbox): sale si y solo si
    se guarda PENDIENTE. Nunca habla con el broker."""

    @abstractmethod
    def encargar(self, encargo: EncargoDeMaquetacion) -> None: ...
