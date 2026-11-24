# maquetador/domain/vo/datos_del_informe.py — lo que lleva el PDF del mes (módulo 118)
#
# Los mismos datos que DatosDelInforme de Django (informes/domain/read_models, módulo 88), en el modelo de ESTE
# servicio: llegan por un contrato (el .proto), no por un import. Son value objects que se validan al crearse: el
# maquetador no se fía de quien lo llama (otro servicio, con su propio ciclo de despliegue), y un dato que no vale es
# DatosInvalidosException (INVALID_ARGUMENT), no un PDF raro ni un 500.
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException

COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True, slots=True)
class CategoriaDelInforme:
    nombre: str  # la categoría principal (las subcategorías suman en su padre), o «Sin categoría»
    color: str  # #rrggbb
    total: Decimal
    porcentaje: Decimal

    def __post_init__(self):
        # El color acaba dentro de un atributo style: con cualquier texto, sería CSS de quien llama (otra regla, una
        # url(…)). Solo un #rrggbb no puede ser otra cosa
        if not COLOR.fullmatch(self.color):
            raise DatosInvalidosException(f"Color {self.color!r}: tiene que ser #rrggbb")


@dataclass(frozen=True, slots=True)
class PresupuestoDelInforme:
    categoria: str
    importe: Decimal
    gastado: Decimal
    porcentaje: int


@dataclass(frozen=True, slots=True)
class MovimientoDelInforme:
    fecha: date
    concepto: str
    cuenta: str
    importe: Decimal
    categoria: str | None  # «Padre › Hija» si es una subcategoría; None: sin categoría


@dataclass(frozen=True, slots=True)
class ResumenDelInforme:
    mes: date  # el día 1 del mes
    gastos: Decimal
    ingresos: Decimal
    balance: Decimal
    variacion: Decimal | None  # frente al mes anterior, en %; None si el anterior no tuvo gastos
    por_categoria: tuple[CategoriaDelInforme, ...]
    presupuestos: tuple[PresupuestoDelInforme, ...]

    def __post_init__(self):
        if self.mes.day != 1:
            raise DatosInvalidosException(f"El mes es su día 1, no {self.mes:%Y-%m-%d}")


@dataclass(frozen=True, slots=True)
class DatosDelInforme:
    hogar: str  # su nombre
    resumen: ResumenDelInforme
    movimientos: tuple[MovimientoDelInforme, ...]  # ordenados por la categoría: se agrupan los consecutivos

    def __post_init__(self):
        if not self.hogar.strip():
            raise DatosInvalidosException("El informe necesita el nombre del hogar")
