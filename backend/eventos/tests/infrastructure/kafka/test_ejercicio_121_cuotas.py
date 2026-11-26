"""Ejercicio 3 del 121: una cuota por usuario (infra/kafka/cuotas.sh) frena a un consumidor que lee demasiado.

Contra el broker de desarrollo: 3 MiB en un topic de usar y tirar y un usuario de usar y tirar con los permisos de
estadísticas, leyéndolos con la cuota por defecto (la de cuotas.sh, 4 MiB/s) y con una de 256 KiB/s. Con ella, el broker no corta: retrasa sus respuestas
(throttle) y el consumidor tarda lo que dice la cuota.
"""

import json
import os
import shutil
import subprocess
import time

import pytest
from confluent_kafka import Consumer, Producer

from eventos.tests.infrastructure.kafka import broker

CUOTAS = broker.RAIZ / "infra" / "kafka" / "cuotas.sh"
TAMANO, MENSAJES = 64 * 1024, 48  # 3 MiB


@pytest.fixture
def exec_kafka(kafka):
    """KAFKA_EXEC para cuotas.sh: el contenedor del broker de compose.eventos.yaml."""
    if not shutil.which("docker"):
        pytest.skip("sin Docker")
    salida = subprocess.run(
        ["docker", "compose", "-f", str(broker.RAIZ / "compose.eventos.yaml"), "ps", "-q", "kafka"],
        capture_output=True,
        text=True,
        cwd=broker.RAIZ,
    )
    if not salida.stdout.strip():
        pytest.skip("el broker no es el de compose.eventos.yaml")
    return f"docker exec -i {salida.stdout.strip()}"


def _cuota(exec_kafka: str, usuario: str, config: str) -> str:
    entorno = {**os.environ, "KAFKA_EXEC": exec_kafka}
    return subprocess.run(
        [str(CUOTAS), usuario, config], env=entorno, capture_output=True, text=True, check=True
    ).stdout


def _leer_todo(config: dict, topic: str, grupo: str) -> tuple[float, float]:
    """(segundos, throttle máximo en ms que dicen las estadísticas de librdkafka) en leer los MENSAJES."""
    throttle = [0.0]

    def estadisticas(datos: str) -> None:
        for b in json.loads(datos).get("brokers", {}).values():
            throttle[0] = max(throttle[0], b.get("throttle", {}).get("max", 0))

    c = Consumer(
        {**config, "log_level": 0, "group.id": grupo, "auto.offset.reset": "earliest", "enable.auto.commit": False,
         "fetch.max.bytes": 1024 * 1024, "statistics.interval.ms": 500, "stats_cb": estadisticas}
    )  # fmt: skip
    c.subscribe([topic])
    leidos, inicio = 0, None
    fin = time.monotonic() + 60
    while leidos < MENSAJES and time.monotonic() < fin:
        m = c.poll(0.5)
        if m is not None and not m.error():
            inicio = inicio or time.monotonic()
            leidos += 1
    segundos = time.monotonic() - inicio
    c.poll(1)  # una vuelta más para recibir las últimas estadísticas
    c.close()
    assert leidos == MENSAJES
    return segundos, throttle[0]


def test_con_su_cuota_el_consumidor_va_al_ritmo_que_le_dejan(kafka, nombres, usuario_kafka, exec_kafka):
    p = Producer({**kafka["base"], "log_level": 0, "compression.type": "none"})
    for _ in range(MENSAJES):
        p.produce(nombres.movimientos, partition=0, value=os.urandom(TAMANO))  # aleatorio: no se comprime
    assert p.flush(30) == 0

    por_defecto = usuario_kafka("estadisticas")
    rapido, throttle_sin = _leer_todo(por_defecto, nombres.movimientos, nombres.grupo)

    con_cuota = usuario_kafka("estadisticas")
    usuario = con_cuota["sasl.username"]
    assert _cuota(exec_kafka, usuario, "consumer_byte_rate=262144") == f"cuota {usuario}: consumer_byte_rate=262144\n"
    try:
        lento, throttle_con = _leer_todo(con_cuota, nombres.movimientos, nombres.grupo)
    finally:
        _cuota(exec_kafka, usuario, "-consumer_byte_rate")  # la cuota no se va con el usuario: se quita aparte
    print(
        f"por defecto: {rapido:.1f} s (throttle {throttle_sin} ms); 256 KiB/s: {lento:.1f} s (throttle {throttle_con} ms)"
    )
    assert throttle_sin == 0 and throttle_con > 0
    assert lento > 6 > rapido  # 3 MiB a 256 KiB/s son ~12 s (el primer segundo va sin frenar: la ventana empieza vacía)
