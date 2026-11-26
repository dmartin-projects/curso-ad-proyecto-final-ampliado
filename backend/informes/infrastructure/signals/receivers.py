# informes/infrastructure/signals/receivers.py — adapter de entrada: lo que cuentan otras apps (módulo 122)
from django.dispatch import receiver

from eventos.infrastructure.signals.eventos_signals import comandos_publicados
from informes.application.confirmar_encargos_use_case.dtos.confirmar_encargos_input_dto import (
    ConfirmarEncargosInputDTO,
)
from informes.infrastructure import container
from informes.infrastructure.cola.mensajes import ENCARGO


@receiver(comandos_publicados, dispatch_uid="informes_encargos_publicados")
def al_publicar_comandos(sender, comandos, **kwargs):
    # El relay ya tiene la confirmación de RabbitMQ: los encargos de esos trabajos pasan a ENCARGADO
    trabajos = tuple(correlacion for tipo, correlacion in comandos if tipo == ENCARGO and correlacion)
    if trabajos:
        container.confirmar_encargos().ejecutar(ConfirmarEncargosInputDTO(trabajos))
