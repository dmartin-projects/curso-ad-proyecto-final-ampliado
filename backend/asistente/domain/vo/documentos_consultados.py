# asistente/domain/vo/documentos_consultados.py — lo que deja buscar_en_documentos para la interfaz (módulo 100b)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FuenteDeDocumento:
    cita: str  # «D12·p3»
    documento_id: int
    nombre: str
    pagina: int
    fragmento: str  # el principio del trozo: lo que la interfaz enseña junto a la cita (de dónde sale el dato)


@dataclass(frozen=True, slots=True)
class DocumentosConsultados:
    """Las fuentes que el modelo PUEDE citar en esta respuesta: la interfaz enlaza cada [D12·p3] con su documento, y
    una cita que no está aquí es inventada (citas_inventadas)."""

    fuentes: tuple[FuenteDeDocumento, ...]
