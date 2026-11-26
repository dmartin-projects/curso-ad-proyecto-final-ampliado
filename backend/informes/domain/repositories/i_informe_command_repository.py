# informes/domain/repositories/i_informe_command_repository.py — el lado de escritura de los informes (módulos 88 y 122)
from abc import ABC, abstractmethod
from datetime import datetime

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

    # ── El encargo al maquetador (módulo 122) ──
    @abstractmethod
    def guardar_encargo(self, informe: Informe) -> None:
        """Guarda el estado del encargo sin tocar el archivo (el PDF anterior, si lo hay, se queda)."""

    @abstractmethod
    def del_trabajo(self, trabajo_id: str) -> Informe | None:
        """El informe de ese trabajo (el en curso o el último), con su hogar bloqueado como en del_mes. None si ningún
        informe tiene ese trabajo (uno ya reemplazado por otro encargo, o un id que no es nuestro)."""

    @abstractmethod
    def confirmar_encargos(self, trabajo_ids: list[str]) -> int:
        """PENDIENTE → ENCARGADO para esos trabajos (el broker ya tiene sus encargos). Los demás, como estaban."""

    @abstractmethod
    def en_curso_desde_antes_de(self, momento: datetime, limite: int = 100) -> list[Informe]:
        """Los encargos en curso cuyo último envío es anterior a `momento` (sin bloquear: quien los trate, los vuelve a
        leer con su hogar bloqueado)."""

    @abstractmethod
    def descartar(self, archivo: str) -> None:
        """Borra un archivo subido que ningún informe referencia: la transacción falló después de subirlo."""
