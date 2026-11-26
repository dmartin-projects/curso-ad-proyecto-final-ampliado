# maquetador/application/ports/i_subida_de_pdf.py — dejar el PDF donde dice el encargo (módulo 122)
from abc import ABC, abstractmethod


class ISubidaDePdf(ABC):
    """El claim check, del lado del maquetador: el PDF no vuelve por la cola, se sube a la URL de subida del encargo
    (una valet key del almacenamiento de quien encarga). SubidaFallidaException o EntregaNoPermitidaException si no."""

    @abstractmethod
    def subir(self, url: str, pdf: bytes) -> None: ...
