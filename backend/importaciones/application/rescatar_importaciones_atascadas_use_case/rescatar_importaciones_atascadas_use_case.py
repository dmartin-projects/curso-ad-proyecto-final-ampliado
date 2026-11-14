# importaciones/application/rescatar_importaciones_atascadas_use_case/rescatar_importaciones_atascadas_use_case.py (módulos 75 y 88)
from datetime import timedelta

from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from importaciones.application.rescatar_importaciones_atascadas_use_case.dtos.rescatar_importaciones_atascadas_input_dto import (  # noqa: E501
    RescatarImportacionesAtascadasInputDTO,
)
from importaciones.application.rescatar_importaciones_atascadas_use_case.i_rescatar_importaciones_atascadas_use_case import (  # noqa: E501
    IRescatarImportacionesAtascadasUseCase,
)
from importaciones.domain.enums.estado_importacion import EstadoImportacion as E
from importaciones.domain.events.extracto_subido_event import ExtractoSubidoEvent
from importaciones.domain.events.importacion_confirmada_event import ImportacionConfirmadaEvent
from importaciones.domain.events.importacion_terminada_event import ImportacionTerminadaEvent
from importaciones.domain.repositories.i_importacion_command_repository import IImportacionCommandRepository

QUIETO = timedelta(hours=1)
MAXIMO = timedelta(hours=6)  # desde que se subió: más que eso, a error (deshacer y repetir)
MENSAJE = "La importación se interrumpió. Puedes deshacer y repetir."


class RescatarImportacionesAtascadasUseCase(IRescatarImportacionesAtascadasUseCase):
    """Las importaciones en pendiente, analizando o importando que nadie procesa. Tres caminos llevan ahí: el broker no
    responde al encolar (los eventos salen en on_commit, después del commit); el worker muere analizando (la segunda
    entrega encontraba "analizando" y no hacía nada: el reclamo anulaba el acks_late), o se pierde el cierre del chord.
    Volver a lanzar es seguro: analizar crea las filas en la misma transacción que cambia el estado, e importar_lote
    solo toca filas sin movimiento. Lo pide beat, sin persona: no exige rol."""

    def __init__(
        self,
        *,
        importaciones: IImportacionCommandRepository,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
    ):
        self.importaciones, self.eventos, self.uow, self.reloj = importaciones, eventos, uow, reloj

    def ejecutar(self, entrada: RescatarImportacionesAtascadasInputDTO) -> int:
        ahora = self.reloj.ahora()
        with self.uow:
            atascadas = self.importaciones.atascadas(ahora - QUIETO)
            for importacion_id, estado, subida in atascadas:
                if subida < ahora - MAXIMO:
                    if formato := self.importaciones.fallar(importacion_id, MENSAJE, ahora):
                        self.eventos.publicar(ImportacionTerminadaEvent(importacion_id, str(formato), completada=False))
                    continue
                self.importaciones.tocar(importacion_id, ahora)  # que el siguiente barrido espere a esta entrega
                if estado == E.IMPORTANDO:
                    filas = tuple(self.importaciones.filas_sin_importar(importacion_id))  # solo lo que falta
                    self.eventos.publicar(ImportacionConfirmadaEvent(importacion_id, filas))
                else:
                    self.importaciones.reclamar(
                        importacion_id, de=E.ANALIZANDO, a=E.PENDIENTE
                    )  # para que analizar pueda
                    self.eventos.publicar(ExtractoSubidoEvent(importacion_id))
        return len(atascadas)
