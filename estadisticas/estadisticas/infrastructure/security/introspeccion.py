# estadisticas/infrastructure/security/introspeccion.py — preguntar al authorization server si un token sigue vivo
# (RFC 7662), ejercicio 1 del módulo 119
#
# Para las operaciones de alto riesgo. Un JWT se comprueba en local y vale hasta su `exp` aunque lo revoquen; el
# servidor sabe si lo han revocado. Se paga con una llamada por petición (y con depender de que el servidor conteste:
# si no contesta, la operación NO se hace: fail closed). Estadísticas se autentica como cliente `estadisticas`, con el
# scope `introspection` (con su secreto, client_secret_basic: el servidor admite también private_key_jwt).
import base64
import json
import urllib.error
import urllib.parse
import urllib.request


class IntrospeccionNoDisponible(Exception):  # noqa: N818
    pass


class Introspeccion:
    def __init__(self, url: str, client_id: str, secreto: str, timeout: float = 2.0):
        self.url, self.timeout = url, timeout
        credenciales = base64.b64encode(f"{client_id}:{secreto}".encode()).decode()  # nunca en un log
        self._cabeceras = {"Authorization": f"Basic {credenciales}", "Accept": "application/json"}

    def activo(self, token: str) -> dict | None:
        """La respuesta del servidor si el token está activo (client_id, scope, aud, exp…); None si no."""
        if not self.url:
            raise IntrospeccionNoDisponible("sin OAUTH_INTROSPECCION_URL")
        cuerpo = urllib.parse.urlencode({"token": token}).encode()
        peticion = urllib.request.Request(self.url, data=cuerpo, headers=self._cabeceras, method="POST")
        try:
            with urllib.request.urlopen(peticion, timeout=self.timeout) as r:  # noqa: S310 — la URL es un ajuste
                datos = json.loads(r.read())
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise IntrospeccionNoDisponible(type(e).__name__) from e
        return datos if datos.get("active") is True else None
