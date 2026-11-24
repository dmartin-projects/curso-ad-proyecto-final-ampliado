# informes/application/generar_informe_use_case/generar_informe_use_case.py (módulos 78 y 88)
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.generar_informe_use_case.dtos.generar_informe_input_dto import GenerarInformeInputDTO
from informes.application.generar_informe_use_case.i_generar_informe_use_case import IGenerarInformeUseCase
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.shared.dtos.informe_output_dto import InformeOutputDTO
from informes.domain.bo.informe import Informe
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
    ):
        self.informes, self.datos, self.maquetador, self.eventos = informes, datos, maquetador, eventos
        self.uow, self.reloj = uow, reloj

    def ejecutar(self, entrada: GenerarInformeInputDTO) -> InformeOutputDTO:
        hogar_id, mes = entrada.hogar_id, entrada.mes
        datos = self.datos.del_mes(hogar_id, mes)  # lo que lleva el PDF, de finanzas y hogares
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
