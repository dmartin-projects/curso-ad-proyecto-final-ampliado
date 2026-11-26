# oauth/infrastructure/database/models/cliente_oauth_model.py — lo que Gastos añade a cada Application de django-oauth-toolkit (módulos 90, 119 y 123)
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from oauth2_provider.settings import APPLICATION_MODEL


class ClienteOAuth(models.Model):
    """El tipo de cliente y los scopes que puede pedir. django-oauth-toolkit no guarda scopes por aplicación: sin
    esto, cualquier cliente podría pedir cualquier scope (el ScopesPorCliente del servidor los lee de aquí)."""

    class Tipo(models.TextChoices):
        NATIVA = "nativa", _("Aplicación nativa (CLI, escritorio, móvil)")
        WEB = "web", _("Aplicación web con backend")
        SERVICIO = "servicio", _("Servicio (máquina a máquina)")
        DISPOSITIVO = "dispositivo", _("Dispositivo sin navegador (device flow)")  # ejercicio 3

    aplicacion = models.OneToOneField(APPLICATION_MODEL, on_delete=models.CASCADE, related_name="cliente_gastos")
    tipo = models.CharField(_("tipo"), max_length=12, choices=Tipo)
    scopes = ArrayField(models.CharField(max_length=40), verbose_name=_("scopes permitidos"))
    # Módulo 119, los de servicio: {"https://maquetador.gastos.internal": ["maquetador:maquetar"], …}. El `resource` que
    # pueden pedir (el `aud` del JWT de servicio) y, para cada uno, qué scopes. Vacío: sus tokens son para la API
    audiencias = models.JSONField(_("audiencias"), default=dict, blank=True)
    # Módulo 119: sus claves PÚBLICAS (un JWKS, RFC 7517) para private_key_jwt. Varias a la vez, cada una con su kid:
    # así se rota sin cortes (se añade la nueva, el cliente pasa a firmar con ella y se retira la vieja)
    jwks = models.JSONField(_("claves públicas (JWKS)"), null=True, blank=True)
    # Módulo 123, los de servicio: la política de token exchange (RFC 8693). {"https://estadisticas.gastos.internal":
    # ["gastos:leer"]}: para qué servicio puede pedir un token EN NOMBRE de una persona y con qué scopes. Vacío: nada
    intercambios = models.JSONField(_("intercambios de tokens"), default=dict, blank=True)
    creado = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = _("cliente OAuth")
        verbose_name_plural = _("clientes OAuth")

    def __str__(self):
        return f"{self.aplicacion.name} ({self.tipo})"
