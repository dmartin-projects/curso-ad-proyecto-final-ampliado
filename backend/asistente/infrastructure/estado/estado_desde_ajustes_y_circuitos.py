# asistente/infrastructure/estado/estado_desde_ajustes_y_circuitos.py — IEstadoDelAsistente (módulo 107)
"""Tres cosas apagan el asistente:

- el interruptor, ASISTENTE_ACTIVO=false en el entorno: quien opera la app lo decide (un incidente de seguridad, un gasto
  que se dispara, el proveedor que cambia de condiciones). Se aplica al reiniciar los procesos, en segundos; o sin
  reiniciar, `manage.py interruptor_asistente apagar` (ejercicio 1: una fila en la base de datos, hasta que alguien lo
  encienda);
- todos los modelos de la cadena con el circuito abierto (módulo 94): Groq no responde. Mejor un 503 antes de empezar
  que una pregunta que se guarda y falla dentro del stream;
- un modelo de la cadena, el auxiliar o el clasificador sin su clave (GROQ_API_KEY, o ANTHROPIC_API_KEY para los
  "claude-…"): si no, la
  pregunta empezaría (el 200 ya enviado) y reventaría al crear el cliente. Quien usa la app ve "falta configuración";
  el log dice qué falta, para quien la opera."""

import logging
from collections.abc import Callable

from django.conf import settings
from django.core.cache import cache

from asistente.application.ports.i_estado_del_asistente import IEstadoDelAsistente
from asistente.domain.vo.estado_del_asistente import APAGADO, SIN_CONFIGURAR, SIN_MODELOS, EstadoDelAsistente
from core.infrastructure.cache.circuit_breaker import CircuitBreaker

logger = logging.getLogger(__name__)

AVISADO_SIN_CONFIGURAR = "asistente:avisado_sin_configurar"
AVISO_CADA = 300  # segundos: el estado se mira en cada pregunta y en cada lectura de las métricas; el aviso, no tanto


class EstadoDesdeAjustesYCircuitos(IEstadoDelAsistente):
    def __init__(
        self,
        circuito: Callable[[str], CircuitBreaker],
        falta: Callable[[str], str],
        apagado: Callable[[], object] = lambda: None,
    ):
        self.circuito = circuito  # el del container, para que el nombre del circuito sea el mismo
        self.falta = falta  # el ajuste que le falta a un modelo ("" si tiene su clave): la regla del container
        self.apagado = apagado  # ejercicio 1: el apagado de manage.py interruptor_asistente, si está en vigor

    def estado(self):
        if not settings.ASISTENTE_ACTIVO or self.apagado():
            return EstadoDelAsistente(False, APAGADO)
        modelos = [settings.ASISTENTE_MODELO, *settings.ASISTENTE_MODELOS_RESERVA]
        # Y los que no contestan pero se usan en cada pregunta: el auxiliar (títulos, resúmenes) y el clasificador. Con
        # Claude de principal siguen en Groq si no se cambian, y sin su clave fallarían a mitad de la pregunta
        configurados = [*modelos, settings.ASISTENTE_MODELO_AUXILIAR]
        if settings.ASISTENTE_DETECTOR_INYECCION:
            configurados.append(settings.ASISTENTE_DETECTOR_INYECCION)
        if faltan := {m: ajuste for m in configurados if (ajuste := self.falta(m))}:
            # El detalle, aquí, y una vez cada 5 minutos (cache.add: solo el primero lo consigue, en todos los procesos):
            # mientras no se arregle se sigue viendo, sin llenar el log con cada pregunta ni cada lectura de métricas
            if cache.add(AVISADO_SIN_CONFIGURAR, True, timeout=AVISO_CADA):
                detalle = "; ".join(f"falta {a} para {m}" for m, a in faltan.items())
                logger.warning("Asistente sin configurar: %s", detalle)
            return EstadoDelAsistente(False, SIN_CONFIGURAR)
        if all(self.circuito(m).abierto for m in modelos):
            return EstadoDelAsistente(False, SIN_MODELOS)
        return EstadoDelAsistente(True)
