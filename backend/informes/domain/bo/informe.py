# informes/domain/bo/informe.py — el informe mensual en PDF (módulos 78 y 88)
from dataclasses import dataclass
from datetime import datetime

from core.domain.vo.mes import Mes


@dataclass(eq=False)
class Informe:
    """Uno por hogar y mes: regenerarlo reemplaza su PDF (el nombre del archivo cambia: la caché no sirve el viejo)."""

    hogar_id: int
    mes: Mes
    archivo: str = ""
    tamano: int = 0
    generado_por_id: int | None = None  # None: lo generó Celery Beat, el día 1
    enviado_en: datetime | None = None  # cuándo se mandó a los miembros
    id: int | None = None

    @property
    def automatico(self) -> bool:
        return self.generado_por_id is None

    def mandar(self, pedido: bool, ahora: datetime) -> bool:
        """¿Se manda ahora a los miembros? Si lo pide alguien, cada vez que lo pide; el automático, una sola vez:
        la coordinadora relanzada o una tarea que se vuelve a entregar lo generan otra vez, pero el email no sale
        dos veces."""
        if not pedido or (self.automatico and self.enviado_en is not None):
            return False
        self.enviado_en = ahora
        return True
