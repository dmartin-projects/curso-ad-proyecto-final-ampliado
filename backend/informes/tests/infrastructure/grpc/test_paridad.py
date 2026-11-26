"""El PDF del maquetador (el servicio de verdad, por gRPC) dice lo mismo que el de Django (módulo 118).

Es la red de seguridad del strangler fig: mientras los dos adapters existen, cambiar INFORMES_MAQUETADOR no puede
cambiar el informe. Se compara el TEXTO (pypdfium2, como en el 78), no los bytes: cada PDF lleva su fecha de creación.
La hora del pie («Generado el …»), fija en los dos procesos. Desde el 119, con la identidad de verdad: el token
de gastos-backend lo emite el authorization server de Django y el maquetador lo comprueba con su JWKS (que este test
sirve por HTTP: el mismo documento que /api/oauth/.well-known/jwks.json). Desde el 120, con mTLS: el maquetador, con
su certificado de la PKI de los tests, y Django con el de gastos-backend."""

import json
import os
import shutil
import socket
import subprocess
import threading
from dataclasses import replace
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

import grpc
import pytest
import time_machine
from django.conf import settings
from django.core.cache import cache
from oauth2_provider.utils import jwk_from_pem

from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.identidad.fabrica import tls_de_servicio
from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio
from core.tests import pki
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure import container
from informes.infrastructure.finanzas.datos_del_informe_en_finanzas import DatosDelInformeEnFinanzas
from informes.infrastructure.grpc import credenciales
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from informes.infrastructure.grpc.maquetador_grpc import MaquetadorGrpc
from informes.infrastructure.grpc.mensajes import a_peticion
from informes.infrastructure.pdf import maquetador_weasyprint
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint
from informes.tests.fakes.estadisticas_fake import estadisticas_de_octubre
from informes.tests.infrastructure.pdf.test_maquetador_weasyprint import OCT, texto_pdf

MAQUETADOR = Path(__file__).parents[5] / "maquetador"  # la raíz del repo: backend/../maquetador
AHORA = "2026-11-01 07:00+01:00"
# El servidor, con la hora del test en SU reloj (el port IReloj del use case: la del pie). No con time-machine: el
# maquetador compara el `iat` y el `exp` del token de servicio con la hora del sistema, y con la del 1 de noviembre un
# token emitido hoy sería del futuro (ImmatureSignatureError → UNAUTHENTICATED)
ARRANCAR = f"""
from datetime import datetime
from maquetador.infrastructure import container
from maquetador.infrastructure.clock.reloj_sistema import RelojSistema

class Congelado(RelojSistema):
    def ahora(self):
        return datetime.fromisoformat("{AHORA}").astimezone(self.zona)

container.reloj = lambda: Congelado(container.ajustes().zona_horaria)
from maquetador.infrastructure.grpc.servidor import main
main()
"""


@pytest.fixture(scope="module")
def jwks_de_django():
    """El JWKS del authorization server (la clave de los ID tokens, que firma también los tokens de servicio), por
    HTTP en un puerto libre: el maquetador lo pide como lo pediría a http://web:8000/api/oauth/.well-known/jwks.json."""
    clave = jwk_from_pem(settings.OAUTH2_PROVIDER["OIDC_RSA_PRIVATE_KEY"])
    cuerpo = json.dumps({"keys": [json.loads(clave.export_public()) | {"kid": clave.thumbprint(), "alg": "RS256"}]})

    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(cuerpo.encode())

        def log_message(self, *args):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_port}/jwks.json"
    servidor.shutdown()


@pytest.fixture(scope="module")
def maquetador_real(jwks_de_django):
    uv = shutil.which("uv")
    if uv is None or not (MAQUETADOR / "uv.lock").exists():
        pytest.skip("Hace falta uv y el proyecto maquetador/ (en el CI, su uv sync)")
    puertos = []
    for _ in range(2):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puertos.append(s.getsockname()[1])
    destino = f"localhost:{puertos[0]}"  # el nombre de su certificado
    entorno = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {
        "MAQUETADOR_DIRECCION": f"127.0.0.1:{puertos[0]}",
        "MAQUETADOR_DIRECCION_SALUD": f"127.0.0.1:{puertos[1]}",
        "MAQUETADOR_TLS_DIR": str(pki.directorio() / "maquetador"),
        "MAQUETADOR_PROCESOS": "1",
        "MAQUETADOR_EMISOR": settings.OAUTH2_PROVIDER["OIDC_ISS_ENDPOINT"],  # el `iss` de los tokens de servicio
        "MAQUETADOR_JWKS_URL": jwks_de_django,
    }
    proceso = subprocess.Popen(
        [uv, "run", "--frozen", "python", "-c", ARRANCAR],
        cwd=MAQUETADOR,
        env=entorno,  # sus logs, con los de pytest
    )
    try:
        with grpc.secure_channel(destino, credenciales.del_canal(tls_de_servicio())) as canal:
            grpc.channel_ready_future(canal).result(timeout=60)  # hasta que escucha (uv sync y el pool, la 1.ª vez)
        yield destino
    finally:
        proceso.terminate()
        proceso.wait(timeout=20)


