# asistente/application/quitar_valoracion_use_case/quitar_valoracion_use_case.py (módulo 103)
from asistente.application.quitar_valoracion_use_case.dtos.quitar_valoracion_input_dto import QuitarValoracionInputDTO
from asistente.application.quitar_valoracion_use_case.i_quitar_valoracion_use_case import IQuitarValoracionUseCase
from asistente.domain.exceptions.respuesta_no_encontrada_exception import RespuestaNoEncontradaException
from asistente.domain.repositories.i_valoracion_command_repository import IValoracionCommandRepository
from asistente.domain.repositories.i_valoracion_query_service import IValoracionQueryService
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.rol import Rol


class QuitarValoracionUseCase(IQuitarValoracionUseCase):
    rol_minimo = Rol.LECTOR

    def __init__(
        self, *, valoraciones: IValoracionCommandRepository, consultas: IValoracionQueryService, uow: IUnidadDeTrabajo
    ):
        self.valoraciones, self.consultas, self.uow = valoraciones, consultas, uow

    def ejecutar(self, entrada: QuitarValoracionInputDTO) -> None:
        entrada.actor.exigir(self.rol_minimo)
        usuario_id = entrada.actor.usuario_id
        respuesta = self.consultas.respuesta(usuario_id, entrada.hogar_id, entrada.conversacion_id, entrada.mensaje_id)
        if respuesta is None:
            raise RespuestaNoEncontradaException()
        with self.uow:
            if (valoracion := self.valoraciones.de_la_respuesta(usuario_id, respuesta.mensaje_id)) is not None:
                self.valoraciones.eliminar(valoracion)
