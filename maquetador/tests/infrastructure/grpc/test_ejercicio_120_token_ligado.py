"""Ejercicio 1 del 120 (RFC 8705): un token con `cnf.x5t#S256` solo vale por la conexión con ESE certificado."""

import grpc
import pytest

from maquetador.infrastructure.security.token_ligado import huella
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.infrastructure.conftest import autorizado
from tests.infrastructure.grpc.conftest import maquetar
from tests.infrastructure.grpc.peticion import peticion


def ligado_a(pki, cliente: str):
    return autorizado(cnf={"x5t#S256": huella(pki.clientes[cliente].certificado)})


async def llamar(canal, metadata):
    try:
        return (await maquetar(canal, peticion(datos_de_octubre()), metadata=metadata, timeout=3))[0]
    except grpc.aio.AioRpcError as e:
        return e


async def test_ligado_a_su_certificado_vale(arrancar, pki):
    canal = await arrancar(GeneradorFake(b"%PDF ligado"))
    assert await llamar(canal, ligado_a(pki, "gastos-backend")) == b"%PDF ligado"


async def test_ligado_a_otro_certificado_no_vale_aunque_sea_de_gastos_backend(arrancar, pki):
    """El token se pidió con un certificado y se usa con otro (otra instancia, o alguien que lo robó y tiene un
    certificado de la CA): la firma y el `aud` valen, pero no es su conexión."""
    generador = GeneradorFake()
    canal = await arrancar(generador)
    e = await llamar(canal, ligado_a(pki, "gastos-backend-otra-clave"))
    assert e.code() is grpc.StatusCode.UNAUTHENTICATED and e.details() == "El token está ligado a otro certificado"
    assert generador.llamadas == []


async def test_sin_cnf_vale_salvo_que_se_exija(arrancar):
    canal = await arrancar(GeneradorFake(b"%PDF"))
    assert await llamar(canal, autorizado()) == b"%PDF"
    exigente = await arrancar(GeneradorFake(), exigir_cnf=True)
    e = await llamar(exigente, autorizado())
    assert e.code() is grpc.StatusCode.UNAUTHENTICATED and e.details() == "El token no está ligado a un certificado"


@pytest.mark.parametrize("metadata", [None, (("authorization", "Bearer no-es-un-jwt"),)])
async def test_un_token_que_no_vale_lo_responde_el_del_token(arrancar, metadata):
    e = await llamar(await arrancar(GeneradorFake(), exigir_cnf=True), metadata)
    assert e.code() is grpc.StatusCode.UNAUTHENTICATED and e.details() in (
        "Falta el token de servicio",
        "El token de servicio no vale",
    )
