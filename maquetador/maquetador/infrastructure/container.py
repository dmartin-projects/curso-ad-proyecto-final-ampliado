# maquetador/infrastructure/container.py — composition root del maquetador (módulos 118 y 119)
#
# El ÚNICO sitio que sabe qué implementación va detrás de cada port. Funciones, como en estadísticas (89): el servidor
# gRPC pide container.maquetar_informe() en cada llamada.
from functools import lru_cache

from maquetador.ajustes import ajustes
from maquetador.application.maquetar_informe_use_case.i_maquetar_informe_use_case import IMaquetarInformeUseCase
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.application.ports.i_reloj import IReloj
from maquetador.infrastructure.clock.reloj_sistema import RelojSistema
from maquetador.infrastructure.pdf.generador_en_procesos import GeneradorEnProcesos
from maquetador.infrastructure.security.claves_del_emisor import ClavesDelEmisor
from maquetador.infrastructure.security.validador_de_tokens import ValidadorDeTokens


def reloj() -> IReloj:
    return RelojSistema(ajustes().zona_horaria)


@lru_cache
def generador() -> GeneradorEnProcesos:
    """Uno por proceso: es el pool, y sus procesos viven lo que vive el servidor."""
    return GeneradorEnProcesos(ajustes().procesos)


def maquetar_informe() -> IMaquetarInformeUseCase:
    return MaquetarInformeUseCase(generador=generador(), reloj=reloj())


@lru_cache
def claves() -> ClavesDelEmisor:
    """Una por proceso: la caché del JWKS vive en ella (módulo 119)."""
    return ClavesDelEmisor(str(ajustes().jwks_url))


def validador_de_tokens() -> ValidadorDeTokens:
    a = ajustes()
    return ValidadorDeTokens(claves(), emisor=a.emisor, audiencia=a.audiencia)
