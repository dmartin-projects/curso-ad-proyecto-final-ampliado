"""Las métricas RED de los caminos entre servicios (módulo 124): los nombres y atributos son un contrato con los
paneles y las alertas de Grafana (y con la copia de red.py del maquetador y de estadísticas)."""

import pytest

from core.infrastructure.telemetry import red


class CodigoDeGrpc:
    name = "UNAVAILABLE"


class ErrorDeGrpc(Exception):
    def code(self):
        return CodigoDeGrpc()


def nuevas(telemetria, metrica, antes):
    return {k: v[0] - antes.get(k, (0,))[0] for k, v in telemetria.metrica(metrica).items() if v != antes.get(k)}


def test_los_nombres_y_los_atributos(telemetria):
    antes = telemetria.metrica("gastos.camino.servidor.duracion")
    with red.medir(red.SERVIDOR, red.AMQP, "Encargo") as medida:
        medida.error = "dlq"  # sin excepción: un mensaje que va a la DLQ también es un error
    with pytest.raises(ValueError), red.medir(red.SERVIDOR, red.AMQP, "Encargo"):
        raise ValueError("roto")
    red.registrar(red.SERVIDOR, red.AMQP, "Encargo", 0.2)

    base = (("gastos.camino", "amqp"), ("gastos.operacion", "Encargo"))
    assert nuevas(telemetria, "gastos.camino.servidor.duracion", antes) == {
        (("error.type", "dlq"), *base, ("resultado", "error")): 1,
        (("error.type", "ValueError"), *base, ("resultado", "error")): 1,
        (*base, ("resultado", "ok")): 1,
    }


def test_el_tipo_de_error_es_el_codigo_de_grpc_de_la_causa():
    try:
        try:
            raise ErrorDeGrpc
        except ErrorDeGrpc as e:
            raise RuntimeError("maquetador no disponible") from e
    except RuntimeError as fuera:
        assert red.tipo_de_error(fuera) == "UNAVAILABLE"
    assert red.tipo_de_error(KeyError("x")) == "KeyError"


def test_los_caminos_son_los_de_los_paneles():
    assert (red.GRPC, red.REST_M2M, red.REST_OBO, red.AMQP, red.KAFKA) == (
        "grpc",
        "rest-m2m",
        "rest-obo",
        "amqp",
        "kafka",
    )
