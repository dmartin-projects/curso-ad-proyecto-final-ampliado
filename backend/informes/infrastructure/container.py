# informes/infrastructure/container.py — composition root de los informes (módulos 88, 118, 119, 120, 122, 123 y 124)
from django.conf import settings

from core.domain.vo.credencial_de_persona import CredencialDePersona
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.clock.reloj_django import RelojDjango
from core.infrastructure.database.unidad_de_trabajo_django import UnidadDeTrabajoDjango
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.infrastructure.identidad.auth_delegada import AuthDelegada
from core.infrastructure.identidad.fabrica import tls_de_servicio, tokens_de_servicio, tokens_delegados
from core.infrastructure.telemetry import red
from eventos.infrastructure import container as eventos
from informes.application.barrer_encargos_use_case.barrer_encargos_use_case import BarrerEncargosUseCase
from informes.application.barrer_encargos_use_case.i_barrer_encargos_use_case import IBarrerEncargosUseCase
from informes.application.confirmar_encargos_use_case.confirmar_encargos_use_case import ConfirmarEncargosUseCase
from informes.application.confirmar_encargos_use_case.i_confirmar_encargos_use_case import IConfirmarEncargosUseCase
from informes.application.encargar_informe_use_case.encargar_informe_use_case import EncargarInformeUseCase
from informes.application.encargar_informe_use_case.i_encargar_informe_use_case import IEncargarInformeUseCase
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
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.application.ports.i_maquetador import IMaquetador
from informes.application.recibir_maquetacion_use_case.i_recibir_maquetacion_use_case import (
    IRecibirMaquetacionUseCase,
)
from informes.application.recibir_maquetacion_use_case.recibir_maquetacion_use_case import RecibirMaquetacionUseCase
from informes.application.shared.encargador import Encargador
from informes.application.ver_vista_previa_use_case.i_ver_vista_previa_use_case import IVerVistaPreviaUseCase
from informes.application.ver_vista_previa_use_case.ver_vista_previa_use_case import VerVistaPreviaUseCase
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure.cola.encargos_por_outbox import EncargosPorOutbox
from informes.infrastructure.database.repositories.informe_command_repository_orm import InformeCommandRepositoryORM
from informes.infrastructure.database.repositories.informe_query_service_orm import InformeQueryServiceORM
from informes.infrastructure.estadisticas.estadisticas_por_http import (
    SCOPES_DE_SERVICIO,
    SCOPES_EN_NOMBRE_DE,
    EstadisticasPorHttp,
    Transitorio,
)
from informes.infrastructure.finanzas.datos_del_informe_en_finanzas import DatosDelInformeEnFinanzas
from informes.infrastructure.grpc.maquetador_grpc import MaquetadorGrpc
from informes.infrastructure.messaging.publicador_eventos_django import PublicadorEventosDjango
from informes.infrastructure.pdf.maquetador_en_sombra import MaquetadorEnSombra
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint
from informes.infrastructure.storage.entregas_en_el_almacen import EntregasEnElAlmacen


# ── Quién hace el PDF (módulo 118): INFORMES_MAQUETADOR ──
def maquetador(*, timeout: float | None = None, sombra: bool = True) -> IMaquetador:
    """local (WeasyPrint aquí) o grpc (el servicio maquetador). `timeout`: el deadline de la llamada por gRPC.

    Ejercicio 1: sombra, el local y, de sombra, el de gRPC (se comparan; vale el local). Con `sombra=False` (la vista
    previa: hay alguien esperando), solo el local.

    Módulo 122: cola, el informe del día 1 y el que se pide se ENCARGAN por RabbitMQ (encargar_informe); lo síncrono
    (la vista previa, con una persona esperando) sigue por gRPC."""
    if settings.INFORMES_MAQUETADOR == "local" or (settings.INFORMES_MAQUETADOR == "sombra" and not sombra):
        return MaquetadorWeasyPrint()
    if settings.INFORMES_MAQUETADOR == "sombra":
        return MaquetadorEnSombra(MaquetadorWeasyPrint(), _grpc(timeout), muestreo=settings.MAQUETADOR_SOMBRA_MUESTREO)
    if settings.INFORMES_MAQUETADOR in ("grpc", "cola"):
        return _grpc(timeout)
    raise ValueError(f"INFORMES_MAQUETADOR={settings.INFORMES_MAQUETADOR!r}: local, grpc, sombra o cola")


def circuito_del_maquetador(destino: str) -> CircuitBreaker:
    """Uno por destino: un maquetador caído no abre el circuito de otro. 5 fallos seguidos → 30 s sin llamarlo. El
    nombre es la clave en Redis: la métrica de su estado (metrics/metricas_circuitos.py) lee el mismo."""
    return CircuitBreaker(
        f"maquetador:{destino}", umbral=5, enfriamiento=30, cuentan=(MaquetadorNoDisponibleException,)
    )


def circuito_de_estadisticas(url: str) -> CircuitBreaker:
    """Uno por destino: 5 fallos seguidos → 30 s sin llamarlo (los informes salen sin la sección, sin esperar)."""
    return CircuitBreaker(f"estadisticas:{url}", umbral=5, enfriamiento=30, cuentan=(Transitorio,))


def _grpc(timeout: float | None) -> MaquetadorGrpc:
    destino = settings.MAQUETADOR_GRPC_DESTINO
    return MaquetadorGrpc(
        destino,
        timeout=timeout or settings.MAQUETADOR_GRPC_TIMEOUT,
        circuito=circuito_del_maquetador(destino),
        # Módulo 119: quién llama. Sin la clave de gastos-backend, ImproperlyConfigured (no hay llamada sin identidad)
        tokens=tokens_de_servicio(),
        audiencia=settings.MAQUETADOR_AUDIENCIA,
        tls=tls_de_servicio(),  # módulo 120: mTLS. Sin el certificado de gastos-backend, ImproperlyConfigured
        zona_horaria=settings.TIME_ZONE,  # ejercicio 2 del 118: la misma que usa el adapter local
    )


# ── La sección de estadísticas (módulo 119): INFORMES_ESTADISTICAS_URL ──
def estadisticas(en_nombre_de: CredencialDePersona | None = None) -> IEstadisticasDelInforme | None:
    """El servicio de estadísticas por REST, o None si no está configurado (el informe sale sin la sección).

    Sin persona (el informe del día 1, una tarea): gastos-backend en su propio nombre, con client credentials.
    Módulo 123, con persona (la vista previa): en su nombre, con un token exchange de su token; estadísticas
    comprueba que es miembro del hogar. La identidad la elige el composition root; el adapter es el mismo."""
    url = settings.INFORMES_ESTADISTICAS_URL
    if not url:
        return None
    audiencia = settings.ESTADISTICAS_AUDIENCIA
    if en_nombre_de is None:
        auth, camino = AuthDeServicio(tokens_de_servicio(), audiencia, SCOPES_DE_SERVICIO), red.REST_M2M
    else:
        auth, camino = AuthDelegada(tokens_delegados(), en_nombre_de, audiencia, SCOPES_EN_NOMBRE_DE), red.REST_OBO
    return EstadisticasPorHttp(
        url,
        auth=auth,
        camino=camino,  # módulo 124: las métricas RED, por identidad
        tls=tls_de_servicio(),  # módulo 120: el endpoint interno solo se sirve con mTLS
        circuito=circuito_de_estadisticas(url),
        timeout=settings.INFORMES_ESTADISTICAS_TIMEOUT,
    )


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
        estadisticas=estadisticas(),  # módulo 119: en su propio nombre (no hay persona: lo pide una tarea)
    )


