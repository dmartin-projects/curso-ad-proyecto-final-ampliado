# finanzas/infrastructure/database/models/comercio_model.py (módulos 72 y 87)
# Ojo (módulo 101): las vistas de asistente_sql usan columnas de esta tabla (SQL de asistente/migrations/0005). Cambiar
# el tipo de una o borrarla falla ("used by a view"): la migración tiene que soltar y recrear esas vistas.
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.domain.services.normalizacion import normalizar
from core.models import ModeloConFechas


class Comercio(ModeloConFechas):
    """Comercio global (compartido entre hogares), con nombre normalizado para reconocerlo."""

    nombre = models.CharField(_("nombre"), max_length=120)
    nombre_normalizado = models.CharField(max_length=120, unique=True, editable=False)
    nif = models.CharField(_("NIF"), max_length=15, blank=True)
    categoria_sugerida = models.CharField(_("categoría sugerida"), max_length=60, blank=True)

    class Meta:
        verbose_name = _("comercio")
        indexes = [GinIndex(fields=["nombre_normalizado"], opclasses=["gin_trgm_ops"], name="comercio_trgm")]

    def save(self, *args, **kwargs):
        self.nombre_normalizado = normalizar(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre
