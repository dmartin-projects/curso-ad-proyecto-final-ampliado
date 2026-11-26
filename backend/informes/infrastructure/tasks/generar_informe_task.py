# informes/infrastructure/tasks/generar_informe_task.py — adapter de entrada de Celery (módulos 26, 78, 88, 118, 122
# y 123)
from datetime import date

from celery import shared_task
from django.conf import settings

from core.domain.vo.mes import Mes
from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.application.generar_informe_use_case.dtos.generar_informe_input_dto import GenerarInformeInputDTO
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure import container
from informes.infrastructure.messaging.publicador_eventos_django import GENERAR


# Reintenta lo transitorio: el almacenamiento (OSError) y, con INFORMES_MAQUETADOR=grpc, un maquetador que ahora no
# puede (módulo 118): sin persona esperando, un minuto después vale igual
@shared_task(
    name=GENERAR,
    acks_late=True,
    autoretry_for=(OSError, MaquetadorNoDisponibleException),
    retry_backoff=60,
    max_retries=3,
)
def generar_informe(hogar_id: int, mes: str, usuario_id: int | None = None, enviar: bool = True) -> int:
    # Módulo 123, la regla de las colas: quién lo pidió viaja como DATOS del encargo (`usuario_id`), nunca como su
    # token. Un bearer token de persona en un mensaje caducaría antes de procesarse (10 minutos; una cola con retraso
    # o un reintento a la hora) y quedaría guardado en el broker, legible para quien lo lea. Aquí la confianza la da
    # el broker (quién puede encolar), y por eso la sección de estadísticas se pide en nombre de gastos-backend (y
    # el encargo al maquetador, del 122, tampoco lleva token de nadie)
    mes_ = Mes.de(date.fromisoformat(mes))
    if settings.INFORMES_MAQUETADOR == "cola":
        # Módulo 122: el PDF lo hace el maquetador cuando le llegue el encargo; esta tarea solo lo encarga (y termina)
        encargo = container.encargar_informe().ejecutar(EncargarInformeInputDTO(hogar_id, mes_, usuario_id, enviar))
        return encargo.informe_id
    entrada = GenerarInformeInputDTO(hogar_id, mes_, usuario_id=usuario_id, enviar=enviar)
    informe = container.generar_informe().ejecutar(entrada)
    return informe.id
