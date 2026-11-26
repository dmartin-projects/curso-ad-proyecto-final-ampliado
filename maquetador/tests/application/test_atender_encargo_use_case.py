"""AtenderEncargoUseCase (módulo 122) con fakes: maquetar con el momento del encargo, subir y contar lo subido."""

import hashlib
from datetime import UTC, datetime

from maquetador.application.atender_encargo_use_case.atender_encargo_use_case import AtenderEncargoUseCase
from maquetador.application.atender_encargo_use_case.dtos.atender_encargo_input_dto import AtenderEncargoInputDTO
from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.application.ports.i_subida_de_pdf import ISubidaDePdf
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.conftest import GENERADO


class SubidaFake(ISubidaDePdf):
    def __init__(self):
        self.subidas = []

    def subir(self, url, pdf):
        self.subidas.append((url, pdf))


def test_maquetar_subir_y_contar():
    generador, subida = GeneradorFake(b"%PDF-1.7 x"), SubidaFake()
    caso = AtenderEncargoUseCase(
        maquetar=MaquetarInformeUseCase(generador=generador, reloj=RelojFake(GENERADO)), subida=subida
    )
    momento = datetime(2026, 11, 1, 6, 0, 5, tzinfo=UTC)
    entrada = AtenderEncargoInputDTO(
        trabajo_id="t", maquetar=MaquetarInformeInputDTO(datos=datos_de_octubre(), momento=momento), url="u", clave="k"
    )

    entregado = caso.ejecutar(entrada)

    assert subida.subidas == [("u", b"%PDF-1.7 x")]
    assert (entregado.clave, entregado.tamano) == ("k", 10)
    assert entregado.sha256 == hashlib.sha256(b"%PDF-1.7 x").hexdigest()
    [(_, _, generado)] = generador.llamadas
    assert generado == momento and generado.tzinfo == GENERADO.tzinfo  # el del encargo, en la zona del servicio
