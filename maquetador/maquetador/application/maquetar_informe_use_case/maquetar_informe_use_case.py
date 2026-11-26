# maquetador/application/maquetar_informe_use_case/maquetar_informe_use_case.py (módulos 118 y 122)
#
# El caso de uso del servicio. Lo llama el adapter de entrada de gRPC y, desde el módulo 122, el de la cola de RabbitMQ
# (a través de AtenderEncargoUseCase): el mismo caso de uso con otra puerta. No sabe de gRPC, ni de colas, ni de
# procesos, ni de WeasyPrint.
from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO
from maquetador.application.maquetar_informe_use_case.dtos.pdf_output_dto import PdfOutputDTO
from maquetador.application.maquetar_informe_use_case.i_maquetar_informe_use_case import IMaquetarInformeUseCase
from maquetador.application.ports.i_generador_de_pdf import IGeneradorDePdf
from maquetador.application.ports.i_reloj import IReloj
from maquetador.domain.enums.idioma import Idioma
from maquetador.domain.vo.zona_horaria import zona_horaria


class MaquetarInformeUseCase(IMaquetarInformeUseCase):
    def __init__(self, *, generador: IGeneradorDePdf, reloj: IReloj):
        self.generador, self.reloj = generador, reloj

    def ejecutar(self, entrada: MaquetarInformeInputDTO) -> PdfOutputDTO:
        idioma = Idioma.desde(entrada.idioma)  # antes de maquetar: un idioma que no hay no gasta ni un segundo de CPU
        # La hora del pie, aquí y no en el generador: la decide el servicio (su reloj y su zona) y el generador sigue
        # siendo una función pura, que da igual en qué proceso se ejecute
        generado = self.reloj.ahora()
        if entrada.momento is not None:  # módulo 122: el del encargo, en la zona del servicio
            generado = entrada.momento.astimezone(generado.tzinfo)
        if entrada.zona_horaria:  # ejercicio 2: la pide quien llama (el mismo instante, en otra zona)
            generado = generado.astimezone(zona_horaria(entrada.zona_horaria))
        return PdfOutputDTO(contenido=self.generador.pdf(entrada.datos, idioma, generado))
