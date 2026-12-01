"""Módulo 100b, con Groq de verdad (gpt-oss-120b, grabado en un cassette): una pregunta sobre un contrato subido, con la
búsqueda, las citas y lo privado de otro que no aparece.

    GROQ_API_KEY=… uv run pytest asistente/tests/documentos/test_documentos_con_groq.py --record-mode=once -s

Los documentos son de texto: lo que se prueba aquí es el modelo (que busque, que cite, que no vea lo ajeno), no el
extractor de PDF (eso es test_extraer_texto.py), y así no hace falta nada instalado en el sistema. Los ids de los
documentos van en las citas («D41·p1») y, por tanto, en la petición: se fijan (la secuencia empieza en 41) para que
coincida byte a byte con la grabada. Sin cassette ni clave, se salta (no hay nada que reproducir)."""

from pathlib import Path

import pytest
from django.db import connection

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import IndexarDocumentoInputDTO
from asistente.application.subir_documento_use_case.dtos.subir_documento_input_dto import SubirDocumentoInputDTO
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.services.citas import citas_de
from asistente.infrastructure import container
from asistente.tests.infrastructure.test_chat_con_groq import preguntar
from conftest import MembresiaFactory, UsuarioFactory
from core.domain.enums.rol import Rol
from core.domain.vo.actor import Actor

CASSETTE = (
    Path(__file__).parent / "cassettes" / "test_documentos_con_groq" / "test_groq_una_pregunta_sobre_el_contrato.yaml"
)
pytestmark = [
    pytest.mark.vcr,
    pytest.mark.usefixtures("clave"),
    pytest.mark.django_db,
    # sin cassette, solo si se está grabando (--record-mode=once): tener GROQ_API_KEY en el .env no basta
    pytest.mark.skipif(
        "not CASSETTE.exists() and config.getoption('--record-mode') in (None, 'none')",
        reason="sin cassette: grábalo con GROQ_API_KEY y --record-mode=once",
    ),
]


CONTRATO = """Contrato de suministro eléctrico. Titular: Hogar de prueba. Tarifa 2.0TD con discriminación horaria.

| Periodo | Precio de la energía |
| Punta | 0,182 EUR/kWh |
| Llano | 0,128 EUR/kWh |
| Valle | 0,089 EUR/kWh |

Permanencia: doce meses. Si se cancela antes, una penalización del 5 % de lo que quede."""


def subir(hogar, usuario, contenido: bytes, nombre: str, privado: bool = False) -> int:
    r = container.subir_documento().ejecutar(
        SubirDocumentoInputDTO(
            hogar.pk,
            Actor(usuario.pk, Rol.ADMIN),
            nombre,
            "text/plain",
            contenido,
            TipoDeDocumento.CONTRATO,
            VisibilidadDeDocumento.PRIVADO if privado else VisibilidadDeDocumento.HOGAR,
        )
    )
    container.indexar_documento().ejecutar(IndexarDocumentoInputDTO(hogar.pk, r.documento.id))  # sin esperar al worker
    return r.documento.id


def test_groq_una_pregunta_sobre_el_contrato(casa):
    ana, hogar = casa
    luis = UsuarioFactory(email="luis@example.com", nombre="Luis")
    MembresiaFactory(hogar=hogar, usuario=luis, rol="miembro")
    with connection.cursor() as c:  # ids fijos (41, 42): van en las citas, y las citas en la petición
        c.execute("select setval(pg_get_serial_sequence('asistente_documentodelhogar', 'id'), 41, false)")
    contrato = subir(hogar, ana, CONTRATO.encode(), "Contrato de la luz")
    subir(hogar, luis, "Nómina de Luis. Salario bruto: 2.400 euros al mes.".encode(), "Nómina", privado=True)

    salida = preguntar(casa, "¿Cuánto nos cobran el kWh en valle y cuánto dura la permanencia del contrato de la luz?")

    assert "tool: Buscando en vuestros documentos" in salida
    citas = set(citas_de(salida))
    assert citas and citas <= {f"D{contrato}·p1"}  # solo del contrato (un texto: una página)
    assert "0,089" in salida and "Nómina" not in salida and "2.400" not in salida
