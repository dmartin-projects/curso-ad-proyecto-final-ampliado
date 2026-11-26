# informes/application/shared/encargador.py — el encargo de un informe, para la cola del maquetador (módulo 122)
from datetime import timedelta

from core.application.ports.i_reloj import IReloj
from informes.application.ports.i_entregas import IEntregas
from informes.domain.bo.informe import Informe
from informes.domain.events.informe_fallido_event import InformeFallidoEvent
from informes.domain.read_models.datos_del_informe import DatosDelInforme
from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion

MARGEN_DE_SUBIDA = timedelta(minutes=5)  # la URL de subida vale un poco más que el encargo: lo que tarda en maquetar


class Encargador:
    """Lo que comparten quien encarga (EncargarInformeUseCase), quien reintenta (el barrido y una respuesta que se
    puede reintentar) y quien compensa: cómo es un encargo y cómo es un fallo."""

    def __init__(self, *, entregas: IEntregas, reloj: IReloj, timeout: float):
        self.entregas, self.reloj, self.timeout = entregas, reloj, timedelta(seconds=timeout)

    def encargo(self, informe: Informe, datos: DatosDelInforme) -> EncargoDeMaquetacion:
        """El del intento en curso del informe. Vale `timeout`: después, Django lo habrá reenviado o dado por fallido,
        y el maquetador no debe gastar CPU en él."""
        ahora = self.reloj.ahora()
        return EncargoDeMaquetacion(
            trabajo_id=informe.trabajo_id,
            intento=informe.intentos,
            datos=datos,
            generado_en=ahora,
            entrega=self.entregas.preparar(
                informe.hogar_id, informe.mes, informe.trabajo_id, self.timeout + MARGEN_DE_SUBIDA
            ),
            caduca_en=ahora + self.timeout,
        )

    def fallo(self, informe: Informe) -> InformeFallidoEvent:
        return InformeFallidoEvent(
            informe_id=informe.id,
            hogar_id=informe.hogar_id,
            mes=informe.mes,
            pedido_por_id=informe.pedido_por_id,
            motivo=informe.motivo,
            entrega=self.entregas.clave(informe.hogar_id, informe.mes, informe.trabajo_id),
        )
