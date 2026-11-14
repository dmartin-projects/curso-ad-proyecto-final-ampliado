# usuarios/infrastructure/cache/pendientes_en_cache.py — IPendientes en la caché de Django (Redis) (módulo 92)
import dataclasses
import hashlib
import secrets
import time

from django.conf import settings
from django.core.cache import cache

from usuarios.application.ports.i_pendientes import IPendientes
from usuarios.domain.enums.factor import Factor
from usuarios.domain.vo.login_pendiente import LoginPendiente


def _clave_pendiente(clave: str) -> str:
    return "mfa:pendiente:" + hashlib.sha256(clave.encode()).hexdigest()


def _clave_intentos(clave: str) -> str:
    # Un contador aparte, con INCR (atómico en Redis): leer, sumar uno y escribir dejaría pasar de 5 intentos a
    # peticiones en paralelo (todas leerían el mismo número)
    return "mfa:intentos:" + hashlib.sha256(clave.encode()).hexdigest()


class PendientesEnCache(IPendientes):
    """El login a medias. Como la transacción social: el navegador lleva una clave aleatoria (cookie HttpOnly) y aquí
    se guarda su hash. No es una sesión: con ella solo se puede intentar el segundo factor, unas pocas veces. (El
    límite de verdad es el de la cuenta, en la base de datos y con la fila bloqueada: SegundoFactor.fallos.)"""

    def guardar(self, pendiente):
        clave = secrets.token_urlsafe(32)
        self._poner(clave, pendiente, time.time() + settings.MFA_PENDIENTE_SEGUNDOS)
        return clave

    def leer(self, clave):
        datos = cache.get(_clave_pendiente(clave))
        if not datos:
            return None
        intentos = cache.get(_clave_intentos(clave), 0)
        return LoginPendiente(
            **datos["pendiente"] | {"primero": Factor(datos["pendiente"]["primero"]), "intentos": intentos}
        )

    def intento(self, clave):
        datos = cache.get(_clave_pendiente(clave))
        if not datos:
            return False
        restante = max(1, int(datos["caduca"] - time.time()))  # lo que le quedaba: un intento no alarga su vida
        cache.add(_clave_intentos(clave), 0, timeout=restante)  # solo si no existe: el primero lo crea a 0
        try:
            intentos = cache.incr(_clave_intentos(clave))
        except ValueError:  # ha caducado entre las dos líneas
            return False
        if intentos > LoginPendiente.MAX_INTENTOS:
            # El login pendiente, fuera; el contador se queda hasta que caduque: si se borrara, otra petición que ya
            # hubiera leído el pendiente lo volvería a crear a 0 y tendría otros cinco intentos
            cache.delete(_clave_pendiente(clave))
            return False
        return True

    def consumir(self, clave):
        pendiente = self.leer(clave)
        # delete() dice si existía: de dos peticiones a la vez, solo una abre la sesión
        if pendiente is None or not cache.delete(_clave_pendiente(clave)):
            return None
        cache.delete(_clave_intentos(clave))
        return pendiente

    def _poner(self, clave, pendiente, caduca: float):
        datos = {"pendiente": dataclasses.asdict(pendiente), "caduca": caduca}
        cache.set(_clave_pendiente(clave), datos, timeout=max(1, int(caduca - time.time())))
