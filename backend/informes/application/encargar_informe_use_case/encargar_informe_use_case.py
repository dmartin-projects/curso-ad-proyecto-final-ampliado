# informes/application/encargar_informe_use_case/encargar_informe_use_case.py (módulo 122)
#
# La primera mitad del informe por la cola: reúne los datos y ENCARGA el PDF al maquetador. La segunda mitad
# (RecibirMaquetacionUseCase) llega cuando contesta, en otro proceso. Entre las dos, el estado vive en el informe.
from collections.abc import Callable
from uuid import uuid4

from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.application.encargar_informe_use_case.dtos.encargo_output_dto import EncargoOutputDTO
from informes.application.encargar_informe_use_case.i_encargar_informe_use_case import IEncargarInformeUseCase
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_encargos_de_maquetacion import IEncargosDeMaquetacion
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.shared.con_estadisticas import datos_del_mes
from informes.application.shared.encargador import Encargador
from informes.domain.bo.informe import Informe
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository


class EncargarInformeUseCase(IEncargarInformeUseCase):
    """Lo pide la tarea generar_informe (la coordinadora del día 1 o el POST de una persona) con
    INFORMES_MAQUETADOR=cola. Idempotente: con un encargo en curso no sale otro."""

    def __init__(
        self,
        *,
        informes: IInformeCommandRepository,
        datos: IDatosDelInforme,
        encargos: IEncargosDeMaquetacion,
        encargador: Encargador,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
        estadisticas: IEstadisticasDelInforme | None = None,
        nuevo_id: Callable[[], str] = lambda: str(uuid4()),
    ):
        self.informes, self.datos, self.encargos, self.encargador = informes, datos, encargos, encargador
        self.uow, self.reloj, self.estadisticas, self.nuevo_id = uow, reloj, estadisticas, nuevo_id

    def ejecutar(self, entrada: EncargarInformeInputDTO) -> EncargoOutputDTO:
        # FUERA de la transacción: leer los datos (y la llamada a estadísticas) no bloquea el hogar
        datos = datos_del_mes(self.datos, self.estadisticas, entrada.hogar_id, entrada.mes)
        with self.uow:
            informe = self.informes.del_mes(entrada.hogar_id, entrada.mes) or Informe(entrada.hogar_id, entrada.mes)
            nuevo = informe.encargar(
                self.nuevo_id(), usuario_id=entrada.usuario_id, enviar=entrada.enviar, ahora=self.reloj.ahora()
            )
            self.informes.guardar_encargo(informe)
            if nuevo:
                # En la MISMA transacción que PENDIENTE (el outbox): el encargo sale si y solo si se guarda el estado
                self.encargos.encargar(self.encargador.encargo(informe, datos))
        return EncargoOutputDTO(informe.id, informe.trabajo_id, nuevo)
