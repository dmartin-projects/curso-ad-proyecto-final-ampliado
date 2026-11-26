"""Quién puede llamar al maquetador (módulos 119 y 120): sin el emisor, su JWKS y su certificado, no arranca."""

import pytest
from pydantic import ValidationError

from maquetador.ajustes import Ajustes

BASE = {"emisor": "http://e", "jwks_url": "http://web:8000/api/oauth/.well-known/jwks.json", "tls_dir": "/run/tls"}


def test_sin_emisor_jwks_ni_certificado_no_arranca(monkeypatch):
    for variable in ("MAQUETADOR_EMISOR", "MAQUETADOR_JWKS_URL", "MAQUETADOR_TLS_DIR"):
        monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValidationError) as e:
        Ajustes(_env_file=None)
    assert {error["loc"][0] for error in e.value.errors()} == {"emisor", "jwks_url", "tls_dir"}


def test_el_jwks_es_una_url_y_la_audiencia_la_del_maquetador():
    with pytest.raises(ValidationError, match="jwks_url"):
        Ajustes(_env_file=None, **(BASE | {"jwks_url": "jwks.json"}))
    a = Ajustes(_env_file=None, **BASE)
    assert a.audiencia == "https://maquetador.gastos.internal"
    assert a.clientes == {"gastos-backend"} and a.direccion_salud == "127.0.0.1:50052"


@pytest.mark.parametrize("direccion", ["0.0.0.0:50052", "maquetador:50052", "[::]:50052", "10.0.0.5:50052"])
def test_la_salud_sin_tls_solo_en_loopback(direccion):
    with pytest.raises(ValidationError, match="solo en loopback"):
        Ajustes(_env_file=None, **(BASE | {"direccion_salud": direccion}))


@pytest.mark.parametrize("direccion", ["127.0.0.1:50052", "localhost:50052", "[::1]:50052", "127.0.0.1:0"])
def test_la_salud_en_loopback(direccion):
    assert Ajustes(_env_file=None, **(BASE | {"direccion_salud": direccion})).direccion_salud == direccion


def test_los_clientes_permitidos_desde_el_entorno(monkeypatch):
    monkeypatch.setenv("MAQUETADOR_CLIENTES", '["gastos-backend", "otro"]')
    assert Ajustes(_env_file=None, **BASE).clientes == {"gastos-backend", "otro"}
