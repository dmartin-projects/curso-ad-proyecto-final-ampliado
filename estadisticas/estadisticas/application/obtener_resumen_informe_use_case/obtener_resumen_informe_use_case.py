# estadisticas/application/obtener_resumen_informe_use_case/obtener_resumen_informe_use_case.py — lo que el informe
# mensual de Django lleva de estadísticas (módulo 119)
#
# Un use case de CONSULTA para otro SERVICIO, no para una persona: lo llama Django (gastos-backend) al generar el
# informe del día 1, sin nadie delante. Lo mismo que ya calcula el servicio (la tendencia y el gasto por día de la
# semana) en un solo resumen del mes: una llamada por informe, no dos.
from estadisticas.application.decorators.with_transaction import with_transaction
from estadisticas.application.obtener_resumen_informe_use_case.dtos.dia_de_mas_gasto_output_dto import (
    DiaDeMasGastoOutputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.dtos.mes_del_resumen_output_dto import (
    MesDelResumenOutputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.dtos.obtener_resumen_informe_input_dto import (
    ObtenerResumenInformeInputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.dtos.resumen_informe_output_dto import (
    ResumenInformeOutputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.i_obtener_resumen_informe_use_case import (
    IObtenerResumenInformeUseCase,
)
from estadisticas.application.ports.i_reloj import IReloj
from estadisticas.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from estadisticas.domain.repositories.i_movimiento_query_service import IMovimientoQueryService
from estadisticas.domain.repositories.i_progreso_query_service import IProgresoQueryService
from estadisticas.domain.repositories.queries.periodo_del_hogar_query import PeriodoDelHogarQuery
from estadisticas.domain.services.medias_por_dia import gasto_medio_por_dia
from estadisticas.domain.vo.mes import Mes
from estadisticas.domain.vo.periodo import Periodo

MESES_DE_TENDENCIA = 6


class ObtenerResumenInformeUseCase(IObtenerResumenInformeUseCase):
    def __init__(
        self,
        *,
        uow: IUnidadDeTrabajo,
        movimientos: IMovimientoQueryService,
        progreso: IProgresoQueryService,
        reloj: IReloj,
    ):
        self.uow = uow
        self.movimientos, self.progreso, self.reloj = movimientos, progreso, reloj

    @with_transaction
    async def ejecutar(self, entrada: ObtenerResumenInformeInputDTO) -> ResumenInformeOutputDTO:
        mes = Mes.desde_texto(entrada.mes)  # MesMalFormadoException: 422
        tendencia = await self.movimientos.tendencia(
            PeriodoDelHogarQuery(entrada.hogar_id, Periodo.de_meses(mes, MESES_DE_TENDENCIA))
        )
        del_mes = Periodo.de_meses_hasta_hoy(mes, 1, self.reloj.hoy())  # el mes en curso, solo hasta hoy
        medias = gasto_medio_por_dia(
            await self.movimientos.gasto_por_dia_de_la_semana(PeriodoDelHogarQuery(entrada.hogar_id, del_mes)), del_mes
        )
        dia, _, media = max(medias, key=lambda m: m[2])  # con empate, el primero de la semana
        return ResumenInformeOutputDTO(
            hogar_id=entrada.hogar_id,
            mes=str(mes),
            ultimo_evento=await self.progreso.ultimo_evento(),
            tendencia=[
                MesDelResumenOutputDTO(mes=m.mes, gastos=m.gastos, ingresos=m.ingresos, ahorro=m.ahorro)
                for m in tendencia
            ],
            dia_de_mas_gasto=DiaDeMasGastoOutputDTO(dia=dia, gasto_medio=media) if media > 0 else None,
        )
