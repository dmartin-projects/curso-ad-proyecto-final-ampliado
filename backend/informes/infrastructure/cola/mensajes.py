# informes/infrastructure/cola/mensajes.py — los mensajes de la cola del maquetador, en su contrato (módulo 122)
#
# El contrato es el de contratos/gastos/maquetador/v1/maquetador.proto (los mismos datos que por gRPC) y en la cola
# viaja su JSON canónico. Se reutiliza el mapper del adapter de gRPC (a_peticion): los datos del informe se traducen al
# contrato en un solo sitio.
from datetime import datetime

from google.protobuf import json_format

from informes.application.recibir_maquetacion_use_case.dtos.respuesta_de_maquetacion_input_dto import (
    RespuestaDeMaquetacionInputDTO,
)
from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion
from informes.infrastructure.cola.nombres import COLA_RESPUESTAS, VERSION_DEL_ESQUEMA
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from informes.infrastructure.grpc.mensajes import a_peticion

ENCARGO = pb.MaquetarInformeEncargo.DESCRIPTOR.full_name  # gastos.maquetador.v1.MaquetarInformeEncargo
MAQUETADO = pb.InformeMaquetado.DESCRIPTOR.full_name
FALLIDA = pb.MaquetacionFallida.DESCRIPTOR.full_name


class MensajeNoValidoException(Exception):
    """Un mensaje que no se puede leer: va a la DLQ (reintentarlo daría lo mismo)."""


def encargo(e: EncargoDeMaquetacion) -> tuple[dict, dict]:
    """(el cuerpo, las propiedades AMQP) del encargo."""
    m = pb.MaquetarInformeEncargo(
        trabajo_id=e.trabajo_id,
        peticion=a_peticion(e.datos, None),
        entrega=pb.Entrega(url=e.entrega.url, clave=e.entrega.clave),
    )
    m.generado_en.FromDatetime(e.generado_en)
    m.atender_antes_de.FromDatetime(e.caduca_en)  # ejercicio 3: la versión 2 del esquema
    propiedades = {
        "message_id": f"{e.trabajo_id}.{e.intento}",  # cada intento, un mensaje
        "correlation_id": e.trabajo_id,  # el trabajo: lo que vuelve en la respuesta
        "reply_to": COLA_RESPUESTAS,
        # Lo que el broker lo guarda sin entregar: pasado ese tiempo ya se habrá reenviado o dado por fallido. Y en una
        # cabecera, el momento exacto, por si espera en una cola de reintentos (allí la caducidad no cuenta). Ejercicio 3:
        # en la versión 2 también va en el cuerpo; la cabecera se queda mientras quede algún consumidor de la 1
        "expiration": str(max(1, int((e.caduca_en - e.generado_en).total_seconds() * 1000))),
        "timestamp": int(e.generado_en.timestamp()),
        "headers": {
            "x-version-esquema": VERSION_DEL_ESQUEMA,
            "x-caduca": e.caduca_en.isoformat(),
            "x-intento": e.intento,
        },
    }
    return json_format.MessageToDict(m), propiedades


def respuesta(tipo: str, cuerpo: bytes, correlation_id: str | None) -> RespuestaDeMaquetacionInputDTO:
    """La respuesta del maquetador. Lee el JSON canónico ignorando lo que no conoce (un campo nuevo del maquetador no
    rompe a Django). Un tipo desconocido, un JSON roto o un trabajo que no es el del correlation_id: no vale."""
    clases = {MAQUETADO: pb.InformeMaquetado, FALLIDA: pb.MaquetacionFallida}
    if tipo not in clases:
        raise MensajeNoValidoException(f"tipo desconocido: {tipo!r}")
    try:
        m = json_format.Parse(cuerpo, clases[tipo](), ignore_unknown_fields=True)
    except (json_format.ParseError, UnicodeDecodeError) as e:
        raise MensajeNoValidoException(f"{tipo}: {e}") from None
    if not m.trabajo_id or m.trabajo_id != correlation_id:
        raise MensajeNoValidoException(f"trabajo {m.trabajo_id!r} con correlation_id {correlation_id!r}")
    if tipo == MAQUETADO:
        return RespuestaDeMaquetacionInputDTO(m.trabajo_id, True, clave=m.clave, tamano=m.tamano, sha256=m.sha256)
    return RespuestaDeMaquetacionInputDTO(m.trabajo_id, False, motivo=m.motivo, reintentable=m.reintentable)


def caduca(cabeceras: dict) -> datetime | None:
    valor = (cabeceras or {}).get("x-caduca")
    return datetime.fromisoformat(valor) if valor else None
