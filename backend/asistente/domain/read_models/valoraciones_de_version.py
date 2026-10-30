# asistente/domain/read_models/valoraciones_de_version.py — 👍 y 👎 de una versión del prompt (módulo 103)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ValoracionesDeVersion:
    prompt: str
    bien: int
    mal: int

    @property
    def proporcion_mal(self) -> float:
        total = self.bien + self.mal
        return self.mal / total if total else 0.0
