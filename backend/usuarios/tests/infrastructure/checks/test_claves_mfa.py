"""El check de despliegue de MFA_CLAVES: vacía, la de desarrollo o mal copiada no pasan (revisión del módulo 92)."""

import pytest
from cryptography.fernet import Fernet

from usuarios.infrastructure.checks.claves_mfa import CLAVE_DE_DESARROLLO, claves_mfa

BUENA = Fernet.generate_key().decode()


@pytest.mark.parametrize(
    "claves, ids",
    [
        ([BUENA], []),
        ([BUENA, Fernet.generate_key().decode()], []),  # rotando: la nueva y la vieja
        ([], ["usuarios.E001"]),
        ([""], ["usuarios.E001"]),
        ([CLAVE_DE_DESARROLLO], ["usuarios.E002"]),
        (["ci"], ["usuarios.E003"]),  # lo que pasaba el CI: arrancaba igual
        ([BUENA, BUENA[:-4]], ["usuarios.E003"]),  # una mal copiada
    ],
)
def test_claves_mfa(settings, claves, ids):
    settings.MFA_CLAVES = claves
    errores = claves_mfa()
    assert [e.id for e in errores] == ids
    assert all(BUENA not in e.msg and BUENA[:-4] not in e.msg for e in errores)  # nunca el valor de una clave
