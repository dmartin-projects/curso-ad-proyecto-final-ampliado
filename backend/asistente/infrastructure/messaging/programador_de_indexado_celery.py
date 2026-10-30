# asistente/infrastructure/messaging/programador_de_indexado_celery.py — indexar, en el worker (módulo 100b)
from celery import current_app
from django.db import transaction

from asistente.application.ports.i_programador_de_indexado import IProgramadorDeIndexado

INDEXAR = "asistente.tasks.indexar_documento"  # a la cola "ocr" (CELERY_TASK_ROUTES): CPU, como el OCR de tickets


class ProgramadorDeIndexadoCelery(IProgramadorDeIndexado):
    def programar(self, hogar_id, documento_id):
        transaction.on_commit(lambda: current_app.tasks[INDEXAR].delay(hogar_id, documento_id))
