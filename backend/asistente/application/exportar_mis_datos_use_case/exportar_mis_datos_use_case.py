# asistente/application/exportar_mis_datos_use_case/exportar_mis_datos_use_case.py (ejercicio 2 del 107)
"""Derecho de acceso y portabilidad (RGPD, artículos 15 y 20): todo lo que el asistente guarda de una persona en un
hogar, en un formato que se lee y que otro programa puede importar (JSON). Lo que ve la persona, no lo interno: las
preguntas y las respuestas como se ven en el chat (sin los resultados de las tools, que son datos del hogar que ya
tiene en la app), cómo las ha valorado (módulo 103), sus recuerdos y lo que ha gastado del plan."""

from asistente.application.exportar_mis_datos_use_case.dtos.exportar_mis_datos_input_dto import (
    ExportarMisDatosInputDTO,
)
from asistente.domain.read_models.mensaje_visible import MensajeVisible
from asistente.domain.repositories.i_conversacion_query_service import IConversacionQueryService
from asistente.domain.repositories.i_recuerdo_query_service import IRecuerdoQueryService
from asistente.domain.repositories.i_valoracion_query_service import IValoracionQueryService
from core.domain.enums.rol import Rol

MAX_CONVERSACIONES = 10_000


class ExportarMisDatosUseCase:
    rol_minimo = Rol.LECTOR

    def __init__(
        self,
        *,
        conversaciones: IConversacionQueryService,
        recuerdos: IRecuerdoQueryService,
        valoraciones: IValoracionQueryService,
    ):
        self.conversaciones, self.recuerdos, self.valoraciones = conversaciones, recuerdos, valoraciones

    def ejecutar(self, entrada: ExportarMisDatosInputDTO) -> dict:
        entrada.actor.exigir(self.rol_minimo)
        usuario, hogar = entrada.actor.usuario_id, entrada.hogar_id
        valoraciones = self.valoraciones.de_la_persona(usuario, hogar)
        conversaciones = []
        for c in self.conversaciones.listar(usuario, hogar, limite=MAX_CONVERSACIONES):
            detalle = self.conversaciones.detalle(usuario, hogar, c.id)
            if detalle is None:  # borrada mientras tanto
                continue
            conversaciones.append(
                {
                    "titulo": c.titulo,
                    "actualizada": c.actualizada.isoformat(),
                    "mensajes": [_mensaje(m, valoraciones.get(m.id)) for m in detalle.mensajes],
                }
            )
        recuerdos = [{"texto": r.texto, "creado": r.creado.isoformat()} for r in self.recuerdos.listar(usuario, hogar)]
        return {"conversaciones": conversaciones, "recuerdos": recuerdos}


def _mensaje(m: MensajeVisible, valoracion: tuple[str, str] | None) -> dict:
    mensaje = {"rol": m.rol, "texto": m.texto, "adjunto": m.nombre_adjunto, "creado": m.creado.isoformat()}
    if valoracion is not None:  # el comentario también es suyo: lo escribió ella
        mensaje["valoracion"] = {"valor": valoracion[0], "comentario": valoracion[1]}
    return mensaje
