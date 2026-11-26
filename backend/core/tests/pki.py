"""La PKI de los tests (módulo 120), con el MISMO script que en desarrollo y en producción: infra/ca/crear.py.

Una por proceso (cada worker de xdist, la suya), en un directorio temporal, como las claves RSA de config/settings/
test.py: la CA (con su clave, para que los tests emitan lo que necesiten) y los directorios de cada servicio, con el
mismo reparto que en la EC2 (backend/, maquetador/, estadisticas/). Los servidores, con localhost (como en desarrollo).
Un subproceso de un test usa la de su padre: VARIABLE en su entorno (entorno()).
"""

import atexit
import datetime as dt
import importlib.util
import os
import shutil
import sys
import tempfile
from functools import cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
VARIABLE = "GASTOS_PKI_DE_LOS_TESTS"


@cache
def script():
    """infra/ca/crear.py como módulo (crear_ca, emitir, guardar, SERVICIOS…)."""
    ruta = RAIZ / "infra" / "ca" / "crear.py"
    spec = importlib.util.spec_from_file_location("infra_ca_crear", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses lo busca ahí
    spec.loader.exec_module(modulo)
    return modulo


@cache
def directorio() -> Path:
    if heredada := os.environ.get(VARIABLE):
        return Path(heredada)
    raiz = Path(tempfile.mkdtemp(prefix="gastos-pki-"))
    atexit.register(shutil.rmtree, raiz, ignore_errors=True)
    ca = script()
    autoridad = ca.crear_ca("Gastos CA interna (tests)")
    ca.guardar_ca(autoridad, raiz / "ca")
    emitidos = [ca.emitir(autoridad, p, desarrollo=True) for p in ca.perfiles(None)]
    ca.guardar(emitidos, ca.pem_certificado(autoridad.certificado), raiz)
    return raiz


def autoridad():
    ca = script()
    return ca.leer_ca((directorio() / "ca" / "ca.crt").read_bytes(), (directorio() / "ca" / "ca.key").read_bytes())


def emitir_en(destino: Path, identidad: str, *, de=None, desarrollo=True, caducado=False, usos=None) -> Path:
    """Un directorio de servicio más (ca.crt de la CA de los tests, tls.crt y tls.key): `de` otra CA, para un
    impostor; `caducado`, vencido hace 10 días; `usos`, otro EKU. Devuelve `destino`/<unidad>."""
    ca = script()
    base = ca.SERVICIOS.get(identidad) or ca.Perfil(identidad, identidad, (identidad,), frozenset({ca.CLIENTE}))
    perfil = ca.Perfil(base.identidad, base.unidad, base.dns, usos or base.usos)
    ahora = dt.datetime.now(dt.UTC) - dt.timedelta(days=100) if caducado else None
    emitido = ca.emitir(de or autoridad(), perfil, desarrollo=desarrollo, ahora=ahora)
    (directorio_de,) = ca.guardar([emitido], (directorio() / "ca" / "ca.crt").read_bytes(), destino)
    return directorio_de


def entorno() -> dict[str, str]:
    """El entorno de un subproceso que tiene que confiar (y ser de confianza) con la misma CA que este proceso."""
    return os.environ | {VARIABLE: str(directorio())}
