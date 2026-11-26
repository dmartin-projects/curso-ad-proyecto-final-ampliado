"""La PKI de los tests (módulo 120), con el MISMO script que en desarrollo y en producción: infra/ca/crear.py."""

import datetime as dt
import importlib.util
import sys
from pathlib import Path

RUTA = Path(__file__).resolve().parents[2] / "infra" / "ca" / "crear.py"
_spec = importlib.util.spec_from_file_location("infra_ca_crear", RUTA)
ca = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ca  # dataclasses lo busca ahí
_spec.loader.exec_module(ca)


def crear(directorio: Path) -> dict[str, Path]:
    """El listener interno (estadisticas/, con localhost) y los clientes de los ataques, cada uno en su directorio."""
    buena, otra = ca.crear_ca("Gastos CA interna (tests)"), ca.crear_ca("Otra CA (un atacante)")
    confianza = ca.pem_certificado(buena.certificado)
    backend = ca.SERVICIOS["gastos-backend"]
    otro = ca.Perfil("estadisticas-consumidor", "otro-servicio", ("estadisticas-consumidor",), frozenset({ca.CLIENTE}))
    hace_cien_dias = dt.datetime.now(dt.UTC) - dt.timedelta(days=100)
    servidor = ca.emitir(buena, ca.SERVICIOS["estadisticas-interno"], desarrollo=True)
    casos = {
        "estadisticas": servidor,
        "backend": ca.emitir(buena, backend),
        "otra-ca": ca.emitir(otra, backend),
        "otro-servicio": ca.emitir(buena, otro),
        "caducado": ca.emitir(buena, backend, ahora=hace_cien_dias),
        "el-del-servidor": servidor,  # solo serverAuth
    }
    for nombre, emitido in casos.items():
        ca.guardar([emitido], confianza, directorio / nombre)
    return {nombre: directorio / nombre / emitido.perfil.unidad for nombre, emitido in casos.items()}
