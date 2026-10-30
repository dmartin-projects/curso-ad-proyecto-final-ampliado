# asistente/infrastructure/database/models/trozo_de_documento_model.py — el índice de los documentos (módulo 100b)
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from pgvector.django import VectorField

from asistente.infrastructure.database.models.documento_del_hogar_model import DocumentoDelHogar
from asistente.infrastructure.database.models.trozo_de_ayuda_model import DIMENSION


class TrozoDeDocumento(models.Model):
    """Como TrozoDeAyuda, con el PERMISO copiado de su documento en cada fila (hogar_id, visibilidad, propietario_id):
    así la búsqueda filtra en el mismo WHERE que ordena, sin un JOIN que olvidar.

    Sin índice HNSW, a propósito. Un índice aproximado busca primero los vecinos más cercanos de TODA la tabla y
    DESPUÉS aplica el WHERE: con muchos hogares, los 40 más cercanos pueden ser de otros y quedarse en cero (en
    pgvector 0.8 lo arregla `hnsw.iterative_scan`). Un hogar tiene cientos de trozos, no millones: con el índice por
    hogar_id, PostgreSQL lee solo los suyos y los compara todos (búsqueda exacta), en milisegundos."""

    documento = models.ForeignKey(DocumentoDelHogar, on_delete=models.CASCADE, related_name="trozos")
    hogar_id = models.BigIntegerField()
    visibilidad = models.CharField(max_length=10)
    propietario_id = models.BigIntegerField(null=True)  # quien lo subió (para lo privado)
    clave = models.CharField(max_length=60, unique=True)  # documento#página#parte
    pagina = models.PositiveIntegerField()
    texto = models.TextField()
    normalizado = models.TextField()
    huella = models.CharField(max_length=16)
    modelo = models.CharField(max_length=200, blank=True)
    embedding = VectorField(dimensions=DIMENSION, null=True, blank=True)
    busqueda = models.GeneratedField(
        expression=SearchVector("normalizado", config="spanish"), output_field=SearchVectorField(), db_persist=True
    )

    class Meta:
        indexes = [
            models.Index(fields=["hogar_id", "visibilidad", "propietario_id"], name="asistente_trozodoc_lector"),
            GinIndex(fields=["busqueda"], name="asistente_trozodoc_texto"),
        ]

    def __str__(self):
        return self.clave
