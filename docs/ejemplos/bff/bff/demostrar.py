# bff/demostrar.py — `uv run python -m bff.demostrar`: el BFF de verdad, en dos procesos de uvicorn, y lo que ve cada
# uno (módulo 124)
#
# Arranca el proveedor (http://127.0.0.1:9101: authorization server y API) y el BFF (https://localhost:9100, con un
# certificado de usar y tirar: sin HTTPS, el navegador no guarda una cookie Secure). Después hace de navegador con httpx
# (su tarro de cookies, como el de un navegador) y con curl, y enseña:
#   1. la cookie que recibe el navegador y lo que JavaScript puede leer de ella (nada: HttpOnly);
#   2. que en nada de lo que el navegador ha recibido hay un token (están en el BFF);
#   3. la protección CSRF: sin X-BFF, 403; desde otra máquina, sin la cookie, 401;
#   4. el XSS: un script inyectado en la página PUEDE llamar a la API mientras la página está abierta (el navegador pone
#      la cookie), pero no se lleva nada que sirva después; tras cerrar la sesión, ni eso;
#   5. el refresh, en el servidor: el access token dura 12 s y el BFF lo renueva sin que el navegador se entere.
import datetime as dt
import ipaddress
import json
import logging
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from bff import bff, proveedor

BFF, PROVEEDOR = "https://localhost:9100", "http://127.0.0.1:9101"


def certificado(directorio: Path) -> tuple[Path, Path]:
    """Un certificado autofirmado para localhost, solo para esta demostración."""
    clave = ec.generate_private_key(ec.SECP256R1())
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    ahora = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(clave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora).not_valid_after(ahora + dt.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                                    x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .sign(clave, hashes.SHA256())
    )  # fmt: skip
    crt, key = directorio / "bff.crt", directorio / "bff.key"
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(clave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))  # fmt: skip
    return crt, key


def arrancar(app, **opciones) -> uvicorn.Server:
    servidor = uvicorn.Server(uvicorn.Config(app, log_level="warning", **opciones))
    threading.Thread(target=servidor.run, daemon=True).start()
    while not servidor.started:
        time.sleep(0.05)
    return servidor


