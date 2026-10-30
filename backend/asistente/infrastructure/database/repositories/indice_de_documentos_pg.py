# asistente/infrastructure/database/repositories/indice_de_documentos_pg.py — los trozos, con su permiso (módulo 100b)
"""Las dos búsquedas empiezan por `_visibles(lector)`: el filtro de permisos va en el WHERE de la MISMA consulta que
ordena y corta (LIMIT). No hay un "buscar y luego quitar lo que no puede ver": eso devolvería menos resultados de
los pedidos (o ninguno) y, peor, un fallo en el segundo paso enseñaría lo ajeno."""

import re

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import F, Q
from pgvector.django import CosineDistance

from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.read_models.pasaje_de_documento import PasajeDeDocumento
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from asistente.domain.services.normalizar import sin_tildes
from asistente.domain.vo.lector import Lector
from asistente.infrastructure.database.models.trozo_de_documento_model import TrozoDeDocumento as TrozoModel
from asistente.infrastructure.database.repositories.indice_de_ayuda_pg import VACIAS


def _visibles(lector: Lector, tipo=None):
    filas = TrozoModel.objects.filter(hogar_id=lector.hogar_id).filter(
        Q(visibilidad=VisibilidadDeDocumento.HOGAR) | Q(propietario_id=lector.usuario_id)
    )
    return filas.filter(documento__tipo=str(tipo)) if tipo else filas  # ejercicio 1: además, el tipo


class IndiceDeDocumentosPG(IIndiceDeDocumentos):
    def huellas(self, documento_id):
        filas = TrozoModel.objects.filter(documento_id=documento_id).values_list("clave", "huella", "modelo")
        return {c: (h, m) for c, h, m in filas}

    def guardar(self, hogar_id, visibilidad, propietario_id, trozos, vectores, modelo):
        for n, t in enumerate(trozos):
            TrozoModel.objects.update_or_create(
                clave=t.clave,
                defaults={
                    "documento_id": t.documento_id,
                    "hogar_id": hogar_id,
                    "visibilidad": str(visibilidad),
                    "propietario_id": propietario_id,
                    "pagina": t.pagina,
                    "texto": t.texto,
                    "normalizado": sin_tildes(t.para_indexar),
                    "huella": t.huella,
                    "modelo": modelo if vectores is not None else "",
                    "embedding": vectores[n] if vectores is not None else None,
                },
            )

    def borrar(self, claves):
        TrozoModel.objects.filter(clave__in=claves).delete()

    def borrar_documento(self, documento_id):
        TrozoModel.objects.filter(documento_id=documento_id).delete()

    def cambiar_permisos(self, documento_id, visibilidad, propietario_id):
        TrozoModel.objects.filter(documento_id=documento_id).update(
            visibilidad=str(visibilidad), propietario_id=propietario_id
        )

    def hay(self, lector):
        return _visibles(lector).exists()

    def buscar_por_texto(self, lector, consulta, limite, tipo=None):
        palabras = [p for p in re.findall(r"\w+", sin_tildes(consulta)) if p not in VACIAS and len(p) > 1]
        if not palabras:
            return []
        query = SearchQuery(" | ".join(palabras), search_type="raw", config="spanish")
        filas = (
            _visibles(lector, tipo)
            .filter(busqueda=query)
            .select_related("documento")
            .annotate(puntos=SearchRank(F("busqueda"), query))
            .order_by("-puntos", "clave")[:limite]
        )
        return [_pasaje(f, f.puntos) for f in filas]

    def buscar_por_vector(self, lector, vector, modelo, limite, tipo=None):
        filas = (
            _visibles(lector, tipo)
            .filter(modelo=modelo, embedding__isnull=False)
            .select_related("documento")
            .annotate(distancia=CosineDistance("embedding", vector))
            .order_by("distancia", "clave")[:limite]
        )
        return [_pasaje(f, 1 - f.distancia) for f in filas]


def _pasaje(f: TrozoModel, puntuacion: float) -> PasajeDeDocumento:
    return PasajeDeDocumento(f.clave, f.documento_id, f.documento.nombre, f.pagina, f.texto, float(puntuacion))
