# maquetador/infrastructure/pdf/generador_en_procesos.py — IGeneradorDePdf en un pool de procesos (módulo 118)
#
# Maquetar es CPU (el layout de WeasyPrint, en buena parte Python): con hilos, el GIL deja hacer un PDF a la vez. Cada
# PDF va a un proceso del pool, y el servidor gRPC sigue atendiendo (health checks, RESOURCE_EXHAUSTED…) mientras.
#
# Los procesos se crean con "spawn" (un intérprete nuevo), no con fork: el proceso que los crea es el servidor gRPC, y
# gRPC no admite fork en el lado del servidor (doc/fork_support.md: solo clientes, y con condiciones).
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from multiprocessing import get_context

from maquetador.application.ports.i_generador_de_pdf import IGeneradorDePdf
from maquetador.domain.enums.idioma import Idioma
from maquetador.domain.vo.datos_del_informe import DatosDelInforme
from maquetador.infrastructure.pdf.generador_weasyprint import GeneradorWeasyPrint


def _pdf(datos: DatosDelInforme, idioma: Idioma, generado: datetime) -> bytes:
    return GeneradorWeasyPrint().pdf(datos, idioma, generado)  # en el proceso hijo: los datos llegan con pickle


def _calentar() -> None:
    import weasyprint  # noqa: F401 — lo que más tarda la primera vez (Pango, fuentes): mejor al arrancar


class GeneradorEnProcesos(IGeneradorDePdf):
    def __init__(self, procesos: int):
        self.procesos = procesos
        self.pool = ProcessPoolExecutor(max_workers=procesos, mp_context=get_context("spawn"))

    def pdf(self, datos: DatosDelInforme, idioma: Idioma, generado: datetime) -> bytes:
        return self.pool.submit(_pdf, datos, idioma, generado).result()  # espera en un hilo, no en el event loop

    def calentar(self) -> None:
        for futuro in [self.pool.submit(_calentar) for _ in range(self.procesos)]:
            futuro.result()

    def cerrar(self) -> None:
        self.pool.shutdown(cancel_futures=True)
