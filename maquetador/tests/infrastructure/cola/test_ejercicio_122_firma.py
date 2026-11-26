"""Ejercicio 1 del 122: encargos firmados (JWS en la cabecera x-firma) y comprobados con el JWKS de quien encarga,
además de lo que comprueba el broker. Contra RabbitMQ de verdad."""

import hashlib
import json
import time

import jwt
import pytest

from maquetador.infrastructure.cola import mensajes
from maquetador.infrastructure.security.firma_de_encargos import (
    FirmaNoValidaException,
    VerificadorDeFirmas,
    canonico,
)
from tests.infrastructure.cola.conftest import encargo, mensaje
from tests.infrastructure.cola.test_consumidor_rabbitmq import atender, terminar
from tests.infrastructure.conftest import CLAVE, KID, jwks, nueva_clave


def firmar(cuerpo: bytes, trabajo: str, *, intento=1, clave=CLAVE, kid=KID, iss="gastos-backend", vida=600) -> str:
    """Lo que hace Django (backend/informes/infrastructure/cola/firma.py)."""
    ahora = int(time.time())
    claims = {"iss": iss, "sub": trabajo, "mid": f"{trabajo}.{intento}", "typ": mensajes.ENCARGO}
    claims |= {"sha256": hashlib.sha256(canonico(cuerpo)).hexdigest(), "iat": ahora, "exp": ahora + vida}
    return jwt.encode(claims, clave, algorithm="RS256", headers={"typ": "gastos-encargo+jwt", "kid": kid})


@pytest.fixture
def firmantes(tmp_path):
    ruta = tmp_path / "gastos-backend.jwks.json"
    ruta.write_text(json.dumps(jwks()))
    return ruta


def _comprobar(firma, cuerpo, trabajo, mid=None):
    v = VerificadorDeFirmas(jwks(), emisores=frozenset({"gastos-backend"}))
    v.comprobar(
        firma, cuerpo, tipo=mensajes.ENCARGO, correlation_id=trabajo, message_id=mid or f"{trabajo}.1", ahora=None
    )


def test_la_firma_ata_el_cuerpo_y_el_mensaje():
    trabajo = "t-1"
    cuerpo = json.dumps({"b": 1, "a": "x"}).encode()
    _comprobar(firmar(cuerpo, trabajo), cuerpo, trabajo)
    _comprobar(firmar(cuerpo, trabajo), json.dumps({"a": "x", "b": 1}).encode(), trabajo)  # otro orden: lo mismo
    casos = {
        "el cuerpo no es el que se firmó": (firmar(cuerpo, trabajo), b'{"a":"y","b":1}', trabajo, None),
        "la firma es de otro mensaje": (firmar(cuerpo, trabajo), cuerpo, "t-2", None),
        "kid 'otra' desconocido": (firmar(cuerpo, trabajo, kid="otra"), cuerpo, trabajo, None),
        "InvalidSignatureError": (firmar(cuerpo, trabajo, clave=nueva_clave()), cuerpo, trabajo, None),
        "ExpiredSignatureError": (firmar(cuerpo, trabajo, vida=-60), cuerpo, trabajo, None),
        "emisor 'maquetador'": (firmar(cuerpo, trabajo, iss="maquetador"), cuerpo, trabajo, None),
        "sin firma": (None, cuerpo, trabajo, None),
    }
    for motivo, (firma, c, t, mid) in casos.items():
        with pytest.raises(FirmaNoValidaException, match=motivo):
            _comprobar(firma, c, t, mid)


async def test_si_se_exige_un_encargo_sin_firma_no_se_atiende(vhost, almacen, firmantes):
    trabajo, cuerpo = encargo(almacen)
    c, parar, tarea, resultados = await atender(
        vhost, almacen, mensaje(cuerpo, trabajo), firmantes=firmantes, exigir_firma=True
    )
    await terminar(c, parar, tarea)
    assert resultados == ["dlq"] and almacen.peticiones == 0


async def test_con_la_firma_buena_se_atiende_y_con_otra_no(vhost, almacen, firmantes):
    trabajo, cuerpo = encargo(almacen)
    m = mensaje(cuerpo, trabajo)
    m.headers["x-firma"] = firmar(cuerpo, trabajo)
    c, parar, tarea, resultados = await atender(vhost, almacen, m, firmantes=firmantes, exigir_firma=True)
    await terminar(c, parar, tarea)
    assert resultados == ["maquetado"]

    otro, cuerpo_otro = encargo(almacen)  # la firma buena de un trabajo, pegada a otro encargo
    m = mensaje(cuerpo_otro, otro)
    m.headers["x-firma"] = firmar(cuerpo, trabajo)
    c, parar, tarea, resultados = await atender(vhost, almacen, m, firmantes=firmantes, exigir_firma=True)
    await terminar(c, parar, tarea)
    assert resultados == ["dlq"]
