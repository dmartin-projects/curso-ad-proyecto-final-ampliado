"""Quién puede llamar al maquetador (módulo 119): sin el emisor y su JWKS, el servicio no arranca."""

import pytest
from pydantic import ValidationError

from maquetador.ajustes import Ajustes


def test_sin_emisor_ni_jwks_no_arranca(monkeypatch):
    for variable in ("MAQUETADOR_EMISOR", "MAQUETADOR_JWKS_URL"):
        monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValidationError) as e:
        Ajustes(_env_file=None)
    assert {error["loc"][0] for error in e.value.errors()} == {"emisor", "jwks_url"}


def test_el_jwks_es_una_url_y_la_audiencia_la_del_maquetador():
    with pytest.raises(ValidationError, match="jwks_url"):
        Ajustes(_env_file=None, emisor="http://localhost:8000/api/oauth", jwks_url="jwks.json")
    a = Ajustes(_env_file=None, emisor="http://e", jwks_url="http://web:8000/api/oauth/.well-known/jwks.json")
    assert a.audiencia == "https://maquetador.gastos.internal"