# ── El informe por la cola (módulo 122): encargar, recibir, confirmar y barrer ──
def _encargador() -> Encargador:
    return Encargador(
        entregas=EntregasEnElAlmacen(),
        reloj=RelojDjango(),
        timeout=settings.INFORMES_ENCARGO_TIMEOUT,
        factor=settings.INFORMES_ENCARGO_FACTOR,  # ejercicio 2
    )


def _encargos() -> EncargosPorOutbox:
    # Ejercicio 1: con INFORMES_FIRMAR_ENCARGOS, cada encargo lleva su JWS (la clave de gastos-backend del 119)
    firma_con = None
    if settings.INFORMES_FIRMAR_ENCARGOS:
        firma_con = (settings.CLIENTE_DE_SERVICIO["client_id"], settings.CLIENTE_DE_SERVICIO["clave"])
    return EncargosPorOutbox(eventos.outbox(), firma_con=firma_con)


def encargar_informe() -> IEncargarInformeUseCase:
    return EncargarInformeUseCase(
        informes=InformeCommandRepositoryORM(),
        datos=DatosDelInformeEnFinanzas(),
        encargos=_encargos(),
        encargador=_encargador(),
        uow=UnidadDeTrabajoDjango(),
        reloj=RelojDjango(),
        estadisticas=estadisticas(),
    )


def recibir_maquetacion() -> IRecibirMaquetacionUseCase:
    return RecibirMaquetacionUseCase(
        informes=InformeCommandRepositoryORM(),
        entregas=EntregasEnElAlmacen(),
        encargos=_encargos(),
        encargador=_encargador(),
        datos=DatosDelInformeEnFinanzas(),
        eventos=PublicadorEventosDjango(),
        uow=UnidadDeTrabajoDjango(),
        reloj=RelojDjango(),
        intentos=settings.INFORMES_ENCARGO_INTENTOS,
        estadisticas=estadisticas(),
    )


def confirmar_encargos() -> IConfirmarEncargosUseCase:
    return ConfirmarEncargosUseCase(informes=InformeCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


def barrer_encargos() -> IBarrerEncargosUseCase:
    return BarrerEncargosUseCase(
        informes=InformeCommandRepositoryORM(),
        datos=DatosDelInformeEnFinanzas(),
        encargos=_encargos(),
        encargador=_encargador(),
        eventos=PublicadorEventosDjango(),
        uow=UnidadDeTrabajoDjango(),
        reloj=RelojDjango(),
        timeout=settings.INFORMES_ENCARGO_TIMEOUT,
        intentos=settings.INFORMES_ENCARGO_INTENTOS,
        estadisticas=estadisticas(),
        factor=settings.INFORMES_ENCARGO_FACTOR,  # ejercicio 2: la saga completa
        plazo=settings.INFORMES_ENCARGO_PLAZO,
    )


def ver_vista_previa(persona: CredencialDePersona | None = None) -> IVerVistaPreviaUseCase:
    """`persona`: el token con el que ha llamado (la view lo saca de la petición). Sin él (una sesión de Django, sin
    token que cambiar), la vista previa no lleva la sección de estadísticas: nunca en nombre propio con una persona
    delante (gastos-backend podría pedir cualquier hogar; así, estadísticas decide con la persona)."""
    return VerVistaPreviaUseCase(
        datos=DatosDelInformeEnFinanzas(),
        maquetador=maquetador(timeout=settings.MAQUETADOR_GRPC_TIMEOUT_VISTA_PREVIA, sombra=False),
        reloj=RelojDjango(),
        estadisticas=estadisticas(en_nombre_de=persona) if persona is not None else None,  # módulo 123
    )


# ── Lectura ──
def listar_informes() -> IListarInformesUseCase:
    return ListarInformesUseCase(informes=InformeQueryServiceORM())


def obtener_informe() -> IObtenerInformeUseCase:
    return ObtenerInformeUseCase(informes=InformeQueryServiceORM())


def listar_hogares_sin_informe() -> IListarHogaresSinInformeUseCase:
    return ListarHogaresSinInformeUseCase(informes=InformeQueryServiceORM())
