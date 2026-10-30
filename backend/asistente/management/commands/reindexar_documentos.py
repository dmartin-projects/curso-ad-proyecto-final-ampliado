# asistente/management/commands/reindexar_documentos.py — los documentos de los hogares, al día (módulo 100b)
"""manage.py reindexar_documentos [--reconstruir] [--hogar N] [--en-la-cola] — tras cambiar el troceado, el extractor
o el modelo de embeddings. Incremental: un trozo con el mismo texto y el mismo modelo no se vuelve a embeber
(--reconstruir, sí). Aquí mismo, uno detrás de otro, con su salida; con --en-la-cola (ejercicio 3), a los workers de
la cola "ocr": miles de documentos, sin una sesión abierta horas y repartidos entre varios procesos."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import (
    IndexarDocumentoInputDTO,
)
from asistente.infrastructure import container


class Command(BaseCommand):
    help = "Vuelve a indexar los documentos de los hogares (solo lo que ha cambiado)."

    def add_arguments(self, parser):
        parser.add_argument("--reconstruir", action="store_true", help="Volver a embeber todos los trozos")
        parser.add_argument("--hogar", type=int, help="Solo los de este hogar")
        parser.add_argument("--en-la-cola", action="store_true", help="Encolarlos (Celery) en vez de indexarlos aquí")

    def handle(self, *args, **o):
        documentos = [(h, d) for h, d in container.documentos_a_reindexar() if not o["hogar"] or h == o["hogar"]]
        if o["en_la_cola"]:  # ejercicio 3
            if o["reconstruir"]:
                raise CommandError("--reconstruir no va con --en-la-cola: la tarea es incremental.")
            programador = container.programador_de_indexado()
            with transaction.atomic():  # el .delay() va en on_commit: al salir, todos a la vez
                for hogar_id, documento_id in documentos:
                    programador.programar(hogar_id, documento_id)
            self.stdout.write(f"{len(documentos)} documentos en la cola.")
            return
        indexar = container.indexar_documento()
        totales = {"documentos": 0, "trozos": 0, "cambiados": 0, "embebidos": 0, "borrados": 0, "ilegibles": 0}
        for hogar_id, documento_id in documentos:
            r = indexar.ejecutar(IndexarDocumentoInputDTO(hogar_id, documento_id, reconstruir=o["reconstruir"]))
            totales["documentos"] += 1
            totales["trozos"] += r.trozos
            totales["cambiados"] += r.cambiados
            totales["embebidos"] += r.embebidos
            totales["borrados"] += r.borrados
            totales["ilegibles"] += r.estado == "ilegible"
        t = totales
        self.stdout.write(
            f"{t['documentos']} documentos ({t['ilegibles']} ilegibles): {t['trozos']} trozos, "
            f"{t['cambiados']} nuevos o cambiados ({t['embebidos']} embebidos), {t['borrados']} borrados."
        )
