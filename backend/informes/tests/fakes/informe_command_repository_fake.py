# informes/tests/fakes/informe_command_repository_fake.py — IInformeCommandRepository en memoria (módulos 88 y 122)
from core.tests.fakes.almacen_en_memoria import AlmacenEnMemoria, copia
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository


class InformeCommandRepositoryFake(AlmacenEnMemoria, IInformeCommandRepository):
    def del_mes(self, hogar_id, mes):
        return next((copia(i) for i in self._datos.values() if (i.hogar_id, i.mes) == (hogar_id, mes)), None)

    def __init__(self):
        super().__init__()
        self.archivos: set[str] = set()  # el "storage": no es transaccional, la unidad de trabajo no lo deshace

    def subir(self, hogar_id, mes, pdf):
        archivo = f"informes/{hogar_id}/{mes}-{len(self.archivos) + 1}.pdf"
        self.archivos.add(archivo)
        return archivo

    def guardar(self, informe, archivo):
        anterior = self._datos[informe.id].archivo if informe.id in self._datos else None
        self._asignar_id(informe)
        informe.archivo = archivo
        self._datos[informe.id] = copia(informe)
        return anterior if anterior != archivo else None

    # ── El encargo (módulo 122) ──
    def guardar_encargo(self, informe):
        archivo = self._datos[informe.id].archivo if informe.id in self._datos else ""
        self._asignar_id(informe)
        guardado = copia(informe)
        guardado.archivo = archivo  # el archivo no cambia
        self._datos[informe.id] = guardado

    def del_trabajo(self, trabajo_id):
        return next((copia(i) for i in self._datos.values() if i.trabajo_id == trabajo_id), None)

    def confirmar_encargos(self, trabajo_ids):
        confirmados = [i for i in self._datos.values() if i.trabajo_id in trabajo_ids and i.confirmar_encargo()]
        return len(confirmados)

    def en_curso_desde_antes_de(self, momento, limite=100):
        vencidos = [i for i in self._datos.values() if i.en_curso and i.encargado_en < momento]
        return [copia(i) for i in sorted(vencidos, key=lambda i: i.encargado_en)[:limite]]

    def descartar(self, archivo):
        if all(i.archivo != archivo for i in self._datos.values()):
            self.archivos.discard(archivo)
