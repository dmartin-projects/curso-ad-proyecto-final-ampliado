# importaciones/application/detener_importacion_use_case/detener_importacion_use_case.py (módulos 79 y 88)
from core.application.ports.i_auditoria import IAuditoria
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.accion import Accion
from core.domain.enums.rol import Rol
from importaciones.application.detener_importacion_use_case.dtos.detener_importacion_input_dto import (
    DetenerImportacionInputDTO,
)
from importaciones.application.detener_importacion_use_case.i_detener_importacion_use_case import (
    IDetenerImportacionUseCase,
)
from importaciones.application.shared.dtos.importacion_output_dto import ImportacionOutputDTO
from importaciones.domain.enums.estado_importacion import PARADA
from importaciones.domain.events.importacion_terminada_event import ImportacionTerminadaEvent
from importaciones.domain.exceptions.estado_no_permitido_exception import EstadoNoPermitidoException
from importaciones.domain.repositories.i_importacion_command_repository import IImportacionCommandRepository

MENSAJE = "Soporte ha detenido la importación. Puedes deshacer y repetir."


class DetenerImportacionUseCase(IDetenerImportacionUseCase):
    """Soporte da por fallida una importación parada, para poder deshacerla ya y no esperar a las 6 horas del barrido.

    Solo si lleva PARADA sin moverse: no se corta una que avanza. Los lotes que aún estén en la cola ven el estado
    error y no hacen nada. Queda en la auditoría.
    """

    rol_minimo = Rol.ADMIN  # lo pide el backoffice, con Actor.soporte

    def __init__(
        self,
        *,
        importaciones: IImportacionCommandRepository,
        auditoria: IAuditoria,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
    ):
        self.importaciones, self.auditoria, self.eventos, self.uow = importaciones, auditoria, eventos, uow
        self.reloj = reloj

    def ejecutar(self, entrada: DetenerImportacionInputDTO) -> ImportacionOutputDTO:
        entrada.actor.exigir(self.rol_minimo)
        ahora = self.reloj.ahora()
        with self.uow:
            antes = self.importaciones.obtener(entrada.hogar_id, entrada.importacion_id, bloquear=True)
            formato = self.importaciones.fallar(antes.id, MENSAJE, ahora, quieta_desde=ahora - PARADA)
            if formato is None:
                raise EstadoNoPermitidoException()  # terminada, o viva: no se toca
            importacion = self.importaciones.obtener(entrada.hogar_id, entrada.importacion_id)
            self.auditoria.registrar(Accion.MODIFICAR, importacion, entrada.actor.usuario_id, antes=antes)
            self.eventos.publicar(ImportacionTerminadaEvent(importacion.id, str(formato), completada=False))
        return ImportacionOutputDTO.desde_bo(importacion)
