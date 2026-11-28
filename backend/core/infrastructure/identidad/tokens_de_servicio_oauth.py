# core/infrastructure/identidad/tokens_de_servicio_oauth.py — ITokenDeServicio con client credentials y
# private_key_jwt contra el authorization server de Gastos (módulo 119); desde el 123, también ITokenDelegado (token
# exchange: en nombre de una persona)
#
# Django es aquí un CLIENTE de su propio authorization server (el del módulo 90), como lo sería cualquier otro servicio:
# pide el token por HTTP al token endpoint. Lo que añade a una petición de token sin más:
# - una caché en memoria por (audiencia, scopes), en cada proceso. No en Redis: un token en una caché compartida es
#   un secreto más que proteger, y pedir uno por proceso cada pocos minutos no cuesta nada;
# - la renovación ANTES de caducar (al 80 % de su vida, menos unos segundos al azar: así los procesos que arrancaron a
#   la vez no lo piden todos en el mismo segundo);
# - single flight: diez peticiones a la vez que se encuentran sin token piden UNO (las demás esperan a ese);
# - si el servidor de autorización no contesta y el token que se tiene aún no ha caducado, se sigue usando.
#
# Los tokens en nombre de una persona (en_nombre_de), en cambio, NO se guardan: uno por petición. Una caché por
# (persona, audiencia, scope) tendría que saber de qué token de partida salió cada uno (de qué sesión: cerrada, el
# suyo tiene que dejar de usarse; con qué scopes: el de un gst_at_ de solo lectura no puede servir a la SPA ni al
# revés), así que la clave sería ese token (un secreto usado como clave), y solo serviría mientras viva: las vistas
# previas repetidas con el mismo access en sus 10 minutos. Y lo que se ahorra es poco: la
# vista previa es de una persona esperando (como mucho 30 por hora, su throttle) y el intercambio, una petición por
# la red interna (unos milisegundos). Sin caché, el token delegado no sobrevive a la petición que lo pidió.
import os
import random
import ssl
import threading
import time
import uuid
from dataclasses import dataclass

import httpx
import jwt

from core.application.ports.i_token_de_servicio import ITokenDeServicio
from core.application.ports.i_token_delegado import ITokenDelegado
from core.domain.exceptions.token_de_servicio_no_disponible_exception import TokenDeServicioNoDisponibleException
from core.domain.exceptions.token_de_servicio_rechazado_exception import TokenDeServicioRechazadoException
from core.domain.vo.credencial_de_persona import CredencialDePersona
from core.infrastructure.identidad.claves_de_servicio import jwk_publica

TIPO_ASERCION = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"  # RFC 8693
VIDA_ASERCION = 60  # segundos: el máximo que acepta el servidor (oauth/infrastructure/server/asercion_de_cliente.py)
RENOVAR = 0.8  # al 80 % de la vida del token


@dataclass(frozen=True, slots=True)
class _Guardado:
    token: str
    renovar: float  # time.monotonic(): cuándo pedir otro
    caduca: float  # time.monotonic(): cuándo deja de valer


