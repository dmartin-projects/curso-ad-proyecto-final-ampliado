# asistente/infrastructure/database/repositories/valoracion_command_repository_orm.py (módulo 103)
from asistente.domain.bo.valoracion import Valoracion
from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from asistente.domain.exceptions.valoracion_no_encontrada_exception import ValoracionNoEncontradaException
from asistente.domain.repositories.i_valoracion_command_repository import IValoracionCommandRepository
from asistente.infrastructure.database.models.valoracion_model import Valoracion as ValoracionModel


def _bo(f: ValoracionModel) -> Valoracion:
    return Valoracion(
        f.usuario_id,
        f.hogar_id,
        f.mensaje_id,
        ValorDeValoracion(f.valor),
        f.prompt,
        f.creada,
        f.comentario,
        EstadoDeValoracion(f.estado),
        id=f.pk,
    )


class ValoracionCommandRepositoryORM(IValoracionCommandRepository):
    def de_la_respuesta(self, usuario_id, mensaje_id):
        fila = ValoracionModel.objects.filter(usuario_id=usuario_id, mensaje_id=mensaje_id).first()
        return _bo(fila) if fila else None

    def obtener(self, valoracion_id):
        fila = ValoracionModel.objects.filter(pk=valoracion_id).first()
        if fila is None:
            raise ValoracionNoEncontradaException()
        return _bo(fila)

    def guardar(self, valoracion):
        campos = {"valor": str(valoracion.valor), "comentario": valoracion.comentario, "estado": str(valoracion.estado)}
        if valoracion.id is not None:
            ValoracionModel.objects.filter(pk=valoracion.id).update(**campos)
            return
        # Dos PUT a la vez de la misma persona (un doble clic): la restricción única deja una; la segunda la actualiza
        fila, _ = ValoracionModel.objects.update_or_create(
            usuario_id=valoracion.usuario_id,
            mensaje_id=valoracion.mensaje_id,
            defaults=campos,
            create_defaults={
                **campos,
                "hogar_id": valoracion.hogar_id,
                "prompt": valoracion.prompt,
                "creada": valoracion.creada,
            },
        )
        valoracion.id = fila.pk

    def eliminar(self, valoracion):
        ValoracionModel.objects.filter(pk=valoracion.id).delete()
