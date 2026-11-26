# maquetador/infrastructure/security/tls.py — el certificado del maquetador y las CA en las que confía (módulo 120)
#
# Los tres archivos que deja infra/ca/crear.py en el directorio de cada servicio (y desplegar-desde-ssm.sh en la EC2):
# ca.crt, tls.crt y tls.key. Se leen al arrancar: rotar es emitir otros y reiniciar (el despliegue lo hace solo).
from dataclasses import dataclass
from pathlib import Path

import grpc


@dataclass(frozen=True, slots=True)
class MaterialTls:
    ca: bytes  # una o varias CA (durante una rotación de la CA, las dos)
    certificado: bytes
    clave: bytes

    def __repr__(self) -> str:  # la clave, nunca en un log ni en un traceback
        return "MaterialTls(…)"


def leer(directorio: Path) -> MaterialTls:
    faltan = [n for n in ("ca.crt", "tls.crt", "tls.key") if not (directorio / n).is_file()]
    if faltan:
        raise FileNotFoundError(
            f"{directorio}: faltan {', '.join(faltan)} (en desarrollo: uv run infra/ca/crear.py desarrollo)"
        )
    return MaterialTls(
        (directorio / "ca.crt").read_bytes(),
        (directorio / "tls.crt").read_bytes(),
        (directorio / "tls.key").read_bytes(),
    )


def credenciales_de_servidor(m: MaterialTls) -> grpc.ServerCredentials:
    """TLS con certificado de cliente OBLIGATORIO y firmado por una de nuestras CA: sin él, el handshake ni termina
    (el cliente ve UNAVAILABLE y aquí no llega ninguna llamada). Quién es ese cliente: certificado_de_cliente.py."""
    return grpc.ssl_server_credentials([(m.clave, m.certificado)], root_certificates=m.ca, require_client_auth=True)
