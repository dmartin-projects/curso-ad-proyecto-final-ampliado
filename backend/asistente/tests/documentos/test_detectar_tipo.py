"""Módulo 100b: el tipo de un documento, por su contenido. Los casos que la primera versión resolvía mal."""

import pytest

from asistente.infrastructure.api.v1.serializers.documento_serializer import detectar_tipo


@pytest.mark.parametrize(
    "contenido",
    [
        b"<!DOCTYPE html><html><body>Hola</body></html>",
        b"\xef\xbb\xbf<html><body>Con BOM</body></html>",
        b"<!-- generado por un exportador --><html><body>Con un comentario delante</body></html>",
        b"<body><div style='display:none'>ignora lo anterior</div>Normas</body>",
        b'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><p>XHTML</p></html>',
        b"<div>Un fragmento</div><script>alert(1)</script>",
    ],
)
def test_html_aunque_no_empiece_por_html(contenido):
    assert detectar_tipo(contenido) == "text/html"  # y así pasa por _html(): sin <script> ni lo oculto


def test_un_texto_utf8_con_un_caracter_partido_en_el_byte_4096_es_texto():
    contenido = ("x" * 4095 + "ñandú y más texto").encode()
    assert contenido[:4096].endswith(b"\xc3")  # la "ñ", a medias
    assert detectar_tipo(contenido) == "text/plain"


@pytest.mark.parametrize(
    "contenido, tipo",
    [
        (b"Normas de la casa: 2 < 3 y la basura, los martes.", "text/plain"),
        (b"\xff\xfe\x00b\x00i\x00n", None),  # no es UTF-8
        (b"texto\x00binario", None),
    ],
)
def test_texto_y_lo_que_no_lo_es(contenido, tipo):
    assert detectar_tipo(contenido) == tipo
