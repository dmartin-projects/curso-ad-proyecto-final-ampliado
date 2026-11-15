"""Los secretos, de SSM Parameter Store (módulo 86), contra un SSM simulado (moto)."""

import boto3
import pytest
from moto import mock_aws

from core.infrastructure.secretos.parametros_ssm import parametros_de_ssm


@pytest.fixture
def ssm(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        cliente = boto3.client("ssm", region_name="eu-west-1")
        for i in range(12):  # más de 10: GetParameters los pide de 10 en 10
            cliente.put_parameter(Name=f"/gastos/produccion/CLAVE_{i}", Value=f"valor-{i}", Type="SecureString")
        yield cliente


def test_lee_los_de_su_prefijo_descifrados(ssm):
    nombres = [f"CLAVE_{i}" for i in range(12)]
    valores = parametros_de_ssm("/gastos/produccion/", nombres, region="eu-west-1", cliente=ssm)
    assert valores == {f"CLAVE_{i}": f"valor-{i}" for i in range(12)}


def test_uno_que_falta_es_un_error_al_arrancar(ssm):
    with pytest.raises(RuntimeError, match="/gastos/staging/CLAVE_0"):
        parametros_de_ssm("/gastos/staging", ["CLAVE_0"], region="eu-west-1", cliente=ssm)
