# core/infrastructure/cache/circuit_breaker.py — circuit breaker compartido entre procesos, con el estado en la caché (Redis) (módulos 27, 88 y 94)
from django.core.cache import cache

from core.infrastructure.cache.circuito_abierto_exception import CircuitoAbiertoException


class CircuitBreaker:
    """CLOSED → (umbral fallos seguidos) → OPEN → (enfriamiento) → HALF-OPEN: una sola llamada de prueba.

    El estado vive en la caché (Redis), así que lo comparten todos los procesos.

    `cuentan`: las excepciones que dicen "el servicio no está" (por defecto, todas). Las demás pasan sin tocar el
    contador: un ticket ilegible (la IA contesta, pero con un JSON que no vale) no es un proveedor caído, y cinco de
    un mismo usuario en dos minutos abrirían el circuito para TODOS los hogares.
    """

    def __init__(
        self, nombre: str, umbral: int = 5, enfriamiento: int = 60, cuentan: tuple[type[Exception], ...] = (Exception,)
    ):
        self.clave_fallos = f"cb:{nombre}:fallos"
        self.clave_abierto = f"cb:{nombre}:abierto"  # existe mientras está abierto (TTL)
        self.clave_por_probar = f"cb:{nombre}:por_probar"  # se abrió y aún no ha vuelto a cerrar
        self.clave_probando = f"cb:{nombre}:probando"  # la llamada de prueba en curso
        self.umbral, self.enfriamiento, self.cuentan = umbral, enfriamiento, cuentan

    @property
    def abierto(self) -> bool:
        return bool(cache.get(self.clave_abierto))

    @property
    def cerrado(self) -> bool:
        """Ni abierto ni semiabierto: desde que se abrió, una llamada de prueba ha salido bien. Semiabierto dura hasta
        que alguien llama (sin tráfico, indefinidamente): el destino puede seguir caído sin que nadie lo vea (módulo 124)."""
        return not cache.get_many([self.clave_abierto, self.clave_por_probar])

    def llamar(self, funcion, *args, **kwargs):
        if self.abierto:
            raise CircuitoAbiertoException(self.clave_abierto)
        semiabierto = bool(cache.get(self.clave_por_probar))
        # cache.add es atómico: de todas las llamadas que llegan a la vez, solo una prueba
        if semiabierto and not cache.add(self.clave_probando, True, timeout=self.enfriamiento):
            raise CircuitoAbiertoException(self.clave_probando)
        try:
            resultado = funcion(*args, **kwargs)
        except self.cuentan:
            if semiabierto:
                self._abrir(self.enfriamiento)  # la prueba falla: abierto otra vez, sin esperar a `umbral` fallos
                raise
            cache.add(self.clave_fallos, 0, timeout=self.enfriamiento)  # crea el contador si no existe
            if cache.incr(self.clave_fallos) >= self.umbral:  # incremento atómico en Redis
                self._abrir(self.enfriamiento)
            raise
        except Exception:
            self._contesto(semiabierto)  # contestó (mal, pero contestó): para el circuito es una llamada buena
            raise
        self._contesto(semiabierto)
        return resultado

    def _contesto(self, semiabierto: bool) -> None:
        if semiabierto:  # la prueba ha salido bien: cerrado
            cache.delete_many([self.clave_fallos, self.clave_por_probar, self.clave_probando])
        else:  # una llamada que empezó antes de abrirse no cierra nada: solo pone a cero los fallos
            cache.delete(self.clave_fallos)

    def abrir(self, segundos: float) -> None:
        """Abre el circuito YA, sin esperar al umbral: cuando el otro lado dice "vuelve dentro de N s" (un 429 con
        retry-after, módulo 94). Cuando pasan, semiabierto: la llamada siguiente hace de prueba."""
        self._abrir(segundos)

    def _abrir(self, segundos: float) -> None:
        cache.set(self.clave_abierto, True, timeout=max(1, round(segundos)))
        cache.set(self.clave_por_probar, True, timeout=None)  # al caducar 'abierto': semiabierto
        cache.delete_many([self.clave_fallos, self.clave_probando])
