"""El servidor gRPC de verdad, en un puerto libre de este equipo (módulo 118): deadlines, códigos de estado, load
shedding, salud y reflection. El caso de uso, con el generador de verdad o con uno que tarda lo que el test quiera."""

import asyncio
import threading
import time

import grpc
import jwt
import pytest
from grpc_health.v1 import health_pb2, health_pb2_grpc
from grpc_reflection.v1alpha import reflection_pb2, reflection_pb2_grpc

from maquetador.ajustes import Ajustes
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from maquetador.infrastructure.grpc.servidor import SERVICIO, crear_servidor, marcar
from maquetador.infrastructure.pdf.generador_weasyprint import GeneradorWeasyPrint
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.conftest import (
    AUTORIZADO,
    EMISOR,
    GENERADO,
    autorizado,
    jwks,
    nueva_clave,
    texto_pdf,
    token,
    validador,
)
from tests.infrastructure.grpc.peticion import peticion


@pytest.fixture
async def arrancar():
    """await arrancar(generador, **ajustes) → un canal a un servidor nuevo, ya SERVING. Al acabar, todo se cierra."""
    abiertos = []

    async def _arrancar(generador, *, claves=None, **cambios):
        base = {"direccion": "127.0.0.1:0", "tiempo_minimo": 0.0, "emisor": EMISOR, "jwks_url": "http://as.test/jwks"}
        a = Ajustes(_env_file=None, **(base | cambios))
        caso_de_uso = MaquetarInformeUseCase(generador=generador, reloj=RelojFake(GENERADO))
        servidor, salud, puerto = crear_servidor(a, lambda: caso_de_uso, validador(claves))
        await servidor.start()
        await marcar(salud, health_pb2.HealthCheckResponse.SERVING)
        canal = grpc.aio.insecure_channel(f"127.0.0.1:{puerto}")
        abiertos.append((servidor, canal))
        return canal

    yield _arrancar
    for servidor, canal in abiertos:
        await canal.close()
        await servidor.stop(None)


async def maquetar(canal, p, *, metadata=AUTORIZADO, **kwargs) -> tuple[bytes, int]:
    llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(p, metadata=metadata, **kwargs)
    trozos = [r.trozo async for r in llamada]
    return b"".join(trozos), len(trozos)


