# informes/infrastructure/database/repositories/informe_command_repository_orm.py — IInformeCommandRepository con el ORM (módulos 88 y 122)
from datetime import datetime

from django.core.files.base import ContentFile

from core.domain.vo.mes import Mes
from hogares.models import Hogar as HogarModel
from informes.domain.bo.informe import Informe
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository
from informes.infrastructure.database.mappers.informe_mapper import bo_a_fila, informe_a_bo
from informes.infrastructure.database.models.informe_mensual_model import EN_CURSO
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual as InformeMensualModel


class InformeCommandRepositoryORM(IInformeCommandRepository):
    def del_mes(self, hogar_id: int, mes: Mes) -> Informe | None:
        # Un SELECT … FOR UPDATE que no encuentra filas no bloquea nada: la primera vez, dos generaciones a la vez
        # (Beat y un usuario) acabarían las dos en un INSERT y la segunda en un IntegrityError. Se bloquea el hogar
        HogarModel.objects.select_for_update().filter(pk=hogar_id).exists()
        fila = InformeMensualModel.objects.filter(hogar_id=hogar_id, mes=mes.inicio).first()
        if fila is None:
            return None
        return informe_a_bo(fila)

    def subir(self, hogar_id: int, mes: Mes, pdf: bytes) -> str:
        campo = InformeMensualModel._meta.get_field("archivo")
        destino = campo.generate_filename(InformeMensualModel(hogar_id=hogar_id, mes=mes.inicio), "informe.pdf")
        return campo.storage.save(destino, ContentFile(pdf))  # ruta_informe: un nombre nuevo cada vez

    def guardar(self, informe: Informe, archivo: str) -> str | None:
        fila = self._fila(informe)
        anterior = fila.archivo.name or None
        bo_a_fila(informe, fila)
        fila.archivo.name = archivo
        fila.save()
        informe.id, informe.archivo = fila.pk, fila.archivo.name
        return anterior if anterior != archivo else None

    def guardar_encargo(self, informe: Informe) -> None:
        fila = self._fila(informe)
        bo_a_fila(informe, fila)
        fila.save()
        informe.id = fila.pk

    def del_trabajo(self, trabajo_id: str) -> Informe | None:
        hogar_id = InformeMensualModel.objects.filter(trabajo_id=trabajo_id).values_list("hogar_id", flat=True).first()
        if hogar_id is None:
            return None
        HogarModel.objects.select_for_update().filter(pk=hogar_id).exists()  # como del_mes: el hogar, bloqueado
        fila = InformeMensualModel.objects.filter(trabajo_id=trabajo_id).first()
        return None if fila is None else informe_a_bo(fila)

    def confirmar_encargos(self, trabajo_ids: list[str]) -> int:
        # Un UPDATE condicional: solo los que siguen PENDIENTES (uno que ya está LISTO no vuelve atrás)
        return InformeMensualModel.objects.filter(trabajo_id__in=trabajo_ids, estado="pendiente").update(
            estado="encargado"
        )

    def en_curso_desde_antes_de(self, momento: datetime, limite: int = 100) -> list[Informe]:
        filas = InformeMensualModel.objects.filter(estado__in=EN_CURSO, encargado_en__lt=momento)
        return [informe_a_bo(f) for f in filas.order_by("encargado_en")[:limite]]

    def _fila(self, informe: Informe) -> InformeMensualModel:
        return InformeMensualModel.objects.filter(pk=informe.id).first() or InformeMensualModel(
            hogar_id=informe.hogar_id, mes=informe.mes.inicio
        )

    def descartar(self, archivo: str) -> None:
        # (y no "si hubo una excepción": un on_commit que falle llega aquí con el informe ya guardado)
        if not InformeMensualModel.objects.filter(archivo=archivo).exists():
            InformeMensualModel._meta.get_field("archivo").storage.delete(archivo)
