# asistente/infrastructure/tasks/indexar_documento_task.py — adapter de entrada de Celery (módulo 100b)
from celery import shared_task
from django.core.cache import cache

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import (
    IndexarDocumentoInputDTO,
)
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.infrastructure import container
from asistente.infrastructure.documentos.extractor_de_texto import SEGUNDOS
from asistente.infrastructure.messaging.programador_de_indexado_celery import INDEXAR

ENTREGAS = 3
MOTIVO_SIN_MEMORIA = "No se ha podido leer: al abrirlo se agota la memoria. Prueba con un PDF más pequeño o con texto."


# acks_late: si el worker muere a mitad (un OCR largo, un OOM), la tarea vuelve a la cola; indexar dos veces es
# inofensivo (incremental: lo que ya está igual no se toca). Un PDF ilegible no es un fallo: queda ILEGIBLE.
# Sus límites, no los de todas las tareas (300 s): el extractor tiene SEGUNDOS para leer el documento, y si se le
# acaban lo marca ILEGIBLE; el soft limit, un poco después, por si una sola página se cuelga (también acaba en ILEGIBLE).
@shared_task(
    name=INDEXAR,
    ignore_result=True,
    acks_late=True,
    soft_time_limit=SEGUNDOS + 60,
    time_limit=SEGUNDOS + 120,
)
def indexar_documento(hogar_id: int, documento_id: int) -> None:
    # Un "poison message": si el worker muere SIEMPRE con este documento (memoria), acks_late y
    # CELERY_TASK_REJECT_ON_WORKER_LOST lo devuelven a la cola una y otra vez, y la cola "ocr" (la de los tickets) no
    # avanza. Cada entrega se cuenta; a la cuarta, se renuncia: ILEGIBLE, sin abrirlo
    clave = f"asistente:indexar:{documento_id}:entregas"
    cache.add(clave, 0, timeout=24 * 3600)
    renunciar = MOTIVO_SIN_MEMORIA if cache.incr(clave) > ENTREGAS else ""
    try:
        container.indexar_documento().ejecutar(IndexarDocumentoInputDTO(hogar_id, documento_id, renunciar=renunciar))
    except DocumentoNoEncontradoException:  # borrado antes de que le llegara el turno
        pass
    cache.delete(clave)  # ha terminado (indexado o ILEGIBLE): la próxima vez se cuenta de cero
