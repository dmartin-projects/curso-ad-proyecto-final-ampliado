# estadisticas/infrastructure/database/models/version_borrada_model.py — la tabla `versiones_borradas` (módulo 89)
from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from estadisticas.infrastructure.database.models.base import Base


class VersionBorradaModel(Base):
    """Hasta qué versión se borró cada objeto. Un tombstone borra la fila y, sin esto, con ella se iría la versión:
    un mensaje anterior que llegara después (dos relays, una reconstrucción a medias) entraría por el INSERT y
    resucitaría el objeto. Una fila por objeto borrado: pocas, y nunca se consultan más que por su clave."""

    __tablename__ = "versiones_borradas"

    entidad: Mapped[str] = mapped_column(String(20), primary_key=True)  # "movimiento" o "membresia"
    clave: Mapped[str] = mapped_column(String(40), primary_key=True)  # el id, o "hogar:usuario"
    version: Mapped[int] = mapped_column(BigInteger)
