# informes/infrastructure/database/mappers/informe_mapper.py — fila → BO (módulos 88 y 122)
from core.domain.vo.mes import Mes
from informes.domain.bo.informe import Informe
from informes.domain.enums.estado_del_informe import EstadoDelInforme
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual as InformeMensualModel


def informe_a_bo(fila: InformeMensualModel) -> Informe:
    return Informe(
        hogar_id=fila.hogar_id,
        mes=Mes.de(fila.mes),
        archivo=fila.archivo.name,
        tamano=fila.tamano,
        generado_por_id=fila.generado_por_id,
        enviado_en=fila.enviado_en,
        id=fila.pk,
        estado=EstadoDelInforme(fila.estado),
        trabajo_id=str(fila.trabajo_id) if fila.trabajo_id else None,
        encargado_en=fila.encargado_en,
        primer_encargo_en=fila.primer_encargo_en,
        intentos=fila.intentos,
        pedido_por_id=fila.pedido_por_id,
        enviar_al_terminar=fila.enviar_al_terminar,
        motivo=fila.motivo,
    )


def bo_a_fila(informe: Informe, fila: InformeMensualModel) -> None:
    """Lo que cambia del informe (el archivo, aparte: lo pone quien lo sube)."""
    fila.generado_por_id, fila.tamano, fila.enviado_en = informe.generado_por_id, informe.tamano, informe.enviado_en
    fila.estado, fila.trabajo_id, fila.encargado_en = informe.estado, informe.trabajo_id, informe.encargado_en
    fila.intentos, fila.pedido_por_id, fila.primer_encargo_en = (
        informe.intentos,
        informe.pedido_por_id,
        informe.primer_encargo_en,
    )
    fila.enviar_al_terminar, fila.motivo = informe.enviar_al_terminar, informe.motivo
