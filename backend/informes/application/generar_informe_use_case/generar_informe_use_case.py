# informes/application/generar_informe_use_case/generar_informe_use_case.py (módulos 78, 88, 119 y 122)
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.generar_informe_use_case.dtos.generar_informe_input_dto import GenerarInformeInputDTO
from informes.application.generar_informe_use_case.i_generar_informe_use_case import IGenerarInformeUseCase
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.shared.con_estadisticas import datos_del_mes
from informes.application.shared.dtos.informe_output_dto import InformeOutputDTO
from informes.domain.bo.informe import Informe
from informes.domain.enums.estado_del_informe import EstadoDelInforme
from informes.domain.events.informe_generado_event import InformeGeneradoEvent
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository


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
        # Lo que lleva el PDF, de finanzas y hogares, y desde el 119 la sección del servicio de estadísticas
        datos = datos_del_mes(self.datos, self.estadisticas, hogar_id, mes)
        pdf = self.maquetador.pdf(datos)  # FUERA de la transacción: puede tardar segundos
        archivo = self.informes.subir(hogar_id, mes, pdf)  # también fuera: con S3 es red
        try:
            with self.uow:
                informe = self.informes.del_mes(hogar_id, mes) or Informe(hogar_id=hogar_id, mes=mes)
                informe.generado_por_id, informe.tamano = entrada.usuario_id, len(pdf)
                informe.estado = EstadoDelInforme.LISTO  # módulo 122: maquetado aquí, sin encargo de por medio
                enviar = informe.mandar(entrada.enviar, self.reloj.ahora())
                anterior = self.informes.guardar(informe, archivo)
                self.eventos.publicar(InformeGeneradoEvent(informe.id, enviar, anterior))
        except BaseException:
            self.informes.descartar(archivo)  # solo si ningún informe lo referencia: no quedan huérfanos
            raise
        return InformeOutputDTO.desde_bo(informe)
