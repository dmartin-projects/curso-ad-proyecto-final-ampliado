"""MaquetadorGrpc contra un servidor gRPC de verdad (módulo 118): el mensaje que manda, el deadline, qué se reintenta
y qué no, el circuit breaker y los canales después del fork."""

import socket
import subprocess
import sys
import time
from datetime import date
from decimal import Decimal

import grpc
import pytest
from django.core.cache import cache

from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio
from core.tests import pki
from core.tests.fakes.tokens_de_servicio_fake import TokensDeServicioFake
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.domain.read_models.datos_del_informe import (
    CategoriaDelInforme,
    DatosDelInforme,
    MovimientoDelInforme,
    PresupuestoDelInforme,
    ResumenDelInforme,
)
from informes.infrastructure.grpc import maquetador_grpc
from informes.infrastructure.grpc.maquetador_grpc import MaquetadorGrpc
from informes.tests.infrastructure.grpc.servidor_de_prueba import arrancar

MAQUETADOR = "https://maquetador.gastos.internal"
U, D, X = grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.RESOURCE_EXHAUSTED


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()  # el estado del circuito vive en la caché


@pytest.fixture
def servidor():
    s, servicer, destino = arrancar()
    yield servicer, destino
    s.stop(None)


def adapter(destino, *, timeout=5.0, umbral=5, tokens=None, tls=None) -> MaquetadorGrpc:
    circuito = CircuitBreaker(
        f"maquetador:{destino}", umbral=umbral, enfriamiento=30, cuentan=(MaquetadorNoDisponibleException,)
    )
    tokens = tokens or TokensDeServicioFake()
    tls = tls or TlsDeServicio(pki.directorio() / "backend")
    return MaquetadorGrpc(destino, timeout=timeout, circuito=circuito, tokens=tokens, audiencia=MAQUETADOR, tls=tls)


def datos() -> DatosDelInforme:
    resumen = ResumenDelInforme(
        mes=date(2026, 10, 1),
        gastos=Decimal("1254.50"),
        ingresos=Decimal("2E+3"),  # un Decimal con exponente: viaja como "2000"
        balance=Decimal("745.50"),
        variacion=None,
        por_categoria=(CategoriaDelInforme("Comida", "#1e88e5", Decimal("1234.50"), Decimal("98.4")),),
        presupuestos=(PresupuestoDelInforme("Comida", Decimal("1000"), Decimal("1234.50"), 123),),
    )
    movimientos = (
        MovimientoDelInforme(date(2026, 10, 2), "Muebles", "Común", Decimal("-1234.50"), "Comida"),
        MovimientoDelInforme(date(2026, 10, 5), "Cine", "Común", Decimal("-20"), None),
    )
    return DatosDelInforme(hogar="Casa", resumen=resumen, movimientos=movimientos)


def test_manda_los_datos_tipados_y_junta_los_trozos(servidor):
    servicer, destino = servidor

    assert adapter(destino).pdf(datos(), "en") == b"%PDF-1.7 de prueba"

    (p,) = servicer.peticiones
    assert p.idioma == "en" and p.datos.hogar == "Casa" and p.zona_horaria == ""
    r = p.datos.resumen
    assert (r.mes.anio, r.mes.mes, r.mes.dia) == (2026, 10, 1)
    assert (r.gastos.valor, r.ingresos.valor) == ("1254.50", "2000")  # texto exacto, nunca un double
    assert not r.HasField("variacion")  # None: el campo no va (no es un 0)
    assert r.presupuestos[0].porcentaje == 123 and r.por_categoria[0].color == "#1e88e5"
    assert p.datos.movimientos[0].categoria == "Comida"
    assert not p.datos.movimientos[1].HasField("categoria")  # optional: None no es ""


