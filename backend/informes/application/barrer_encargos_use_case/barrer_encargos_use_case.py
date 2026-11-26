# informes/application/barrer_encargos_use_case/barrer_encargos_use_case.py (módulo 122)
#
# El timeout de la saga. Un encargo puede quedarse sin respuesta (el maquetador caído más que el timeout, el mensaje en
# su DLQ sin que pudiera contestar, una respuesta perdida en otra DLQ): nadie lo cerraría nunca. Beat lo barre cada
# pocos minutos: lo que lleva más de `timeout` en curso se REENVÍA (otro encargo del mismo trabajo) mientras queden
# intentos, y si no, se da por FALLIDO con su compensación (InformeFallidoEvent).
#
# Ejercicio 2, la saga completa: cada reintento espera más que el anterior (`factor`: 10 min, 20, 40…) y la saga tiene
# un plazo total desde el primer envío (`plazo`): pasado, FALLIDO aunque queden intentos.
from datetime import timedelta

from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.barrer_encargos_use_case.dtos.barrer_encargos_input_dto import BarrerEncargosInputDTO
from informes.application.barrer_encargos_use_case.dtos.barrido_output_dto import BarridoOutputDTO
from informes.application.barrer_encargos_use_case.i_barrer_encargos_use_case import IBarrerEncargosUseCase
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_encargos_de_maquetacion import IEncargosDeMaquetacion
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.shared.con_estadisticas import datos_del_mes
from informes.application.shared.encargador import Encargador
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository


class BarrerEncargosUseCase(IBarrerEncargosUseCase):
    """Lo pide la tarea periódica barrer_encargos (Beat), sin persona: no exige rol."""

    def __init__(
        self,
        *,
        informes: IInformeCommandRepository,
        datos: IDatosDelInforme,
        encargos: IEncargosDeMaquetacion,
        encargador: Encargador,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
        timeout: float,
        intentos: int,
        estadisticas: IEstadisticasDelInforme | None = None,
        factor: float = 1.0,
        plazo: float | None = None,
    ):
        self.informes, self.datos, self.encargos, self.encargador = informes, datos, encargos, encargador
        self.eventos, self.uow, self.reloj = eventos, uow, reloj
        self.timeout, self.intentos, self.estadisticas = timeout, intentos, estadisticas
        self.factor, self.plazo = factor, plazo

    def ejecutar(self, entrada: BarrerEncargosInputDTO) -> BarridoOutputDTO:
        ahora = self.reloj.ahora()
        reenviados, fallidos = [], []
        # Los que llevan al menos el timeout más corto (el del primer intento); cuál ha vencido lo dice cada uno
        for candidato in self.informes.en_curso_desde_antes_de(ahora - timedelta(seconds=self.timeout), entrada.limite):
            if not candidato.vencido(ahora, self.timeout, self.factor):
                continue
            quedan = candidato.intentos < self.intentos and not candidato.fuera_de_plazo(ahora, self.plazo)
            datos = datos_del_mes(self.datos, self.estadisticas, candidato.hogar_id, candidato.mes) if quedan else None
            with self.uow:  # uno a uno: cada informe, con su hogar bloqueado, en su transacción
                informe = self.informes.del_trabajo(candidato.trabajo_id)
                if informe is None or not informe.vencido(ahora, self.timeout, self.factor):
                    continue  # mientras tanto llegó la respuesta (o lo reenvió otro barrido)
                if informe.intentos < self.intentos and datos is not None:
                    informe.reenviar(ahora)
                    self.informes.guardar_encargo(informe)
                    self.encargos.encargar(self.encargador.encargo(informe, datos))
                    reenviados.append(informe.trabajo_id)
                else:
                    fuera = informe.fuera_de_plazo(ahora, self.plazo)
                    informe.fallar(
                        "Fuera de plazo" if fuera else f"Sin respuesta del maquetador tras {informe.intentos} intentos"
                    )
                    self.informes.guardar_encargo(informe)
                    self.eventos.publicar(self.encargador.fallo(informe))
                    fallidos.append(informe.trabajo_id)
        return BarridoOutputDTO(tuple(reenviados), tuple(fallidos))
