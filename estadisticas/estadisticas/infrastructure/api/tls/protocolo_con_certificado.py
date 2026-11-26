# estadisticas/infrastructure/api/tls/protocolo_con_certificado.py — el certificado del cliente, para la aplicación
# (módulo 120)
#
# uvicorn hace el mTLS entero (ssl_cert_reqs=CERT_REQUIRED con nuestras CA: sin un certificado válido, el handshake no
# termina), pero no le cuenta a la aplicación QUIÉN se conectó: no implementa la extensión TLS de ASGI
# (https://asgi.readthedocs.io/en/latest/specs/tls.html). Este protocolo es el de uvicorn más esa extensión: en cada
# conexión lee el certificado verificado del socket y lo deja en scope["extensions"]["tls"] de cada petición
# (client_cert_chain, client_cert_name, tls_version). Así la dependencia que comprueba la identidad
# (cliente_con_certificado.py) solo lee ASGI estándar: si uvicorn la implementa algún día, esta clase sobra.
import asyncio
import ssl

from uvicorn.protocols.http.auto import AutoHTTPProtocol

VERSIONES = {"TLSv1.2": 0x0303, "TLSv1.3": 0x0304}


class ProtocoloConCertificado(AutoHTTPProtocol):  # type: ignore[misc, valid-type]
    def connection_made(self, transport: asyncio.Transport) -> None:  # type: ignore[override]
        super().connection_made(transport)
        tls = extension_tls(transport.get_extra_info("ssl_object"))
        app = self.app

        async def con_tls(scope, receive, send):
            if tls is not None and scope["type"] in ("http", "websocket"):
                scope.setdefault("extensions", {})["tls"] = tls
            await app(scope, receive, send)

        self.app = con_tls


def extension_tls(ssl_object: ssl.SSLObject | None) -> dict | None:
    if ssl_object is None:
        return None
    der = ssl_object.getpeercert(binary_form=True)  # solo si se verificó (CERT_REQUIRED): si no, None
    sujeto = ssl_object.getpeercert() or {}
    nombre = ",".join(f"{k}={v}" for rdn in reversed(sujeto.get("subject", ())) for k, v in rdn) or None
    return {
        "server_cert": None,
        "client_cert_chain": [ssl.DER_cert_to_PEM_cert(der)] if der else [],
        "client_cert_name": nombre,
        "client_cert_error": None,
        "tls_version": VERSIONES.get(ssl_object.version()),
        "cipher_suite": None,  # el ssl de Python da el nombre, no el número IANA que pide la especificación
    }
