# informes/application/ports/i_entregas.py — dónde deja el maquetador el PDF de un encargo (módulo 122)
from abc import ABC, abstractmethod
from datetime import timedelta

from core.domain.vo.mes import Mes
from informes.domain.vo.encargo_de_maquetacion import Entrega, ProblemaDeEntrega


class IEntregas(ABC):
    """El claim check, del lado de Django: el PDF no viaja por la cola. Django prepara un sitio en SU almacenamiento (una
    URL de subida que caduca, para una clave fija por trabajo), el maquetador sube ahí, contesta con la clave, el tamaño
    y el SHA-256, y Django comprueba lo que hay antes de darlo por bueno."""

    @abstractmethod
    def clave(self, hogar_id: int, mes: Mes, trabajo_id: str) -> str:
        """La clave del PDF de un trabajo: fija (repetirlo sobrescribe el mismo objeto). La decide Django, no quien
        contesta: una respuesta con otra clave no vale."""

    @abstractmethod
    def preparar(self, hogar_id: int, mes: Mes, trabajo_id: str, validez: timedelta) -> Entrega:
        """La URL de subida para esa clave, válida `validez`."""

    @abstractmethod
    def comprobar(self, clave: str, tamano: int, sha256: str) -> ProblemaDeEntrega | None:
        """None si en `clave` hay un PDF con ese tamaño y ese SHA-256; si no, qué no cuadra (`sustituida` si hay un
        PDF, pero con otro tamaño u otro SHA-256)."""
