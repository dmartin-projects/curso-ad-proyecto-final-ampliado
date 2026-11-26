"""mTLS (módulo 120): quién puede CONECTAR con el maquetador. Los ataques, contra el servidor de verdad con su TLS: sin
certificado, con uno de otra CA, caducado, con uno válido de otro servicio, con el del propio servidor (solo
serverAuth), sin TLS; y el bueno. En ninguno de los malos se maqueta. El token (119) es siempre el bueno: lo que se
prueba es la conexión."""

import grpc
import pytest

from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from maquetador.infrastructure.security import tls
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.infrastructure.grpc.conftest import maquetar
from tests.infrastructure.grpc.peticion import peticion


async def llamar(canal) -> grpc.aio.AioRpcError | bytes:
    try:
        return (await maquetar(canal, peticion(datos_de_octubre()), timeout=3))[0]
    except grpc.aio.AioRpcError as e:
        return e


@pytest.mark.parametrize(
    "cliente",
    [
        "sin-certificado",  # TLS, pero sin certificado de cliente: el handshake no termina
        "otra-ca",  # «gastos-backend», pero firmado por otra CA
        "caducado",  # de nuestra CA, pero venció hace 10 días
        "el-del-servidor",  # de nuestra CA y vigente, pero solo serverAuth: no vale como cliente (EKU)
    ],
)
async def test_sin_un_certificado_de_cliente_que_valga_ni_conecta(arrancar, cliente):
    generador = GeneradorFake()
    await arrancar(generador)

    e = await llamar(arrancar.conectar(cliente))

    assert isinstance(e, grpc.aio.AioRpcError) and e.code() is grpc.StatusCode.UNAVAILABLE  # no llega a ser una llamada
    assert generador.llamadas == []


async def test_un_certificado_valido_de_otro_servicio_permission_denied(arrancar):
    """La CA lo firmó y está vigente: conecta. Pero no es gastos-backend, y el token (que es bueno) no basta."""
    generador = GeneradorFake()
    await arrancar(generador)

    e = await llamar(arrancar.conectar("otro-servicio"))

    assert e.code() is grpc.StatusCode.PERMISSION_DENIED and generador.llamadas == []
    assert e.details() == "El certificado no es de un cliente permitido"


async def test_sin_tls_solo_responde_la_salud(arrancar):
    """El puerto de la salud no tiene TLS (lo usa el healthcheck): por él, nada más, ni con un token bueno."""
    generador = GeneradorFake()
    await arrancar(generador)

    e = await llamar(arrancar.conectar(None))

    assert e.code() is grpc.StatusCode.UNAUTHENTICATED and e.details() == "Falta el certificado de cliente"
    assert generador.llamadas == []


async def test_un_cliente_sin_tls_contra_el_puerto_del_servicio(arrancar):
    await arrancar(GeneradorFake())
    canal = grpc.aio.insecure_channel(f"127.0.0.1:{arrancar.puertos.servicio}")
    try:
        e = await llamar(canal)
    finally:
        await canal.close()
    assert e.code() is grpc.StatusCode.UNAVAILABLE


async def test_con_el_certificado_de_gastos_backend_y_su_token_maqueta(arrancar):
    await arrancar(GeneradorFake(b"%PDF-1.7 por mTLS"))
    assert await llamar(arrancar.conectar("gastos-backend")) == b"%PDF-1.7 por mTLS"


async def test_el_certificado_no_sustituye_al_token(arrancar):
    """Defensa en profundidad: con el certificado bueno pero sin token, UNAUTHENTICATED (el del 119)."""
    generador = GeneradorFake()
    canal = await arrancar(generador)
    llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(peticion(datos_de_octubre()), timeout=3)
    with pytest.raises(grpc.aio.AioRpcError) as e:
        [r async for r in llamada]
    assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED and e.value.details() == "Falta el token de servicio"
    assert generador.llamadas == []


async def test_el_permitido_es_un_ajuste(arrancar):
    await arrancar(GeneradorFake(), clientes=frozenset({"estadisticas-consumidor"}))
    assert isinstance(await llamar(arrancar.conectar("otro-servicio")), bytes)
    assert (await llamar(arrancar.conectar("gastos-backend"))).code() is grpc.StatusCode.PERMISSION_DENIED


def test_sin_sus_archivos_no_se_monta(tmp_path):
    (tmp_path / "ca.crt").write_text("x")
    with pytest.raises(FileNotFoundError, match="faltan tls.crt, tls.key"):
        tls.leer(tmp_path)
    assert "BEGIN" not in repr(tls.MaterialTls(b"ca", b"-----BEGIN", b"-----BEGIN PRIVATE KEY"))
