# informes/application/listar_hogares_sin_informe_use_case/listar_hogares_sin_informe_use_case.py (módulo 88)
from zoneinfo import ZoneInfo

from informes.application.listar_hogares_sin_informe_use_case.dtos.listar_hogares_sin_informe_input_dto import (
    ListarHogaresSinInformeInputDTO,
)
from informes.application.listar_hogares_sin_informe_use_case.i_listar_hogares_sin_informe_use_case import (
    IListarHogaresSinInformeUseCase,
)
from informes.domain.repositories.i_informe_query_service import IInformeQueryService
from informes.domain.services.meses import mes_a_informar


class ListarHogaresSinInformeUseCase(IListarHogaresSinInformeUseCase):
    """Lo pide la tarea de Beat, cada hora y sin persona: no exige rol. En cada zona horaria donde ya son las 7:00 del
    día 1, los hogares de esa zona que aún no tienen el informe del mes anterior (con ese mes)."""

    def __init__(self, *, informes: IInformeQueryService):
        self.informes = informes

    def ejecutar(self, entrada: ListarHogaresSinInformeInputDTO):
        pendientes = []
        for zona in self.informes.zonas_horarias():
            if (mes := mes_a_informar(entrada.ahora.astimezone(ZoneInfo(zona)))) is not None:
                pendientes += [(hogar_id, mes) for hogar_id in self.informes.hogares_sin_informe(mes, zona)]
        return pendientes
