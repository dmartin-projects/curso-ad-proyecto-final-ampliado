"""La subida del PDF (módulo 122): solo a las URL permitidas, y qué fallos se reintentan aquí."""

import httpx
import pytest

from maquetador.domain.exceptions.entrega_no_permitida_exception import EntregaNoPermitidaException
from maquetador.domain.exceptions.subida_fallida_exception import SubidaFallidaException
from maquetador.infrastructure.entrega.subida_por_http import SubidaPorHttp, permitida

BASE = "https://gastos-archivos.s3.eu-west-1.amazonaws.com/informes/"


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data/",  # el IMDS (SSRF)
        "https://gastos-archivos.s3.eu-west-1.amazonaws.com.evil.com/informes/x.pdf",  # el host, exacto
        "http://gastos-archivos.s3.eu-west-1.amazonaws.com/informes/x.pdf",  # el esquema, también
        "https://gastos-archivos.s3.eu-west-1.amazonaws.com/otra-cosa/x.pdf",  # fuera del prefijo
        "https://gastos-archivos.s3.eu-west-1.amazonaws.com/informes/../tickets/x.pdf",  # ni con «..»
        "https://alguien@gastos-archivos.s3.eu-west-1.amazonaws.com/informes/x.pdf",  # ni con usuario
    ],
)
def test_lo_que_no_es_del_almacenamiento_no_se_permite(url):
    assert not permitida(url, (BASE,))
    with pytest.raises(EntregaNoPermitidaException):
        SubidaPorHttp((BASE,)).subir(url, b"%PDF")


def test_sin_lista_no_se_sube_a_ningun_sitio():
    assert not permitida(BASE + "x.pdf", ())


def _con(respuesta):
    return httpx.Client(transport=httpx.MockTransport(respuesta))


def test_sube_con_el_content_type_de_la_firma():
    vistas = []

    def responder(peticion):
        vistas.append((peticion.method, peticion.headers["content-type"], peticion.content))
        return httpx.Response(200)

    SubidaPorHttp((BASE,), cliente=_con(responder)).subir(BASE + "x.pdf?X-Amz-Signature=abc", b"%PDF-1.7")
    assert vistas == [("PUT", "application/pdf", b"%PDF-1.7")]


@pytest.mark.parametrize(("codigo", "aqui"), [(503, True), (429, True), (403, False), (301, False)])
def test_que_se_reintenta_aqui_y_que_no(codigo, aqui):
    with pytest.raises(SubidaFallidaException) as e:
        SubidaPorHttp((BASE,), cliente=_con(lambda _: httpx.Response(codigo))).subir(BASE + "x.pdf", b"%PDF")
    assert e.value.aqui is aqui


def test_la_red_se_reintenta_aqui():
    def caida(_):
        raise httpx.ConnectError("sin red")

    with pytest.raises(SubidaFallidaException) as e:
        SubidaPorHttp((BASE,), cliente=_con(caida)).subir(BASE + "x.pdf", b"%PDF")
    assert e.value.aqui and "ConnectError" in e.value.motivo
