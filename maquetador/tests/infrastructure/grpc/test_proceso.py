"""El proceso entero, como en el contenedor (módulo 118): `python -m maquetador.grpc`, su healthcheck
(`python -m maquetador.salud`) y la parada con SIGTERM. Desde el 119, con el JWKS de un emisor de verdad (HTTP); desde
el 120, con mTLS (sus archivos, los de la PKI de los tests) y la salud por su puerto sin TLS."""

import os
import signal
import socket
import subprocess
import sys
import time

import grpc
import pytest

from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from tests.fakes.datos import datos_de_octubre
from tests.infrastructure.conftest import AUTORIZADO, EMISOR, autorizado, texto_pdf
from tests.infrastructure.grpc.peticion import peticion


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def salud(entorno) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "maquetador.salud"], env=entorno, capture_output=True, text=True)


def test_arranca_responde_y_para_con_sigterm(emisor, pki):
    puerto = puerto_libre()
    entorno = os.environ | {
        "MAQUETADOR_DIRECCION": f"127.0.0.1:{puerto}",
        "MAQUETADOR_DIRECCION_SALUD": f"127.0.0.1:{puerto_libre()}",
        "MAQUETADOR_TLS_DIR": str(pki.maquetador),
        "MAQUETADOR_PROCESOS": "1",
        "MAQUETADOR_EMISOR": EMISOR,
        "MAQUETADOR_JWKS_URL": emisor.url,
    }
    servidor = subprocess.Popen([sys.executable, "-m", "maquetador.grpc"], env=entorno, stderr=subprocess.PIPE)
    try:
        for _ in range(100):  # el pool de PDF se calienta antes de abrir el puerto
            if (r := salud(entorno)).returncode == 0:
                break
            time.sleep(0.1)
        assert r.stdout == "maquetador: SERVING\n"

        with grpc.secure_channel(f"localhost:{puerto}", pki.clientes["gastos-backend"].credenciales()) as canal:
            llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(
                peticion(datos_de_octubre()), timeout=20, metadata=AUTORIZADO
            )
            assert "Casa · Octubre 2026" in texto_pdf(b"".join(t.trozo for t in llamada))
            with pytest.raises(grpc.RpcError) as e:  # un token para otro servicio
                otra = autorizado(aud="https://estadisticas.gastos.internal")
                list(pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(peticion(datos_de_octubre()), metadata=otra))
            assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED
    finally:
        servidor.send_signal(signal.SIGTERM)
        assert servidor.wait(timeout=15) == 0  # para ordenadamente: NOT_SERVING, termina lo que tenga y sale
    assert salud(entorno).returncode == 1
