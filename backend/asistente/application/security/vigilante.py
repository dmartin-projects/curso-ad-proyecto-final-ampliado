# asistente/application/security/vigilante.py — el clasificador, con su política (módulo 102)
import logging
from collections.abc import Callable

from asistente.application.ports.i_detector_de_inyeccion import IDetectorDeInyeccion
from asistente.domain.exceptions.llm_exception import LLMException
from asistente.domain.exceptions.llm_no_disponible_exception import LLMNoDisponibleException

logger = logging.getLogger(__name__)


class Vigilante:
    """Decide qué hacer con la puntuación de un IDetectorDeInyeccion:

    - por encima del umbral, el texto es sospechoso: quien llama lo retira (no lo lee el modelo) y avisa;
    - si el clasificador NO ESTÁ DISPONIBLE (LLMNoDisponibleException: un 429, un 5xx, sin conexión, o un 401/403/404,
      que son de la configuración: la clave o el modelo), se deja pasar
      (fail open) y queda en el log. Es una decisión: el asistente no se cae porque falle una capa, y las demás (el
      Actor de solo lectura, las propuestas que se confirman, la procedencia, la respuesta saneada) no dependen de él.
      Con fail closed, una caída de Groq dejaría sin leer todos los tickets, y la tentación sería apagarlo;
    - cualquier otro fallo (un 4xx, una respuesta que no es una puntuación, un texto demasiado largo para revisarlo
      entero) depende de LA ENTRADA, y la entrada la puede elegir el atacante: un texto hecho para que el clasificador
      conteste 400 pasaría sin revisar. Ahí, fail closed: se trata como sospechoso.
    """

    def __init__(
        self,
        detector: IDetectorDeInyeccion,
        umbral: float = 0.5,
        al_detectar: Callable[[str, float], None] | None = None,  # ejercicio 1: la métrica (origen, puntuación)
        # Y la de cuando NO se ha podido revisar (origen, "sin_revisar" o "retirado_por_error"): el fail open y el fail
        # closed, sin ella, solo estarían en el log. Una alerta sobre "sin_revisar" dice que la capa está apagada
        al_no_revisar: Callable[[str, str], None] | None = None,
    ):
        if not 0 < umbral < 1:
            raise ValueError("El umbral va entre 0 y 1.")
        self.detector, self.umbral, self.al_detectar = detector, umbral, al_detectar
        self.al_no_revisar = al_no_revisar

    def sospechoso(self, texto: str, origen: str) -> float | None:
        """La puntuación si el texto parece una inyección; None si no (o si no se ha podido saber)."""
        if not texto.strip():
            return None
        try:
            puntuacion = self.detector.puntuar(texto)
        except LLMNoDisponibleException as e:  # el motivo, en el log: un 401 se arregla; un 429, se espera
            logger.warning("Sin clasificador de inyecciones (%s): %s pasa sin revisar", e, origen)
            self._no_revisado(origen, "sin_revisar")
            return None
        except LLMException as e:
            logger.warning(
                "El clasificador (%s) no ha podido revisar %s (%s): se trata como sospechoso",
                self.detector.modelo,
                origen,
                e,
            )
            self._no_revisado(origen, "retirado_por_error")
            return 1.0
        if puntuacion < self.umbral:
            return None
        # Sin el texto: puede llevar datos del hogar, y el log lo lee más gente que el chat
        logger.warning(
            "Posible prompt injection en %s (%.3f)",
            origen,
            puntuacion,
            extra={"asistente": {"inyeccion": origen, "puntuacion": round(puntuacion, 3)}},
        )
        if self.al_detectar is not None:
            self.al_detectar(origen, puntuacion)
        return puntuacion

    def _no_revisado(self, origen: str, resultado: str) -> None:
        if self.al_no_revisar is not None:
            self.al_no_revisar(origen, resultado)
