# maquetador/infrastructure/grpc/maquetador_servicer.py — adapter de entrada: el servicio gRPC (módulo 118)
import asyncio
from collections.abc import AsyncIterator, Callable

import grpc

from maquetador.application.maquetar_informe_use_case.i_maquetar_informe_use_case import IMaquetarInformeUseCase
from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from maquetador.infrastructure.grpc.mensajes import a_entrada


class MaquetadorServicer(pb_grpc.MaquetadorServiceServicer):
    def __init__(self, maquetar: Callable[[], IMaquetarInformeUseCase], *, tiempo_minimo: float, trozo: int):
        self.maquetar, self.tiempo_minimo, self.trozo = maquetar, tiempo_minimo, trozo

    async def MaquetarInforme(  # el nombre del RPC en el .proto (CamelCase)
        self, request: pb.MaquetarInformeRequest, context: grpc.aio.ServicerContext
    ) -> AsyncIterator[pb.MaquetarInformeResponse]:
        # El deadline viaja con la llamada (cabecera grpc-timeout): el servidor sabe cuánto le queda a quien espera.
        # Si no llega para un PDF, ni empieza: el que llama ya habrá desistido cuando termine
        restante = context.time_remaining()
        if restante is not None and restante < self.tiempo_minimo:
            await context.abort(
                grpc.StatusCode.DEADLINE_EXCEEDED,
                f"Quedan {restante:.2f} s del deadline; maquetar necesita al menos {self.tiempo_minimo:g} s",
            )
        try:
            entrada = a_entrada(request)
            # El use case es síncrono y espera a su proceso del pool: en un hilo, para no parar el event loop
            pdf = await asyncio.to_thread(self.maquetar().ejecutar, entrada)
        except DatosInvalidosException as e:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(e))
        for inicio in range(0, len(pdf.contenido), self.trozo):
            yield pb.MaquetarInformeResponse(trozo=pdf.contenido[inicio : inicio + self.trozo])
