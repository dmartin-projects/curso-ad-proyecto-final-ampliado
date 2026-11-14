# informes/domain/repositories/i_informe_command_repository.py — el lado de escritura de los informes (módulo 88)
from abc import ABC, abstractmethod

from core.domain.vo.mes import Mes
from informes.domain.bo.informe import Informe


class IInformeCommandRepository(ABC):
    @abstractmethod
    def del_mes(self, hogar_id: int, mes: Mes) -> Informe | None:
        """Con el HOGAR bloqueado hasta el final de la transacción: dos generaciones a la vez van una detrás de otra y
        no crean dos (uno por hogar y mes). Bloquear el informe no basta: la primera vez todavía no existe."""

    @abstractmethod
    def subir(self, hogar_id: int, mes: Mes, pdf: bytes) -> str:
        """Sube el PDF con un nombre nuevo y lo devuelve. FUERA de la transacción: con S3 es red, y dentro el hogar
        seguiría bloqueado mientras tanto."""

    @abstractmethod
    def guardar(self, informe: Informe, archivo: str) -> str | None:
        """Guarda el informe con su archivo nuevo (ya subido). Devuelve el que tenía (para borrarlo), o None."""

    @abstractmethod
    def descartar(self, archivo: str) -> None:
        """Borra un archivo subido que ningún informe referencia: la transacción falló después de subirlo."""
