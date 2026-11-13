# eventos/infrastructure/messaging/instantanea.py — el estado actual de todo, al outbox: para la primera carga o
# para reparar una proyección (módulos 85 y 88)
from django.db import transaction

from eventos.domain.services import mensajes
from eventos.infrastructure.database.models.evento_pendiente_model import EventoPendiente as EventoPendienteModel
from eventos.infrastructure.messaging.outbox_django import fila_del_outbox, traza_en_curso


def instantanea(*, hogar_id: int | None = None, lote: int = 2000) -> int:
    """Un mensaje por cada movimiento y membresía que existe HOY (tipo "instantanea").

    Para la primera puesta en marcha (los datos de antes del módulo 85 no tienen eventos) y para reparar
    una proyección que se ha desviado. Repetirla es inofensivo: el consumidor se queda con la última versión.

    Cada lote, en su transacción y con sus filas BLOQUEADAS hasta que sus eventos están en el outbox. Sin el
    bloqueo, una lectura podía ver el estado viejo de un movimiento, otra petición cambiarlo (o borrarlo) y
    escribir su evento, y el de la instantánea, insertado después, llevar la versión más alta: el consumidor se
    quedaría con el estado viejo, o resucitaría lo borrado (una membresía borrada volvería a dar acceso).
    Con FOR UPDATE, el cambio concurrente espera y su evento nace después; lo que se borró antes, ya no se lee.
    """
    from finanzas.models import Movimiento
    from hogares.models import Membresia

    traza = traza_en_curso()
    n = 0
    for filas, mensaje in (
        (Membresia.objects, lambda mb: mensajes.membresia(mb.hogar_id, mb.usuario_id, mb.rol, tipo="instantanea")),
        (Movimiento.objects, lambda m: mensajes.movimiento(m, "instantanea")),
    ):
        if hogar_id is not None:
            filas = filas.filter(hogar_id=hogar_id)
        ultimo = 0
        while True:
            with transaction.atomic():  # un lote cada vez: no bloquea 100.000 movimientos durante toda la carga
                bloque = list(filas.filter(pk__gt=ultimo).order_by("pk").select_for_update(of=("self",))[:lote])
                if not bloque:
                    break
                EventoPendienteModel.objects.bulk_create([fila_del_outbox(mensaje(x), traza) for x in bloque])
            n += len(bloque)
            ultimo = bloque[-1].pk
    return n
