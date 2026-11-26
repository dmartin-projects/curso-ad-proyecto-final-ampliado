# maquetador/infrastructure/entrega/subida_por_http.py — ISubidaDePdf: un PUT a la URL prefirmada (módulo 122)
#
# La URL llega en un mensaje: antes de pedir nada, tiene que empezar por uno de los prefijos permitidos
# (MAQUETADOR_ENTREGAS: el bucket de Django y su prefijo de informes). Sin redirecciones (una respuesta 3xx no lleva a
# otro sitio) y con un tiempo máximo. El Content-Type es el que va en la firma (application/pdf).
from urllib.parse import urlsplit

import httpx

from maquetador.application.ports.i_subida_de_pdf import ISubidaDePdf
from maquetador.domain.exceptions.entrega_no_permitida_exception import EntregaNoPermitidaException
from maquetador.domain.exceptions.subida_fallida_exception import SubidaFallidaException


def permitida(url: str, prefijos: tuple[str, ...]) -> bool:
    """Por prefijo y además por partes: "https://bucket.s3…/informes/" no deja pasar "https://bucket.s3….evil/…" (el
    esquema y el host, exactos) ni "…/informes/../otra" (sin segmentos «..»)."""
    partes = urlsplit(url)
    if ".." in partes.path.split("/") or partes.username or partes.password:
        return False
    for prefijo in prefijos:
        p = urlsplit(prefijo)
        if (partes.scheme, partes.netloc) == (p.scheme, p.netloc) and partes.path.startswith(p.path):
            return True
    return False


class SubidaPorHttp(ISubidaDePdf):
    def __init__(self, prefijos: tuple[str, ...], *, timeout: float = 30.0, cliente: httpx.Client | None = None):
        self.prefijos, self.timeout = prefijos, timeout
        self.cliente = cliente or httpx.Client(timeout=timeout, follow_redirects=False)

    def subir(self, url: str, pdf: bytes) -> None:
        if not permitida(url, self.prefijos):
            host = urlsplit(url).netloc
            raise EntregaNoPermitidaException(f"la URL de subida ({host}) no es de un almacenamiento permitido")
        try:
            respuesta = self.cliente.put(url, content=pdf, headers={"Content-Type": "application/pdf"})
        except httpx.HTTPError as e:  # la red, un timeout: con la misma URL, más tarde
            raise SubidaFallidaException(f"{type(e).__name__}", aqui=True) from None
        if respuesta.status_code >= 500 or respuesta.status_code == 429:
            raise SubidaFallidaException(f"HTTP {respuesta.status_code}", aqui=True)
        if respuesta.status_code >= 300:  # 403: caducada o mal firmada; repetir con ESTA URL no sirve
            raise SubidaFallidaException(f"HTTP {respuesta.status_code}", aqui=False)
