# informes/application/recibir_maquetacion_use_case/recibir_maquetacion_use_case.py (módulo 122)
#
# La segunda mitad del informe por la cola: la respuesta del maquetador. La entrega es AL MENOS UNA VEZ (el maquetador
# puede contestar dos veces el mismo trabajo: un encargo que se vuelve a entregar, un reenvío por timeout cuya primera
# respuesta llega tarde), así que esto es un consumidor idempotente. El inbox es la máquina de estados del informe:
# solo vale la respuesta del trabajo EN CURSO; la segunda, o una de un trabajo ya cerrado, se descarta sin tocar nada.
# Y una respuesta buena cuyo PDF ya no está (otra subida del mismo trabajo lo ha sustituido), también: vale la de esa.
import logging
from dataclasses import replace

from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_encargos_de_maquetacion import IEncargosDeMaquetacion
from informes.application.ports.i_entregas import IEntregas
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.recibir_maquetacion_use_case.dtos.respuesta_de_maquetacion_input_dto import (
    RespuestaDeMaquetacionInputDTO,
)
from informes.application.recibir_maquetacion_use_case.dtos.resultado_de_recepcion import ResultadoDeRecepcion
from informes.application.recibir_maquetacion_use_case.i_recibir_maquetacion_use_case import (
    IRecibirMaquetacionUseCase,
)
from informes.application.shared.con_estadisticas import datos_del_mes
from informes.application.shared.encargador import Encargador
from informes.domain.events.informe_generado_event import InformeGeneradoEvent
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository
from informes.domain.vo.encargo_de_maquetacion import ProblemaDeEntrega

logger = logging.getLogger(__name__)


class RecibirMaquetacionUseCase(IRecibirMaquetacionUseCase):
    """Lo pide el consumidor de gastos.informes.respuestas (manage.py escuchar_respuestas_maquetador), sin persona."""

    def __init__(
        self,
        *,
        informes: IInformeCommandRepository,
        entregas: IEntregas,
        encargos: IEncargosDeMaquetacion,
        encargador: Encargador,
        datos: IDatosDelInforme,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
        intentos: int,
        estadisticas: IEstadisticasDelInforme | None = None,
    ):
        self.informes, self.entregas, self.encargos, self.encargador = informes, entregas, encargos, encargador
        self.datos, self.eventos, self.uow, self.reloj = datos, eventos, uow, reloj
        self.intentos, self.estadisticas = intentos, estadisticas

    def ejecutar(self, entrada: RespuestaDeMaquetacionInputDTO) -> ResultadoDeRecepcion:
        # 1. Sin bloquear nada largo: ¿es una respuesta que se espera? Lo que haga falta leer fuera (el PDF del
        # almacenamiento, los datos para un reenvío), fuera de la transacción que bloquea el hogar
        with self.uow:
            informe = self.informes.del_trabajo(entrada.trabajo_id)
        if informe is None or not informe.acepta(entrada.trabajo_id):
            logger.info("Respuesta del trabajo %s descartada (repetida o tardía)", entrada.trabajo_id)
            return ResultadoDeRecepcion.DESCARTADA
        motivo, reintentable = entrada.motivo, entrada.reintentable
        if entrada.maquetado:
            problema = self._comprobar(informe, entrada)
            if problema and problema.sustituida:
                # Un reenvío ha vuelto a subir el PDF a la misma clave (no son deterministas): su respuesta viene
                # detrás, y si no llega, el barrido lo reenvía o lo da por fallido
                logger.info(
                    "Respuesta del trabajo %s descartada: %s (otra subida)", entrada.trabajo_id, problema.motivo
                )
                return ResultadoDeRecepcion.DESCARTADA
            motivo, reintentable = problema.motivo if problema else "", False
        datos = None
        if motivo and reintentable and informe.intentos < self.intentos:
            datos = datos_del_mes(self.datos, self.estadisticas, informe.hogar_id, informe.mes)

        # 2. Con el hogar bloqueado, otra vez: otra réplica del consumidor puede haber procesado la copia
        with self.uow:
            informe = self.informes.del_trabajo(entrada.trabajo_id)
            if informe is None or not informe.acepta(entrada.trabajo_id):
                return ResultadoDeRecepcion.DESCARTADA
            ahora = self.reloj.ahora()
            if not motivo:
                enviar = informe.terminar(entrada.clave, entrada.tamano, ahora)
                anterior = self.informes.guardar(informe, entrada.clave)
                self.eventos.publicar(InformeGeneradoEvent(informe.id, enviar, anterior))
                return ResultadoDeRecepcion.ACEPTADA
            if datos is not None:
                logger.warning("Trabajo %s: %s; otro intento (%s)", entrada.trabajo_id, motivo, informe.intentos + 1)
                informe.reenviar(ahora)
                self.informes.guardar_encargo(informe)
                self.encargos.encargar(self.encargador.encargo(informe, datos))
                return ResultadoDeRecepcion.REENVIADA
            logger.error("Trabajo %s fallido: %s", entrada.trabajo_id, motivo)
            informe.fallar(motivo)
            self.informes.guardar_encargo(informe)
            self.eventos.publicar(self.encargador.fallo(informe))
            return ResultadoDeRecepcion.FALLIDA

    def _comprobar(self, informe, entrada: RespuestaDeMaquetacionInputDTO) -> ProblemaDeEntrega | None:
        """Qué no cuadra de una respuesta buena, o None. La clave la decide Django (no la respuesta) y el PDF tiene que
        estar ahí, con ese tamaño y ese SHA-256: no se da por bueno lo que solo se ha contado."""
        esperada = self.entregas.clave(informe.hogar_id, informe.mes, informe.trabajo_id)
        if entrada.clave != esperada:
            return ProblemaDeEntrega(f"la respuesta trae otra clave ({entrada.clave!r})")
        problema = self.entregas.comprobar(entrada.clave, entrada.tamano, entrada.sha256)
        return replace(problema, motivo=f"la entrega no cuadra: {problema.motivo}") if problema else None
