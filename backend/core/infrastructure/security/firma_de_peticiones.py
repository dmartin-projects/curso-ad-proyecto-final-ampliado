# core/infrastructure/security/firma_de_peticiones.py — peticiones firmadas entre servicios (módulo 86b)
"""Una Lambda que llama a la API no es una persona: no tiene sesión ni JWT. Firma cada petición con un secreto que
comparte con la API (HMAC-SHA256), como un webhook (módulo 27).

Lo firmado: el momento, el método, la ruta y el cuerpo. Cambiar cualquiera rompe la firma. El momento acota la
repetición: una petición capturada solo vale VENTANA segundos (y además las operaciones son idempotentes).
Cabeceras: X-Firma-Momento (segundos desde 1970) y X-Firma (hex)."""

import hashlib
import hmac
import time

VENTANA = 300  # s: el reloj de la Lambda y el de la EC2 (los dos con NTP de AWS) no se separan tanto


def firmar(secreto: str, momento: int, metodo: str, ruta: str, cuerpo: bytes) -> str:
    mensaje = b"\n".join([str(momento).encode(), metodo.upper().encode(), ruta.encode(), cuerpo])
    return hmac.new(secreto.encode(), mensaje, hashlib.sha256).hexdigest()


def cabeceras(secreto: str, metodo: str, ruta: str, cuerpo: bytes, ahora: float | None = None) -> dict[str, str]:
    momento = int(ahora if ahora is not None else time.time())
    return {"X-Firma-Momento": str(momento), "X-Firma": firmar(secreto, momento, metodo, ruta, cuerpo)}


def es_valida(
    secreto: str, momento: str, firma: str, metodo: str, ruta: str, cuerpo: bytes, ahora: float | None = None
) -> bool:
    if not secreto or not momento.isdigit() or not firma:
        return False  # sin secreto configurado, nadie entra (mejor que todos)
    if abs((ahora if ahora is not None else time.time()) - int(momento)) > VENTANA:
        return False
    return hmac.compare_digest(firmar(secreto, int(momento), metodo, ruta, cuerpo), firma)  # en tiempo constante
