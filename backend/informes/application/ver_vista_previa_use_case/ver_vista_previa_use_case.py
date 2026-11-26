# informes/application/ver_vista_previa_use_case/ver_vista_previa_use_case.py (módulos 118 y 123)
from core.application.ports.i_reloj import IReloj
from core.domain.enums.rol import Rol
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.shared.con_estadisticas import datos_del_mes
from informes.application.ver_vista_previa_use_case.dtos.ver_vista_previa_input_dto import VerVistaPreviaInputDTO
from informes.application.ver_vista_previa_use_case.i_ver_vista_previa_use_case import IVerVistaPreviaUseCase
from informes.domain.services.meses import comprobar_mes


class VerVistaPreviaUseCase(IVerVistaPreviaUseCase):
    """El PDF del mes AL MOMENTO, con una persona esperando (GET …/informes/2026-10/vista-previa/): no se guarda ni se
    envía. Lo que ve es lo que ya puede ver en el dashboard, así que basta con leer el hogar.

    Síncrono de punta a punta: si el maquetador no puede ahora, MaquetadorNoDisponibleException (un 503). El camino
    asíncrono (PedirInformeUseCase: un 202 y la notificación) sigue disponible para eso.

    Módulo 123: con la sección de estadísticas, como el informe del día 1 y con su misma degradación. El adapter
    llama en nombre de la persona que espera (token exchange), así que estadísticas decide con ella; el use case no
    lo sabe."""

    rol_minimo = Rol.LECTOR

    def __init__(
        self,
        *,
        datos: IDatosDelInforme,
        maquetador: IMaquetador,
        reloj: IReloj,
        estadisticas: IEstadisticasDelInforme | None = None,
    ):
        self.datos, self.maquetador, self.reloj, self.estadisticas = datos, maquetador, reloj, estadisticas

    def ejecutar(self, entrada: VerVistaPreviaInputDTO) -> bytes:
        entrada.actor.exigir(self.rol_minimo)
        mes = comprobar_mes(entrada.mes, self.reloj.hoy())
        datos = datos_del_mes(self.datos, self.estadisticas, entrada.hogar_id, mes)
        return self.maquetador.pdf(datos, entrada.idioma)
