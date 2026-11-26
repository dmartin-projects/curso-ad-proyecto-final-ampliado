"""La vista previa con la sección de estadísticas (módulo 123): con una persona delante, Django pide la sección EN SU
NOMBRE (token exchange de su token: el authorization server de verdad, sin red) y estadísticas decide con ella. Si no
se puede (sesión cerrada, la política no lo deja, estadísticas dice que no), la vista previa sale igual, con la nota."""

import functools

import httpx
import jwt
import pytest
from django.core.cache import cache

from informes.infrastructure import container
from informes.tests.infrastructure.pdf.test_maquetador_weasyprint import texto_pdf
from oauth.models import ClienteOAuth, IntercambioDeToken
from usuarios.application.cerrar_todas_las_sesiones_use_case.dtos.cerrar_todas_las_sesiones_input_dto import (
    CerrarTodasLasSesionesInputDTO,
)
from usuarios.infrastructure import container as cuentas

pytestmark = pytest.mark.django_db
SECCION = "Los últimos seis meses"
NOTA = "Las estadísticas no estaban disponibles al generar este informe."
RESUMEN = {
    "hogar_id": 1,
    "mes": "2026-10",
    "ultimo_evento": None,
    "tendencia": [
        {"mes": m, "gastos": "10.00", "ingresos": "0", "ahorro": "-10.00"}
        for m in ("2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10")
    ],
    "dia_de_mas_gasto": {"dia": 5, "gasto_medio": "18.00"},
}


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()  # el circuito y los throttles


@pytest.fixture
def estadisticas(settings, monkeypatch, gastos_backend):
    """Estadísticas detrás de un transporte de httpx: apunta lo que recibe y contesta lo que diga el test."""
    settings.INFORMES_ESTADISTICAS_URL = "https://estadisticas-interno:8443"
    servicio = type("Estadisticas", (), {"autorizaciones": [], "estado": 200})()

    def contestar(peticion: httpx.Request) -> httpx.Response:
        servicio.autorizaciones.append(peticion.headers["Authorization"].removeprefix("Bearer "))
        return httpx.Response(servicio.estado, json=RESUMEN if servicio.estado == 200 else {"detail": "no"})

    transporte = httpx.MockTransport(contestar)
    monkeypatch.setattr(
        container, "EstadisticasPorHttp", functools.partial(container.EstadisticasPorHttp, transporte=transporte)
    )
    return servicio


def url(hogar, mes="2026-10"):
    return f"/api/v1/hogares/{hogar.pk}/informes/{mes}/vista-previa/"


def pdf(respuesta) -> str:
    assert respuesta.status_code == 200, respuesta.content[:300]
    return texto_pdf(b"".join(respuesta.streaming_content))


def test_la_seccion_se_pide_en_nombre_de_la_persona(hogar_con_datos, sesion, estadisticas):
    hogar, roles = hogar_con_datos
    lector = roles["lector"]

    texto = pdf(sesion(lector).get(url(hogar)))

    assert SECCION in texto and NOTA not in texto
    (token,) = estadisticas.autorizaciones
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["sub"] == str(lector.pk) and claims["act"] == {"sub": "gastos-backend"}
    assert (claims["aud"], claims["scope"]) == ("https://estadisticas.gastos.internal", "gastos:leer")
    assert claims["sid"]  # la sesión de la SPA: estadísticas lo corta si se cierra
    assert IntercambioDeToken.objects.get().resultado == "concedido"


def test_sin_token_de_persona_no_hay_seccion_ni_se_pide_en_nombre_propio(hogar_con_datos, cliente, estadisticas):
    hogar, roles = hogar_con_datos
    texto = pdf(cliente(roles["lector"]).get(url(hogar)))  # force_authenticate: sin Bearer que cambiar
    assert SECCION not in texto and NOTA not in texto and estadisticas.autorizaciones == []


def test_si_estadisticas_dice_que_no_sale_con_la_nota(hogar_con_datos, sesion, estadisticas):
    hogar, roles = hogar_con_datos
    estadisticas.estado = 404  # p. ej., la persona no es miembro en su proyección (aún no le ha llegado el evento)
    texto = pdf(sesion(roles["lector"]).get(url(hogar)))
    assert NOTA in texto and SECCION not in texto


def test_si_el_servidor_no_cambia_el_token_tambien(hogar_con_datos, sesion, estadisticas):
    hogar, roles = hogar_con_datos
    ClienteOAuth.objects.filter(aplicacion__client_id="gastos-backend").update(intercambios={})
    texto = pdf(sesion(roles["lector"]).get(url(hogar)))
    assert NOTA in texto and estadisticas.autorizaciones == []  # sin token, ni se llama
    assert IntercambioDeToken.objects.get().resultado == "unauthorized_client"


def test_con_la_sesion_cerrada_a_media_peticion(hogar_con_datos, sesion, estadisticas, monkeypatch):
    """La sesión se cierra entre que la API autentica la petición y Django pide el token: el servidor ya no lo da."""
    hogar, roles = hogar_con_datos
    lector = roles["lector"]
    original = container.ver_vista_previa

    def cerrando(persona):
        cuentas.cerrar_todas_las_sesiones().ejecutar(CerrarTodasLasSesionesInputDTO(lector.pk))
        return original(persona)

    monkeypatch.setattr(container, "ver_vista_previa", cerrando)
    texto = pdf(sesion(lector).get(url(hogar)))
    assert NOTA in texto and estadisticas.autorizaciones == []
    assert IntercambioDeToken.objects.get().resultado == "invalid_request"
