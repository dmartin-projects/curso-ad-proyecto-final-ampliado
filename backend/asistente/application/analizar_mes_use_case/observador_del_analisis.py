# asistente/application/analizar_mes_use_case/observador_del_analisis.py — el progreso del análisis (módulo 105)
from collections.abc import Callable

from asistente.application.ports.i_observador_agente import IObservadorAgente
from asistente.domain.exceptions.analisis_detenido_exception import AnalisisDetenidoException

ESPECIALISTAS = {"especialista_gastos": "el gasto", "especialista_presupuestos": "los presupuestos",
                 "especialista_comercios": "los comercios"}  # fmt: skip


class ObservadorDelAnalisis(IObservadorAgente):
    """Los pasos que importan a quien espera: qué especialista empieza y cuál termina.

    Ejercicios 1 y 2: y entre especialista y especialista, si hay que parar (`parar()` → el motivo o None). Ahí, y no
    en cada respuesta del modelo: dentro de un especialista, una excepción sería un error de su tool para el
    orquestador; aquí sale del bucle del orquestador."""

    def __init__(self, avisar: Callable[[dict], None], parar: Callable[[], str | None] = lambda: None):
        self.avisar, self.parar = avisar, parar

    def respuesta(self, respuesta):
        pass

    def llamada(self, llamada):
        if llamada.nombre in ESPECIALISTAS:
            self._comprobar()
            self.avisar({"estado": "en_curso", "paso": f"Analizando {ESPECIALISTAS[llamada.nombre]}"})

    def resultado(self, resultado, duracion_ms):
        if resultado.nombre in ESPECIALISTAS:
            self.avisar({"estado": "en_curso", "paso": f"Listo: {ESPECIALISTAS[resultado.nombre]}"})
            self._comprobar()

    def _comprobar(self):
        if (motivo := self.parar()) is not None:
            raise AnalisisDetenidoException(motivo)
