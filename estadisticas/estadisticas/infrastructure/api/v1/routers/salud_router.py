# estadisticas/infrastructure/api/v1/routers/salud_router.py — GET /salud, para el healthcheck del Dockerfile
# (módulos 85 y 89). Fuera del esquema OpenAPI.
from contextlib import AbstractAsyncContextManager
from typing import Annotated

from fastapi import APIRouter, Depends

from estadisticas.domain.repositories.i_progreso_query_service import IProgresoQueryService
from estadisticas.infrastructure import container

router = APIRouter()


@router.get("/salud", include_in_schema=False)
async def salud(
    progreso: Annotated[AbstractAsyncContextManager[IProgresoQueryService], Depends(container.progreso_query_service)],
) -> dict:
    async with progreso as p:
        return {"bd": "ok", "ultimo_evento": await p.ultimo_evento()}  # si PostgreSQL no responde, un 500
