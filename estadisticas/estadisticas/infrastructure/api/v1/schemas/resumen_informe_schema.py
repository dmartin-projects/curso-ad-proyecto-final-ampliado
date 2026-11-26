# estadisticas/infrastructure/api/v1/schemas/resumen_informe_schema.py (módulo 119)
#
# El contrato con Django (el informe mensual): lo comprueba Pact (backend/informes/tests/contratos/
# test_pact_estadisticas.py y tests/infrastructure/api/v1/test_pact_proveedor.py). Un campo nuevo no rompe a
# Django; quitar o cambiar uno, sí.
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from estadisticas.infrastructure.api.v1.schemas.mes_schema import Mes


class DiaDeMasGasto(BaseModel):
    dia: int  # 1 = lunes … 7 = domingo (ISO)
    gasto_medio: Decimal


class ResumenInforme(BaseModel):
    hogar_id: int
    mes: str  # "2026-10"
    ultimo_evento: datetime | None
    tendencia: list[Mes]  # los 6 meses que terminan en `mes`
    dia_de_mas_gasto: DiaDeMasGasto | None
