# asistente/application/valorar_respuesta_use_case/valorar_respuesta_use_case.py (módulo 103)
from asistente.application.shared.dtos.valoracion_output_dto import ValoracionOutputDTO
from asistente.application.valorar_respuesta_use_case.dtos.valorar_respuesta_input_dto import ValorarRespuestaInputDTO
from asistente.application.valorar_respuesta_use_case.i_valorar_respuesta_use_case import IValorarRespuestaUseCase
from asistente.domain.bo.valoracion import Valoracion
from asistente.domain.exceptions.respuesta_no_encontrada_exception import RespuestaNoEncontradaException
from asistente.domain.repositories.i_valoracion_command_repository import IValoracionCommandRepository
from asistente.domain.repositories.i_valoracion_query_service import IValoracionQueryService
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.rol import Rol


class ValorarRespuestaUseCase(IValorarRespuestaUseCase):
    """Las conversaciones son de cada persona: solo se valoran las respuestas de las suyas (las de otra, para ella, no
    existen). Un PUT, no un POST: la misma valoración dos veces deja lo mismo (un doble clic, un reintento de red)."""

    rol_minimo = Rol.LECTOR

    def __init__(
        self,
        *,
        valoraciones: IValoracionCommandRepository,
        consultas: IValoracionQueryService,
        reloj: IReloj,
        uow: IUnidadDeTrabajo,
    ):
        self.valoraciones, self.consultas, self.reloj, self.uow = valoraciones, consultas, reloj, uow

    def ejecutar(self, entrada: ValorarRespuestaInputDTO) -> ValoracionOutputDTO:
        entrada.actor.exigir(self.rol_minimo)
        usuario_id = entrada.actor.usuario_id
        respuesta = self.consultas.respuesta(usuario_id, entrada.hogar_id, entrada.conversacion_id, entrada.mensaje_id)
        if respuesta is None:
            raise RespuestaNoEncontradaException()
        with self.uow:
            valoracion = self.valoraciones.de_la_respuesta(usuario_id, respuesta.mensaje_id)
            if valoracion is None:
                valoracion = Valoracion(
                    usuario_id,
                    entrada.hogar_id,
                    respuesta.mensaje_id,
                    entrada.valor,
                    respuesta.prompt,
                    self.reloj.ahora(),
                    entrada.comentario,
                )
            else:
                valoracion.cambiar(entrada.valor, entrada.comentario)
            self.valoraciones.guardar(valoracion)
        return ValoracionOutputDTO.desde_bo(valoracion)
