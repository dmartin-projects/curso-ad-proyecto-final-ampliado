# asistente/management/commands/reindexar_documentos.py — los documentos de los hogares, al día (módulo 100b)
"""manage.py reindexar_documentos [--reconstruir] [--hogar N] — tras cambiar el troceado, el extractor o el modelo de
embeddings. Incremental: un trozo con el mismo texto y el mismo modelo no se vuelve a embeber (--reconstruir, sí).
Aquí mismo, uno detrás de otro (no en la cola): es una tarea de mantenimiento, con su salida."""

from django.core.management.base import BaseCommand

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import (
    IndexarDocumentoInputDTO,
)
from asistente.infrastructure import container


class Command(BaseCommand):
    help = "Vuelve a indexar los documentos de los hogares (solo lo que ha cambiado)."

    def add_arguments(self, parser):
        parser.add_argument("--reconstruir", action="store_true", help="Volver a embeber todos los trozos")
        parser.add_argument("--hogar", type=int, help="Solo los de este hogar")

    def handle(self, *args, **o):
        indexar = container.indexar_documento()
        totales = {"documentos": 0, "trozos": 0, "cambiados": 0, "embebidos": 0, "borrados": 0, "ilegibles": 0}
        for hogar_id, documento_id in container.documentos_a_reindexar():
            if o["hogar"] and hogar_id != o["hogar"]:
                continue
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
