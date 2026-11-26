"""Ejercicio 2 del 120: cambiar de CA sin cortes, con las dos CA en el ca.crt de confianza durante la rotación.

Los tres pasos del runbook, con el servidor de verdad y clientes de cada CA:
1. todos confían en las dos (la vieja sigue firmando);
2. se firma con la nueva (unos servicios ya tienen el certificado nuevo y otros aún el viejo: se entienden);
3. se retira la vieja (lo que aún tuviera un certificado de ella deja de conectar)."""

import grpc
import pytest

from maquetador.ajustes import Ajustes
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.infrastructure.grpc.servidor import crear_servidor
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.conftest import EMISOR, GENERADO, ca, validador
from tests.infrastructure.grpc.conftest import maquetar
from tests.infrastructure.grpc.peticion import peticion

VIEJA, NUEVA = ca.crear_ca("Gastos CA interna (2026)"), ca.crear_ca("Gastos CA interna (2031)")
PEM = {"vieja": ca.pem_certificado(VIEJA.certificado), "nueva": ca.pem_certificado(NUEVA.certificado)}


def confianza(*cuales: str) -> bytes:
    return b"".join(PEM[c] for c in cuales)


async def servidor(tmp_path, firma, *confia):
    """El maquetador con su certificado de `firma` y las CA de `confia` en su ca.crt. Devuelve el puerto."""
    autoridad = VIEJA if firma == "vieja" else NUEVA
    ca.guardar([ca.emitir(autoridad, ca.SERVICIOS["maquetador"], desarrollo=True)], confianza(*confia), tmp_path)
    a = Ajustes(
        _env_file=None,
        direccion="127.0.0.1:0",
        direccion_salud="127.0.0.1:0",
        tls_dir=tmp_path / "maquetador",
        emisor=EMISOR,
        jwks_url="http://as.test/jwks",
        tiempo_minimo=0.0,
    )
    caso = MaquetarInformeUseCase(generador=GeneradorFake(b"%PDF"), reloj=RelojFake(GENERADO))
    s, _, puertos = crear_servidor(a, lambda: caso, validador())
    await s.start()
    return s, puertos.servicio


async def conecta(puerto, firma, *confia) -> bool:
    """¿Maqueta un gastos-backend con un certificado de `firma` que confía en `confia`?"""
    autoridad = VIEJA if firma == "vieja" else NUEVA
    e = ca.emitir(autoridad, ca.SERVICIOS["gastos-backend"])
    credenciales = grpc.ssl_channel_credentials(
        confianza(*confia), ca.pem_clave(e.clave), ca.pem_certificado(e.certificado)
    )
    async with grpc.aio.secure_channel(f"localhost:{puerto}", credenciales) as canal:
        try:
            return (await maquetar(canal, peticion(datos_de_octubre()), timeout=3))[0] == b"%PDF"
        except grpc.aio.AioRpcError as error:
            assert error.code() is grpc.StatusCode.UNAVAILABLE  # el handshake no termina
            return False


@pytest.mark.parametrize(
    ("paso", "servidor_firma", "confianza_paso", "esperado"),
    [
        # antes: todo de la vieja; un cliente con la nueva no conecta (aún nadie confía en ella)
        ("antes", "vieja", ("vieja",), {"vieja": True, "nueva": False}),
        # 1: todos confían en las dos; los certificados siguen siendo de la vieja (y uno nuevo ya valdría)
        ("1-confiar", "vieja", ("vieja", "nueva"), {"vieja": True, "nueva": True}),
        # 2: el servidor ya tiene el de la nueva; los clientes, unos y otros: todos conectan
        ("2-firmar", "nueva", ("nueva", "vieja"), {"vieja": True, "nueva": True}),
        # 3: fuera la vieja; lo que quedara con un certificado suyo, fuera
        ("3-retirar", "nueva", ("nueva",), {"vieja": False, "nueva": True}),
    ],
    ids=lambda v: v if isinstance(v, str) else None,
)
async def test_los_tres_pasos(tmp_path, paso, servidor_firma, confianza_paso, esperado):
    s, puerto = await servidor(tmp_path, servidor_firma, *confianza_paso)
    try:
        for firma_cliente, conecta_esperado in esperado.items():
            assert await conecta(puerto, firma_cliente, *confianza_paso) is conecta_esperado, (paso, firma_cliente)
    finally:
        await s.stop(None)


def test_emitir_firma_con_la_primera_del_ca_crt(tmp_path, monkeypatch, capsys):
    """El paso 2: `crear.py emitir` con «nueva + vieja» en el ca.crt firma con la nueva y reparte las dos."""
    import io

    (tmp_path / "ca.crt").write_bytes(confianza("nueva", "vieja"))
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(ca.pem_clave(NUEVA.clave))))
    ca.main(["emitir", "--ca-cert", str(tmp_path / "ca.crt"), "--ca-clave", "-", "--salida", str(tmp_path / "out")])
    emitido = ca.x509.load_pem_x509_certificate((tmp_path / "out" / "maquetador" / "tls.crt").read_bytes())
    assert emitido.issuer == NUEVA.certificado.subject
    assert (tmp_path / "out" / "maquetador" / "ca.crt").read_bytes() == confianza("nueva", "vieja")
    with pytest.raises(ValueError, match="no es la del certificado"):  # la clave de la vieja con «nueva» delante
        monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(ca.pem_clave(VIEJA.clave))))
        ca.main(["emitir", "--ca-cert", str(tmp_path / "ca.crt"), "--ca-clave", "-", "--salida", str(tmp_path / "o2")])
