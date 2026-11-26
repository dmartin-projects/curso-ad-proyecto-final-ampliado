"""EstadisticasPorHttp (módulo 119): el contrato del endpoint interno, el token, qué se reintenta (y con qué espera) y
qué no, el circuit breaker y la traducción a EstadisticasNoDisponiblesException. Contra un estadísticas de mentira
(httpx.MockTransport); el de verdad, en el contrato de Pact (informes/tests/contratos/)."""

from datetime import date
from decimal import Decimal

import httpx
import pytest
from django.core.cache import cache

from core.domain.exceptions.token_de_servicio_rechazado_exception import TokenDeServicioRechazadoException
from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.tests.fakes.tokens_de_servicio_fake import TokensDeServicioFake
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.infrastructure.estadisticas.estadisticas_por_http import SCOPES_DE_SERVICIO as SCOPES
from informes.infrastructure.estadisticas.estadisticas_por_http import EstadisticasPorHttp, Transitorio

OCT = Mes(2026, 10)
URL = "http://estadisticas.test"
RESUMEN = {
    "hogar_id": 7,
    "mes": "2026-10",
    "ultimo_evento": "2026-11-01T06:59:58Z",
    "tendencia": [
        {"mes": "2026-09", "gastos": "980.00", "ingresos": "2000.00", "ahorro": "1020.00"},
        {"mes": "2026-10", "gastos": "1254.50", "ingresos": "2000.00", "ahorro": "745.50"},
    ],
    "dia_de_mas_gasto": {"dia": 5, "gasto_medio": "72.30"},
}


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()  # el circuito vive en la caché


class Estadisticas:
    """Lo que contestan, una respuesta por llamada (la última se repite), y lo que les llega."""

    def __init__(self, *respuestas):
        self.respuestas, self.peticiones, self.autorizaciones = list(respuestas) or [(200, RESUMEN)], [], []

    def __call__(self, peticion: httpx.Request) -> httpx.Response:
        self.peticiones.append(peticion)
        self.autorizaciones.append(peticion.headers.get("Authorization"))  # httpx repite la MISMA petición
        respuesta = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        if isinstance(respuesta, Exception):
            raise respuesta
        estado, cuerpo = respuesta
        return httpx.Response(estado, json=cuerpo)


def adapter(servidor, *, tokens=None, umbral=5, esperas=None):
    circuito = CircuitBreaker(f"estadisticas:{URL}", umbral=umbral, enfriamiento=30, cuentan=(Transitorio,))
    return EstadisticasPorHttp(
        URL,
        auth=AuthDeServicio(tokens or TokensDeServicioFake(), "https://estadisticas.gastos.internal", SCOPES),
        circuito=circuito,
        transporte=httpx.MockTransport(servidor),
        dormir=(esperas.append if esperas is not None else lambda s: None),
        azar=lambda a, b: b,  # el máximo del jitter: así se ve el backoff
    )


def test_el_resumen_del_mes_con_el_token_de_servicio():
    servidor, tokens = Estadisticas(), TokensDeServicioFake()

    e = adapter(servidor, tokens=tokens).del_mes(7, OCT)

    (peticion,) = servidor.peticiones
    assert str(peticion.url) == f"{URL}/estadisticas/v1/interno/hogares/7/resumen-informe?mes=2026-10"
    assert servidor.autorizaciones == ["Bearer token-1"]
    assert tokens.pedidos == [("https://estadisticas.gastos.internal", frozenset({"estadisticas:informes"}))]
    assert [m.mes for m in e.tendencia] == [date(2026, 9, 1), date(2026, 10, 1)]
    assert e.tendencia[1].ahorro == Decimal("745.50") and (e.dia_de_mas_gasto.dia, e.dia_de_mas_gasto.gasto_medio) == (
        5,
        Decimal("72.30"),
    )


def test_un_mes_sin_gastos():
    e = adapter(Estadisticas((200, RESUMEN | {"dia_de_mas_gasto": None}))).del_mes(7, OCT)
    assert e.dia_de_mas_gasto is None


