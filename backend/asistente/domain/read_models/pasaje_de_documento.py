# asistente/domain/read_models/pasaje_de_documento.py — un trozo de un documento que encaja con una pregunta (100b)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PasajeDeDocumento:
    clave: str
    documento_id: int
    nombre: str
    pagina: int
    texto: str
    puntuacion: float  # de su búsqueda: solo ordena dentro de ella

    @property
    def cita(self) -> str:
        return f"D{self.documento_id}·p{self.pagina}"
