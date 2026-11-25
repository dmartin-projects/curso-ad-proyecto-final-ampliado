# informes/infrastructure/grpc/mensajes.py — de DatosDelInforme al mensaje del contrato (módulos 118 y 119)
#
# El mapper del adapter de salida: el resto de Django no ve nunca un mensaje de Protobuf.
from datetime import date
from decimal import Decimal

from informes.domain.read_models.datos_del_informe import DatosDelInforme, EstadisticasDelInforme
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb


def a_peticion(datos: DatosDelInforme, idioma: str | None, zona_horaria: str = "") -> pb.MaquetarInformeRequest:
    r = datos.resumen
    resumen = pb.ResumenDelInforme(
        mes=_fecha(r.mes),
        gastos=_decimal(r.gastos),
        ingresos=_decimal(r.ingresos),
        balance=_decimal(r.balance),
        variacion=None if r.variacion is None else _decimal(r.variacion),  # sin el campo: «no hubo gastos antes»
        por_categoria=[
            pb.CategoriaDelInforme(
                nombre=c.nombre, color=c.color, total=_decimal(c.total), porcentaje=_decimal(c.porcentaje)
            )
            for c in r.por_categoria
        ],
        presupuestos=[
            pb.PresupuestoDelInforme(
                categoria=p.categoria, importe=_decimal(p.importe), gastado=_decimal(p.gastado), porcentaje=p.porcentaje
            )
            for p in r.presupuestos
        ],
    )
    movimientos = [
        pb.MovimientoDelInforme(
            fecha=_fecha(m.fecha),
            concepto=m.concepto,
            cuenta=m.cuenta,
            importe=_decimal(m.importe),
            categoria=m.categoria,  # optional: con None, el campo no va (y el maquetador lee None, no "")
        )
        for m in datos.movimientos
    ]
    return pb.MaquetarInformeRequest(
        datos=pb.DatosDelInforme(
            hogar=datos.hogar,
            resumen=resumen,
            movimientos=movimientos,
            estadisticas=_estadisticas(datos.estadisticas),  # módulo 119: con None, el campo no va
            estadisticas_no_disponibles=datos.estadisticas_no_disponibles,
        ),
        idioma=idioma or "",
        zona_horaria=zona_horaria,  # ejercicio 2: un maquetador que aún no conoce el campo lo ignora
    )


def _estadisticas(e: EstadisticasDelInforme | None) -> pb.EstadisticasDelInforme | None:
    if e is None:
        return None
    dia = e.dia_de_mas_gasto
    return pb.EstadisticasDelInforme(
        tendencia=[
            pb.MesDeTendencia(
                mes=_fecha(m.mes), gastos=_decimal(m.gastos), ingresos=_decimal(m.ingresos), ahorro=_decimal(m.ahorro)
            )
            for m in e.tendencia
        ],
        dia_de_mas_gasto=None if dia is None else pb.DiaDeMasGasto(dia=dia.dia, gasto_medio=_decimal(dia.gasto_medio)),
    )


def _decimal(valor: Decimal) -> pb.Decimal:
    return pb.Decimal(valor=format(valor, "f"))  # "f": siempre "1000.00", nunca "1E+3"


def _fecha(dia: date) -> pb.Fecha:
    return pb.Fecha(anio=dia.year, mes=dia.month, dia=dia.day)
