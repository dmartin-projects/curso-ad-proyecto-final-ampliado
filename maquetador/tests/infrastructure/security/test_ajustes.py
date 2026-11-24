"""El secreto del maquetador (módulo 118): obligatorio y, fuera de desarrollo, ni el del repositorio ni uno corto."""

import pytest
from pydantic import ValidationError

from maquetador.ajustes import SECRETO_DE_DESARROLLO, Ajustes


def test_sin_secreto_no_arranca(monkeypatch):
    monkeypatch.delenv("MAQUETADOR_SECRETO", raising=False)
    with pytest.raises(ValidationError, match="secreto"):
        Ajustes(_env_file=None)


def test_el_de_desarrollo_solo_en_desarrollo():
    assert Ajustes(_env_file=None, entorno="desarrollo", secreto=SECRETO_DE_DESARROLLO)
    with pytest.raises(ValidationError, match="el de desarrollo"):
        Ajustes(_env_file=None, secreto=SECRETO_DE_DESARROLLO)  # sin decir el entorno: es de verdad


def test_fuera_de_desarrollo_al_menos_32_caracteres():
    with pytest.raises(ValidationError, match="32 caracteres"):
        Ajustes(_env_file=None, secreto="corto")
    assert Ajustes(_env_file=None, secreto="x" * 32).secreto.get_secret_value() == "x" * 32


def test_el_secreto_no_sale_en_los_logs():
    assert "x" * 32 not in repr(Ajustes(_env_file=None, secreto="x" * 32))  # SecretStr: '**********'
