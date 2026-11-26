# oauth/infrastructure/signals/receivers.py — lo que oauth hace cuando pasa algo en otra app (módulo 123)
from django.dispatch import receiver
from oauth2_provider.models import get_access_token_model

from oauth.infrastructure.database.models.intercambio_de_token_model import IntercambioDeToken
from usuarios.infrastructure.signals.usuarios_signals import sesiones_cerradas


@receiver(sesiones_cerradas, dispatch_uid="oauth_sesiones_cerradas")
def revocar_los_intercambiados(sender, sids, **kwargs):
    """Una sesión cerrada (92b) corta también lo que se consiguió con ella por token exchange: las filas de DOT de
    esos tokens se borran (revocados: la introspección dice active=false). El JWT ya entregado sigue firmado hasta su
    exp (5 minutos como mucho); lo rechaza al momento quien recibe las sesiones cerradas y mira su `sid`
    (estadísticas, por gastos.sesiones)."""
    tokens = IntercambioDeToken.objects.filter(sid__in=sids, token__isnull=False).values_list("token_id", flat=True)
    get_access_token_model().objects.filter(pk__in=list(tokens)).delete()
