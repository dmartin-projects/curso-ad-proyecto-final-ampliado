"""Las dos Lambdas del monitor de costes (módulo 86c), con los clientes de AWS de mentira (botocore Stubber)."""

import os
import sys
from datetime import date
from pathlib import Path

import boto3
import pytest
from botocore.stub import ANY, Stubber

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apagar  # noqa: E402
import resumen_diario  # noqa: E402

os.environ.setdefault("AWS_DEFAULT_REGION", "eu-west-1")


def _coste(importe):
    return {"UnblendedCost": {"Amount": str(importe), "Unit": "USD"}}


@pytest.mark.parametrize(
    ("hoy", "esperado"),
    [(date(2026, 11, 15), ("2026-11-01", "2026-11-15")), (date(2026, 12, 1), ("2026-11-01", "2026-12-01"))],
)
def test_del_dia_1_a_hoy_y_el_dia_1_el_mes_anterior(hoy, esperado):
    assert resumen_diario.periodo(hoy) == esperado


def test_el_resumen_sin_creditos_por_servicio_y_con_prevision(monkeypatch):
    monkeypatch.setenv("TEMA_ARN", "arn:aws:sns:eu-west-1:123456789012:gastos-alertas")
    ce, sns = boto3.client("ce", region_name="us-east-1"), boto3.client("sns", region_name="eu-west-1")
    with Stubber(ce) as s_ce, Stubber(sns) as s_sns:
        s_ce.add_response(
            "get_cost_and_usage",
            {
                "ResultsByTime": [
                    {
                        "Groups": [
                            {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": _coste(6.5)},
                            {"Keys": ["Amazon Relational Database Service"], "Metrics": _coste(3.25)},
                            {"Keys": ["AWS Lambda"], "Metrics": _coste(0.001)},
                        ]
                    }
                ]
            },  # fmt: skip
            {
                "TimePeriod": {"Start": "2026-11-01", "End": "2026-11-15"},
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "Filter": resumen_diario.SIN_CREDITOS,
                "GroupBy": ANY,
            },  # fmt: skip
        )
        s_ce.add_response("get_cost_and_usage", {"ResultsByTime": [{"Total": _coste(-9.75)}]}, None)
        s_ce.add_response("get_cost_forecast", {"Total": {"Amount": "11.0", "Unit": "USD"}}, None)
        s_sns.add_response(
            "publish", {"MessageId": "1"}, {"TopicArn": ANY, "Subject": "Gastos en AWS: 9.75 $", "Message": ANY}
        )

        texto = resumen_diario.manejar({}, ce=ce, sns=sns, hoy=date(2026, 11, 15))

    assert texto.splitlines()[:3] == [
        "Gastos en AWS, noviembre hasta ayer: 9.75 $ (sin créditos).",
        "Previsión a fin de mes: 20.75 $.",
        "Pagado con créditos: 9.75 $.",
    ]
    assert "Compute" in texto.splitlines()[4] and "Lambda" not in texto  # de mayor a menor, sin los céntimos sueltos


def test_el_dia_1_el_mes_cerrado_sin_sumarle_la_prevision_del_nuevo(monkeypatch):
    monkeypatch.setenv("TEMA_ARN", "arn:aws:sns:eu-west-1:123456789012:gastos-alertas")
    ce, sns = boto3.client("ce", region_name="us-east-1"), boto3.client("sns", region_name="eu-west-1")
    with Stubber(ce) as s_ce, Stubber(sns) as s_sns:
        s_ce.add_response(
            "get_cost_and_usage",
            {
                "ResultsByTime": [
                    {"Groups": [{"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": _coste(22)}]}
                ]
            },
            {
                "TimePeriod": {"Start": "2026-11-01", "End": "2026-12-01"},
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "Filter": resumen_diario.SIN_CREDITOS,
                "GroupBy": ANY,
            },  # fmt: skip
        )
        s_ce.add_response("get_cost_and_usage", {"ResultsByTime": [{"Total": _coste(-22)}]}, None)
        # Sin get_cost_forecast: la de diciembre no es la de noviembre (si se llamara, Stubber fallaría)
        s_sns.add_response(
            "publish", {"MessageId": "1"}, {"TopicArn": ANY, "Subject": "Gastos en AWS: 22.00 $", "Message": ANY}
        )
        texto = resumen_diario.manejar({}, ce=ce, sns=sns, hoy=date(2026, 12, 1))

    assert texto.splitlines()[:2] == [
        "Gastos en AWS, noviembre (mes cerrado): 22.00 $ (sin créditos).",
        "Pagado con créditos: 22.00 $.",
    ]
    assert "Previsión" not in texto


def test_una_cuenta_nueva_sin_datos_para_prever(monkeypatch):
    monkeypatch.setenv("TEMA_ARN", "arn:aws:sns:eu-west-1:123456789012:gastos-alertas")
    ce, sns = boto3.client("ce", region_name="us-east-1"), boto3.client("sns", region_name="eu-west-1")
    with Stubber(ce) as s_ce, Stubber(sns) as s_sns:
        s_ce.add_response("get_cost_and_usage", {"ResultsByTime": [{"Groups": []}]}, None)
        s_ce.add_response("get_cost_and_usage", {"ResultsByTime": [{"Total": _coste(0)}]}, None)
        s_ce.add_client_error("get_cost_forecast", "DataUnavailableException")
        s_sns.add_response("publish", {"MessageId": "1"}, None)
        texto = resumen_diario.manejar({}, ce=ce, sns=sns, hoy=date(2026, 11, 3))
    assert "Previsión: aún sin datos." in texto


def test_el_freno_para_la_maquina_de_gastos_y_solo_esa():
    ec2 = boto3.client("ec2", region_name="eu-west-1")
    with Stubber(ec2) as s:
        s.add_response(
            "describe_instances",
            {"Reservations": [{"Instances": [{"InstanceId": "i-0abc"}]}]},
            {
                "Filters": [
                    {"Name": "tag:Name", "Values": ["gastos"]},
                    {"Name": "instance-state-name", "Values": ["pending", "running"]},
                ]
            },  # fmt: skip
        )
        s.add_response("stop_instances", {"StoppingInstances": []}, {"InstanceIds": ["i-0abc"]})
        assert apagar.manejar({}, ec2=ec2) == ["i-0abc"]


def test_el_freno_con_la_maquina_ya_apagada_no_hace_nada():
    ec2 = boto3.client("ec2", region_name="eu-west-1")
    with Stubber(ec2) as s:
        s.add_response("describe_instances", {"Reservations": []}, None)
        assert apagar.manejar({}, ec2=ec2) == []  # y sin llamar a stop_instances: Stubber fallaría
