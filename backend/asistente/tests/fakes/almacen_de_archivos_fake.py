# asistente/tests/fakes/almacen_de_archivos_fake.py — IAlmacenDeArchivos en memoria (módulo 97)
from datetime import UTC, datetime

from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos

ANTIGUO = datetime(2026, 1, 1, tzinfo=UTC)


class AlmacenDeArchivosFake(IAlmacenDeArchivos):
    def __init__(self):
        self.archivos: dict[str, bytes] = {}
        self.modificados: dict[str, datetime] = {}  # módulo 107: sin fecha, uno antiguo (el barrido lo puede borrar)

    def guardar(self, carpeta, contenido):
        ruta = f"{carpeta}/archivo-{len(self.archivos) + 1}"
        self.archivos[ruta] = contenido
        return ruta

    def url(self, ruta):
        return f"https://almacen.example/{ruta}?firma=fake"

    def leer(self, ruta):
        return self.archivos[ruta]

    def borrar(self, ruta):
        self.archivos.pop(ruta, None)

    def listar(self, carpeta):
        return [(r, self.modificados.get(r, ANTIGUO)) for r in self.archivos if r.startswith(f"{carpeta}/")]