def test_modulo_119_las_estadisticas_viajan_en_los_campos_nuevos(servidor):
    from dataclasses import replace

    from informes.tests.fakes.estadisticas_fake import estadisticas_de_octubre

    servicer, destino = servidor
    adapter(destino).pdf(replace(datos(), estadisticas=estadisticas_de_octubre()))
    adapter(destino).pdf(replace(datos(), estadisticas_no_disponibles=True))
    adapter(destino).pdf(datos())

    con, no_disponibles, sin = (p.datos for p in servicer.peticiones)
    assert [(m.mes.mes, m.gastos.valor) for m in con.estadisticas.tendencia][-1] == (10, "1254.50")
    assert (con.estadisticas.dia_de_mas_gasto.dia, con.estadisticas.dia_de_mas_gasto.gasto_medio.valor) == (5, "72.30")
    assert not no_disponibles.HasField("estadisticas") and no_disponibles.estadisticas_no_disponibles
    assert not sin.HasField("estadisticas") and not sin.estadisticas_no_disponibles  # como el Django del 118


def test_el_deadline_viaja_con_la_llamada(servidor):
    servicer, destino = servidor
    adapter(destino, timeout=4.0).pdf(datos())
    # el servidor sabe cuánto le queda a quien espera (unos milisegundos de holgura: los relojes de los dos lados)
    assert 3.0 < servicer.deadlines[0] <= 4.1


def test_unavailable_se_reintenta_y_acaba_bien(servidor):
    """retryPolicy de la service config: UNAVAILABLE (casi siempre, no llegó a empezar; y maquetar es idempotente),
    hasta 3 intentos con backoff."""
    servicer, destino = servidor
    servicer.fallos = [U, U]

    assert adapter(destino).pdf(datos()) == b"%PDF-1.7 de prueba"
    assert len(servicer.peticiones) == 3  # dos UNAVAILABLE y la buena: el que llama solo ve la buena


def test_unavailable_tres_veces_es_maquetador_no_disponible(servidor):
    servicer, destino = servidor
    servicer.fallos = [U, U, U, U]

    with pytest.raises(MaquetadorNoDisponibleException) as e:
        adapter(destino).pdf(datos())
    assert e.value.motivo.endswith("UNAVAILABLE") and len(servicer.peticiones) == 3  # maxAttempts: 3


@pytest.mark.parametrize("codigo", [X, D])
def test_resource_exhausted_y_deadline_no_se_reintentan(servidor, codigo):
    servicer, destino = servidor
    servicer.fallos = [codigo, codigo]

    with pytest.raises(MaquetadorNoDisponibleException):
        adapter(destino).pdf(datos())
    assert len(servicer.peticiones) == 1


def test_un_deadline_que_vence_esperando(servidor):
    servicer, destino = servidor
    servicer.tarda = 1.0

    inicio = time.monotonic()
    with pytest.raises(MaquetadorNoDisponibleException) as e:
        adapter(destino, timeout=0.3).pdf(datos())
    assert e.value.motivo.endswith("DEADLINE_EXCEEDED") and time.monotonic() - inicio < 0.9


def test_un_dato_que_no_vale_no_es_falta_de_disponibilidad(servidor):
    """INVALID_ARGUMENT: un error del contrato o de los datos. Ni se reintenta ni abre el circuito: un 500."""
    servicer, destino = servidor
    servicer.fallos = [grpc.StatusCode.INVALID_ARGUMENT] * 3
    a = adapter(destino, umbral=2)

    for _ in range(3):
        with pytest.raises(grpc.RpcError) as e:
            a.pdf(datos())
        assert e.value.code() is grpc.StatusCode.INVALID_ARGUMENT
    assert len(servicer.peticiones) == 3 and not a.circuito.abierto


def puerto_cerrado() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{s.getsockname()[1]}"  # al salir del with, nadie escucha ahí


def test_sin_servidor_el_circuito_se_abre_y_deja_de_llamar():
    destino = puerto_cerrado()
    a = adapter(destino, umbral=2)
    for _ in range(2):
        with pytest.raises(MaquetadorNoDisponibleException):
            a.pdf(datos())  # UNAVAILABLE, con sus reintentos
    assert a.circuito.abierto

    inicio = time.monotonic()
    with pytest.raises(MaquetadorNoDisponibleException) as e:
        a.pdf(datos())
    assert e.value.motivo.endswith("circuito abierto") and time.monotonic() - inicio < 0.05  # ni lo intenta


