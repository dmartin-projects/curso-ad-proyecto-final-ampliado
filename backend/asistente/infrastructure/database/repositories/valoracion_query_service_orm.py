# asistente/infrastructure/database/repositories/valoracion_query_service_orm.py (módulo 103)
from django.db.models import Count, Max, Q

from asistente.domain.read_models.respuesta_valorable import RespuestaValorable
from asistente.domain.read_models.valoracion_pendiente import ValoracionPendiente
from asistente.domain.read_models.valoraciones_de_version import ValoracionesDeVersion
from asistente.domain.repositories.i_valoracion_query_service import IValoracionQueryService
from asistente.infrastructure.database.models.mensaje_model import Mensaje as MensajeModel
from asistente.infrastructure.database.models.valoracion_model import Valoracion as ValoracionModel


class ValoracionQueryServiceORM(IValoracionQueryService):
    def respuesta(self, usuario_id, hogar_id, conversacion_id, mensaje_id):
        fila = (
            MensajeModel.objects.filter(
                pk=mensaje_id,
                conversacion_id=conversacion_id,
                conversacion__usuario_id=usuario_id,
                conversacion__hogar_id=hogar_id,
                rol=MensajeModel.Rol.MODELO,
                visible=True,
                incompleto=False,
            )
            .values("pk", "prompt")
            .first()
        )
        return RespuestaValorable(fila["pk"], fila["prompt"]) if fila else None

    def de_la_persona(self, usuario_id, hogar_id):  # ejercicio 2 del 107
        filas = ValoracionModel.objects.filter(usuario_id=usuario_id, hogar_id=hogar_id)
        return {
            f["mensaje_id"]: (f["valor"], f["comentario"]) for f in filas.values("mensaje_id", "valor", "comentario")
        }

    def por_version(self, desde):
        filas = (
            ValoracionModel.objects.filter(creada__gte=desde)
            .values("prompt")
            .annotate(
                bien=Count("pk", filter=Q(valor=ValoracionModel.Valor.BIEN)),
                mal=Count("pk", filter=Q(valor=ValoracionModel.Valor.MAL)),
                ultima=Max("creada"),
            )
            .order_by("-ultima")
        )
        return tuple(ValoracionesDeVersion(f["prompt"], f["bien"], f["mal"]) for f in filas)

    def pendientes(self, limite):
        # Dos consultas más por fila (su pregunta y sus turnos): es la cola del personal, de `limite` en `limite`
        filas = list(
            ValoracionModel.objects.filter(valor=ValoracionModel.Valor.MAL, estado=ValoracionModel.Estado.PENDIENTE)
            .select_related("mensaje")
            .order_by("creada", "id")[:limite]
        )
        return tuple(_pendiente(f) for f in filas)


def _pendiente(f: ValoracionModel) -> ValoracionPendiente:
    """La pregunta es el último mensaje visible de la persona antes de la respuesta; lo que hay entre medias (oculto en
    el chat) son los turnos del agente: sus tool calls son la trayectoria."""
    respuesta = f.mensaje
    pregunta = (
        MensajeModel.objects.filter(
            conversacion_id=respuesta.conversacion_id, pk__lt=respuesta.pk, rol=MensajeModel.Rol.USUARIO, visible=True
        )
        .order_by("-pk")
        .first()
    )
    desde = pregunta.pk if pregunta else 0
    turnos = MensajeModel.objects.filter(
        conversacion_id=respuesta.conversacion_id, pk__gt=desde, pk__lt=respuesta.pk, rol=MensajeModel.Rol.MODELO
    ).order_by("pk")
    tools, vueltas = [], 1  # la respuesta final también es una vuelta
    for turno in turnos.values_list("contenido", flat=True):
        if llamadas := turno.get("llamadas"):
            tools += [ll["nombre"] for ll in llamadas]
            vueltas += 1
    return ValoracionPendiente(
        f.pk,
        f.creada,
        f.prompt,
        f.comentario,
        pregunta.texto if pregunta else "",
        respuesta.texto,
        tuple(tools),
        vueltas,
    )
