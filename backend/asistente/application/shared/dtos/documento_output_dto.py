# asistente/application/shared/dtos/documento_output_dto.py (módulo 100b)
from dataclasses import dataclass
from datetime import datetime

from asistente.domain.bo.documento_del_hogar import DocumentoDelHogar
from asistente.domain.read_models.documento_listado import DocumentoListado


@dataclass(frozen=True, slots=True)
class DocumentoOutputDTO:
    id: int
    nombre: str
    tipo: str
    formato: str
    visibilidad: str
    estado: str
    motivo: str
    paginas: int
    tamano: int
    subido_por_id: int | None
    subido_por: str
    creado: datetime

    @classmethod
    def desde_read_model(cls, d: DocumentoListado) -> "DocumentoOutputDTO":
        return cls(
            d.id,
            d.nombre,
            d.tipo,
            d.formato,
            d.visibilidad,
            d.estado,
            d.motivo,
            d.paginas,
            d.tamano,
            d.subido_por_id,
            d.subido_por,
            d.creado,
        )

    @classmethod
    def desde_bo(cls, d: DocumentoDelHogar, subido_por: str = "") -> "DocumentoOutputDTO":
        return cls(
            d.id,
            d.nombre,
            d.tipo.value,
            d.formato.value,
            d.visibilidad.value,
            d.estado.value,
            d.motivo,
            d.paginas,
            d.tamano,
            d.subido_por_id,
            subido_por,
            d.creado,
        )
