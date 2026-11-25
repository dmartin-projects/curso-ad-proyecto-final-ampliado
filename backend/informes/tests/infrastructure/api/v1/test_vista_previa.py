"""La vista previa del informe (módulo 118): síncrona, con el maquetador local o por gRPC, y 503 si no puede."""

import socket

import jwt
import pytest
from django.core.cache import cache

from informes.tests.infrastructure.grpc.servidor_de_prueba import arrancar
from informes.tests.infrastructure.pdf.test_maquetador_weasyprint import texto_pdf

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()  # el circuito y los throttles


def url(hogar, mes="2026-10"):
    return f"/api/v1/hogares/{hogar.pk}/informes/{mes}/vista-previa/"


def test_el_pdf_del_mes_al_momento(hogar_con_datos, cliente):
    hogar, roles = hogar_con_datos

    r = cliente(roles["lector"]).get(url(hogar))

    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert r["Content-Disposition"] == 'inline; filename="gastos-Piso Ruzafa-2026-10.pdf"'  # se abre, no se descarga
    assert r["Cache-Control"] == "no-store"
    assert "Piso Ruzafa · Octubre 2026" in texto_pdf(b"".join(r.streaming_content))


def test_ni_de_otro_hogar_ni_de_un_mes_futuro(hogar_con_datos, cliente):
    hogar, roles = hogar_con_datos
    assert cliente(roles["ajeno"]).get(url(hogar)).status_code == 404
    assert cliente(roles["lector"]).get(url(hogar, "2999-01")).status_code == 400
    assert cliente(roles["lector"]).get(url(hogar, "2026-13")).status_code == 404


def test_por_grpc(hogar_con_datos, cliente, settings, gastos_backend):
    servidor, servicer, destino = arrancar()
    settings.INFORMES_MAQUETADOR, settings.MAQUETADOR_GRPC_DESTINO = "grpc", destino
    hogar, roles = hogar_con_datos
    try:
        r = cliente(roles["lector"]).get(url(hogar))
    finally:
        servidor.stop(None)

    assert r.status_code == 200 and b"".join(r.streaming_content) == b"%PDF-1.7 de prueba"
    assert servicer.peticiones[0].datos.hogar == "Piso Ruzafa"
    (autorizacion,) = servicer.autorizaciones  # módulo 119: el JWT de gastos-backend para el maquetador
    claims = jwt.decode(autorizacion.removeprefix("Bearer "), options={"verify_signature": False})
    assert (claims["client_id"], claims["aud"], claims["scope"]) == (
        "gastos-backend",
        "https://maquetador.gastos.internal",
        "maquetador:maquetar",
    )
    assert 4.0 < servicer.deadlines[0] <= 6.0  # MAQUETADOR_GRPC_TIMEOUT_VISTA_PREVIA: hay alguien esperando


def test_sin_maquetador_503_con_retry_after(hogar_con_datos, cliente, settings, gastos_backend):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        settings.MAQUETADOR_GRPC_DESTINO = f"127.0.0.1:{s.getsockname()[1]}"  # nadie escucha
    settings.INFORMES_MAQUETADOR = "grpc"
    hogar, roles = hogar_con_datos

    respuestas = [cliente(roles["lector"]).get(url(hogar)) for _ in range(6)]

    assert {r.status_code for r in respuestas} == {503}
    r = respuestas[-1]  # la sexta, ya con el circuito abierto (5 fallos): sin llamar al maquetador
    assert r["Retry-After"] == "30" and r.data["type"] == "maquetador_no_disponible"
    assert "POST …/informes/" in r.data["title"]  # el camino asíncrono (202) sigue abierto
    assert "127.0.0.1" not in str(r.data)  # el motivo (destino, código de gRPC) va a los logs, no a la respuesta


def test_con_su_propio_limite(hogar_con_datos, cliente, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**ScopedRateThrottle.THROTTLE_RATES, "vista_previa": "2/hour"}
    )
    hogar, roles = hogar_con_datos
    assert [cliente(roles["lector"]).get(url(hogar)).status_code for _ in range(3)] == [200, 200, 429]
