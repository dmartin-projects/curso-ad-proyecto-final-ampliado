"""Del modelo al mensaje de Protobuf: lo que hace el cliente (Django), aquí para escribir los tests (módulo 118)."""

from maquetador.domain.vo.datos_del_informe import DatosDelInforme
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb


def peticion(datos: DatosDelInforme, idioma: str = "es") -> pb.MaquetarInformeRequest:
    r = datos.resumen

    def dec(valor):
        return pb.Decimal(valor=str(valor))

    def fecha(d):
        return pb.Fecha(anio=d.year, mes=d.month, dia=d.day)

    resumen = pb.ResumenDelInforme(
        mes=fecha(r.mes),
        gastos=dec(r.gastos),
        ingresos=dec(r.ingresos),
        balance=dec(r.balance),
        variacion=dec(r.variacion) if r.variacion is not None else None,
        por_categoria=[
            pb.CategoriaDelInforme(nombre=c.nombre, color=c.color, total=dec(c.total), porcentaje=dec(c.porcentaje))
            for c in r.por_categoria
        ],
        presupuestos=[
            pb.PresupuestoDelInforme(
                categoria=p.categoria, importe=dec(p.importe), gastado=dec(p.gastado), porcentaje=p.porcentaje
            )
            for p in r.presupuestos
        ],
    )
    movimientos = [
        pb.MovimientoDelInforme(
            fecha=fecha(m.fecha), concepto=m.concepto, cuenta=m.cuenta, importe=dec(m.importe), categoria=m.categoria
        )
        for m in datos.movimientos
    ]
    return pb.MaquetarInformeRequest(
        datos=pb.DatosDelInforme(hogar=datos.hogar, resumen=resumen, movimientos=movimientos), idioma=idioma
    )
