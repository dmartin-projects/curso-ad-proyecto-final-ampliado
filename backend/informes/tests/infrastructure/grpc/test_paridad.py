"""El PDF del maquetador (el servicio de verdad, por gRPC) dice lo mismo que el de Django (módulo 118).

Es la red de seguridad del strangler fig: mientras los dos adapters existen, cambiar INFORMES_MAQUETADOR no puede
cambiar el informe. Se compara el TEXTO (pypdfium2, como en el 78), no los bytes: cada PDF lleva su fecha de creación.
La hora, congelada en los dos procesos (el pie dice «Generado el …»)."""

import os
import shutil
import socket
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import grpc
import pytest
import time_machine
from django.conf import settings
from django.core.cache import cache

from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure import container
from informes.infrastructure.finanzas.datos_del_informe_en_finanzas import DatosDelInformeEnFinanzas
from informes.infrastructure.grpc.maquetador_grpc import MaquetadorGrpc
from informes.infrastructure.pdf import maquetador_weasyprint
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint
from informes.tests.infrastructure.pdf.test_maquetador_weasyprint import OCT, texto_pdf

MAQUETADOR = Path(__file__).parents[5] / "maquetador"  # la raíz del repo: backend/../maquetador
AHORA = "2026-11-01 07:00+01:00"
# El servidor, con la hora del test: time-machine en el proceso del maquetador antes de arrancarlo
ARRANCAR = f"""
import time_machine
time_machine.travel("{AHORA}", tick=True).start()
from maquetador.infrastructure.grpc.servidor import main
main()
"""


@pytest.fixture(scope="module")
def maquetador_real():
    uv = shutil.which("uv")
    if uv is None or not (MAQUETADOR / "uv.lock").exists():
        pytest.skip("Hace falta uv y el proyecto maquetador/ (en el CI, su uv sync)")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        destino = f"127.0.0.1:{s.getsockname()[1]}"
    entorno = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {
        "MAQUETADOR_DIRECCION": destino,
        "MAQUETADOR_PROCESOS": "1",
        "MAQUETADOR_SECRETO": settings.MAQUETADOR_SECRETO,  # el de los tests: el maquetador exige el mismo
    }
    proceso = subprocess.Popen(
        [uv, "run", "--frozen", "python", "-c", ARRANCAR],
        cwd=MAQUETADOR,
        env=entorno,  # sus logs, con los de pytest
    )
    try:
        with grpc.insecure_channel(destino) as canal:
            grpc.channel_ready_future(canal).result(timeout=60)  # hasta que escucha (uv sync y el pool, la 1.ª vez)
        yield destino
    finally:
        proceso.terminate()
        proceso.wait(timeout=20)


@pytest.mark.django_db
def test_el_pdf_por_grpc_dice_lo_mismo_que_el_local(hogar_con_datos, maquetador_real):
    cache.clear()
    hogar, _ = hogar_con_datos
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))
    circuito = CircuitBreaker("maquetador:paridad", cuentan=(MaquetadorNoDisponibleException,))

    with time_machine.travel(AHORA, tick=False):
        local = MaquetadorWeasyPrint().pdf(datos, "es")
    remoto = MaquetadorGrpc(maquetador_real, timeout=20, circuito=circuito, secreto=settings.MAQUETADOR_SECRETO)
    remoto = remoto.pdf(datos, "es")

    assert texto_pdf(remoto) == texto_pdf(local)
    assert "Piso Ruzafa · Octubre 2026" in texto_pdf(remoto) and "1\xa0254,50 €" in texto_pdf(remoto)
    assert "Generado el 1 de noviembre de 2026 a las 07:00." in texto_pdf(remoto)


@pytest.mark.django_db
def test_ejercicio_1_en_sombra_contra_el_maquetador_de_verdad(
    hogar_con_datos, maquetador_real, settings, caplog, monkeypatch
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
