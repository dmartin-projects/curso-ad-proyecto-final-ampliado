# informes/domain/enums/estado_del_informe.py — dónde está el informe del mes (módulo 122)
from enum import StrEnum


class EstadoDelInforme(StrEnum):
    """La máquina de estados del informe cuando lo maqueta otro servicio por una cola (el process manager):

        PENDIENTE ──(el broker confirma el encargo)──► ENCARGADO ──(respuesta buena)──► LISTO
            │                                            │
            └──────────(respuesta mala o sin respuesta tras los reintentos: compensación)──► FALLIDO

    Con el maquetador local o por gRPC, el informe nace LISTO (se maqueta en la misma tarea).
    """

    PENDIENTE = "pendiente"  # encargado y guardado, con el encargo en el outbox: aún no está en el broker
    ENCARGADO = "encargado"  # el broker tiene el encargo: falta la respuesta del maquetador
    LISTO = "listo"
    FALLIDO = "fallido"
