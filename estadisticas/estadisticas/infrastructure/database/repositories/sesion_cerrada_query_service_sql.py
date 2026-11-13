# estadisticas/infrastructure/database/repositories/sesion_cerrada_query_service_sql.py —
# ISesionCerradaQueryService con SQLAlchemy (módulo 92)
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from estadisticas.domain.repositories.i_sesion_cerrada_query_service import ISesionCerradaQueryService
from estadisticas.infrastructure.database.models.sesion_cerrada_model import SesionCerradaModel


class SesionCerradaQueryServiceSQL(ISesionCerradaQueryService):
    def __init__(self, sesion: Session):
        self.sesion = sesion

    def cerrada(self, sid: str) -> bool:
        consulta = exists().where(SesionCerradaModel.sid == sid, SesionCerradaModel.hasta > func.now())
        return bool(self.sesion.scalar(select(consulta)))