def test_el_circuito_es_por_destino(servidor):
    _, destino = servidor
    caido = adapter(puerto_cerrado(), umbral=1)
    with pytest.raises(MaquetadorNoDisponibleException):
        caido.pdf(datos())
    assert caido.circuito.abierto
    assert adapter(destino).pdf(datos()) == b"%PDF-1.7 de prueba"  # el otro destino, con su circuito cerrado


# Un proceso nuevo, como el principal de un worker de Celery prefork: importa Django y el adapter (sin abrir ningún
# canal) y crea sus hijos con fork; cada hijo llama al maquetador con su propio canal.
PREFORK = """
import multiprocessing, sys
import django
django.setup()
from informes.tests.infrastructure.grpc.test_maquetador_grpc import adapter, datos

def hijo(cola):
    cola.put(adapter(sys.argv[1]).pdf(datos()))

if __name__ == "__main__":
    contexto = multiprocessing.get_context("fork")
    cola = contexto.Queue()
    hijos = [contexto.Process(target=hijo, args=(cola,)) for _ in range(3)]
    for h in hijos:
        h.start()
    for h in hijos:
        h.join(timeout=20)
    print([cola.get(timeout=1) for _ in hijos], [h.exitcode for h in hijos])
"""


def test_los_canales_se_crean_despues_del_fork(servidor):
    _, destino = servidor
    r = subprocess.run(
        [sys.executable, "-c", PREFORK, destino], capture_output=True, text=True, timeout=60, env=pki.entorno()
    )
    assert r.stdout.strip() == "[b'%PDF-1.7 de prueba', b'%PDF-1.7 de prueba', b'%PDF-1.7 de prueba'] [0, 0, 0]", (
        r.stderr
    )


def test_un_proceso_nuevo_no_usa_los_canales_del_padre(servidor, monkeypatch):
    _, destino = servidor
    tls = TlsDeServicio(pki.directorio() / "backend")
    canales = maquetador_grpc.Canales()
    canales.stub(destino, tls)
    canal = canales._canales[(destino, tls.directorio)]
    canales.stub(destino, tls)
    assert canales._canales[(destino, tls.directorio)] is canal  # el mismo proceso: el mismo canal
    monkeypatch.setattr(maquetador_grpc.os, "getpid", lambda: -1)  # como si fuera el hijo de un fork
    canales.stub(destino, tls)
    assert canales._canales[(destino, tls.directorio)] is not canal


# ── Quién llama (módulo 119): el token de servicio ──
def test_cada_llamada_lleva_el_token_de_servicio_tambien_los_reintentos(servidor):
    servicer, destino = servidor
    servicer.fallos = [U, U]
    tokens = TokensDeServicioFake()
    adapter(destino, tokens=tokens).pdf(datos())
    assert servicer.autorizaciones == ["Bearer token-1"] * 3
    assert tokens.pedidos == [(MAQUETADOR, frozenset({"maquetador:maquetar"}))]  # su audiencia y su scope


def test_un_token_rechazado_se_tira_y_se_repite_una_vez_con_otro(servidor):
    servicer, destino = servidor
    servicer.rechaza = {"Bearer token-1"}
    tokens = TokensDeServicioFake()
    assert adapter(destino, tokens=tokens).pdf(datos()) == b"%PDF-1.7 de prueba"
    assert servicer.autorizaciones == ["Bearer token-1", "Bearer token-2"] and tokens.descartados == ["token-1"]


def test_rechazado_dos_veces_es_un_error_de_configuracion(servidor):
    """Otro emisor, otra audiencia, otra clave en los dos lados: con un token nuevo tampoco. Ni se reintenta más ni
    abre el circuito (un 500 que hay que mirar)."""
    servicer, destino = servidor
    servicer.rechaza = {"Bearer token-1", "Bearer token-2"}
    a = adapter(destino, umbral=1)

    with pytest.raises(grpc.RpcError) as e:
        a.pdf(datos())

    assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED and len(servicer.peticiones) == 2
    assert not a.circuito.abierto


def test_sin_token_de_servicio_el_maquetador_no_esta_disponible(servidor):
    servicer, destino = servidor
    tokens = TokensDeServicioFake()
    tokens.caido = True
    with pytest.raises(MaquetadorNoDisponibleException) as e:
        adapter(destino, tokens=tokens).pdf(datos())
    assert e.value.motivo.endswith("sin token de servicio")
    assert servicer.peticiones == []  # ni se llama


