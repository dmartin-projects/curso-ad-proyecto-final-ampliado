# informes/application/generar_informe_use_case/generar_informe_use_case.py (módulos 78, 88 y 119)
import logging
from dataclasses import replace

from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.generar_informe_use_case.dtos.generar_informe_input_dto import GenerarInformeInputDTO
from informes.application.generar_informe_use_case.i_generar_informe_use_case import IGenerarInformeUseCase
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.shared.dtos.informe_output_dto import InformeOutputDTO
from informes.domain.bo.informe import Informe
from informes.domain.events.informe_generado_event import InformeGeneradoEvent
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository

logger = logging.getLogger(__name__)


class GenerarInformeUseCase(IGenerarInformeUseCase):
    """Genera (o regenera) el PDF del mes. Idempotente: un informe por hogar y mes, y el automático se manda una vez.
    Lo pide una tarea."""

    def __init__(
        self,
        *,
        informes: IInformeCommandRepository,
        datos: IDatosDelInforme,
        maquetador: IMaquetador,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
        estadisticas: IEstadisticasDelInforme | None = None,  # módulo 119; sin él, el informe no lleva la sección
    ):
        self.informes, self.datos, self.maquetador, self.eventos = informes, datos, maquetador, eventos
        self.uow, self.reloj, self.estadisticas = uow, reloj, estadisticas

    def ejecutar(self, entrada: GenerarInformeInputDTO) -> InformeOutputDTO:
        hogar_id, mes = entrada.hogar_id, entrada.mes
        datos = self.datos.del_mes(hogar_id, mes)  # lo que lleva el PDF, de finanzas y hogares
        datos = self._con_estadisticas(datos, hogar_id, mes)  # y, desde el 119, del servicio de estadísticas
        pdf = self.maquetador.pdf(datos)  # FUERA de la transacción: puede tardar segundos
        archivo = self.informes.subir(hogar_id, mes, pdf)  # también fuera: con S3 es red
        try:
            with self.uow:
                informe = self.informes.del_mes(hogar_id, mes) or Informe(hogar_id=hogar_id, mes=mes)
                informe.generado_por_id, informe.tamano = entrada.usuario_id, len(pdf)
                enviar = informe.mandar(entrada.enviar, self.reloj.ahora())
                anterior = self.informes.guardar(informe, archivo)
                self.eventos.publicar(InformeGeneradoEvent(informe.id, enviar, anterior))
        except BaseException:
            self.informes.descartar(archivo)  # solo si ningún informe lo referencia: no quedan huérfanos
            raise
        return InformeOutputDTO.desde_bo(informe)

    def _con_estadisticas(self, datos, hogar_id, mes):
        """Degradación: si estadísticas no contesta, el informe sale igual, sin la sección y con una nota. Una
        sección secundaria no tumba lo principal (el PDF del mes)."""
        if self.estadisticas is None:
            return datos
        try:
            return replace(datos, estadisticas=self.estadisticas.del_mes(hogar_id, mes))
        except EstadisticasNoDisponiblesException as e:
            logger.warning("Informe del hogar %s (%s) sin estadísticas: %s", hogar_id, mes, e.motivo)
            return replace(datos, estadisticas_no_disponibles=True)
