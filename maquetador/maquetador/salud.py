# maquetador/salud.py — `python -m maquetador.salud`: el HEALTHCHECK del Dockerfile (módulos 118 y 120)
#
# Pregunta al servicio de salud de gRPC (grpc.health.v1) del propio contenedor: 0 si responde SERVING, 1 si no. El
# grpc_health_probe oficial es otro binario que meter en la imagen; con grpcio ya instalado, son diez líneas.
# Por el puerto de la salud (MAQUETADOR_DIRECCION_SALUD), sin TLS y en loopback: el healthcheck no tiene certificado
# de cliente, y el puerto del servicio exige uno.
import sys

import grpc
from grpc_health.v1 import health_pb2, health_pb2_grpc

from maquetador.ajustes import ajustes


def main() -> int:
    with grpc.insecure_channel(ajustes().direccion_salud) as canal:
        try:
            r = health_pb2_grpc.HealthStub(canal).Check(health_pb2.HealthCheckRequest(service=""), timeout=3)
        except grpc.RpcError as e:
            print(f"maquetador: {e.code().name}", file=sys.stderr)
            return 1
    print(f"maquetador: {health_pb2.HealthCheckResponse.ServingStatus.Name(r.status)}")
    return 0 if r.status == health_pb2.HealthCheckResponse.SERVING else 1


if __name__ == "__main__":
    sys.exit(main())
