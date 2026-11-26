# maquetador/application/atender_encargo_use_case/atender_encargo_use_case.py (módulo 122)
#
# Un encargo de la cola: maquetar (el mismo caso de uso que gRPC) y dejar el PDF donde dice. Lo que se contesta (la
# clave, el tamaño y el SHA-256) lo publica el adapter de la cola DESPUÉS de esto, y el ack va después de publicar.
#
# Idempotente por la clave del trabajo, y por eso sin outbox: el maquetador no guarda nada propio (no tiene base de
# datos). Repetir un encargo (RabbitMQ lo entrega otra vez si el proceso cae antes del ack) vuelve a maquetar y a
# subir a la MISMA clave, que el almacenamiento sustituye de golpe, y vuelve a contestar: quien encargó se queda con la
# primera respuesta. No hay un estado local que deba cambiar a la vez que se publica (lo que el outbox protege en
# Django): si cae en medio, lo que queda a medias se repite entero.
import hashlib

from maquetador.application.atender_encargo_use_case.dtos.atender_encargo_input_dto import AtenderEncargoInputDTO
from maquetador.application.atender_encargo_use_case.dtos.entregado_output_dto import EntregadoOutputDTO
from maquetador.application.atender_encargo_use_case.i_atender_encargo_use_case import IAtenderEncargoUseCase
from maquetador.application.maquetar_informe_use_case.i_maquetar_informe_use_case import IMaquetarInformeUseCase
from maquetador.application.ports.i_subida_de_pdf import ISubidaDePdf


class AtenderEncargoUseCase(IAtenderEncargoUseCase):
    def __init__(self, *, maquetar: IMaquetarInformeUseCase, subida: ISubidaDePdf):
        self.maquetar, self.subida = maquetar, subida

    def ejecutar(self, entrada: AtenderEncargoInputDTO) -> EntregadoOutputDTO:
        pdf = self.maquetar.ejecutar(entrada.maquetar).contenido
        self.subida.subir(entrada.url, pdf)
        return EntregadoOutputDTO(
            trabajo_id=entrada.trabajo_id, clave=entrada.clave, tamano=len(pdf), sha256=hashlib.sha256(pdf).hexdigest()
        )