class TokensDeServicioOAuth(ITokenDeServicio, ITokenDelegado):
    def __init__(
        self,
        *,
        client_id: str,
        clave_privada: str,
        emisor: str,
        token_url: str,
        timeout: float = 5.0,
        transporte: httpx.BaseTransport | None = None,  # los tests: el token endpoint de Django sin red
        verify: ssl.SSLContext | bool = True,  # ejercicio 1 del 120: con el certificado de mTLS (token endpoint https)
        reloj=time.monotonic,
        azar=random.uniform,
    ):
        self.client_id, self.emisor, self.token_url, self.timeout = client_id, emisor, token_url, timeout
        self._clave = clave_privada  # nunca en un log ni en una excepción
        publica = jwk_publica(clave_privada)
        self._kid, self._alg = publica["kid"], publica["alg"]  # el kid que tiene registrado (RFC 7638: su huella)
        self._transporte, self._verify, self._reloj, self._azar = transporte, verify, reloj, azar
        self._pid, self._guardados, self._cerrojos, self._cerrojo = None, {}, {}, threading.Lock()

    def token(self, audiencia: str | None, scopes: frozenset[str]) -> str:
        clave = (audiencia, frozenset(scopes))
        guardado = self._vigente(clave)
        if guardado is not None:
            return guardado.token
        with self._cerrojo_de(clave):  # single flight: uno pide; los demás esperan aquí y se llevan el suyo
            guardado = self._guardados.get(clave)
            if guardado is not None and self._reloj() < guardado.renovar:
                return guardado.token
            try:
                nuevo = self._pedir(audiencia, clave[1])
            except TokenDeServicioNoDisponibleException:
                if guardado is not None and self._reloj() < guardado.caduca:
                    return guardado.token  # el servidor no contesta, pero el que hay todavía vale
                raise
            self._guardados[clave] = nuevo
            return nuevo.token

    def descartar(self, audiencia: str | None, scopes: frozenset[str], token: str) -> None:
        clave = (audiencia, frozenset(scopes))
        with self._cerrojo_de(clave):
            guardado = self._guardados.get(clave)
            if guardado is not None and guardado.token == token:  # si otro ya lo ha renovado, el nuevo se queda
                del self._guardados[clave]

    def en_nombre_de(self, persona: CredencialDePersona, audiencia: str, scopes: frozenset[str]) -> str:
        """Módulo 123: token exchange. El actor es gastos-backend (su aserción, como en client credentials); el
        sujeto, la persona (su token, tal cual llegó). Sin caché (arriba, el porqué)."""
        datos = {
            "grant_type": TOKEN_EXCHANGE,
            "subject_token": persona.token,
            "subject_token_type": persona.tipo.value,
            "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "resource": audiencia,
            "scope": " ".join(sorted(scopes)),
            "client_assertion_type": TIPO_ASERCION,
            "client_assertion": self._asercion(),
        }
        return self._post(datos)["access_token"]

    # ── Lo de dentro ──
    def _vigente(self, clave) -> _Guardado | None:
        self._por_proceso()
        guardado = self._guardados.get(clave)
        return guardado if guardado is not None and self._reloj() < guardado.renovar else None

    def _por_proceso(self) -> None:
        """Tras un fork (Celery prefork, gunicorn), el hijo empieza de cero: un cerrojo copiado mientras otro hilo del
        padre lo tenía cogido se quedaría cerrado para siempre."""
        if self._pid != (pid := os.getpid()):
            self._pid, self._guardados, self._cerrojos, self._cerrojo = pid, {}, {}, threading.Lock()

    def _cerrojo_de(self, clave) -> threading.Lock:
        self._por_proceso()
        with self._cerrojo:
            return self._cerrojos.setdefault(clave, threading.Lock())

    def _asercion(self) -> str:
        ahora = int(time.time())
        claims = {  # RFC 7523 §3, con el aud del RFC 10070: el issuer del servidor, no la URL de su token endpoint
            "iss": self.client_id,
            "sub": self.client_id,
            "aud": self.emisor,
            "iat": ahora,
            "exp": ahora + VIDA_ASERCION,
            "jti": uuid.uuid4().hex,  # una por petición: el servidor no admite la misma dos veces
        }
        cabecera = {"typ": "client-authentication+jwt", "kid": self._kid}
        return jwt.encode(claims, self._clave, algorithm=self._alg, headers=cabecera)

    def _pedir(self, audiencia: str | None, scopes: frozenset[str]) -> _Guardado:
        datos = {
            "grant_type": "client_credentials",
            "scope": " ".join(sorted(scopes)),
            "client_assertion_type": TIPO_ASERCION,
            "client_assertion": self._asercion(),
        }
        if audiencia:  # RFC 8707: el servicio al que se va a llamar (el `aud` del token)
            datos["resource"] = audiencia
        cuerpo = self._post(datos)
        vida = float(cuerpo["expires_in"])
        ahora = self._reloj()
        # Al 80 %, menos hasta un 10 % al azar (jitter): con 300 s, entre los 210 y los 240
        return _Guardado(cuerpo["access_token"], ahora + vida * RENOVAR - self._azar(0, vida * 0.1), ahora + vida)

    def _post(self, datos: dict) -> dict:
        try:
            with httpx.Client(transport=self._transporte, timeout=self.timeout, verify=self._verify) as http:
                respuesta = http.post(self.token_url, data=datos)
        except httpx.HTTPError as e:
            raise TokenDeServicioNoDisponibleException(f"Token endpoint: {type(e).__name__}") from e
        if respuesta.status_code >= 500:
            raise TokenDeServicioNoDisponibleException(f"Token endpoint: {respuesta.status_code}")
        if respuesta.status_code != 200:
            error = _campo(respuesta, "error")
            raise TokenDeServicioRechazadoException(f"Token endpoint: {respuesta.status_code} {error}")
        return respuesta.json()


def _campo(respuesta: httpx.Response, nombre: str) -> str:
    try:
        return str(respuesta.json().get(nombre, ""))
    except ValueError:
        return ""
