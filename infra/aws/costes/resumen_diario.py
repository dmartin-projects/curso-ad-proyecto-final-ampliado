# infra/aws/costes/resumen_diario.py — una Lambda que cada mañana manda lo gastado en AWS (módulo 86c)
"""Lo gastado este mes hasta ayer, por servicio, y la previsión hasta fin de mes, por email (SNS). El día 1, el mes
que acaba de cerrar, sin previsión (la que hay es la del mes nuevo: sumarla mezclaría dos meses).

SIN los créditos: con el Free Plan, la factura neta es 0 mientras quedan créditos, y lo que interesa es a qué ritmo
se gastan. Cost Explorer cobra 0,01 $ por petición: tres al día, unos 0,90 $ al mes. Sin dependencias: el runtime
de Lambda trae boto3."""

import os
from datetime import UTC, date, datetime, timedelta

import boto3

SIN_CREDITOS = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
SOLO_CREDITOS = {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit"]}}
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def periodo(hoy: date) -> tuple[str, str]:
    """Del día 1 hasta hoy (Cost Explorer no incluye el último día). El día 1, el mes anterior entero."""
    inicio = hoy.replace(day=1)
    if inicio == hoy:
        inicio = (hoy - timedelta(days=1)).replace(day=1)
    return inicio.isoformat(), hoy.isoformat()


def _siguiente_mes(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def resumen(
    grupos: list[tuple[str, float]], prevision: float | None, creditos: float, inicio: str, *, cerrado: bool = False
) -> str:
    total = sum(c for _, c in grupos)
    mes = MESES[int(inicio[5:7]) - 1]
    if cerrado:
        lineas = [f"Gastos en AWS, {mes} (mes cerrado): {total:.2f} $ (sin créditos)."]
    else:
        lineas = [f"Gastos en AWS, {mes} hasta ayer: {total:.2f} $ (sin créditos)."]
        lineas.append(
            f"Previsión a fin de mes: {prevision:.2f} $." if prevision is not None else "Previsión: aún sin datos."
        )
    if creditos:
        lineas.append(f"Pagado con créditos: {abs(creditos):.2f} $.")
    lineas.append("")
    for servicio, coste in sorted(grupos, key=lambda g: -g[1])[:8]:
        if coste >= 0.01:
            lineas.append(f"  {coste:7.2f} $  {servicio}")
    return "\n".join(lineas)


def manejar(evento, contexto=None, *, ce=None, sns=None, hoy: date | None = None) -> str:
    ce = ce or boto3.client("ce", region_name="us-east-1")  # Cost Explorer solo tiene endpoint en us-east-1
    sns = sns or boto3.client("sns")
    hoy = hoy or datetime.now(UTC).date()
    inicio, fin = periodo(hoy)

    r = ce.get_cost_and_usage(
        TimePeriod={"Start": inicio, "End": fin},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        Filter=SIN_CREDITOS,
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    grupos = [
        (g["Keys"][0], float(g["Metrics"]["UnblendedCost"]["Amount"]))
        for periodo_ in r["ResultsByTime"]
        for g in periodo_["Groups"]
    ]
    c = ce.get_cost_and_usage(
        TimePeriod={"Start": inicio, "End": fin}, Granularity="MONTHLY", Metrics=["UnblendedCost"], Filter=SOLO_CREDITOS
    )
    creditos = sum(float(p["Total"]["UnblendedCost"]["Amount"]) for p in c["ResultsByTime"])
    cerrado = hoy.day == 1  # el periodo es el mes anterior entero (periodo())
    prevision = None if cerrado else _prevision(ce, hoy, sum(c for _, c in grupos))

    texto = resumen(grupos, prevision, creditos, inicio, cerrado=cerrado)
    total = sum(c for _, c in grupos)
    sns.publish(TopicArn=os.environ["TEMA_ARN"], Subject=f"Gastos en AWS: {total:.2f} $", Message=texto)
    return texto


def _prevision(ce, hoy: date, gastado: float) -> float | None:
    """Lo gastado hasta ayer más lo que Cost Explorer prevé de hoy a fin de mes (None sin historial)."""
    try:
        f = ce.get_cost_forecast(
            TimePeriod={"Start": hoy.isoformat(), "End": _siguiente_mes(hoy).isoformat()},
            Metric="UNBLENDED_COST",
            Granularity="MONTHLY",
            Filter=SIN_CREDITOS,
        )
        return gastado + float(f["Total"]["Amount"])
    except ce.exceptions.DataUnavailableException:  # las primeras semanas de una cuenta: no hay con qué prever
        return None
