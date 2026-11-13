# asistente/domain/exceptions/respuesta_mal_formada_exception.py — el modelo no escribe algo válido (módulo 94)
from asistente.domain.exceptions.llm_no_disponible_exception import LLMNoDisponibleException


class RespuestaMalFormadaException(LLMNoDisponibleException):
    """El modelo ha escrito, reintento incluido, una tool call o un JSON que el proveedor no acepta (el 400
    tool_use_failed de Groq). Para quien pregunta, el modelo "no está disponible" (por eso hereda de ahí), y otro
    modelo puede hacerlo bien. Pero el proveedor no está caído: no cuenta para su circuit breaker (LLMConReserva), que
    comparten todos los hogares, y tres preguntas así no lo dejan fuera para todo el mundo."""
