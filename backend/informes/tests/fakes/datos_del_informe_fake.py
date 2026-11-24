# informes/tests/fakes/datos_del_informe_fake.py — IDatosDelInforme: un hogar con un mes vacío (módulo 88)
from decimal import Decimal

from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.domain.read_models.datos_del_informe import DatosDelInforme, ResumenDelInforme


class DatosDelInformeFake(IDatosDelInforme):
    def del_mes(self, hogar_id, mes):
        cero = Decimal("0")
        resumen = ResumenDelInforme(mes.inicio, cero, cero, cero, None, por_categoria=(), presupuestos=())
        return DatosDelInforme(hogar=f"Hogar {hogar_id}", resumen=resumen, movimientos=())