def titulo(texto: str) -> None:
    print(f"\n── {texto} ──")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="   [servidor del BFF] %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    tmp = Path(tempfile.mkdtemp(prefix="bff-"))
    crt, key = certificado(tmp)
    estado = proveedor.Estado(
        clientes={"bff": proveedor.Cliente("secreto-del-bff", frozenset({f"{BFF}/bff/callback"}))}, vida_access=12
    )
    ajustes = bff.Ajustes(proveedor=PROVEEDOR, proveedor_publico=PROVEEDOR, api=PROVEEDOR, client_id="bff",
                          secreto="secreto-del-bff", redirect_uri=f"{BFF}/bff/callback")  # fmt: skip
    app_bff = bff.crear_app(ajustes)
    servidores = [
        arrancar(proveedor.crear_app(estado), host="127.0.0.1", port=9101),
        arrancar(app_bff, host="127.0.0.1", port=9100, ssl_certfile=str(crt), ssl_keyfile=str(key)),
    ]
    vistas: list[httpx.Response] = []
    navegador = httpx.Client(verify=str(crt), event_hooks={"response": [lambda r: r.read() and None]})
    try:
        titulo("1. Iniciar sesión (el navegador: /bff/login → el proveedor → /bff/callback)")
        r = navegador.get(f"{BFF}/bff/login")
        vistas.append(r)
        consulta = {k: v[0] for k, v in parse_qs(urlparse(r.headers["location"]).query).items()}
        formulario = {k: consulta[k] for k in ("client_id", "redirect_uri", "state", "code_challenge", "scope")}
        r = navegador.post(
            f"{PROVEEDOR}/authorize", data=formulario | {"usuario": "ana", "contrasena": "contraseña-de-ana"}
        )
        vistas.append(r)
        r = navegador.get(r.headers["location"])
        vistas.append(r)
        sesion = navegador.cookies["__Host-sesion"]
        print("Set-Cookie:", r.headers["set-cookie"].replace(sesion, "<64 caracteres al azar>"))
        visibles = {c.name: c.value for c in navegador.cookies.jar if not c.has_nonstandard_attr("HttpOnly")}
        print(
            "document.cookie (lo que lee JavaScript):", json.dumps("; ".join(f"{k}={v}" for k, v in visibles.items()))
        )

        titulo("2. ¿Hay algún token en lo que ha recibido el navegador?")
        [s] = app_bff.state.sesiones.values()
        visto = " ".join(x.text + str(x.headers) for x in vistas) + str(dict(navegador.cookies))
        print(f"el access token ({len(s.access)} caracteres, guardado en el BFF), en el navegador: {s.access in visto}")
        print(
            f"el refresh token ({len(s.refresh)} caracteres, guardado en el BFF), en el navegador: {s.refresh in visto}"
        )
        print("cookies del navegador:", sorted(navegador.cookies.keys()), "(un id al azar: no es un token de nada)")

        titulo("3. La API por el BFF, y CSRF")
        r = navegador.get(f"{BFF}/bff/api/yo", headers={"X-BFF": "1"})
        print("GET /bff/api/yo con X-BFF:", r.status_code, r.json())
        print("lo que recibió la API:", {k: v[:24] + "…" for k, v in estado.llamadas_a_la_api[-1]["cabeceras"].items()
                                          if k in ("authorization", "cookie")})  # fmt: skip
        curl = ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--cacert", str(crt)]
        peticion = ["-X", "POST", "-H", "Content-Type: application/json", "-d", '{"texto":"transferir"}']
        sin_cabecera = subprocess.run(
            [*curl, *peticion, "-b", f"__Host-sesion={sesion}", f"{BFF}/bff/api/notas"], capture_output=True, text=True
        ).stdout
        print(
            "curl POST /bff/api/notas con la cookie y SIN X-BFF (lo que puede un formulario de otra web):", sin_cabecera
        )
        otra = subprocess.run([*curl, "-H", "X-BFF: 1", f"{BFF}/bff/api/yo"], capture_output=True, text=True).stdout
        print("curl GET /bff/api/yo con X-BFF y SIN la cookie (el atacante desde su máquina):", otra)

        titulo("4. Un XSS en la página")
        r = navegador.post(
            f"{BFF}/bff/api/notas", json={"texto": "lo escribió un script inyectado"}, headers={"X-BFF": "1"}
        )
        print("fetch('/bff/api/notas', {headers: {'X-BFF': '1'}}) desde el script inyectado:", r.status_code, r.json())
        visibles = "; ".join(c.name for c in navegador.cookies.jar if not c.has_nonstandard_attr("HttpOnly"))
        print(
            "lo que el script puede mandarse a su servidor: document.cookie =", json.dumps(visibles), "y las respuestas"
        )
        print("→ puede USAR la sesión mientras la página está abierta; no se LLEVA ningún token que valga después")

        titulo("5. El refresh, en el servidor (el access token dura 12 s)")
        antes = s.access
        time.sleep(3)  # quedan menos de 10 s: el BFF lo renueva antes de llamar
        r = navegador.get(f"{BFF}/bff/api/yo", headers={"X-BFF": "1"})
        print("GET /bff/api/yo:", r.status_code, "· access token nuevo en el BFF:", s.access != antes,
              "· cookies del navegador sin cambios:", sorted(navegador.cookies.keys()))  # fmt: skip

        titulo("6. Cerrar la sesión")
        cerrar = navegador.post(f"{BFF}/bff/logout", headers={"X-BFF": "1"}).status_code
        revocado = estado.refrescos[s.refresh]["familia"] in estado.familias_revocadas
        print("POST /bff/logout:", cerrar, "· refresh revocado en el proveedor:", revocado)
        tras = subprocess.run([*curl, "-H", "X-BFF: 1", "-b", f"__Host-sesion={sesion}", f"{BFF}/bff/api/yo"],
                              capture_output=True, text=True).stdout  # fmt: skip
        print("la cookie de antes (copiada a mano: JavaScript no puede), después del logout:", tras)
    finally:
        navegador.close()
        for servidor in servidores:
            servidor.should_exit = True


if __name__ == "__main__":
    main()
