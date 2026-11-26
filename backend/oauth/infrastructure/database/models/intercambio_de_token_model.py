# oauth/infrastructure/database/models/intercambio_de_token_model.py — la auditoría del token exchange (módulo 123)
from django.db import models
from django.utils import timezone


class IntercambioDeToken(models.Model):
    """Cada petición de token exchange de un cliente autenticado, concedida o no: quién actuó (el cliente), en nombre
    de quién, para qué servicio, con qué scopes y qué se decidió. Nunca un token: de lo emitido, su jti.

    `sid`: la sesión de la SPA del token de partida. Al cerrarla, los tokens emitidos desde ella se borran (los que
    se comprueban preguntando al servidor dejan de valer al momento; un JWT ya entregado vale hasta su exp, como mucho
    5 minutos, salvo en los servicios que reciben las sesiones cerradas, como estadísticas, que también lo rechazan)."""

    creado = models.DateTimeField(default=timezone.now, db_index=True)
    actor = models.CharField(max_length=100)  # el client_id autenticado: quien actúa
    usuario_id = models.BigIntegerField(null=True)  # la persona; None si se denegó antes de leer su token
    audiencia = models.CharField(max_length=200)
    scopes = models.CharField(max_length=200, blank=True)  # los pedidos (concedido: los del token)
    tipo_de_sujeto = models.CharField(max_length=60, blank=True)  # subject_token_type
    sid = models.CharField(max_length=64, blank=True, db_index=True)
    resultado = models.CharField(max_length=30)  # "concedido" o el código de error (invalid_request…)
    motivo = models.CharField(max_length=200, blank=True)
    jti = models.CharField(max_length=64, blank=True)
    # El token emitido (la fila de DOT, con su hash): borrarlo es revocarlo (introspección: active=false)
    token = models.ForeignKey(
        "oauth2_provider.AccessToken", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "intercambio de token"
        verbose_name_plural = "intercambios de tokens"

    def __str__(self):
        return f"{self.actor} por {self.usuario_id} → {self.audiencia}: {self.resultado}"
