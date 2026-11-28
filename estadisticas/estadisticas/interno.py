# estadisticas/interno.py — el listener INTERNO, con mTLS: `python -m estadisticas.interno` (módulo 120)
#
# Los endpoints para otros servicios (/estadisticas/v1/interno/…), en su propio proceso y su propio puerto (8443), con
# TLS y certificado de cliente OBLIGATORIO. La API pública (uvicorn estadisticas.api:app, detrás de Caddy) no cambia.
#
# Por qué un proceso aparte y no un segundo puerto en el de la API pública: las rutas internas no existen en la pública
# (ni un error de Caddy las publica), cada una tiene su configuración de TLS (Caddy termina el TLS público; aquí, mTLS
# extremo a extremo) y se escalan y reinician por separado. Cuesta un proceso (unos 130 MB de memoria con OpenTelemetry
# y los logs por OTLP: 126 MB medidos con docker stats). Y por qué uvicorn con sus opciones de TLS y no un proxy delante
# (Caddy, Envoy): el TLS llega hasta el proceso que tiene la ruta; con un proxy, el último salto iría en claro o habría
# que repetir el mTLS.
import ssl

import uvicorn

from estadisticas.ajustes import ajustes
from estadisticas.infrastructure.api.app import crear_app_interna
from estadisticas.infrastructure.api.tls.protocolo_con_certificado import ProtocoloConCertificado
from estadisticas.infrastructure.telemetry.registro import configurar_logs

configurar_logs()  # módulo 124: texto o JSON (LOG_FORMAT), con el trace_id
app = crear_app_interna()


def configuracion(**cambios) -> uvicorn.Config:
    """La de uvicorn: TLS 1.3, certificado de cliente obligatorio y de nuestras CA, y el protocolo que le cuenta a la
    aplicación quién se conectó. Sin su directorio de TLS, no hay listener (no existe un modo sin TLS)."""
    a = ajustes()
    if a.interno_tls_dir is None:
        raise SystemExit("INTERNO_TLS_DIR: el directorio con ca.crt, tls.crt y tls.key (infra/ca/crear.py)")
    d = a.interno_tls_dir
    faltan = [n for n in ("ca.crt", "tls.crt", "tls.key") if not (d / n).is_file()]
    if faltan:
        raise SystemExit(f"INTERNO_TLS_DIR={d}: faltan {', '.join(faltan)}")

    def contexto(_config, por_defecto) -> ssl.SSLContext:
        c = por_defecto()
        c.minimum_version = ssl.TLSVersion.TLSv1_3  # entre servicios propios no hay clientes antiguos
        return c

    return uvicorn.Config(
        app,
        **(
            {
                "host": a.interno_host,
                "port": a.interno_puerto,
                "http": ProtocoloConCertificado,
                "ssl_certfile": d / "tls.crt",
                "ssl_keyfile": d / "tls.key",
                "ssl_ca_certs": d / "ca.crt",
                "ssl_cert_reqs": ssl.CERT_REQUIRED,
                "ssl_context_factory": contexto,
                "log_level": "info",
            }
            | cambios
        ),
    )


def main() -> None:
    uvicorn.Server(configuracion()).run()


if __name__ == "__main__":
    main()
