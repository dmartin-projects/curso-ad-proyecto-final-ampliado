# estadisticas/infrastructure/database/models/sesion_cerrada_model.py — la tabla `sesiones_cerradas` (módulo 92)
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from estadisticas.infrastructure.database.models.base import Base


class SesionCerradaModel(Base):
    """Las sesiones de Gastos cerradas cuyos access tokens aún no han caducado: unas pocas filas, unos minutos."""

    __tablename__ = "sesiones_cerradas"

    sid: Mapped[str] = mapped_column(String(36), primary_key=True)
    hasta: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
