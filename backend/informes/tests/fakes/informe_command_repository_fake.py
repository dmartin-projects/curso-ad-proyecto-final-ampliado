# informes/tests/fakes/informe_command_repository_fake.py — IInformeCommandRepository en memoria (módulo 88)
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
        return anterior

    def descartar(self, archivo):
        if all(i.archivo != archivo for i in self._datos.values()):
            self.archivos.discard(archivo)
