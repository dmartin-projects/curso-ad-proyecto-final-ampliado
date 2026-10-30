# asistente/application/documentos/buscador_de_documentos.py — la R de RAG sobre los documentos del hogar (módulo 100b)
"""Como el de la ayuda (módulo 100): por palabras y por significado, fusionado con RRF. Dos diferencias:

1. Siempre con un Lector: el índice filtra por hogar y por quién puede ver cada trozo ANTES de ordenar. Lo que no
   puedes ver no llega ni a la lista de candidatos, así que tampoco al modelo (ni a su contexto, ni a un log).
2. Sin reescribir ni reordenar con el modelo auxiliar: las preguntas sobre documentos suelen llevar las palabras del
   documento ("la garantía de la lavadora", "permanencia del contrato de la luz") y la búsqueda por texto las
   encuentra. Añadirlo es el ejercicio 2: con el conjunto de evaluación (módulo 103) se mide si compensa.
"""

import logging
from dataclasses import dataclass

from asistente.application.ports.i_embeddings import IEmbeddings
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.exceptions.embeddings_no_disponibles_exception import EmbeddingsNoDisponiblesException
from asistente.domain.read_models.pasaje_de_documento import PasajeDeDocumento
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from asistente.domain.services.fusion_rrf import fusionar
from asistente.domain.vo.lector import Lector

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class BusquedaDeDocumentos:
    pasajes: tuple[PasajeDeDocumento, ...]
    modo: str  # "híbrida" o "texto"


class BuscadorDeDocumentos:
    def __init__(
        self, *, indice: IIndiceDeDocumentos, embeddings: IEmbeddings | None, candidatos: int = 8, devolver: int = 4
    ):
        self.indice, self.embeddings = indice, embeddings
        self.candidatos, self.devolver = candidatos, devolver

    def hay_documentos(self, lector: Lector) -> bool:
        return self.indice.hay(lector)

    def buscar(self, lector: Lector, pregunta: str, tipo: TipoDeDocumento | None = None) -> BusquedaDeDocumentos:
        listas = [self.indice.buscar_por_texto(lector, pregunta, self.candidatos, tipo)]
        modo = "texto"
        if self.embeddings is not None:
            try:
                vector = self.embeddings.consulta(pregunta)
                listas.append(
                    self.indice.buscar_por_vector(lector, vector, self.embeddings.modelo, self.candidatos, tipo)
                )
                modo = "híbrida"
            except EmbeddingsNoDisponiblesException as e:
                logger.warning("Búsqueda en los documentos solo por texto: %s", e)
        pasajes = fusionar(listas, clave=lambda p: p.clave)[: self.devolver]
        return BusquedaDeDocumentos(tuple(pasajes), modo)
