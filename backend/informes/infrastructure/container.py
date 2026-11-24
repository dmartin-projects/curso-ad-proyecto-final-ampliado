# informes/infrastructure/container.py — composition root de los informes (módulos 88 y 118)
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.clock.reloj_django import RelojDjango
from core.infrastructure.database.unidad_de_trabajo_django import UnidadDeTrabajoDjango
from informes.application.generar_informe_use_case.generar_informe_use_case import GenerarInformeUseCase
from informes.application.generar_informe_use_case.i_generar_informe_use_case import IGenerarInformeUseCase
from informes.application.listar_hogares_sin_informe_use_case.i_listar_hogares_sin_informe_use_case import (
    IListarHogaresSinInformeUseCase,
)
from informes.application.listar_hogares_sin_informe_use_case.listar_hogares_sin_informe_use_case import (
    ListarHogaresSinInformeUseCase,
)
from informes.application.listar_informes_use_case.i_listar_informes_use_case import IListarInformesUseCase
from informes.application.listar_informes_use_case.listar_informes_use_case import ListarInformesUseCase
from informes.application.obtener_informe_use_case.i_obtener_informe_use_case import IObtenerInformeUseCase
from informes.application.obtener_informe_use_case.obtener_informe_use_case import ObtenerInformeUseCase
from informes.application.pedir_informe_use_case.i_pedir_informe_use_case import IPedirInformeUseCase
from informes.application.pedir_informe_use_case.pedir_informe_use_case import PedirInformeUseCase
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.ver_vista_previa_use_case.i_ver_vista_previa_use_case import IVerVistaPreviaUseCase
from informes.application.ver_vista_previa_use_case.ver_vista_previa_use_case import VerVistaPreviaUseCase
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure.database.repositories.informe_command_repository_orm import InformeCommandRepositoryORM
from informes.infrastructure.database.repositories.informe_query_service_orm import InformeQueryServiceORM
from informes.infrastructure.finanzas.datos_del_informe_en_finanzas import DatosDelInformeEnFinanzas
from informes.infrastructure.grpc.maquetador_grpc import MaquetadorGrpc
from informes.infrastructure.messaging.publicador_eventos_django import PublicadorEventosDjango
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint


# ── Quién hace el PDF (módulo 118): INFORMES_MAQUETADOR ──
def maquetador(*, timeout: float | None = None) -> IMaquetador:
    """local (WeasyPrint aquí) o grpc (el servicio maquetador). `timeout`: el deadline de la llamada por gRPC."""
    if settings.INFORMES_MAQUETADOR == "local":
        return MaquetadorWeasyPrint()
    if settings.INFORMES_MAQUETADOR == "grpc":
        destino = settings.MAQUETADOR_GRPC_DESTINO
        if not settings.MAQUETADOR_SECRETO:
            raise ImproperlyConfigured("INFORMES_MAQUETADOR=grpc necesita MAQUETADOR_SECRETO (el del maquetador)")
        return MaquetadorGrpc(
            destino,
            timeout=timeout or settings.MAQUETADOR_GRPC_TIMEOUT,
            # Uno por destino: un maquetador caído no abre el circuito de otro. 5 fallos seguidos → 30 s sin llamarlo
            circuito=CircuitBreaker(
                f"maquetador:{destino}", umbral=5, enfriamiento=30, cuentan=(MaquetadorNoDisponibleException,)
            ),
            secreto=settings.MAQUETADOR_SECRETO,
        )
    raise ValueError(f"INFORMES_MAQUETADOR={settings.INFORMES_MAQUETADOR!r}: local o grpc")


def pedir_informe() -> IPedirInformeUseCase:
    return PedirInformeUseCase(eventos=PublicadorEventosDjango(), uow=UnidadDeTrabajoDjango(), reloj=RelojDjango())


def generar_informe() -> IGenerarInformeUseCase:
    return GenerarInformeUseCase(
        informes=InformeCommandRepositoryORM(),
        datos=DatosDelInformeEnFinanzas(),
        maquetador=maquetador(),
        eventos=PublicadorEventosDjango(),
        uow=UnidadDeTrabajoDjango(),
        reloj=RelojDjango(),
    )


def ver_vista_previa() -> IVerVistaPreviaUseCase:
    return VerVistaPreviaUseCase(
        datos=DatosDelInformeEnFinanzas(),
        maquetador=maquetador(timeout=settings.MAQUETADOR_GRPC_TIMEOUT_VISTA_PREVIA),
        reloj=RelojDjango(),
    )


# ── Lectura ──
def listar_informes() -> IListarInformesUseCase:
    return ListarInformesUseCase(informes=InformeQueryServiceORM())


def obtener_informe() -> IObtenerInformeUseCase:
    return ObtenerInformeUseCase(informes=InformeQueryServiceORM())


def listar_hogares_sin_informe() -> IListarHogaresSinInformeUseCase:
    return ListarHogaresSinInformeUseCase(informes=InformeQueryServiceORM())
