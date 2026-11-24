# maquetador/application/maquetar_informe_use_case/maquetar_informe_use_case.py (módulo 118)
#
# El caso de uso del servicio. Lo llama el adapter de entrada de gRPC (y, en los módulos siguientes, los de la cola y
# del REST asíncrono: el mismo caso de uso con otras puertas). No sabe de gRPC, ni de procesos, ni de WeasyPrint.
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
        if entrada.zona_horaria:  # ejercicio 2: la pide quien llama (el mismo instante, en otra zona)
            generado = generado.astimezone(zona_horaria(entrada.zona_horaria))
        return PdfOutputDTO(contenido=self.generador.pdf(entrada.datos, idioma, generado))
