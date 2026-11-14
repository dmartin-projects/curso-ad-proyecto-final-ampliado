# asistente/infrastructure/signals/receivers.py — lo que el asistente escucha de otras apps (revisión del 100b)
"""Adapters de entrada, como las tareas: traducen un evento de otra app a un use case del asistente.

Los privados de quien se va: nadie más puede verlos ni borrarlos (ni el administrador), así que se borran.
- Al salir de un hogar o ser expulsado: hogares envía `miembros_cambiados(usuario_id)` al confirmarse la baja (también
  en un alta: el use case mira de qué hogares sigue siendo miembro y no toca esos).
- Al borrar la cuenta: antes del DELETE (pre_delete), que después `subido_por` ya es NULL y no se sabe de quién eran.
  En la misma transacción que el borrado de la cuenta: si se deshace, las filas vuelven (los archivos no: el almacén no
  es transaccional, y es el lado bueno del error: un archivo menos de alguien que quería irse).
"""

import logging

from django.conf import settings
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from asistente.application.borrar_privados_de_quien_se_va_use_case.dtos.borrar_privados_de_quien_se_va_input_dto import (
    BorrarPrivadosDeQuienSeVaInputDTO,
)
from asistente.infrastructure import container
from hogares.infrastructure.signals.hogares_signals import miembros_cambiados

logger = logging.getLogger(__name__)


@receiver(miembros_cambiados, dispatch_uid="asistente_privados_de_quien_se_va")
def al_cambiar_miembros(sender, usuario_id, **kwargs):
    borrados = container.borrar_privados_de_quien_se_va().ejecutar(BorrarPrivadosDeQuienSeVaInputDTO(usuario_id))
    if borrados:
        logger.info("Borrados %s documentos privados de quien ha salido de un hogar", borrados)


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL, dispatch_uid="asistente_privados_de_una_cuenta_borrada")
def al_borrar_cuenta(sender, instance, **kwargs):
    container.borrar_privados_de_quien_se_va().ejecutar(
        BorrarPrivadosDeQuienSeVaInputDTO(instance.pk, cuenta_borrada=True)
    )
