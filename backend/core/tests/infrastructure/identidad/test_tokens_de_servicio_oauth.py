"""El cliente de los tokens de servicio (módulo 119): contra el authorization server de verdad (el de Django, sin red)
y, para lo que depende del tiempo o de la concurrencia, contra uno de mentira."""

import threading
import time

import httpx
import jwt
import pytest
from django.conf import settings

from core.domain.exceptions.token_de_servicio_no_disponible_exception import TokenDeServicioNoDisponibleException
from core.domain.exceptions.token_de_servicio_rechazado_exception import TokenDeServicioRechazadoException
from core.infrastructure.identidad import tokens_de_servicio_oauth
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.infrastructure.identidad.tokens_de_servicio_oauth import TokensDeServicioOAuth

MAQUETADOR, ESTADISTICAS = "https://maquetador.gastos.internal", "https://estadisticas.gastos.internal"
MAQUETAR, INFORMES = frozenset({"maquetador:maquetar"}), frozenset({"estadisticas:informes"})


class Reloj:
    def __init__(self):
        self.ahora = 1000.0

    def __call__(self):
        return self.ahora


class ServidorFalso:
    """Un token endpoint que cuenta lo que le piden y contesta lo que diga el test."""

    def __init__(self, vida=300, estado=200, tarda=0.0):
        self.vida, self.estado, self.tarda, self.peticiones, self.caido = vida, estado, tarda, [], False
        self._lock = threading.Lock()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.caido:
            raise httpx.ConnectError("caído", request=request)
        time.sleep(self.tarda)
        with self._lock:
            self.peticiones.append(dict(httpx.QueryParams(request.content.decode())))
            n = len(self.peticiones)
        if self.estado != 200:
            return httpx.Response(self.estado, json={"error": "invalid_client"})
        return httpx.Response(200, json={"access_token": f"token-{n}", "expires_in": self.vida, "token_type": "Bearer"})


def cliente(servidor, reloj=None, azar=lambda a, b: b) -> TokensDeServicioOAuth:
    return TokensDeServicioOAuth(
        client_id="gastos-backend",
        clave_privada=settings.CLIENTE_DE_SERVICIO["clave"],
        emisor="http://localhost:8000/api/oauth",
        token_url="http://as.test/token/",
        transporte=httpx.MockTransport(servidor),
        reloj=reloj or Reloj(),
        azar=azar,
    )


# ── Con el authorization server de verdad ──
def test_pide_un_jwt_para_cada_audiencia_y_lo_guarda(gastos_backend):
    del_maquetador = gastos_backend.token(MAQUETADOR, MAQUETAR)
    assert gastos_backend.token(MAQUETADOR, MAQUETAR) == del_maquetador  # de la caché
    de_estadisticas = gastos_backend.token(ESTADISTICAS, INFORMES)
    assert jwt.decode(del_maquetador, options={"verify_signature": False})["aud"] == MAQUETADOR
    assert jwt.decode(de_estadisticas, options={"verify_signature": False})["aud"] == ESTADISTICAS


def test_una_audiencia_que_no_es_suya_es_un_error_de_configuracion(gastos_backend):
    with pytest.raises(TokenDeServicioRechazadoException, match="400 invalid_target"):
        gastos_backend.token("https://otro.gastos.internal", MAQUETAR)
    with pytest.raises(TokenDeServicioRechazadoException, match="400 invalid_scope"):
        gastos_backend.token(MAQUETADOR, INFORMES)


def test_la_asercion_que_manda(gastos_backend, monkeypatch):
    enviadas = []
    original = TokensDeServicioOAuth._asercion
    monkeypatch.setattr(
        TokensDeServicioOAuth, "_asercion", lambda self: enviadas.append(original(self)) or enviadas[-1]
    )
    gastos_backend.token(MAQUETADOR, MAQUETAR)
    cabecera, claims = (
        jwt.get_unverified_header(enviadas[0]),
        jwt.decode(enviadas[0], options={"verify_signature": False}),
    )
    assert cabecera["typ"] == "client-authentication+jwt" and cabecera["alg"] == "RS256"
    assert claims["iss"] == claims["sub"] == "gastos-backend" and claims["aud"] == "http://localhost:8000/api/oauth"
    assert claims["exp"] - claims["iat"] == 60 and claims["jti"]


# ── Caché, renovación y single flight ──
def test_se_renueva_al_80_por_ciento_menos_el_jitter():
    servidor, reloj = ServidorFalso(vida=300), Reloj()
    tokens = cliente(servidor, reloj, azar=lambda a, b: 20.0)  # 20 s de jitter: se renueva a los 240 - 20 = 220 s
    assert tokens.token(MAQUETADOR, MAQUETAR) == "token-1"
    reloj.ahora += 219
    assert tokens.token(MAQUETADOR, MAQUETAR) == "token-1"
    reloj.ahora += 1
    assert tokens.token(MAQUETADOR, MAQUETAR) == "token-2" and len(servidor.peticiones) == 2


