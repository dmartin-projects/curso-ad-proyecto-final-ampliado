# informes/application/ver_vista_previa_use_case/ver_vista_previa_use_case.py (módulo 118)
from core.application.ports.i_reloj import IReloj
from core.domain.enums.rol import Rol
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.ver_vista_previa_use_case.dtos.ver_vista_previa_input_dto import VerVistaPreviaInputDTO
from informes.application.ver_vista_previa_use_case.i_ver_vista_previa_use_case import IVerVistaPreviaUseCase
from informes.domain.services.meses import comprobar_mes


class VerVistaPreviaUseCase(IVerVistaPreviaUseCase):
    """El PDF del mes AL MOMENTO, con una persona esperando (GET …/informes/2026-10/vista-previa/): no se guarda ni se
    envía. Lo que ve es lo que ya puede ver en el dashboard, así que basta con leer el hogar.

    Síncrono de punta a punta: si el maquetador no puede ahora, MaquetadorNoDisponibleException (un 503). El camino
    asíncrono (PedirInformeUseCase: un 202 y la notificación) sigue disponible para eso."""

    rol_minimo = Rol.LECTOR

    def __init__(self, *, datos: IDatosDelInforme, maquetador: IMaquetador, reloj: IReloj):
        self.datos, self.maquetador, self.reloj = datos, maquetador, reloj

    def ejecutar(self, entrada: VerVistaPreviaInputDTO) -> bytes:
        entrada.actor.exigir(self.rol_minimo)
        mes = comprobar_mes(entrada.mes, self.reloj.hoy())
        return self.maquetador.pdf(self.datos.del_mes(entrada.hogar_id, mes), entrada.idioma)
