"""infra/aws/desplegar-desde-ssm.sh (módulo 120): con los secretos de Django aún en el prefijo plano del 86, se para
antes de tocar el .env. Contra un `aws` de mentira (un script en el PATH que contesta desde un JSON), en una copia."""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AWS = """#!PYTHON
import json, sys
ruta = sys.argv[sys.argv.index("--path") + 1]
parametros = json.load(open(sys.argv[0] + ".json")).get(ruta, {})
print(json.dumps({"Parameters": [{"Name": ruta + k, "Value": v} for k, v in parametros.items()]}))
"""
TLS = {"TLS_CA": "ca", "TLS_CERTIFICADO": "certificado", "TLS_CLAVE": "clave"}


def _desplegar(tmp_path: Path, parametros: dict[str, dict[str, str]]) -> subprocess.CompletedProcess:
    entorno = tmp_path / "staging"
    (entorno / "infra/aws").mkdir(parents=True)
    (entorno / "infra/entornos").mkdir()
    shutil.copy(RAIZ / "infra/aws/desplegar-desde-ssm.sh", entorno / "infra/aws/")
    (entorno / "infra/entornos/staging.env").write_text("OAUTH_ISSUER=https://staging.example/api/oauth\n")
    (entorno / ".env").write_text("DJANGO_SECRET_KEY=la-del-despliegue-anterior\n")
    binarios = tmp_path / "bin"
    binarios.mkdir()
    aws = binarios / "aws"
    aws.write_text(AWS.replace("PYTHON", sys.executable))
    (binarios / "aws.json").write_text(json.dumps(parametros))
    aws.chmod(aws.stat().st_mode | stat.S_IXUSR)
    variables = {**os.environ, "PATH": f"{binarios}:{os.environ['PATH']}", "REGION": "eu-west-1"}
    return subprocess.run(
        ["bash", "infra/aws/desplegar-desde-ssm.sh", "staging"],
        cwd=entorno,
        env=variables,
        capture_output=True,
        text=True,
    )


def test_sin_los_secretos_de_django_en_su_prefijo_no_toca_el_env(tmp_path):
    """El primer despliegue del 120 con los secretos aún en /gastos/<e>/CLAVE (86): solo están los TLS_* que deja
    subir-certificados.sh. Sin la guarda, el .env se reescribiría sin DJANGO_SECRET_KEY ni GHCR_TOKEN."""
    salida = _desplegar(tmp_path, {"/gastos/staging/backend/": TLS, "/gastos/staging/": {"DJANGO_SECRET_KEY": "x"}})
    assert salida.returncode != 0
    assert "/gastos/staging/backend/ no tiene DJANGO_SECRET_KEY" in salida.stderr
    assert "subir-secretos.sh staging" in salida.stderr
    assert (tmp_path / "staging/.env").read_text() == "DJANGO_SECRET_KEY=la-del-despliegue-anterior\n"


def test_con_los_secretos_de_django_sigue(tmp_path):
    """Con DJANGO_SECRET_KEY en su prefijo, la guarda no para: escribe el .env (y se para después, en lo que aquí falta)."""
    salida = _desplegar(tmp_path, {"/gastos/staging/backend/": TLS | {"DJANGO_SECRET_KEY": "nueva"}})
    assert "no tiene DJANGO_SECRET_KEY" not in salida.stderr
    assert "DJANGO_SECRET_KEY=nueva" in (tmp_path / "staging/.env").read_text()
