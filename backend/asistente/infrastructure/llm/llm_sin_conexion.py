# asistente/infrastructure/llm/llm_sin_conexion.py — soltar la conexión a la base de datos mientras habla el modelo (módulo 97)
"""Un decorator del port ILLM (como LLMConReserva y LLMMedido), por fuera de todos.

El use case del chat corre entero en el hilo de la petición: lee, llama al modelo (varias vueltas, segundos o minutos),
escribe. Sin esto, la conexión a PostgreSQL de ese hilo sigue abierta y ociosa todo ese rato: con unas decenas de
respuestas lentas a la vez se acaba `max_connections` (o el pool de DB_POOL_MAX) antes que la CPU.

Antes de cada llamada, la conexión se cierra (con pool, vuelve al pool). La siguiente consulta abre otra sola: Django
conecta cuando hace falta. Dentro de una transacción no: cerrar la perdería (y no se hace una llamada al modelo con una
transacción abierta, por lo mismo).
"""

from collections.abc import Callable

from django.db import connection

from asistente.application.ports.i_llm import ILLM
from asistente.domain.vo.peticion_llm import PeticionLLM
from asistente.domain.vo.respuesta_llm import RespuestaLLM


class LLMSinConexion(ILLM):
    def __init__(self, dentro: ILLM):
        self.dentro = dentro

    @property
    def modelo(self) -> str:
        return self.dentro.modelo

    def generar(self, peticion: PeticionLLM) -> RespuestaLLM:
        _soltar()
        return self.dentro.generar(peticion)

    def generar_en_streaming(self, peticion: PeticionLLM, al_texto: Callable[[str], None]) -> RespuestaLLM:
        _soltar()
        return self.dentro.generar_en_streaming(peticion, al_texto)

    def contar_tokens(self, peticion: PeticionLLM) -> int:
        _soltar()  # con Claude, count_tokens también es una llamada de red
        return self.dentro.contar_tokens(peticion)


def _soltar() -> None:
    if not connection.in_atomic_block:
        connection.close()
