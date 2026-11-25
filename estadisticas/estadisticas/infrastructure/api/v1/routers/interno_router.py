# estadisticas/infrastructure/api/v1/routers/interno_router.py — GET /interno/hogares/{hogar_id}/resumen-informe
# (módulo 119)
#
# Para OTRO servicio (Django, al generar el informe del día 1), no para una persona: no hay usuario del que comprobar
# que es miembro del hogar. Es un *trusted subsystem*: estadísticas se fía de que gastos-backend solo pide los hogares
# que debe (por eso el scope es solo para él, y cada llamada queda en el log con quién la hizo). El riesgo, dicho: un
# fallo en Django daría acceso a cualquier hogar (confused deputy); con una persona delante, el 124 usa token exchange.
import logging
from typing import Annotated

from fastapi import APIRouter, Depends

from estadisticas.application.obtener_resumen_informe_use_case.dtos.obtener_resumen_informe_input_dto import (
    ObtenerResumenInformeInputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.i_obtener_resumen_informe_use_case import (
    IObtenerResumenInformeUseCase,
)
from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.dependencies.servicio_actual import servicio_con
from estadisticas.infrastructure.api.v1.schemas.resumen_informe_schema import ResumenInforme
from estadisticas.infrastructure.security.token_de_servicio import Servicio

router = APIRouter(prefix="/interno", tags=["interno"])
logger = logging.getLogger("estadisticas.auditoria")


@router.get("/hogares/{hogar_id}/resumen-informe", response_model=ResumenInforme)
def resumen_informe(
    hogar_id: int,
    mes: str,
    servicio: Annotated[Servicio, Depends(servicio_con("estadisticas:informes"))],
    caso: Annotated[IObtenerResumenInformeUseCase, Depends(container.obtener_resumen_informe)],
) -> ResumenInforme:
    """Lo que el informe mensual de un hogar lleva de estadísticas: la tendencia de 6 meses y el día de más gasto."""
    # La auditoría: quién (el client_id del token, nunca el token), qué hogar y qué mes, y el jti para cruzarlo con
    # los logs del authorization server
    logger.info(
        "resumen-informe hogar=%s mes=%s por %s (jti %s)",
        hogar_id,
        mes,
        servicio.client_id,
        servicio.jti,
        extra={"client_id": servicio.client_id, "hogar_id": hogar_id},
    )
    dto = caso.ejecutar(ObtenerResumenInformeInputDTO(hogar_id=hogar_id, mes=mes))
    return ResumenInforme.model_validate(dto, from_attributes=True)
