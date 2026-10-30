# asistente/application/analizar_mes_use_case/observador_del_analisis.py — el progreso del análisis (módulo 105)
from collections.abc import Callable

from asistente.application.ports.i_observador_agente import IObservadorAgente

ESPECIALISTAS = {"especialista_gastos": "el gasto", "especialista_presupuestos": "los presupuestos",
                 "especialista_comercios": "los comercios"}  # fmt: skip


class ObservadorDelAnalisis(IObservadorAgente):
    """Los pasos que importan a quien espera: qué especialista empieza y cuál termina."""

    def __init__(self, avisar: Callable[[dict], None]):
        self.avisar = avisar

    def respuesta(self, respuesta):
        pass

    def llamada(self, llamada):
        if llamada.nombre in ESPECIALISTAS:
            self.avisar({"estado": "en_curso", "paso": f"Analizando {ESPECIALISTAS[llamada.nombre]}"})

    def resultado(self, resultado, duracion_ms):
        if resultado.nombre in ESPECIALISTAS:
            self.avisar({"estado": "en_curso", "paso": f"Listo: {ESPECIALISTAS[resultado.nombre]}"})
