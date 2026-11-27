# asistente/management/commands/indexar_ayuda.py — el índice de la ayuda, al día (módulo 100)
"""manage.py indexar_ayuda [--reconstruir] [--exigir-vectores] — después de cambiar un .md de asistente/ayuda/ (en el
despliegue, tras migrate). Incremental: solo recalcula lo que ha cambiado; --reconstruir, todo (al cambiar de modelo de
embeddings); --exigir-vectores, un error si se ha indexado sin modelo (ejercicio 1)."""

from django.core.management.base import BaseCommand, CommandError

from asistente.application.indexar_ayuda_use_case.dtos.indexar_ayuda_input_dto import IndexarAyudaInputDTO
from asistente.infrastructure import container


class Command(BaseCommand):
    help = "Pone al día el índice de la ayuda del asistente (pgvector y búsqueda de texto)."

    def add_arguments(self, parser):
        parser.add_argument("--reconstruir", action="store_true", help="Borrar el índice y calcularlo de cero")
        parser.add_argument(
            "--exigir-vectores", action="store_true", help="Error si no hay modelo de embeddings (ejercicio 1)"
        )

    def handle(self, *args, **o):
        r = container.indexar_ayuda().ejecutar(IndexarAyudaInputDTO(reconstruir=o["reconstruir"]))
        modelo = f"con {r.modelo}" if r.modelo else "SIN vectores (sin modelo de embeddings): solo búsqueda por texto"
        self.stdout.write(
            f"{r.trozos} trozos: {r.nuevos_o_cambiados} nuevos o cambiados, {r.borrados} borrados; {modelo}."
        )
        for clave in r.rechazados:  # ejercicio 2 del 102
            self.stderr.write(f"Fuera del índice (parece una prompt injection): {clave}")
        if o["exigir_vectores"] and not r.modelo:  # indexado igual (la búsqueda por texto funciona), pero se avisa
            raise CommandError("Indexado sin vectores: el modelo de embeddings no está (¿ASISTENTE_EMBEDDINGS_CACHE?).")
