# asistente/domain/read_models/resultado_remoto.py — lo que devuelve una tool de otro servidor MCP (módulo 104)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ResultadoRemoto:
    texto: str
    es_error: bool = False