async def test_el_pdf_llega_en_trozos(arrancar):
    canal = await arrancar(GeneradorWeasyPrint(), trozo=4096)

    pdf, trozos = await maquetar(canal, peticion(datos_de_octubre()), timeout=10)

    assert trozos > 1 and trozos == -(-len(pdf) // 4096)  # el PDF entero, en trozos de 4 KiB como mucho
    assert "Casa · Octubre 2026" in texto_pdf(pdf) and "Generado el 1 de noviembre de 2026 a las 07:00." in texto_pdf(
        pdf
    )


async def test_si_no_le_queda_tiempo_ni_empieza(arrancar):
    generador = GeneradorFake()
    canal = await arrancar(generador, tiempo_minimo=2.0)

    inicio = time.monotonic()
    with pytest.raises(grpc.aio.AioRpcError) as e:
        await maquetar(canal, peticion(datos_de_octubre()), timeout=0.5)

    assert e.value.code() is grpc.StatusCode.DEADLINE_EXCEEDED
    assert "maquetar necesita al menos 2 s" in e.value.details()  # lo dice el servidor: no venció en el cliente
    assert time.monotonic() - inicio < 0.4 and generador.llamadas == []  # al momento, y sin maquetar


async def test_el_deadline_que_vence_mientras_maqueta(arrancar):
    suelta = threading.Event()
    canal = await arrancar(GeneradorFake(espera=suelta))
    try:
        with pytest.raises(grpc.aio.AioRpcError) as e:
            await maquetar(canal, peticion(datos_de_octubre()), timeout=0.3)
        assert e.value.code() is grpc.StatusCode.DEADLINE_EXCEEDED
    finally:
        suelta.set()


async def test_sin_deadline_tambien_maqueta(arrancar):
    canal = await arrancar(GeneradorFake(b"%PDF-1.7 sin prisa"), tiempo_minimo=2.0)
    assert await maquetar(canal, peticion(datos_de_octubre())) == (b"%PDF-1.7 sin prisa", 1)


@pytest.mark.parametrize(
    ("estropear", "detalle"),
    [
        (lambda p: setattr(p.datos.resumen.por_categoria[0], "color", "red; x: url(http://a)"), "#rrggbb"),
        (lambda p: setattr(p, "idioma", "fr"), "No se maqueta en 'fr'"),
        (lambda p: setattr(p.datos.resumen.gastos, "valor", "mil"), "no es un decimal"),
    ],
)
async def test_unos_datos_que_no_valen_son_invalid_argument(arrancar, estropear, detalle):
    generador = GeneradorFake()
    canal = await arrancar(generador)
    p = peticion(datos_de_octubre())
    estropear(p)

    with pytest.raises(grpc.aio.AioRpcError) as e:
        await maquetar(canal, p, timeout=5)

    assert e.value.code() is grpc.StatusCode.INVALID_ARGUMENT and detalle in e.value.details()
    assert generador.llamadas == []


async def test_load_shedding_lo_que_no_cabe_es_resource_exhausted_al_momento(arrancar):
    suelta = threading.Event()
    generador = GeneradorFake(espera=suelta)
    canal = await arrancar(generador, concurrentes=1)
    primera = asyncio.create_task(maquetar(canal, peticion(datos_de_octubre()), timeout=10))
    while not generador.llamadas:  # la primera ya está maquetando
        await asyncio.sleep(0.01)

    inicio = time.monotonic()
    with pytest.raises(grpc.aio.AioRpcError) as e:
        await maquetar(canal, peticion(datos_de_octubre()), timeout=10)

    assert e.value.code() is grpc.StatusCode.RESOURCE_EXHAUSTED
    assert time.monotonic() - inicio < 0.5  # no espera su turno: se descarta (y quien llama decide)
    suelta.set()
    assert (await primera)[0] == b"%PDF-1.7 fake"  # la que estaba en curso termina bien


async def test_la_salud_del_servidor_y_del_servicio(arrancar):
    canal = await arrancar(GeneradorFake())
    salud = health_pb2_grpc.HealthStub(canal)
    for nombre in ("", SERVICIO):
        r = await salud.Check(health_pb2.HealthCheckRequest(service=nombre), timeout=2)
        assert r.status == health_pb2.HealthCheckResponse.SERVING
    assert SERVICIO == "gastos.maquetador.v1.MaquetadorService"


async def listar_servicios(canal, metadata=AUTORIZADO) -> list[str]:
    llamada = reflection_pb2_grpc.ServerReflectionStub(canal).ServerReflectionInfo(
        iter([reflection_pb2.ServerReflectionRequest(list_services="")]), timeout=2, metadata=metadata
    )
    async for respuesta in llamada:
        return sorted(s.name for s in respuesta.list_services_response.service)


async def test_sin_reflection_por_defecto(arrancar):
    canal = await arrancar(GeneradorFake())
    with pytest.raises(grpc.aio.AioRpcError) as e:
        await listar_servicios(canal)
    assert e.value.code() is grpc.StatusCode.UNIMPLEMENTED


async def test_con_reflection_en_desarrollo(arrancar):
    canal = await arrancar(GeneradorFake(), reflection=True)
    assert await listar_servicios(canal) == [
        "gastos.maquetador.v1.MaquetadorService",
        "grpc.health.v1.Health",
        "grpc.reflection.v1alpha.ServerReflection",
    ]


# ── Quién llama (módulo 119): un JWT de servicio, con cada comprobación de RFC 9068 §4 ──
def sin_firma() -> str:
    return token(alg="none")


def hs256_con_la_publica() -> str:
    """La confusión de algoritmos: un HS256 «firmado» con algo que tiene cualquiera (la clave pública del JWKS). No
    llega ni a comprobarse la firma: HS256 no está en la lista blanca."""
    return token(alg="HS256", clave=jwks()["keys"][0]["n"])  # el módulo de la pública: lo publica el JWKS


@pytest.mark.parametrize(
    "metadata",
    [
        None,
        (("authorization", "Bearer no-es-un-jwt"),),
        (("authorization", token()),),  # sin «Bearer»
        (("authorization", f"Bearer {sin_firma()}"),),
        (("authorization", f"Bearer {hs256_con_la_publica()}"),),
        autorizado(typ="JWT"),  # un ID token: firmado con la misma clave, pero no es un access token
        autorizado(aud="https://estadisticas.gastos.internal"),  # un token para otro servicio
        autorizado(iss="https://otro.example.com/oauth"),
        autorizado(vida=-60),  # caducado (más allá del margen)
        autorizado(clave=nueva_clave()),  # firmado con otra clave, con el kid de la buena
        autorizado(kid="otra"),  # un kid que el JWKS no tiene
        autorizado(client_id=None),  # sin un claim obligatorio de RFC 9068
    ],
    ids=[
        "sin-metadata",
        "no-es-un-jwt",
        "sin-bearer",
        "alg-none",
        "hs256-con-la-publica",
        "id-token-typ",
        "otra-audiencia",
        "otro-emisor",
        "caducado",
        "otra-clave",
        "kid-desconocido",
        "sin-client-id",
    ],
)
async def test_sin_un_token_de_servicio_valido_unauthenticated_y_ni_se_maqueta(arrancar, metadata):
    generador = GeneradorFake()
    canal = await arrancar(generador)

    with pytest.raises(grpc.aio.AioRpcError) as e:
        await maquetar(canal, peticion(datos_de_octubre()), metadata=metadata, timeout=5)

    assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED and generador.llamadas == []
    assert e.value.details() in ("Falta el token de servicio", "El token de servicio no vale")  # sin el motivo


async def test_un_token_sin_el_scope_permission_denied(arrancar):
    generador = GeneradorFake()
    canal = await arrancar(generador)
    with pytest.raises(grpc.aio.AioRpcError) as e:
        await maquetar(
            canal, peticion(datos_de_octubre()), metadata=autorizado(scope="estadisticas:informes"), timeout=5
        )
    assert e.value.code() is grpc.StatusCode.PERMISSION_DENIED and generador.llamadas == []
    assert e.value.details() == "Falta el scope maquetador:maquetar"


async def test_con_el_token_maqueta(arrancar):
    canal = await arrancar(GeneradorFake(b"%PDF-1.7 autorizado"))
    assert await maquetar(canal, peticion(datos_de_octubre()), timeout=5) == (b"%PDF-1.7 autorizado", 1)
    metadata = (("authorization", "bearer " + token()),)  # RFC 6750: el esquema, en mayúsculas o minúsculas
    assert await maquetar(canal, peticion(datos_de_octubre()), metadata=metadata, timeout=5)


async def test_sin_el_jwks_y_sin_claves_conocidas_unavailable(arrancar):
    """No poder comprobar no es «no vale»: UNAVAILABLE (quien llama reintenta o abre su circuito), no
    UNAUTHENTICATED."""

    class SinRed:
        def clave(self, _token):
            raise jwt.PyJWKClientConnectionError("sin red")

    canal = await arrancar(GeneradorFake(), claves=SinRed())
    with pytest.raises(grpc.aio.AioRpcError) as e:
        await maquetar(canal, peticion(datos_de_octubre()), timeout=5)
    assert e.value.code() is grpc.StatusCode.UNAVAILABLE


async def test_la_salud_no_pide_token(arrancar):
    """La consulta el healthcheck de Docker (maquetador/salud.py), que no tiene credenciales."""
    canal = await arrancar(GeneradorFake())
    r = await health_pb2_grpc.HealthStub(canal).Check(health_pb2.HealthCheckRequest(service=""), timeout=2)
    assert r.status == health_pb2.HealthCheckResponse.SERVING


async def test_reflection_pide_un_token_pero_no_el_scope(arrancar):
    canal = await arrancar(GeneradorFake(), reflection=True)
    with pytest.raises(grpc.aio.AioRpcError) as e:
        await listar_servicios(canal, metadata=None)
    assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED
    assert len(await listar_servicios(canal, metadata=autorizado(scope="estadisticas:informes"))) == 3


async def test_ejercicio_2_el_campo_nuevo_y_un_cliente_que_no_lo_conoce(arrancar):
    """zona_horaria (el campo 3): con él, el pie en esa zona; sin él (lo que manda un cliente del contrato anterior),
    la del servicio. El mismo servidor atiende a los dos."""
    canal = await arrancar(GeneradorWeasyPrint())
    p = peticion(datos_de_octubre())
    p.zona_horaria = "America/Los_Angeles"
    con_zona, _ = await maquetar(canal, p, timeout=10)
    sin_zona, _ = await maquetar(canal, peticion(datos_de_octubre()), timeout=10)

    assert "Generado el 31 de octubre de 2026 a las 23:00." in texto_pdf(con_zona)
    assert "Generado el 1 de noviembre de 2026 a las 07:00." in texto_pdf(sin_zona)
