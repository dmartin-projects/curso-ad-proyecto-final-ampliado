"""Módulo 100b, ejercicios: buscar por tipo de documento, el tope de documentos por hogar y reindexar en la cola."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command

from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.vo.lector import Lector
from asistente.tests.documentos import muestras
from asistente.tests.documentos.casa_con_documentos import ANA, HOGAR, CasaConDocumentos
from core.domain.exceptions.validacion_exception import ValidacionException

G, F = TipoDeDocumento.GARANTIA, TipoDeDocumento.FACTURA


# ── 1. Por tipo ──
def test_1_la_garantia_y_no_la_factura_de_la_lavadora():
    casa = CasaConDocumentos()
    garantia = casa.subir_e_indexar(ANA, "Lavadora Bosch: tres años de garantía.", nombre="Lavadora", tipo=G)
    factura = casa.subir_e_indexar(ANA, "Lavadora Bosch: 549 euros, pagado con tarjeta.", nombre="Lavadora", tipo=F)
    lector = Lector(HOGAR, ANA)
    assert {p.documento_id for p in casa.buscador.buscar(lector, "lavadora bosch").pasajes} == {garantia, factura}
    assert {p.documento_id for p in casa.buscador.buscar(lector, "lavadora bosch", G).pasajes} == {garantia}


def test_1_el_tipo_es_opcional_y_solo_los_que_hay():
    from asistente.application.tools.buscar_en_documentos_tool import BuscarEnDocumentosTool

    esquema = BuscarEnDocumentosTool.Argumentos.model_json_schema()
    assert "tipo" not in esquema.get("required", [])
    assert BuscarEnDocumentosTool.Argumentos.model_validate_json('{"pregunta": "luz", "tipo": "contrato"}').tipo
    with pytest.raises(ValueError):
        BuscarEnDocumentosTool.Argumentos.model_validate_json('{"pregunta": "luz", "tipo": "nómina"}')


@pytest.mark.django_db
def test_1_en_postgres_con_el_tipo_del_documento(hogar_con_roles, cliente, django_capture_on_commit_callbacks):
    from asistente.infrastructure import container

    hogar, roles = hogar_con_roles
    for nombre, texto, tipo in [
        ("g.txt", b"Garantia de la lavadora: tres anos.", "garantia"),
        ("f.txt", b"Factura de la lavadora: 549 euros.", "factura"),
    ]:
        with django_capture_on_commit_callbacks(execute=True):
            cliente(roles["miembro"]).post(
                f"/api/v1/hogares/{hogar.pk}/asistente/documentos/",
                {"archivo": SimpleUploadedFile(nombre, texto), "tipo": tipo},
                format="multipart",
            )
    pasajes = container.buscador_de_documentos().buscar(Lector(hogar.pk, roles["miembro"].pk), "lavadora", G).pasajes
    assert [p.texto for p in pasajes] == ["Garantia de la lavadora: tres anos."]


# ── 2. El tope ──
def test_2_el_tope_de_documentos_por_hogar():
    casa = CasaConDocumentos()
    casa.subir_.max_documentos = 2
    casa.subir(ANA, "uno")
    casa.subir(ANA, "dos", privado=True)  # los privados también cuentan
    assert casa.subir(ANA, "uno").repetido  # el mismo otra vez no es uno más: no salta
    with pytest.raises(ValidacionException, match="ya tiene 2 documentos") as e:
        casa.subir(ANA, "tres")
    assert e.value.campo == "archivo" and len(casa.almacen.archivos) == 2


# ── 3. En la cola ──
@pytest.mark.django_db
def test_3_reindexar_en_la_cola(hogar_con_roles, cliente, django_capture_on_commit_callbacks, monkeypatch):
    hogar, roles = hogar_con_roles
    with django_capture_on_commit_callbacks(execute=True):
        cliente(roles["miembro"]).post(
            f"/api/v1/hogares/{hogar.pk}/asistente/documentos/",
            {"archivo": SimpleUploadedFile("c.pdf", muestras.pdf_con_tabla())},
            format="multipart",
        )
    encolados = []
    monkeypatch.setattr(
        "asistente.infrastructure.messaging.programador_de_indexado_celery.current_app.tasks",
        {"asistente.tasks.indexar_documento": type("T", (), {"delay": lambda *a: encolados.append(a)})},
    )
    salida = io.StringIO()
    with django_capture_on_commit_callbacks(execute=True):
        call_command("reindexar_documentos", "--en-la-cola", stdout=salida)
    assert salida.getvalue() == "1 documentos en la cola.\n" and len(encolados) == 1
    with pytest.raises(CommandError, match="incremental"):
        call_command("reindexar_documentos", "--en-la-cola", "--reconstruir")
