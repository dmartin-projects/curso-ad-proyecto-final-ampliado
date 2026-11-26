# maquetador/infrastructure/grpc/servidor.py — el servidor gRPC (grpc.aio) y su arranque (módulos 118, 119, 120 y 124)
#
# Tres servicios en el mismo puerto: el del maquetador, el de salud (grpc.health.v1: SERVING / NOT_SERVING, lo que
# consultan el healthcheck de Docker, grpcurl o un balanceador) y, solo en desarrollo, reflection.
#
# Quién llama, en dos capas:
# - la conexión (120): mTLS. El puerto solo habla TLS, y el handshake exige un certificado de cliente de nuestra CA
#   (security/tls.py); después, que ese certificado sea de un cliente permitido (security/certificado_de_cliente.py);
# - la llamada (119): un JWT de servicio en la metadata, comprobado con el JWKS del authorization server de Gastos
#   (security/token_de_servicio.py), que viaja dentro del TLS.
# Y un segundo puerto, sin TLS y solo en loopback, para el healthcheck del contenedor: por él no pasa nada más (el
# interceptor del certificado rechaza cualquier otro método sin certificado).
import asyncio
import logging
import signal
from collections.abc import Callable
from dataclasses import dataclass

import grpc
from grpc_health.v1 import health, health_pb2, health_pb2_grpc
from grpc_reflection.v1alpha import reflection

from maquetador.ajustes import Ajustes, ajustes
from maquetador.application.maquetar_informe_use_case.i_maquetar_informe_use_case import IMaquetarInformeUseCase
from maquetador.infrastructure import container
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from maquetador.infrastructure.grpc.maquetador_servicer import MaquetadorServicer
from maquetador.infrastructure.grpc.metricas_red import MetricasRed
from maquetador.infrastructure.security import tls
from maquetador.infrastructure.security.certificado_de_cliente import CertificadoDeCliente
from maquetador.infrastructure.security.token_de_servicio import TokenDeServicio
from maquetador.infrastructure.security.token_ligado import TokenLigado
from maquetador.infrastructure.security.validador_de_tokens import ValidadorDeTokens
from maquetador.infrastructure.telemetry import caducidad, telemetria
from maquetador.infrastructure.telemetry.registro import configurar_logs

logger = logging.getLogger(__name__)
SERVICIO = pb.DESCRIPTOR.services_by_name["MaquetadorService"].full_name  # gastos.maquetador.v1.MaquetadorService
PARADA = 10.0  # s: lo que se deja terminar a las llamadas en curso al parar (Docker espera 10 s antes de SIGKILL)


@dataclass(frozen=True, slots=True)
class Puertos:
    servicio: int  # mTLS
    salud: int  # sin TLS, en loopback


def crear_servidor(
    a: Ajustes, maquetar: Callable[[], IMaquetarInformeUseCase], validador: ValidadorDeTokens | None = None
) -> tuple[grpc.aio.Server, health.aio.HealthServicer, Puertos]:
    """El servidor montado y sin arrancar, con los puertos en los que escucha (con "…:0", uno libre: los tests).
    `validador`: el de los tokens (por defecto, contra el JWKS de `a.jwks_url`; los tests pasan uno con sus claves).
    Sin su certificado (a.tls_dir), no se monta: no hay un modo sin TLS."""
    material = tls.leer(a.tls_dir)
    validador = validador or container.validador_de_tokens()
    servidor = grpc.aio.server(
        # Load shedding: con `concurrentes` llamadas en curso, la siguiente recibe RESOURCE_EXHAUSTED sin esperar
        maximum_concurrent_rpcs=a.concurrentes,
        # Primero la traza (también la de una llamada rechazada); después, quién se conecta y quién llama
        interceptors=[
            *telemetria.interceptores(),
            MetricasRed(),  # módulo 124: duración y código de cada llamada, también de las rechazadas
            CertificadoDeCliente(a.clientes),
            TokenLigado(exigir=a.exigir_cnf),  # ejercicio 1 (RFC 8705): el token, de ESTA conexión
            TokenDeServicio(validador),
        ],
    )
    servicer = MaquetadorServicer(maquetar, tiempo_minimo=a.tiempo_minimo, trozo=a.trozo)
    pb_grpc.add_MaquetadorServiceServicer_to_server(servicer, servidor)
    salud = health.aio.HealthServicer()
    health_pb2_grpc.add_HealthServicer_to_server(salud, servidor)
    if a.reflection:
        nombres = (SERVICIO, health_pb2.DESCRIPTOR.services_by_name["Health"].full_name, reflection.SERVICE_NAME)
        reflection.enable_server_reflection(nombres, servidor)
    puertos = Puertos(
        servicio=servidor.add_secure_port(a.direccion, tls.credenciales_de_servidor(material)),
        salud=servidor.add_insecure_port(a.direccion_salud),  # el validador de Ajustes: solo loopback
    )
    return servidor, salud, puertos


async def marcar(salud: health.aio.HealthServicer, estado) -> None:
    for nombre in ("", SERVICIO):  # "": el servidor entero, lo que pregunta un health check sin servicio
        await salud.set(nombre, estado)


async def servir(a: Ajustes) -> None:
    generador = container.generador()
    generador.calentar()  # los procesos del pool, con WeasyPrint ya importado: el primer PDF no paga el arranque
    servidor, salud, puertos = crear_servidor(a, container.maquetar_informe)
    await servidor.start()
    await marcar(salud, health_pb2.HealthCheckResponse.SERVING)
    logger.info(
        "Maquetador escuchando en el puerto %s con mTLS (salud: %s; reflection: %s)",
        puertos.servicio,
        puertos.salud,
        a.reflection,
    )

    parar = asyncio.Event()
    for senal in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(senal, parar.set)
    await parar.wait()
    # Parada ordenada: primero NOT_SERVING (quien mira la salud deja de mandar), y las llamadas en curso terminan;
    # las nuevas reciben UNAVAILABLE, que el cliente reintenta en otro sitio (su retryPolicy)
    await marcar(salud, health_pb2.HealthCheckResponse.NOT_SERVING)
    await servidor.stop(PARADA)
    generador.cerrar()


def main() -> None:
    configurar_logs()  # módulo 124: texto o JSON (LOG_FORMAT), con el trace_id
    if telemetria.configurar("maquetador"):
        caducidad.registrar(ajustes().tls_dir)  # los días que le quedan a su certificado (alerta a 14)
    asyncio.run(servir(ajustes()))
