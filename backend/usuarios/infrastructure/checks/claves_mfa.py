# usuarios/infrastructure/checks/claves_mfa.py — un system check de despliegue (revisión del módulo 92)
"""MFA_CLAVES cifra los secretos TOTP (Fernet). En producción, settings exige que exista, pero una lista vacía, una
clave mal copiada o la de desarrollo arrancarían igual, y el error saldría cuando alguien active el MFA o cuando una
cuenta con MFA intente entrar. `manage.py check --deploy` (en el CI y antes de desplegar) lo para antes.

Los mensajes dicen QUÉ clave (su posición), nunca su valor."""

from cryptography.fernet import Fernet
from django.conf import settings
from django.core import checks

# La de .env.example: pública, solo para desarrollo
CLAVE_DE_DESARROLLO = "ZGV2LW5vLXVzYXItZW4tcHJvZHVjY2lvbi0wMTIzNDU="


@checks.register(checks.Tags.security, deploy=True)
def claves_mfa(app_configs=None, **kwargs):
    claves = [c for c in settings.MFA_CLAVES if c.strip()]
    if not claves:
        return [
            checks.Error(
                "MFA_CLAVES está vacía: no se podría cifrar ni leer ningún secreto TOTP.",
                hint="uv run python manage.py generar_clave_mfa, y la clave a los secretos (SOPS).",
                id="usuarios.E001",
            )
        ]
    errores = []
    for posicion, clave in enumerate(claves, start=1):
        if clave == CLAVE_DE_DESARROLLO:
            errores.append(
                checks.Error(
                    f"La clave n.º {posicion} de MFA_CLAVES es la de desarrollo (.env.example), que es pública.",
                    hint="Genera una con manage.py generar_clave_mfa.",
                    id="usuarios.E002",
                )
            )
            continue
        try:
            Fernet(clave)
        except ValueError:  # no son 32 bytes en base64 urlsafe: mal copiada o cortada
            errores.append(
                checks.Error(
                    f"La clave n.º {posicion} de MFA_CLAVES no es una clave de Fernet válida.",
                    hint="32 bytes en base64 urlsafe, como los que da manage.py generar_clave_mfa.",
                    id="usuarios.E003",
                )
            )
    return errores
