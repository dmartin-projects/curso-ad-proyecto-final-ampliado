"""Peticiones firmadas entre servicios (módulo 86b): cualquier cambio rompe la firma, y una vieja no vale."""

from core.infrastructure.security.firma_de_peticiones import VENTANA, cabeceras, es_valida

AHORA = 1_794_700_000.0
RUTA = "/api/v1/interno/tickets/7/entregar/"


def _valida(c, secreto="s", metodo="POST", ruta=RUTA, cuerpo=b'{"a":1}', ahora=AHORA):
    return es_valida(secreto, c["X-Firma-Momento"], c["X-Firma"], metodo, ruta, cuerpo, ahora=ahora)


def test_la_misma_peticion_vale():
    assert _valida(cabeceras("s", "POST", RUTA, b'{"a":1}', ahora=AHORA))


def test_cambiar_cualquier_parte_rompe_la_firma():
    c = cabeceras("s", "POST", RUTA, b'{"a":1}', ahora=AHORA)
    assert not _valida(c, secreto="otro")
    assert not _valida(c, cuerpo=b'{"a":2}')
    assert not _valida(c, ruta="/api/v1/interno/tickets/8/entregar/")
    assert not _valida(c, metodo="PUT")


def test_una_firma_vieja_no_vale_ni_sin_secreto_entra_nadie():
    c = cabeceras("s", "POST", RUTA, b"", ahora=AHORA - VENTANA - 1)
    assert not _valida(c, cuerpo=b"")
    assert not es_valida("", *cabeceras("", "POST", RUTA, b"", ahora=AHORA).values(), "POST", RUTA, b"", ahora=AHORA)
    assert not es_valida("s", "ayer", "x", "POST", RUTA, b"", ahora=AHORA)