def test_dos_adapters_al_mismo_destino_cada_uno_con_su_token(servidor):
    """El canal (la conexión TLS) se comparte; el token va en cada llamada (call credentials), no en el canal."""
    servicer, destino = servidor
    uno, otro = TokensDeServicioFake(), TokensDeServicioFake()
    otro.prefijo = "otro"
    adapter(destino, tokens=uno).pdf(datos())
    adapter(destino, tokens=otro).pdf(datos())
    assert servicer.autorizaciones == ["Bearer token-1", "Bearer otro-1"]


# ── Con qué se conecta (módulo 120): mTLS ──
def test_se_conecta_con_el_certificado_de_gastos_backend(servidor):
    servicer, destino = servidor
    adapter(destino).pdf(datos())
    assert servicer.identidades == [["gastos-backend"]]  # lo que ve el servidor en el handshake


@pytest.fixture
def impostor(tmp_path):
    """Un servidor gRPC con el certificado que diga cada test (el cliente lo tiene que rechazar)."""
    abiertos = []

    def _arrancar(**como):
        s, servicer, destino = arrancar(pki.emitir_en(tmp_path / str(len(abiertos)), **como))
        abiertos.append(s)
        return servicer, destino

    yield _arrancar
    for s in abiertos:
        s.stop(None)


@pytest.mark.parametrize(
    "como",
    [
        {"identidad": "maquetador", "de": "otra"},  # su nombre, pero de otra CA
        {"identidad": "maquetador", "caducado": True},  # de la CA, pero vencido
        {"identidad": "estadisticas-interno", "desarrollo": False},  # válido, pero de otro servicio (otro nombre)
    ],
    ids=["otra-ca", "caducado", "otro-nombre"],
)
def test_no_habla_con_un_servidor_que_no_es_el_maquetador(impostor, como):
    """El cliente también comprueba al servidor: el token no sale hacia un impostor. Para el adapter es «no está»
    (UNAVAILABLE: el handshake no termina), y el impostor no recibe ninguna llamada."""
    if como.get("de") == "otra":
        como["de"] = pki.script().crear_ca("Otra CA (un atacante)")
    servicer, destino = impostor(**como)

    with pytest.raises(MaquetadorNoDisponibleException) as e:
        adapter(destino).pdf(datos())

    assert e.value.motivo.endswith("UNAVAILABLE") and servicer.peticiones == []


def test_no_habla_con_un_servidor_sin_tls():
    s, servicer, destino = arrancar(sin_tls=True)
    try:
        with pytest.raises(MaquetadorNoDisponibleException):
            adapter(destino).pdf(datos())
    finally:
        s.stop(None)
    assert servicer.peticiones == []


def test_grpc_no_manda_el_token_por_un_canal_sin_tls():
    """Lo que hace imposible un descuido: call credentials sobre un canal sin TLS, y la llamada ni sale."""
    from informes.infrastructure.grpc import credenciales
    from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
    from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc

    s, servicer, destino = arrancar(sin_tls=True)
    try:
        with grpc.insecure_channel(destino) as canal, pytest.raises(grpc.RpcError) as e:
            llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(
                pb.MaquetarInformeRequest(), timeout=3, credentials=credenciales.de_la_llamada(lambda: "Bearer x")
            )
            list(llamada)
    finally:
        s.stop(None)
    assert e.value.code() is grpc.StatusCode.UNAUTHENTICATED and "security level" in e.value.details()
    assert servicer.peticiones == []


def test_sin_el_certificado_de_gastos_backend_no_se_monta(settings, tmp_path):
    from django.core.exceptions import ImproperlyConfigured

    from informes.infrastructure import container

    settings.INFORMES_MAQUETADOR = "grpc"
    settings.GASTOS_BACKEND_TLS_DIR = str(tmp_path)
    with pytest.raises(ImproperlyConfigured, match="faltan ca.crt, tls.crt, tls.key"):
        container.maquetador()
    settings.GASTOS_BACKEND_TLS_DIR = ""
    with pytest.raises(ImproperlyConfigured, match="GASTOS_BACKEND_TLS_DIR"):
        container.maquetador()
