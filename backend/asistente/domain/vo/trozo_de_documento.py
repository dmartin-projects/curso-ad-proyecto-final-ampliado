# asistente/domain/vo/trozo_de_documento.py — un trozo de un documento del hogar: lo que se indexa (módulo 100b)
import hashlib
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TrozoDeDocumento:
    documento_id: int
    nombre: str  # el del documento: «Contrato de la luz 2026.pdf»
    pagina: int
    parte: int  # una página larga son varios trozos
    texto: str

    @property
    def clave(self) -> str:
        """Única y estable (documento, página, parte): si el texto de esa parte cambia, se actualiza en su sitio."""
        return f"{self.documento_id}#{self.pagina}#{self.parte}"

    @property
    def cita(self) -> str:
        """Lo que el modelo escribe para citarlo y la interfaz convierte en un enlace: «D12·p3»."""
        return f"D{self.documento_id}·p{self.pagina}"

    @property
    def para_indexar(self) -> str:
        return f"{self.nombre}. {self.texto}"

    @property
    def huella(self) -> str:
        """Si no cambia, no se vuelve a embeber (el índice es incremental)."""
        return hashlib.sha256(self.para_indexar.encode()).hexdigest()[:16]