@pytest.mark.django_db
def test_el_pdf_por_grpc_dice_lo_mismo_que_el_local(hogar_con_datos, maquetador_real, gastos_backend):
    cache.clear()
    hogar, _ = hogar_con_datos
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))
    circuito = CircuitBreaker("maquetador:paridad", cuentan=(MaquetadorNoDisponibleException,))

    with time_machine.travel(AHORA, tick=False):
        local = MaquetadorWeasyPrint().pdf(datos, "es")
    remoto = MaquetadorGrpc(
        maquetador_real,
        timeout=20,
        circuito=circuito,
        tokens=gastos_backend,  # el token, del authorization server de Django (private_key_jwt)
        audiencia=settings.MAQUETADOR_AUDIENCIA,
        tls=tls_de_servicio(),  # y el certificado de gastos-backend (módulo 120)
    ).pdf(datos, "es")

    assert texto_pdf(remoto) == texto_pdf(local)
    assert "Piso Ruzafa · Octubre 2026" in texto_pdf(remoto) and "1\xa0254,50 €" in texto_pdf(remoto)
    assert "Generado el 1 de noviembre de 2026 a las 07:00." in texto_pdf(remoto)


@pytest.mark.django_db
@pytest.mark.parametrize("como", ["con-estadisticas", "no-disponibles"])
def test_la_seccion_de_estadisticas_dice_lo_mismo_por_los_dos_caminos(
    hogar_con_datos, maquetador_real, gastos_backend, como
):
    """Módulo 119: los campos nuevos del contrato (4 y 5) llegan y el maquetador los pinta como la plantilla de Django."""
    cache.clear()
    hogar, _ = hogar_con_datos
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))
    datos = (
        replace(datos, estadisticas=estadisticas_de_octubre())
        if como == "con-estadisticas"
        else replace(datos, estadisticas_no_disponibles=True)
    )
    circuito = CircuitBreaker("maquetador:paridad-119", cuentan=(MaquetadorNoDisponibleException,))

    with time_machine.travel(AHORA, tick=False):
        local = texto_pdf(MaquetadorWeasyPrint().pdf(datos, "es"))
    remoto = MaquetadorGrpc(
        maquetador_real,
        timeout=20,
        circuito=circuito,
        tokens=gastos_backend,
        audiencia=settings.MAQUETADOR_AUDIENCIA,
        tls=tls_de_servicio(),
    ).pdf(datos, "es")

    assert texto_pdf(remoto) == local
    assert ("El día de la semana con más gasto: viernes, 72,30 € de media." in local) is (como == "con-estadisticas")


@pytest.mark.django_db
def test_ejercicio_1_en_sombra_contra_el_maquetador_de_verdad(
    hogar_con_datos, maquetador_real, settings, caplog, monkeypatch, gastos_backend
):
    """INFORMES_MAQUETADOR=sombra: el informe del worker sale del local, y el del maquetador se compara sin diferencias.

    La hora del local se fija solo en su adapter, no con time-machine: grpcio calcula el deadline con time.time(), y
    con la hora congelada en el 1 de noviembre la llamada nacería vencida (DEADLINE_EXCEEDED al momento)."""
    cache.clear()
    pie = datetime(2026, 11, 1, 7, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    monkeypatch.setattr(maquetador_weasyprint.timezone, "localtime", lambda *a: pie)
    settings.INFORMES_MAQUETADOR, settings.MAQUETADOR_GRPC_DESTINO = "sombra", maquetador_real
    hogar, _ = hogar_con_datos
    sombra = container.generar_informe().maquetador
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))

    pdf = sombra.pdf(datos, "es")

    assert "Piso Ruzafa · Octubre 2026" in texto_pdf(pdf)
    assert "Modo sombra" not in caplog.text  # ni distinto ni error


@pytest.mark.django_db
def test_el_maquetador_de_verdad_no_acepta_un_token_de_otra_audiencia(hogar_con_datos, maquetador_real, gastos_backend):
    """Un token de verdad de gastos-backend, pero para estadísticas: el maquetador lo rechaza (su `aud` no es el suyo)."""
    hogar, _ = hogar_con_datos
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))
    de_estadisticas = gastos_backend.token("https://estadisticas.gastos.internal", frozenset({"estadisticas:informes"}))

    canal = grpc.secure_channel(maquetador_real, credenciales.del_canal(tls_de_servicio()))
    with canal, pytest.raises(grpc.RpcError) as e:
        llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(
            a_peticion(datos, "es"), metadata=[("authorization", f"Bearer {de_estadisticas}")], timeout=20
        )
        list(llamada)

    assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED


@pytest.mark.django_db
def test_el_maquetador_de_verdad_no_acepta_otro_certificado_aunque_el_token_valga(
    hogar_con_datos, maquetador_real, gastos_backend, tmp_path
):
    """Módulo 120: un token bueno (robado, digamos) desde una conexión con el certificado válido de OTRO servicio de la
    CA: el maquetador mira quién se conecta, PERMISSION_DENIED."""
    hogar, _ = hogar_con_datos
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))
    token = gastos_backend.token(settings.MAQUETADOR_AUDIENCIA, frozenset({"maquetador:maquetar"}))
    otro = TlsDeServicio(pki.emitir_en(tmp_path, "estadisticas-consumidor"))

    with grpc.secure_channel(maquetador_real, credenciales.del_canal(otro)) as canal, pytest.raises(grpc.RpcError) as e:
        llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(
            a_peticion(datos, "es"), metadata=[("authorization", f"Bearer {token}")], timeout=20
        )
        list(llamada)

    assert e.value.code() is grpc.StatusCode.PERMISSION_DENIED
