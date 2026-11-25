# maquetador/infrastructure/security/claves_del_emisor.py — las claves públicas del authorization server de Gastos, de
# su JWKS (módulo 119)
#
# La misma idea que ClavesDeDjango en estadísticas (módulo 90): caché, una recarga por kid desconocido como mucho cada
# 30 s, y stale-if-error. Otro servicio, otra copia: los servicios no comparten código (cada uno se despliega solo).
import logging
import time

from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKSet

ESPERA_ENTRE_RECARGAS = 30  # segundos

logger = logging.getLogger(__name__)


class ClavesDelEmisor(PyJWKClient):
    """El JWKS del emisor, con caché (5 minutos), y dos cambios sobre PyJWKClient.

    1. **Cuándo se vuelve a pedir.** Un `kid` que no está (el servidor ha rotado la clave) hace que se pida otra vez
       antes de rechazar el token, pero solo cuentan para la espera las recargas forzadas por un `kid` desconocido:
       quien manda tokens con kids inventados no convierte cada llamada en otra al servidor (como mucho, una cada 30 s).
    2. **Si el servidor no contesta**, se sigue con las últimas claves conocidas (stale-if-error). Sin claves
       conocidas, la excepción sube (el interceptor responde UNAVAILABLE: «no puedo comprobarlo», no «no vale»).
    """

    def __init__(self, url: str):
        super().__init__(url, cache_jwk_set=True, lifespan=300, timeout=5, cooldown_duration=0)
        self._ultima_recarga: float | None = None
        self._ultimas_claves: PyJWKSet | None = None

    def clave(self, token: str):
        """La clave pública del kid del token (con una recarga si no está)."""
        return self.get_signing_key_from_jwt(token).key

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
            logger.warning("No se puede descargar el JWKS del emisor: se usan las últimas claves conocidas")
            self.jwk_set_cache.put(self._ultimas_claves)  # el siguiente intento, al caducar (5 min)
            return self._ultimas_claves
        self._ultimas_claves = claves
        return claves
