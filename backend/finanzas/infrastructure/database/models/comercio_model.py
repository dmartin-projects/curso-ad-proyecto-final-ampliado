# finanzas/infrastructure/database/models/comercio_model.py (módulos 70, 72 y 87)
# Ojo (módulo 101): las vistas de asistente_sql usan columnas de esta tabla (SQL de asistente/migrations/0005). Cambiar
# el tipo de una o borrarla falla ("used by a view"): la migración tiene que soltar y recrear esas vistas.
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.domain.services.normalizacion import normalizar
from core.models import ModeloConFechas
from hogares.models import Hogar


class Comercio(ModeloConFechas):
    """Un comercio de UN hogar, con nombre normalizado para reconocerlo.

    Del hogar, como todo lo demás (el hogar es el tenant, módulo 70): los nombres salen de los tickets (lo que lee la IA
    de una foto), y en una tabla compartida el nombre de una clínica o de un autónomo de un hogar aparecería en los
    movimientos de otro, y cualquiera podría sembrar los nombres que quisiera subiendo fotos."""

    hogar = models.ForeignKey(Hogar, on_delete=models.CASCADE, related_name="comercios")
    nombre = models.CharField(_("nombre"), max_length=120)
    nombre_normalizado = models.CharField(max_length=120, editable=False)
    nif = models.CharField(_("NIF"), max_length=15, blank=True)
    categoria_sugerida = models.CharField(_("categoría sugerida"), max_length=60, blank=True)

    class Meta:
        verbose_name = _("comercio")
        constraints = [models.UniqueConstraint(fields=["hogar", "nombre_normalizado"], name="comercio_unico_por_hogar")]
        indexes = [GinIndex(fields=["nombre_normalizado"], opclasses=["gin_trgm_ops"], name="comercio_trgm")]

    def save(self, *args, **kwargs):
        self.nombre_normalizado = normalizar(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre
