# informes/infrastructure/database/repositories/informe_command_repository_orm.py — IInformeCommandRepository con el ORM (módulo 88)
from django.core.files.base import ContentFile

from core.domain.vo.mes import Mes
from hogares.models import Hogar as HogarModel
from informes.domain.bo.informe import Informe
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository
from informes.infrastructure.database.mappers.informe_mapper import informe_a_bo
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
        fila = InformeMensualModel.objects.filter(pk=informe.id).first() or InformeMensualModel(
            hogar_id=informe.hogar_id, mes=informe.mes.inicio
        )
        anterior = fila.archivo.name or None
        fila.generado_por_id, fila.tamano, fila.enviado_en = informe.generado_por_id, informe.tamano, informe.enviado_en
        fila.archivo.name = archivo
        fila.save()
        informe.id, informe.archivo = fila.pk, fila.archivo.name
        return anterior

    def descartar(self, archivo: str) -> None:
        # (y no "si hubo una excepción": un on_commit que falle llega aquí con el informe ya guardado)
        if not InformeMensualModel.objects.filter(archivo=archivo).exists():
            InformeMensualModel._meta.get_field("archivo").storage.delete(archivo)
