"""Módulo 100b: subir (sin duplicados), indexar solo lo que cambia, y lo ilegible."""

import pytest

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import IndexarDocumentoInputDTO
from asistente.application.subir_documento_use_case.dtos.subir_documento_input_dto import SubirDocumentoInputDTO
from asistente.domain.services.trocear_documento import MAX_CARACTERES, trocear_documento
from asistente.domain.vo.pagina_de_texto import PaginaDeTexto
from asistente.tests.documentos.casa_con_documentos import ACTORES, ANA, HOGAR, LUIS, CasaConDocumentos
from asistente.tests.fakes.embeddings_fake import EmbeddingsFake
from core.domain.exceptions.validacion_exception import ValidacionException

CONTRATO = "Contrato de la luz. Permanencia de doce meses.\fTarifa: 0,182 euros el kWh en punta."


def test_subir_lo_deja_pendiente_y_programa_el_indexado():
    casa = CasaConDocumentos()
    r = casa.subir(ANA, CONTRATO)
    assert (r.repetido, r.documento.estado) == (False, "pendiente")
    assert casa.programador.programados == [(HOGAR, r.documento.id)]
    assert list(casa.almacen.archivos) == [f"documentos/{HOGAR}/archivo-1"]  # una ruta nuestra, no el nombre


def test_el_mismo_archivo_dos_veces_es_un_documento():
    casa = CasaConDocumentos()
    primero = casa.subir(ANA, CONTRATO).documento
    otra_vez = casa.subir(LUIS, CONTRATO, nombre="Otra vez el contrato")
    assert otra_vez.repetido and otra_vez.documento.id == primero.id
    assert len(casa.almacen.archivos) == 1 and len(casa.programador.programados) == 1


def test_el_privado_de_otro_no_cuenta_como_repetido():
    """Si contara, «ya lo subiste» le revelaría a Luis que Ana tiene ese archivo."""
    casa = CasaConDocumentos()
    casa.subir(ANA, CONTRATO, privado=True)
    assert not casa.subir(LUIS, CONTRATO).repetido


@pytest.mark.parametrize("tipo", ["image/png", "application/zip", "application/x-msdownload"])
def test_solo_los_formatos_que_se_leen(tipo):
    casa = CasaConDocumentos()
    with pytest.raises(ValidacionException) as e:
        casa.subir_.ejecutar(SubirDocumentoInputDTO(HOGAR, ACTORES[ANA], "x", tipo, b"datos"))
    assert e.value.campo == "archivo" and not casa.almacen.archivos


def test_indexar_trocea_por_pagina_y_marca_indexado():
    casa = CasaConDocumentos(EmbeddingsFake())
    documento_id = casa.subir(ANA, CONTRATO).documento.id
    r = casa.indexar(documento_id)
    assert (r.estado, r.trozos, r.cambiados, r.embebidos, r.borrados, r.modelo) == ("indexado", 2, 2, 2, 0, "fake-384")
    assert casa.documentos.documentos[documento_id].paginas == 2
    assert sorted(casa.indice.trozos) == [f"{documento_id}#1#1", f"{documento_id}#2#1"]


def test_indexar_otra_vez_no_embebe_nada():
    embeddings = EmbeddingsFake()
    casa = CasaConDocumentos(embeddings)
    documento_id = casa.subir_e_indexar(ANA, CONTRATO)
    antes = embeddings.llamadas
    r = casa.indexar(documento_id)
    assert (r.cambiados, r.embebidos, r.borrados) == (0, 0, 0) and embeddings.llamadas == antes


def test_solo_se_reindexa_la_pagina_que_cambia_y_sobra_lo_que_ya_no_esta():
    embeddings = EmbeddingsFake()
    casa = CasaConDocumentos(embeddings)
    documento_id = casa.subir_e_indexar(ANA, CONTRATO + "\fAnexo: condiciones generales.")
    casa.reescribir(
        documento_id, "Contrato de la luz. Permanencia de doce meses.\fTarifa: 0,175 euros el kWh en punta."
    )
    antes = embeddings.llamadas
    r = casa.indexar(documento_id)
    assert (r.trozos, r.cambiados, r.embebidos, r.borrados) == (2, 1, 1, 1)  # la página 2 cambia; la 3 ya no está
    assert embeddings.llamadas == antes + 1
    assert "0,175" in casa.indice.trozos[f"{documento_id}#2#1"]["trozo"].texto


def test_otro_modelo_de_embeddings_lo_vuelve_a_embeber_todo():
    casa = CasaConDocumentos(EmbeddingsFake())
    documento_id = casa.subir_e_indexar(ANA, CONTRATO)
    casa.indexar_.embeddings = EmbeddingsFake(modelo="otro-384")
    assert casa.indexar(documento_id).embebidos == 2


def test_sin_embeddings_se_indexa_para_buscar_por_texto():
    casa = CasaConDocumentos(EmbeddingsFake(caido=True))
    r = casa.indexar(casa.subir(ANA, CONTRATO).documento.id)
    assert (r.estado, r.cambiados, r.embebidos, r.modelo) == ("indexado", 2, 0, "")


def test_ilegible_queda_con_su_motivo_y_sin_trozos_de_antes():
    casa = CasaConDocumentos()
    documento_id = casa.subir_e_indexar(ANA, CONTRATO)
    casa.reescribir(documento_id, "roto")
    r = casa.indexar(documento_id)
    documento = casa.documentos.documentos[documento_id]
    assert (r.estado, documento.motivo) == ("ilegible", "El PDF está dañado o protegido con contraseña.")
    assert not casa.indice.trozos


def test_una_tabla_larga_se_parte_por_filas_con_su_cabecera():
    filas = "\n".join(f"| Mes {n} | {n * 10},00 € |" for n in range(1, 120))
    [pagina] = [PaginaDeTexto(4, "Cuotas del préstamo:\n\n| Mes | Cuota |\n" + filas)]
    trozos = trocear_documento(5, "Préstamo", [pagina])
    tablas = [t for t in trozos if "| Mes " in t.texto]
    assert len(tablas) > 1 and all(t.texto.startswith("| Mes | Cuota |") for t in tablas)
    assert all(len(t.texto) <= MAX_CARACTERES for t in trozos) and {t.pagina for t in trozos} == {4}
    assert sum(t.texto.count("€") for t in tablas) == 119  # ninguna fila perdida ni repetida


def test_renunciar_lo_deja_ilegible_con_el_motivo_sin_abrirlo():
    """El worker ha muerto con él varias veces (la tarea lo cuenta): ni se lee."""
    casa = CasaConDocumentos()
    documento_id = casa.subir_e_indexar(ANA, CONTRATO)
    casa.reescribir(documento_id, "esto ni se mira")
    r = casa.indexar_.ejecutar(IndexarDocumentoInputDTO(HOGAR, documento_id, renunciar="Agota la memoria."))
    assert (r.estado, casa.documentos.documentos[documento_id].motivo) == ("ilegible", "Agota la memoria.")
    assert not casa.indice.trozos


def test_los_vectores_se_calculan_fuera_de_la_transaccion_que_bloquea_el_documento():
    """Revisión del 100b: con cientos de trozos son segundos de CPU; mientras, cambiar o borrar el documento esperaría."""

    class Vigilado(EmbeddingsFake):
        def documentos(self, textos):
            dentro.append(bool(casa.uow._copias))  # ¿hay una transacción abierta?
            return super().documentos(textos)

    dentro: list[bool] = []
    casa = CasaConDocumentos(Vigilado())
    r = casa.indexar(casa.subir(ANA, CONTRATO).documento.id)
    assert r.embebidos > 0 and dentro == [False]
