# maquetador/infrastructure/cola/mensajes.py — los mensajes de la cola, en su contrato (módulo 122)
#
# El contrato es contratos/gastos/maquetador/v1/maquetador.proto; en la cola viaja su JSON canónico. Los datos del
# informe se leen con el mismo mapper que gRPC (a_entrada). Se ignora lo que no se conoce: un campo nuevo de Django no
# rompe a un maquetador que aún no lo tiene.
from datetime import UTC

from google.protobuf import json_format

from maquetador.application.atender_encargo_use_case.dtos.atender_encargo_input_dto import AtenderEncargoInputDTO
from maquetador.application.atender_encargo_use_case.dtos.entregado_output_dto import EntregadoOutputDTO
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from maquetador.infrastructure.grpc.mensajes import a_entrada

ENCARGO = pb.MaquetarInformeEncargo.DESCRIPTOR.full_name
MAQUETADO = pb.InformeMaquetado.DESCRIPTOR.full_name
FALLIDA = pb.MaquetacionFallida.DESCRIPTOR.full_name
VERSIONES = frozenset({"1"})  # las de x-version-esquema que se entienden


class MensajeNoValidoException(ValueError):
    """Un encargo que no se puede leer (ni el trabajo): a la DLQ, sin contestar a nadie."""


def leer_encargo(cuerpo: bytes, correlation_id: str | None) -> pb.MaquetarInformeEncargo:
    try:
        m = json_format.Parse(cuerpo, pb.MaquetarInformeEncargo(), ignore_unknown_fields=True)
    except (json_format.ParseError, UnicodeDecodeError) as e:
        raise MensajeNoValidoException(f"no es un {ENCARGO}: {e}") from None
    if not m.trabajo_id or m.trabajo_id != correlation_id:
        raise MensajeNoValidoException(f"trabajo {m.trabajo_id!r} con correlation_id {correlation_id!r}")
    if not m.HasField("peticion") or not m.entrega.url or not m.entrega.clave:
        raise MensajeNoValidoException("sin datos o sin entrega")
    return m


def a_atender(m: pb.MaquetarInformeEncargo) -> AtenderEncargoInputDTO:
    """DatosInvalidosException si los datos no se pueden maquetar (el trabajo sí se conoce: se contesta)."""
    maquetar = a_entrada(m.peticion)
    if m.HasField("generado_en"):
        maquetar = maquetar.model_copy(update={"momento": m.generado_en.ToDatetime(tzinfo=UTC)})
    return AtenderEncargoInputDTO(trabajo_id=m.trabajo_id, maquetar=maquetar, url=m.entrega.url, clave=m.entrega.clave)


def maquetado(e: EntregadoOutputDTO) -> bytes:
    m = pb.InformeMaquetado(trabajo_id=e.trabajo_id, clave=e.clave, tamano=e.tamano, sha256=e.sha256)
    return json_format.MessageToJson(m, indent=None).encode()


def fallida(trabajo_id: str, motivo: str, *, reintentable: bool) -> bytes:
    m = pb.MaquetacionFallida(trabajo_id=trabajo_id, motivo=motivo, reintentable=reintentable)
    return json_format.MessageToJson(m, indent=None).encode()
