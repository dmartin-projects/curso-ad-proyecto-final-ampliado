# asistente/domain/bo/documento_del_hogar.py — un contrato, una factura o una garantía del hogar (módulo 100b)
from dataclasses import dataclass, field
from datetime import datetime

from asistente.domain.enums.estado_de_documento import EstadoDeDocumento
from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from core.domain.exceptions.validacion_exception import ValidacionException

MAX_NOMBRE = 200
MAX_BYTES = 20 * 1024 * 1024  # 20 MB: un contrato escaneado de 40 páginas cabe; un vídeo, no


@dataclass(eq=False)
class DocumentoDelHogar:
    """El ARCHIVO es la fuente de verdad; su texto troceado en el índice es una copia (se reconstruye). Quién lo ve lo
    decide `visibilidad`, y el índice copia ese permiso en cada trozo para filtrar al buscar (puede_verlo)."""

    hogar_id: int
    subido_por_id: int | None  # None si la persona ya no existe (el documento sigue siendo del hogar)
    nombre: str
    tipo: TipoDeDocumento
    formato: FormatoDeDocumento
    visibilidad: VisibilidadDeDocumento
    ruta: str  # en el almacén (S3 en producción): nunca el nombre que mandó el cliente
    huella: str  # sha256 del archivo: el mismo archivo dos veces es el mismo documento
    tamano: int
    creado: datetime
    estado: EstadoDeDocumento = EstadoDeDocumento.PENDIENTE
    motivo: str = ""  # por qué está ILEGIBLE
    paginas: int = 0
    id: int | None = field(default=None)

    def __post_init__(self):
        self.nombre = " ".join(self.nombre.split())[:MAX_NOMBRE]
        if not self.nombre:
            raise ValidacionException("El documento necesita un nombre.", campo="nombre")
        if not 0 < self.tamano <= MAX_BYTES:
            raise ValidacionException(f"Un documento ocupa como mucho {MAX_BYTES // 2**20} MB.", campo="archivo")

    def puede_verlo(self, usuario_id: int) -> bool:
        return self.visibilidad == VisibilidadDeDocumento.HOGAR or self.subido_por_id == usuario_id

    def puede_cambiarlo(self, usuario_id: int, es_admin: bool) -> bool:
        """Cambiar quién lo ve, renombrarlo o borrarlo: quien lo subió, o un administrador del hogar (no el privado de
        otro: ni el administrador ve lo privado de los demás)."""
        if self.visibilidad == VisibilidadDeDocumento.PRIVADO:
            return self.subido_por_id == usuario_id
        return self.subido_por_id == usuario_id or es_admin

    def indexado(self, paginas: int) -> None:
        self.estado, self.motivo, self.paginas = EstadoDeDocumento.INDEXADO, "", paginas

    def ilegible(self, motivo: str) -> None:
        self.estado, self.motivo, self.paginas = EstadoDeDocumento.ILEGIBLE, motivo[:300], 0
