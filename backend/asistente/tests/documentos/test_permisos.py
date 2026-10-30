"""Módulo 100b, los tests de ataque (con fakes; los mismos en PostgreSQL y por la API, en test_documentos_api.py):
nadie recupera documentos de otros, ni buscando, ni por su id, ni cambiándolos."""

import pytest

from asistente.application.borrar_documento_use_case.dtos.borrar_documento_input_dto import BorrarDocumentoInputDTO
from asistente.application.cambiar_documento_use_case.dtos.cambiar_documento_input_dto import CambiarDocumentoInputDTO
from asistente.application.listar_documentos_use_case.dtos.listar_documentos_input_dto import ListarDocumentosInputDTO
from asistente.application.obtener_documento_use_case.dtos.obtener_documento_input_dto import ObtenerDocumentoInputDTO
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.vo.lector import Lector
from asistente.tests.documentos.casa_con_documentos import ACTORES, ANA, EVA, HOGAR, LUIS, OTRO_HOGAR, CasaConDocumentos
from asistente.tests.fakes.embeddings_fake import EmbeddingsFake
from core.domain.exceptions.sin_permiso_exception import SinPermisoException

GARANTIA = "Garantía de la lavadora: tres años desde la compra."
NOMINA = "Nómina de Ana: salario de octubre y retenciones del IRPF."


@pytest.fixture
def casa():
    casa = CasaConDocumentos(EmbeddingsFake())
    casa.comun = casa.subir_e_indexar(ANA, GARANTIA, nombre="Garantía lavadora")
    casa.privado = casa.subir_e_indexar(ANA, NOMINA, nombre="Nómina", privado=True)
    casa.ajeno = casa.subir_e_indexar(EVA, "Garantía del frigorífico de Eva: dos años.", hogar=OTRO_HOGAR)
    return casa


def buscar(casa, usuario, pregunta, hogar=HOGAR):
    return {p.documento_id for p in casa.buscador.buscar(Lector(hogar, usuario), pregunta).pasajes}


def test_cada_uno_encuentra_lo_suyo_y_lo_del_hogar(casa):
    assert buscar(casa, ANA, "nómina salario garantía") == {casa.comun, casa.privado}
    assert buscar(casa, LUIS, "nómina salario garantía") == {casa.comun}  # la nómina de Ana, no


def test_otro_hogar_no_sale_ni_con_sus_propias_palabras(casa):
    assert casa.ajeno not in buscar(casa, ANA, "garantía frigorífico Eva dos años")
    assert buscar(casa, EVA, "garantía frigorífico", hogar=OTRO_HOGAR) == {casa.ajeno}


def test_ni_por_vector_ni_por_texto_el_filtro_va_antes_de_cortar(casa):
    """Con 1 candidato por búsqueda: si se filtrara DESPUÉS de cortar, el más parecido (la nómina) ocuparía el hueco y
    Luis se quedaría sin nada. Con el filtro en la consulta, encuentra la garantía."""
    casa.buscador.candidatos = casa.buscador.devolver = 1
    assert buscar(casa, LUIS, "nómina de Ana salario garantía") == {casa.comun}


def test_la_lista_y_el_detalle_esconden_lo_privado_de_otros(casa):
    lista = casa.listar.ejecutar(ListarDocumentosInputDTO(HOGAR, ACTORES[LUIS]))
    assert [d.id for d in lista] == [casa.comun]
    for documento_id in (casa.privado, casa.ajeno):  # el mismo error exista o no
        with pytest.raises(DocumentoNoEncontradoException):
            casa.obtener.ejecutar(ObtenerDocumentoInputDTO(HOGAR, ACTORES[LUIS], documento_id))


def test_ni_el_administrador_ve_lo_privado_de_otro(casa):
    privado_de_luis = casa.subir_e_indexar(LUIS, "Informe médico de Luis.", privado=True)
    assert privado_de_luis not in buscar(casa, ANA, "informe médico Luis")
    with pytest.raises(DocumentoNoEncontradoException):
        casa.borrar.ejecutar(BorrarDocumentoInputDTO(HOGAR, ACTORES[ANA], privado_de_luis))


def test_hacerlo_privado_lo_quita_de_las_busquedas_al_momento(casa):
    casa.cambiar.ejecutar(
        CambiarDocumentoInputDTO(HOGAR, ACTORES[ANA], casa.comun, visibilidad=VisibilidadDeDocumento.PRIVADO)
    )
    assert buscar(casa, LUIS, "garantía lavadora") == set()  # sin reindexar: el permiso de los trozos ya ha cambiado
    assert casa.comun in buscar(casa, ANA, "garantía lavadora")
    assert casa.programador.programados.count((HOGAR, casa.comun)) == 1  # el de la subida: no hace falta otro


def test_un_miembro_no_cambia_ni_borra_lo_que_subio_otro(casa):
    with pytest.raises(SinPermisoException):
        casa.cambiar.ejecutar(CambiarDocumentoInputDTO(HOGAR, ACTORES[LUIS], casa.comun, nombre="Mío"))
    with pytest.raises(SinPermisoException):
        casa.borrar.ejecutar(BorrarDocumentoInputDTO(HOGAR, ACTORES[LUIS], casa.comun))


def test_renombrar_lo_vuelve_a_indexar_porque_el_nombre_se_embebe(casa):
    casa.cambiar.ejecutar(CambiarDocumentoInputDTO(HOGAR, ACTORES[ANA], casa.comun, nombre="Lavadora Bosch"))
    assert casa.programador.programados[-1] == (HOGAR, casa.comun)


def test_borrar_quita_el_archivo_y_los_trozos(casa):
    ruta = casa.documentos.documentos[casa.comun].ruta
    casa.borrar.ejecutar(BorrarDocumentoInputDTO(HOGAR, ACTORES[ANA], casa.comun))
    assert ruta not in casa.almacen.archivos
    assert not [c for c, f in casa.indice.trozos.items() if f["trozo"].documento_id == casa.comun]


def test_desde_otro_hogar_un_id_valido_no_existe(casa):
    with pytest.raises(DocumentoNoEncontradoException):
        casa.obtener.ejecutar(ObtenerDocumentoInputDTO(OTRO_HOGAR, ACTORES[EVA], casa.comun))
