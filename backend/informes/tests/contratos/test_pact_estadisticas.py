"""El contrato Django → estadísticas, con Pact (módulo 119): consumer-driven. Django (el consumidor) dice qué pide y
qué necesita de la respuesta; el test lo comprueba contra el mock server de Pact con el adapter DE VERDAD
(EstadisticasPorHttp) y escribe el contrato en contratos/pacts/. Estadísticas (el proveedor) lo verifica contra su API
de verdad (estadisticas/tests/infrastructure/api/v1/test_pact_proveedor.py). El CI comprueba que el archivo está al día
(git diff), como schema.yml.

Los matchers dicen lo que importa: la forma y los tipos (un mes AAAA-MM, un importe como texto decimal, de 1 a 7 el
día), no los números de ejemplo. Un campo nuevo en la respuesta no rompe el contrato; quitar uno que Django lee, sí."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from django.core.cache import cache
from pact import Pact, match

from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.tests.fakes.tokens_de_servicio_fake import TokensDeServicioFake
from informes.infrastructure.estadisticas.estadisticas_por_http import SCOPES_DE_SERVICIO as SCOPES
from informes.infrastructure.estadisticas.estadisticas_por_http import EstadisticasPorHttp, Transitorio

PACTS = Path(__file__).parents[4] / "contratos" / "pacts"  # la raíz del repo: backend/../contratos/pacts
MES = match.regex("2026-10", regex=r"^[0-9]{4}-[0-9]{2}$")
IMPORTE = r"^-?[0-9]+(\.[0-9]+)?$"  # un decimal en texto: "745.50", "0"


def importe(ejemplo: str):
    return match.regex(ejemplo, regex=IMPORTE)  # texto: el dinero nunca como float


def adapter(url: str) -> EstadisticasPorHttp:
    circuito = CircuitBreaker("estadisticas:pact", cuentan=(Transitorio,))
    auth = AuthDeServicio(TokensDeServicioFake(), "https://estadisticas.gastos.internal", SCOPES)
    return EstadisticasPorHttp(url, auth=auth, circuito=circuito)


def interaccion(pact, descripcion, estado, hogar_id, cuerpo):
    (
        pact.upon_receiving(descripcion)
        .given(estado)
        .with_request("GET", f"/estadisticas/v1/interno/hogares/{hogar_id}/resumen-informe")
        .with_query_parameter("mes", "2026-10")
        # El token de servicio: el proveedor pone uno de verdad al verificar (no se puede guardar uno en el contrato)
        .with_header("Authorization", match.regex("Bearer token-1", regex=r"^Bearer [A-Za-z0-9._~+/-]+=*$"))
        .will_respond_with(200)
        .with_body(cuerpo, content_type="application/json")
    )


def test_el_contrato_de_gastos_backend_con_estadisticas():
    """Un solo Pact (y un solo test: con xdist, dos tests escribiendo el mismo archivo se pisarían) con las dos
    interacciones, cada una con su provider state y su hogar (dos peticiones iguales no se podrían distinguir)."""
    cache.clear()
    pact = Pact("gastos-backend", "estadisticas").with_specification("V4")
    # Solo lo que Django lee (tendencia y dia_de_mas_gasto): lo demás de la respuesta (hogar_id, mes, ultimo_evento)
    # puede cambiar sin romper a este consumidor
    con_gastos = {
        "tendencia": match.each_like(
            {"mes": MES, "gastos": importe("1254.50"), "ingresos": importe("2000.00"), "ahorro": importe("745.50")},
            min=1,
        ),
        "dia_de_mas_gasto": {"dia": match.int(5), "gasto_medio": importe("72.30")},
    }
    sin_gastos = {
        "tendencia": match.each_like(
            {"mes": MES, "gastos": importe("0"), "ingresos": importe("0"), "ahorro": importe("0")}
        ),
        "dia_de_mas_gasto": None,
    }
    interaccion(pact, "el resumen del informe de octubre", "el hogar 7 tiene gastos en octubre de 2026", 7, con_gastos)
    interaccion(pact, "el resumen de un mes sin gastos", "el hogar 8 no tiene movimientos", 8, sin_gastos)

    with pact.serve() as servidor:  # al salir, comprueba que llegaron las dos y como se esperaban
        octubre = adapter(str(servidor.url)).del_mes(7, Mes(2026, 10))
        vacio = adapter(str(servidor.url)).del_mes(8, Mes(2026, 10))

    assert octubre.tendencia[0].mes == date(2026, 10, 1) and octubre.dia_de_mas_gasto.gasto_medio == Decimal("72.30")
    assert vacio.dia_de_mas_gasto is None
    pact.write_file(PACTS, overwrite=True)
