# core/infrastructure/identidad/tls_de_servicio.py — el certificado de gastos-backend para mTLS (módulo 120)
#
# La identidad de TRANSPORTE de Django cuando llama a otro servicio (el maquetador por gRPC, estadísticas por REST): su
# certificado de cliente y las CA en las que confía para reconocer al servidor. La de APLICACIÓN es el token de
# servicio (tokens_de_servicio_oauth.py): con mTLS viajan las dos, y el token nunca va en claro.
#
# Tres archivos en un directorio (GASTOS_BACKEND_TLS_DIR), como los deja infra/ca/crear.py: ca.crt, tls.crt y tls.key.
# En la EC2, desplegar-desde-ssm.sh los escribe desde SSM y Compose los monta en /run/tls, de solo lectura.
import ssl
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

ARCHIVOS = ("ca.crt", "tls.crt", "tls.key")


@dataclass(frozen=True)
class TlsDeServicio:
    directorio: Path

    def __post_init__(self):
        faltan = [n for n in ARCHIVOS if not (self.directorio / n).is_file()]
        if faltan:
            raise ImproperlyConfigured(
                f"GASTOS_BACKEND_TLS_DIR={self.directorio}: faltan {', '.join(faltan)} "
                "(en desarrollo: uv run infra/ca/crear.py desarrollo, desde la raíz del repositorio)"
            )

    @property
    def ca(self) -> Path:
        return self.directorio / "ca.crt"

    @property
    def certificado(self) -> Path:
        return self.directorio / "tls.crt"

    @property
    def clave(self) -> Path:
        return self.directorio / "tls.key"

    def pem(self) -> tuple[bytes, bytes, bytes]:
        """(CA, certificado, clave) en PEM: lo que piden las credenciales de gRPC."""
        return self.ca.read_bytes(), self.certificado.read_bytes(), self.clave.read_bytes()

    @cached_property
    def contexto_ssl(self) -> ssl.SSLContext:
        """Para httpx (verify=…): verifica al servidor con NUESTRAS CA (no las del sistema: un certificado público de
        Let's Encrypt para «estadisticas-interno» no valdría) y presenta el certificado de gastos-backend."""
        contexto = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=self.ca)
        contexto.minimum_version = ssl.TLSVersion.TLSv1_3  # entre servicios propios no hay clientes antiguos
        contexto.load_cert_chain(self.certificado, self.clave)
        return contexto

    def __repr__(self) -> str:
        return f"TlsDeServicio({self.directorio})"
