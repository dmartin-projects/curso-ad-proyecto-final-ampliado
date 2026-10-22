# estadisticas/infrastructure/security/claves_de_django.py — las claves públicas de Django, de su JWKS (módulo 90)
import time

from jwt import PyJWKClient

ESPERA_ENTRE_RECARGAS = 30  # segundos


class ClavesDeDjango(PyJWKClient):
    """El JWKS de Django, con caché (5 minutos). Un `kid` que no está (Django ha rotado la clave) hace que PyJWKClient
    lo pida otra vez antes de rechazar el token; aquí, como mucho una vez cada 30 s: quien manda tokens con kids
    inventados no convierte cada una de sus peticiones en otra a Django."""

    def __init__(self, url: str):
        super().__init__(url, cache_jwk_set=True, lifespan=300, timeout=5)
        self._ultima_recarga: float | None = None

    def get_signing_keys(self, refresh: bool = False):
        if refresh:
            ahora = time.monotonic()
            if self._ultima_recarga is not None and ahora - self._ultima_recarga < ESPERA_ENTRE_RECARGAS:
                refresh = False  # se acaba de pedir: el kid no está, y no se vuelve a preguntar todavía
            else:
                self._ultima_recarga = ahora
        return super().get_signing_keys(refresh)
