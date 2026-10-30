# asistente/domain/read_models/documento_listado.py — un documento del hogar, para la lista (módulo 100b)
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class DocumentoListado:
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
    subido_por: str  # su nombre: "lo subió Ana"
    creado: datetime