def test_lo_transitorio_se_reintenta_con_backoff_y_jitter():
    esperas = []
    servidor = Estadisticas((503, {}), (502, {}), (200, RESUMEN))
    assert adapter(servidor, esperas=esperas).del_mes(7, OCT).tendencia
    assert len(servidor.peticiones) == 3 and esperas == [0.2, 0.4]  # full jitter: hasta 0,2 s y hasta 0,4 s


def test_sin_conexion_tres_veces_no_disponible():
    servidor = Estadisticas(httpx.ConnectError("caído"))
    with pytest.raises(EstadisticasNoDisponiblesException) as e:
        adapter(servidor).del_mes(7, OCT)
    assert len(servidor.peticiones) == 3 and e.value.motivo.endswith("ConnectError")


def test_un_timeout_tambien_es_transitorio():
    servidor = Estadisticas(httpx.ReadTimeout("lento"), (200, RESUMEN))
    assert adapter(servidor).del_mes(7, OCT).tendencia and len(servidor.peticiones) == 2


@pytest.mark.parametrize("estado", [403, 404, 422, 500])
def test_un_4xx_o_un_500_no_se_reintenta_ni_abre_el_circuito(estado, caplog):
    servidor = Estadisticas((estado, {"detail": "no"}))
    a = adapter(servidor, umbral=1)
    with pytest.raises(EstadisticasNoDisponiblesException, match=None) as e:
        a.del_mes(7, OCT)
    assert len(servidor.peticiones) == 1 and e.value.motivo.endswith(f"HTTP {estado}")
    assert not a.circuito.abierto and str(estado) in caplog.text


def test_un_401_invalid_token_se_repite_una_vez_con_otro_token():
    servidor = Estadisticas((401, {}), (200, RESUMEN))
    servidor_401 = servidor.__call__

    def con_cabecera(peticion):
        respuesta = servidor_401(peticion)
        if respuesta.status_code == 401:
            return httpx.Response(401, headers={"WWW-Authenticate": 'Bearer error="invalid_token"'})
        return respuesta

    tokens = TokensDeServicioFake()
    assert adapter(con_cabecera, tokens=tokens).del_mes(7, OCT).tendencia
    assert servidor.autorizaciones == ["Bearer token-1", "Bearer token-2"]


def test_el_circuito_se_abre_y_despues_ni_se_llama():
    servidor = Estadisticas((503, {}))
    a = adapter(servidor, umbral=2)
    for _ in range(2):
        with pytest.raises(EstadisticasNoDisponiblesException):
            a.del_mes(7, OCT)
    llamadas = len(servidor.peticiones)
    with pytest.raises(EstadisticasNoDisponiblesException, match=None) as e:
        a.del_mes(7, OCT)
    assert len(servidor.peticiones) == llamadas and e.value.motivo.endswith("circuito abierto")


def test_sin_token_de_servicio_es_transitorio_y_rechazado_no():
    tokens = TokensDeServicioFake()
    tokens.caido = True
    servidor = Estadisticas()
    with pytest.raises(EstadisticasNoDisponiblesException, match=None) as e:
        adapter(servidor, tokens=tokens).del_mes(7, OCT)
    assert e.value.motivo.endswith("sin token de servicio") and servidor.peticiones == []

    class Rechaza(TokensDeServicioFake):
        def token(self, audiencia, scopes):
            raise TokenDeServicioRechazadoException("400 invalid_target")

    with pytest.raises(EstadisticasNoDisponiblesException, match=None) as e:
        adapter(servidor, tokens=Rechaza()).del_mes(7, OCT)
    assert e.value.motivo.endswith("token rechazado")


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"mes": "2026-10"},
        RESUMEN | {"dia_de_mas_gasto": {"dia": 8, "gasto_medio": "1"}},
        RESUMEN | {"tendencia": [{"mes": "2026-10", "gastos": "NaN", "ingresos": "0", "ahorro": "0"}]},
    ],
    ids=["sin-tendencia", "dia-8", "nan"],
)
def test_una_respuesta_que_no_es_la_del_contrato(cuerpo):
    with pytest.raises(EstadisticasNoDisponiblesException, match=None) as e:
        adapter(Estadisticas((200, cuerpo))).del_mes(7, OCT)
    assert e.value.motivo.endswith("respuesta inesperada")
