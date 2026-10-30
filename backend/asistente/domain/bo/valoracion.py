# asistente/domain/bo/valoracion.py — lo que dice una persona de una respuesta del asistente (módulo 103)
from dataclasses import dataclass
from datetime import datetime

from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from core.domain.exceptions.validacion_exception import ValidacionException

MAX_COMENTARIO = 500


@dataclass(eq=False)
class Valoracion:
    """La señal de PRODUCCIÓN: las evals del CI y las semanales miden las preguntas que alguien escribió; esta mide las
    que hace la gente. Una por persona y respuesta: valorar otra vez la cambia.

    Un 👎 entra en la cola de revisión (PENDIENTE) y sale convertido en un caso del golden set (CASO) o DESCARTADO. Si
    la persona cambia de opinión o reescribe el comentario, vuelve a PENDIENTE: lo que se revisó ya no es lo que dice.
    `prompt` es la versión del system prompt que contestó (módulo 96), para comparar versiones con datos de verdad."""

    usuario_id: int
    hogar_id: int
    mensaje_id: int
    valor: ValorDeValoracion
    prompt: str
    creada: datetime
    comentario: str = ""
    estado: EstadoDeValoracion = EstadoDeValoracion.PENDIENTE
    id: int | None = None

    def __post_init__(self):
        self.comentario = _comentario(self.comentario)

    def cambiar(self, valor: ValorDeValoracion, comentario: str) -> None:
        comentario = _comentario(comentario)
        if (valor, comentario) != (self.valor, self.comentario):
            self.valor, self.comentario, self.estado = valor, comentario, EstadoDeValoracion.PENDIENTE

    def revisar(self, estado: EstadoDeValoracion) -> None:
        if self.valor != ValorDeValoracion.MAL:
            raise ValidacionException("Solo se revisan las respuestas marcadas como mal.", campo="estado")
        if estado == EstadoDeValoracion.PENDIENTE:
            raise ValidacionException("Una revisión la convierte en caso o la descarta.", campo="estado")
        self.estado = estado


def _comentario(texto: str) -> str:
    texto = " ".join(texto.split())
    if len(texto) > MAX_COMENTARIO:
        raise ValidacionException(f"El comentario tiene como mucho {MAX_COMENTARIO} caracteres.", campo="comentario")
    return texto
