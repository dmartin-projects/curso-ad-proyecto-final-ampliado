# estadisticas/infrastructure/security/claves_de_django.py — las claves públicas de Django, de su JWKS (módulo 90)
import logging
import time

from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKSet

ESPERA_ENTRE_RECARGAS = 30  # segundos

logger = logging.getLogger(__name__)


class ClavesDeDjango(PyJWKClient):
    """El JWKS de Django, con caché (5 minutos), y dos cambios sobre PyJWKClient.

    1. **Cuándo se vuelve a pedir.** Un `kid` que no está (Django ha rotado la clave) hace que se pida otra vez antes
       de rechazar el token. PyJWKClient lo limita con `cooldown_duration`, pero cuenta desde CUALQUIER descarga,
       también la primera: una clave rotada menos de 30 s después de una descarga se rechazaría. Aquí solo cuentan
       las recargas forzadas por un `kid` desconocido: la primera rotación se recoge en el acto, y quien manda tokens
       con kids inventados no convierte cada petición en otra a Django (como mucho, una cada 30 s).
    2. **Si Django no contesta**, se sigue con las últimas claves conocidas (stale-if-error) y se avisa en el log: un
       token válido no se rechaza por un fallo de Django. Sin claves conocidas, la excepción sube (usuario_actual
       responde 503: "no puedo comprobarlo", no 401: "el token no vale").
    """

    def __init__(self, url: str):
        super().__init__(url, cache_jwk_set=True, lifespan=300, timeout=5, cooldown_duration=0)
        self._ultima_recarga: float | None = None
        self._ultimas_claves: PyJWKSet | None = None

    def get_signing_keys(self, refresh: bool = False):
        if refresh:
            ahora = time.monotonic()
            if self._ultima_recarga is not None and ahora - self._ultima_recarga < ESPERA_ENTRE_RECARGAS:
                refresh = False  # se acaba de pedir: el kid no está, y no se vuelve a preguntar todavía
            else:
                self._ultima_recarga = ahora
        return super().get_signing_keys(refresh)

    def get_jwk_set(self, refresh: bool = False) -> PyJWKSet:
        try:
            claves = super().get_jwk_set(refresh)
        except PyJWKClientConnectionError:
            if self._ultimas_claves is None:
                raise
            logger.warning("No se puede descargar el JWKS de Django: se usan las últimas claves conocidas")
            # Otra vez en la caché: el siguiente intento, al caducar (5 min), no en cada petición (cada uno espera
            # el timeout de 5 s, y en serie: PyJWKClient pide con un cerrojo)
            self.jwk_set_cache.put(self._ultimas_claves)
            return self._ultimas_claves
        self._ultimas_claves = claves
        return claves
