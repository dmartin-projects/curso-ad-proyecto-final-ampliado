# informes/infrastructure/database/models/informe_mensual_model.py — ruta_informe vive aquí: la migración 0001 la usa como informes.models.ruta_informe (módulos 78, 88 y 122)
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.models import ModeloConFechas
from hogares.models import Hogar
from informes.domain.enums.estado_del_informe import EstadoDelInforme


def ruta_informe(instancia: "InformeMensual", nombre: str) -> str:
    # un nombre nuevo en cada generación: la URL vieja (y la caché del navegador) no sirven el PDF anterior
    return f"informes/{instancia.hogar_id}/{instancia.mes:%Y-%m}-{uuid.uuid4().hex[:8]}.pdf"


ESTADOS = [
    (EstadoDelInforme.PENDIENTE.value, _("pendiente")),
    (EstadoDelInforme.ENCARGADO.value, _("encargado")),
    (EstadoDelInforme.LISTO.value, _("listo")),
    (EstadoDelInforme.FALLIDO.value, _("fallido")),
]
EN_CURSO = [EstadoDelInforme.PENDIENTE.value, EstadoDelInforme.ENCARGADO.value]


class InformeMensual(ModeloConFechas):
    hogar = models.ForeignKey(Hogar, on_delete=models.CASCADE, related_name="informes")
    mes = models.DateField(_("mes"))
    archivo = models.FileField(upload_to=ruta_informe)
    tamano = models.PositiveIntegerField(default=0)
    generado_por = models.ForeignKey(  # null = generado automáticamente (Celery Beat)
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    enviado_en = models.DateTimeField(null=True, blank=True)  # el automático se manda una vez (Informe.mandar)
    # ── Módulo 122: el encargo al maquetador por la cola (Informe es su process manager) ──
    estado = models.CharField(max_length=10, choices=ESTADOS, default=EstadoDelInforme.LISTO.value)
    trabajo_id = models.UUIDField(null=True, blank=True, unique=True)  # el correlation_id de los mensajes
    encargado_en = models.DateTimeField(null=True, blank=True)  # el último envío: desde aquí cuenta el timeout
    primer_encargo_en = models.DateTimeField(null=True, blank=True)  # ejercicio 2: el plazo de la saga
    intentos = models.PositiveSmallIntegerField(default=0)
    pedido_por = models.ForeignKey(  # quién pidió el encargo en curso (null: Beat)
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    enviar_al_terminar = models.BooleanField(default=False)
    motivo = models.CharField(max_length=200, blank=True)  # por qué falló el último

    class Meta:
        verbose_name = _("informe mensual")
        verbose_name_plural = _("informes mensuales")
        ordering = ["-mes"]
        constraints = [
            models.UniqueConstraint(fields=["hogar", "mes"], name="informe_unico_por_mes"),
            models.CheckConstraint(condition=Q(mes__day=1), name="informe_mes_dia_1"),
        ]
        indexes = [
            # El barrido de Beat solo mira los encargos en curso: índice parcial, pequeño aunque haya años de informes
            models.Index(fields=["encargado_en"], condition=Q(estado__in=EN_CURSO), name="informe_encargo_en_curso"),
        ]

    def __str__(self):
        return f"{self.hogar} {self.mes:%Y-%m}"
