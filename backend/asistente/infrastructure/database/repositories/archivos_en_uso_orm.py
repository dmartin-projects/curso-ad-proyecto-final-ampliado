# asistente/infrastructure/database/repositories/archivos_en_uso_orm.py — IArchivosEnUso con el ORM (módulo 107)
from asistente.application.ports.i_archivos_en_uso import IArchivosEnUso
from asistente.infrastructure.database.models.documento_del_hogar_model import DocumentoDelHogar
from asistente.infrastructure.database.models.mensaje_model import Mensaje as MensajeModel


class ArchivosEnUsoORM(IArchivosEnUso):
    def del_hogar(self, hogar_id):
        # Los mismos tres sitios que ConversacionCommandRepositoryORM.archivos, para todas las conversaciones del hogar
        rutas = set(DocumentoDelHogar.objects.filter(hogar_id=hogar_id).values_list("ruta", flat=True))
        for adjunto, datos in MensajeModel.objects.filter(conversacion__hogar_id=hogar_id).values_list(
            "adjunto", "datos"
        ):
            rutas |= {adjunto} if adjunto else set()
            rutas |= {a["ruta"] for a in (datos or {}).get("archivos", []) if a.get("ruta")}
            rutas |= set((datos or {}).get("exportados", []))
        return rutas
