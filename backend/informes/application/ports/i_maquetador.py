# informes/application/ports/i_maquetador.py — el PDF del mes (módulo 88)
from abc import ABC, abstractmethod

from informes.domain.read_models.datos_del_informe import DatosDelInforme


class IMaquetador(ABC):
    """Convierte los datos del informe en un PDF. Solo maqueta: no lee nada más (los datos se los da el use case)."""

    @abstractmethod
    def pdf(self, datos: DatosDelInforme, idioma: str | None = None) -> bytes: ...
