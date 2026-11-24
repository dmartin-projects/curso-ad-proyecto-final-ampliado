# informes/domain/read_models/datos_del_informe.py — lo que lleva el PDF del mes (módulo 88)
#
# Datos planos, en las palabras de los informes: los reúne el use case con IDatosDelInforme y se los da al
# maquetador, que no lee nada más. Las piezas solo existen dentro de DatosDelInforme: van en el mismo archivo.
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CategoriaDelInforme:
    nombre: str  # la categoría principal (las subcategorías suman en su padre), o «Sin categoría»
    color: str
    total: Decimal
    porcentaje: Decimal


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
    mes: date  # día 1: lo que espera el filtro |date de la plantilla
    gastos: Decimal
    ingresos: Decimal
    balance: Decimal
    variacion: Decimal | None  # frente al mes anterior, en %; None si el anterior no tuvo gastos
    por_categoria: tuple[CategoriaDelInforme, ...]
    presupuestos: tuple[PresupuestoDelInforme, ...]


@dataclass(frozen=True, slots=True)
class DatosDelInforme:
    hogar: str  # su nombre
    resumen: ResumenDelInforme  # los mismos números que el dashboard
    movimientos: tuple[MovimientoDelInforme, ...]  # ordenados por la categoría: {% regroup %} agrupa consecutivos