def test_el_jitter_es_de_hasta_un_10_por_ciento():
    pedidos = []
    cliente(ServidorFalso(vida=300), azar=lambda a, b: pedidos.append((a, b)) or 0).token(MAQUETADOR, MAQUETAR)
    assert pedidos == [(0, 30.0)]


def test_diez_a_la_vez_piden_un_solo_token():
    servidor = ServidorFalso(tarda=0.2)
    tokens = cliente(servidor)
    resultados = []
    hilos = [threading.Thread(target=lambda: resultados.append(tokens.token(MAQUETADOR, MAQUETAR))) for _ in range(10)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert resultados == ["token-1"] * 10 and len(servidor.peticiones) == 1


def test_descartar_tira_el_token_y_el_siguiente_es_nuevo():
    servidor = ServidorFalso()
    tokens = cliente(servidor)
    viejo = tokens.token(MAQUETADOR, MAQUETAR)
    tokens.descartar(MAQUETADOR, MAQUETAR, viejo)
    nuevo = tokens.token(MAQUETADOR, MAQUETAR)
    tokens.descartar(MAQUETADOR, MAQUETAR, viejo)  # otro hilo, con el viejo: el nuevo no se toca
    assert (viejo, nuevo, tokens.token(MAQUETADOR, MAQUETAR)) == ("token-1", "token-2", "token-2")


def test_el_servidor_caido_y_el_token_que_aun_vale():
    servidor, reloj = ServidorFalso(vida=300), Reloj()
    tokens = cliente(servidor, reloj, azar=lambda a, b: 0)
    tokens.token(MAQUETADOR, MAQUETAR)
    servidor.caido = True
    reloj.ahora += 250  # ya tocaba renovarlo (240), pero caduca a los 300: se sigue usando
    assert tokens.token(MAQUETADOR, MAQUETAR) == "token-1"
    reloj.ahora += 60  # caducado
    with pytest.raises(TokenDeServicioNoDisponibleException):
        tokens.token(MAQUETADOR, MAQUETAR)


def test_un_5xx_es_no_disponible_y_un_4xx_rechazado():
    with pytest.raises(TokenDeServicioNoDisponibleException):
        cliente(ServidorFalso(estado=503)).token(MAQUETADOR, MAQUETAR)
    with pytest.raises(TokenDeServicioRechazadoException):
        cliente(ServidorFalso(estado=401)).token(MAQUETADOR, MAQUETAR)


def test_tras_un_fork_el_hijo_empieza_sin_tokens(monkeypatch):
    servidor = ServidorFalso()
    tokens = cliente(servidor)
    tokens.token(MAQUETADOR, MAQUETAR)
    monkeypatch.setattr(tokens_de_servicio_oauth.os, "getpid", lambda: -1)
    assert tokens.token(MAQUETADOR, MAQUETAR) == "token-2"


# ── httpx.Auth: el token en cada petición, y un 401 invalid_token, una vez ──
def destino(respuestas):
    vistos = []

    def responder(request):
        vistos.append(request.headers["Authorization"])
        estado, cabecera = respuestas.pop(0) if respuestas else (200, None)
        return httpx.Response(estado, headers={"WWW-Authenticate": cabecera} if cabecera else {})

    return vistos, httpx.MockTransport(responder)


def test_auth_pone_el_token_y_reintenta_una_vez_si_ya_no_vale():
    tokens = cliente(ServidorFalso())
    vistos, transporte = destino([(401, 'Bearer error="invalid_token"')])
    with httpx.Client(transport=transporte, auth=AuthDeServicio(tokens, ESTADISTICAS, INFORMES)) as http:
        assert http.get("http://estadisticas.test/x").status_code == 200
    assert vistos == ["Bearer token-1", "Bearer token-2"]


def test_auth_no_entra_en_bucle_ni_reintenta_un_403():
    tokens = cliente(ServidorFalso())
    invalido = (401, 'Bearer error="invalid_token"')
    vistos, transporte = destino([invalido, invalido, invalido])
    with httpx.Client(transport=transporte, auth=AuthDeServicio(tokens, ESTADISTICAS, INFORMES)) as http:
        assert http.get("http://estadisticas.test/x").status_code == 401
    assert len(vistos) == 2
    vistos, transporte = destino([(403, 'Bearer error="insufficient_scope"')])
    with httpx.Client(transport=transporte, auth=AuthDeServicio(tokens, ESTADISTICAS, INFORMES)) as http:
        assert http.get("http://estadisticas.test/x").status_code == 403
    assert len(vistos) == 1
