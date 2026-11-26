"""Ejercicio 3 del 122: un consumidor de la versión N-1. El maquetador entiende la 2 del encargo (la caducidad en el
cuerpo) y la 1 (solo en la cabecera): un encargo de la 1 que esperaba en la cola cuando Django pasó a la 2 sigue
valiendo, y una versión que no conoce va a la DLQ."""

import json
from datetime import UTC, datetime, timedelta

from maquetador.infrastructure.cola import mensajes
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from tests.infrastructure.cola.conftest import contar, encargo, mensaje
from tests.infrastructure.cola.test_consumidor_rabbitmq import atender, terminar

AHORA = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)


def _con_plazo(cuerpo: bytes, plazo: datetime) -> bytes:
    datos = json.loads(cuerpo)
    datos["atenderAntesDe"] = plazo.isoformat().replace("+00:00", "Z")
    return json.dumps(datos).encode()


def test_de_donde_sale_la_caducidad_en_cada_version():
    m = pb.MaquetarInformeEncargo(trabajo_id="t")
    m.atender_antes_de.FromDatetime(AHORA)
    cabecera = {"x-caduca": (AHORA + timedelta(hours=1)).isoformat()}
    assert mensajes.caduca(m, "2", cabecera) == AHORA  # en la 2 vale el cuerpo
    assert mensajes.caduca(pb.MaquetarInformeEncargo(), "1", cabecera) == AHORA + timedelta(
        hours=1
    )  # en la 1, la cabecera
    assert mensajes.caduca(pb.MaquetarInformeEncargo(), "1", {}) is None  # una 1 sin cabecera no caduca


async def test_un_encargo_de_la_version_1_se_sigue_atendiendo(vhost, almacen):
    trabajo, cuerpo = encargo(almacen)  # sin atender_antes_de, con x-caduca y x-version-esquema 1
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo))
    await terminar(c, parar, tarea)
    assert resultados == ["maquetado"]


async def test_en_la_version_2_manda_el_plazo_del_cuerpo(vhost, almacen):
    trabajo, cuerpo = encargo(almacen)
    caducado = _con_plazo(cuerpo, datetime.now(UTC) - timedelta(seconds=1))
    cabeceras = {"x-version-esquema": "2", "x-caduca": (datetime.now(UTC) + timedelta(hours=1)).isoformat()}
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(caducado, trabajo, headers=cabeceras))
    await terminar(c, parar, tarea)
    assert resultados == ["dlq"] and almacen.peticiones == 0  # la cabecera (vieja) decía que no, el cuerpo manda

    trabajo, cuerpo = encargo(almacen)
    vigente = _con_plazo(cuerpo, datetime.now(UTC) + timedelta(minutes=10))
    c, parar, tarea, resultados = await atender(
        vhost, almacen, mensaje(vigente, trabajo, headers={"x-version-esquema": "2"})
    )
    await terminar(c, parar, tarea)
    assert resultados == ["maquetado"]


async def test_una_version_que_no_conoce_no_se_adivina(vhost, almacen):
    trabajo, cuerpo = encargo(almacen)
    c, parar, tarea, resultados = await atender(
        vhost, almacen, mensaje(cuerpo, trabajo, headers={"x-version-esquema": "3"})
    )
    en_dlq = await contar(vhost, "maquetador.encargos.dlq")
    await terminar(c, parar, tarea)
    assert resultados == ["dlq"] and en_dlq == 1
