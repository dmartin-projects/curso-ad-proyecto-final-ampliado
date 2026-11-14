# finanzas/infrastructure/database/repositories/movimiento_command_repository_orm.py (módulos 87 y 88)
#
# El lado de escritura con el ORM: traduce entre el BO y su fila (mappers/) y marca lo que guarda: sus eventos los
# publica el use case, y la alarma (core/infrastructure/signals/red_de_seguridad.py) sabe que no es una escritura
# sin use case.
from django.db.models import F

from core.domain.exceptions.version_cambiada_exception import VersionCambiadaException
from core.domain.vo.dinero import Dinero
from core.domain.vo.mes import Mes
from core.infrastructure.database.guardado import guardar_fila
from core.infrastructure.signals.red_de_seguridad import en_un_caso_de_uso, publicados_por_caso_de_uso
from finanzas.domain.bo.movimiento import Movimiento
from finanzas.domain.exceptions.movimiento_no_encontrado_exception import MovimientoNoEncontradoException
from finanzas.domain.repositories.i_movimiento_command_repository import IMovimientoCommandRepository
from finanzas.infrastructure.database.mappers.movimiento_mapper import movimiento_a_bo, movimiento_a_modelo
from finanzas.infrastructure.database.models.movimiento_model import Movimiento as MovimientoModel

CAMPOS = [
    "cuenta",
    "fecha",
    "importe",
    "concepto",
    "categoria",
    "comercio",
    "etiquetas",
    "notas",
    "origen",
    "revisado",
]  # en un UPDATE nunca cambian hogar, creado_por ni huella (la de las importaciones, módulo 75)


def _columnas(cambios: dict) -> dict:
    return {campo: v.cantidad if isinstance(v, Dinero) else v for campo, v in cambios.items()}


class MovimientoCommandRepositoryORM(IMovimientoCommandRepository):
    def obtener(self, hogar_id: int, movimiento_id: int) -> Movimiento:
        fila = MovimientoModel.objects.filter(hogar_id=hogar_id, pk=movimiento_id).first()
        if fila is None:
            raise MovimientoNoEncontradoException()
        return movimiento_a_bo(fila)

    def obtener_varios(self, hogar_id, ids, *, bloquear=False):
        filas = MovimientoModel.objects.filter(hogar_id=hogar_id, pk__in=list(ids)).order_by("pk")
        return [movimiento_a_bo(f) for f in (filas.select_for_update() if bloquear else filas)]

    def guardar(self, movimiento: Movimiento) -> None:
        fila = publicados_por_caso_de_uso(movimiento_a_modelo(movimiento))  # sus eventos, del use case
        if fila.pk is not None:
            # Bloqueo optimista (módulo 39): solo sobre la versión que se leyó. FOR UPDATE: entre comparar y guardar
            # no se cuela nadie; el bloqueo dura lo que la transacción del use case, no lo que tarda el usuario
            filas = MovimientoModel.objects.select_for_update().values_list("version", flat=True)
            version = filas.filter(pk=fila.pk).first()  # .get() sería un 500 si otra petición lo acaba de borrar
            if version is None:
                raise MovimientoNoEncontradoException()
            if version != movimiento.version:
                raise VersionCambiadaException()
            fila.version = F("version") + 1  # save() relee el número nuevo con RETURNING (Django 6.0)
        guardar_fila(fila, [*CAMPOS, "version"], {}, no_encontrado=MovimientoNoEncontradoException)
        movimiento.id, movimiento.version = fila.pk, fila.version

    def eliminar(self, movimiento: Movimiento) -> None:
        # delete() de una instancia: Django borra en cascada sus adjuntos (GenericRelation) como siempre
        publicados_por_caso_de_uso(MovimientoModel(pk=movimiento.id, hogar_id=movimiento.hogar_id)).delete()

    def actualizar_en_bloque(self, hogar_id, ids, cambios):
        filas = list(MovimientoModel.objects.filter(hogar_id=hogar_id, pk__in=list(ids)).values_list("pk", "fecha"))
        afectados = sorted(pk for pk, _ in filas)
        if afectados:
            # un UPDATE, sin señales; la versión también sube: un If-Match de antes ya no vale (módulo 39)
            filas_afectadas = MovimientoModel.objects.filter(pk__in=afectados)
            filas_afectadas.update(**_columnas(cambios), version=F("version") + 1)
        return afectados, {Mes.de(fecha) for _, fecha in filas}

    # ── En bloque (módulo 88) ──
    def crear_varios(self, movimientos):
        # bulk_create: un INSERT por cada 1.000 y sin post_save (los eventos los publica el use case). PostgreSQL
        # devuelve los ids (RETURNING). Una huella repetida (dos extractos solapados a la vez) es un IntegrityError:
        # la tarea del lote se reintenta y entonces la ve como duplicada (módulo 75).
        filas = MovimientoModel.objects.bulk_create([movimiento_a_modelo(m) for m in movimientos], batch_size=1000)
        for movimiento, fila in zip(movimientos, filas, strict=True):
            movimiento.id = fila.pk

    def eliminar_varios(self, hogar_id, ids):
        # delete() de un QuerySet: Django carga los objetos para borrar en cascada sus adjuntos y emitir post_delete.
        # Ninguna instancia está marcada: el bloque `en_un_caso_de_uso()` le dice a la alarma que esto es un use case.
        with en_un_caso_de_uso():
            MovimientoModel.objects.filter(hogar_id=hogar_id, pk__in=list(ids)).delete()

    def guardar_huellas(self, movimientos):
        filas = [MovimientoModel(pk=m.id, huella=m.huella) for m in movimientos]
        MovimientoModel.objects.bulk_update(filas, ["huella"], batch_size=1000)  # un UPDATE … CASE, sin señales
        # Y la versión, como actualizar_en_bloque: quien editaba con un If-Match de antes recibe un 412
        MovimientoModel.objects.filter(pk__in=[m.id for m in movimientos]).update(version=F("version") + 1)
