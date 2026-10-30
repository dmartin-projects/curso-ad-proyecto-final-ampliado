"""Módulo 100b, de punta a punta: la API, la tarea de Celery (eager), el extractor de verdad y el índice en
PostgreSQL. Los ataques de test_permisos.py, aquí por HTTP y con SQL de verdad."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection

from asistente.domain.vo.lector import Lector
from asistente.infrastructure import container
from asistente.infrastructure.database.models.trozo_de_documento_model import TrozoDeDocumento
from asistente.tests.documentos import muestras
from conftest import HogarFactory, MembresiaFactory
from core.infrastructure.signals.red_de_seguridad import escrituras_directas
from hogares.models import Membresia

pytestmark = pytest.mark.django_db


def url(hogar, sufijo=""):
    return f"/api/v1/hogares/{hogar.pk}/asistente/documentos/{sufijo}"


@pytest.fixture
def subir(cliente, django_capture_on_commit_callbacks):
    def _subir(hogar, usuario, contenido=None, nombre="contrato-luz.pdf", **datos):
        archivo = SimpleUploadedFile(nombre, contenido or muestras.pdf_con_tabla())
        with django_capture_on_commit_callbacks(execute=True):  # el .delay() del on_commit, en eager
            return cliente(usuario).post(url(hogar), {"archivo": archivo, **datos}, format="multipart")

    return _subir


@pytest.fixture
def casa(hogar_con_roles, subir):
    hogar, roles = hogar_con_roles
    comun = subir(hogar, roles["miembro"], tipo="contrato")
    privado = subir(hogar, roles["admin"], muestras.docx_con_tabla(), "seguro.docx", visibilidad="privado")
    otro = HogarFactory()
    eva = MembresiaFactory(hogar=otro, rol="admin").usuario
    ajeno = subir(otro, eva, b"Garantia del frigorifico de Eva: tres anos.", "garantia.txt")
    return hogar, roles, comun.data["id"], privado.data["id"], (otro, eva, ajeno.data["id"])


def test_subir_responde_202_y_el_worker_lo_deja_indexado(hogar_con_roles, subir, cliente):
    hogar, roles = hogar_con_roles
    r = subir(hogar, roles["miembro"], tipo="contrato")
    assert r.status_code == 202 and r.data["estado"] == "pendiente"  # la respuesta sale antes de indexar
    detalle = cliente(roles["miembro"]).get(url(hogar, f"{r.data['id']}/")).data
    assert (detalle["estado"], detalle["paginas"], detalle["formato"]) == ("indexado", 2, "pdf")
    claves = set(TrozoDeDocumento.objects.filter(documento_id=r.data["id"]).values_list("clave", "pagina"))
    assert {p for _, p in claves} == {1, 2}


def test_el_mismo_archivo_otra_vez_es_200_con_el_que_ya_habia(hogar_con_roles, subir):
    hogar, roles = hogar_con_roles
    primero = subir(hogar, roles["miembro"])
    otra = subir(hogar, roles["admin"], nombre="copia.pdf")
    assert (otra.status_code, otra.data["id"]) == (200, primero.data["id"])


@pytest.mark.parametrize(
    "contenido, nombre",
    [(b"\x89PNG\r\n\x1a\n" + b"0" * 20, "foto.pdf"), (b"MZ\x90\x00binario\x00", "programa.txt")],
    ids=["png-con-extension-pdf", "ejecutable"],
)
def test_el_tipo_lo_dice_el_contenido_no_la_extension(hogar_con_roles, subir, contenido, nombre):
    hogar, roles = hogar_con_roles
    r = subir(hogar, roles["miembro"], contenido, nombre)
    assert r.status_code == 400 and "archivo" in r.json()["errors"]


def test_un_pdf_roto_queda_ilegible_con_su_motivo(hogar_con_roles, subir, cliente):
    hogar, roles = hogar_con_roles
    r = subir(hogar, roles["miembro"], b"%PDF-1.7\nesto no es un pdf", "roto.pdf")
    detalle = cliente(roles["miembro"]).get(url(hogar, f"{r.data['id']}/")).data
    assert (detalle["estado"], detalle["motivo"]) == ("ilegible", "El PDF está dañado o protegido con contraseña.")


def test_el_lector_lee_pero_no_sube(hogar_con_roles, subir):
    hogar, roles = hogar_con_roles
    assert subir(hogar, roles["lector"]).status_code == 403


# ── ataques ──
def test_la_lista_de_cada_uno(casa, cliente):
    hogar, roles, comun, privado, _ = casa
    assert [d["id"] for d in cliente(roles["miembro"]).get(url(hogar)).data] == [comun]
    assert {d["id"] for d in cliente(roles["admin"]).get(url(hogar)).data} == {comun, privado}


@pytest.mark.parametrize("metodo", ["get", "patch", "delete"])
def test_lo_privado_de_otro_es_404_por_cualquier_metodo(casa, cliente, metodo):
    hogar, roles, _, privado, _ = casa
    r = getattr(cliente(roles["miembro"]), metodo)(url(hogar, f"{privado}/"), {"visibilidad": "hogar"}, format="json")
    assert r.status_code == 404
    assert cliente(roles["miembro"]).get(url(hogar, f"{privado}/archivo/")).status_code == 404


def test_otro_hogar_es_404_aunque_el_id_exista(casa, cliente):
    hogar, roles, comun, _, (otro, eva, _) = casa
    assert cliente(eva).get(url(otro, f"{comun}/")).status_code == 404  # su hogar, el id de otro
    assert cliente(eva).get(url(hogar, f"{comun}/")).status_code == 404  # el hogar de otro: no es miembro


def test_quien_deja_el_hogar_deja_de_ver_sus_documentos(casa, cliente):
    hogar, roles, comun, _, _ = casa
    with escrituras_directas():  # como si le hubieran sacado del hogar (aquí da igual cómo)
        Membresia.objects.filter(hogar=hogar, usuario=roles["miembro"]).delete()
    assert cliente(roles["miembro"]).get(url(hogar)).status_code == 404
    with pytest.raises(Exception, match="no eres miembro"):
        container.contexto(roles["miembro"].pk, hogar.pk)  # y el asistente no le abre ese hogar


def test_en_postgres_el_filtro_va_en_la_misma_consulta(casa):
    hogar, roles, comun, privado, (otro, eva, ajeno) = casa
    indice = container.buscador_de_documentos().indice
    miembro = Lector(hogar.pk, roles["miembro"].pk)
    encontrados = {
        p.documento_id for p in indice.buscar_por_texto(miembro, "prima seguro impuestos tarifa frigorifico", 10)
    }
    assert encontrados == {comun}  # ni el seguro privado de la admin ni la garantía del otro hogar
    with connection.cursor() as c:  # sin HNSW: el índice aproximado filtraría DESPUÉS de elegir los vecinos
        c.execute("select indexdef from pg_indexes where tablename = 'asistente_trozodedocumento'")
        definiciones = " ".join(f for (f,) in c.fetchall())
    assert "hnsw" not in definiciones and "(hogar_id, visibilidad, propietario_id)" in definiciones


def test_hacerlo_privado_cambia_los_trozos_en_la_misma_peticion(casa, cliente):
    hogar, roles, comun, _, _ = casa
    r = cliente(roles["miembro"]).patch(url(hogar, f"{comun}/"), {"visibilidad": "privado"}, format="json")
    assert r.status_code == 200
    assert set(TrozoDeDocumento.objects.filter(documento_id=comun).values_list("visibilidad", "propietario_id")) == {
        ("privado", roles["miembro"].pk)
    }
    admin = Lector(hogar.pk, roles["admin"].pk)
    assert comun not in {
        p.documento_id for p in container.buscador_de_documentos().buscar(admin, "tarifa punta").pasajes
    }


def test_el_admin_cambia_lo_del_hogar_pero_un_miembro_no(casa, cliente):
    hogar, roles, comun, _, _ = casa
    otro_miembro = MembresiaFactory(hogar=hogar, rol="miembro").usuario
    assert cliente(otro_miembro).delete(url(hogar, f"{comun}/")).status_code == 403
    assert (
        cliente(roles["admin"]).patch(url(hogar, f"{comun}/"), {"nombre": "Luz"}, format="json").data["nombre"] == "Luz"
    )


def test_borrar_quita_el_archivo_y_los_trozos(casa, cliente):
    hogar, roles, comun, _, _ = casa
    assert cliente(roles["miembro"]).delete(url(hogar, f"{comun}/")).status_code == 204
    assert not TrozoDeDocumento.objects.filter(documento_id=comun).exists()


def test_reindexar_no_vuelve_a_escribir_lo_que_no_cambia(casa):
    salida = io.StringIO()
    call_command("reindexar_documentos", stdout=salida)
    salida = salida.getvalue()
    assert "3 documentos (0 ilegibles)" in salida and "0 nuevos o cambiados" in salida
