# maquetador/infrastructure/grpc/mensajes.py — del mensaje de Protobuf al modelo del servicio (módulos 118 y 119)
#
# El mapper del adapter de entrada: lo generado por protoc no sale de infrastructure/grpc. Lo que no se puede leer
# (un decimal que no es un número, una fecha imposible) es DatosInvalidosException, como lo que el dominio rechaza.
from datetime import date
from decimal import Decimal, InvalidOperation

from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO
from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException
from maquetador.domain.vo.datos_del_informe import (
    CategoriaDelInforme,
    DatosDelInforme,
    DiaDeMasGasto,
    EstadisticasDelInforme,
    MesDeTendencia,
    MovimientoDelInforme,
    PresupuestoDelInforme,
    ResumenDelInforme,
)
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb


def a_entrada(peticion: pb.MaquetarInformeRequest) -> MaquetarInformeInputDTO:
    d, r = peticion.datos, peticion.datos.resumen
    resumen = ResumenDelInforme(
        mes=_fecha(r.mes),
        gastos=_decimal(r.gastos),
        ingresos=_decimal(r.ingresos),
        balance=_decimal(r.balance),
        variacion=_decimal(r.variacion) if r.HasField("variacion") else None,
        por_categoria=tuple(
            CategoriaDelInforme(c.nombre, c.color, _decimal(c.total), _decimal(c.porcentaje)) for c in r.por_categoria
        ),
        presupuestos=tuple(
            PresupuestoDelInforme(p.categoria, _decimal(p.importe), _decimal(p.gastado), p.porcentaje)
            for p in r.presupuestos
        ),
    )
    movimientos = tuple(
        MovimientoDelInforme(
            fecha=_fecha(m.fecha),
            concepto=m.concepto,
            cuenta=m.cuenta,
            importe=_decimal(m.importe),
            categoria=m.categoria if m.HasField("categoria") else None,  # optional: "" es una categoría, sin él no
        )
        for m in d.movimientos
    )
    return MaquetarInformeInputDTO(
        datos=DatosDelInforme(
            hogar=d.hogar,
            resumen=resumen,
            movimientos=movimientos,
            # Módulo 119: un cliente que aún no conoce los campos no los manda (sin la sección, como antes)
            estadisticas=_estadisticas(d.estadisticas) if d.HasField("estadisticas") else None,
            estadisticas_no_disponibles=d.estadisticas_no_disponibles,
        ),
        idioma=peticion.idioma,
        zona_horaria=peticion.zona_horaria,  # ejercicio 2: un cliente que no conoce el campo manda "" (la del servicio)
    )


def _estadisticas(e: pb.EstadisticasDelInforme) -> EstadisticasDelInforme:
    tendencia = tuple(
        MesDeTendencia(_fecha(m.mes), _decimal(m.gastos), _decimal(m.ingresos), _decimal(m.ahorro)) for m in e.tendencia
    )
    dia = (
        DiaDeMasGasto(e.dia_de_mas_gasto.dia, _decimal(e.dia_de_mas_gasto.gasto_medio))
        if e.HasField("dia_de_mas_gasto")
        else None
    )
    return EstadisticasDelInforme(tendencia=tendencia, dia_de_mas_gasto=dia)


def _decimal(d: pb.Decimal) -> Decimal:
    try:
        valor = Decimal(d.valor)
    except InvalidOperation:
        raise DatosInvalidosException(f"{d.valor!r} no es un decimal") from None
    if not valor.is_finite():  # Decimal("NaN") e "Infinity" se leen, pero no son importes
        raise DatosInvalidosException(f"{d.valor!r} no es un decimal")
    return valor


def _fecha(f: pb.Fecha) -> date:
    try:
        return date(f.anio, f.mes, f.dia)
    except ValueError:  # un mensaje sin el campo trae 0/0/0: tampoco es una fecha
        raise DatosInvalidosException(f"{f.anio}-{f.mes}-{f.dia} no es una fecha") from None
