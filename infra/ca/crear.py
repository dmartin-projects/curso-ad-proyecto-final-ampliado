# /// script
# requires-python = ">=3.12"
# dependencies = ["cryptography>=46"]
# ///
"""infra/ca/crear.py — la CA interna de Gastos y los certificados de cada servicio (módulo 120)

Solo `cryptography` y la biblioteca estándar: ni openssl, ni cfssl, ni step-ca que instalar. `uv run` lee la cabecera
de arriba (PEP 723) y pone `cryptography` en un entorno de usar y tirar.

    uv run infra/ca/crear.py desarrollo          # Dev Container (postCreateCommand): la CA de desarrollo, si no existe,
                                                 # y certificados nuevos → infra/local/ca/ (fuera del repositorio)
    uv run infra/ca/crear.py ca --nombre "Gastos CA interna (produccion)" --salida DIR      # una vez, en tu Mac
    … | uv run infra/ca/crear.py emitir --ca-cert infra/ca/produccion.crt --ca-clave - --salida DIR
    uv run infra/ca/crear.py caducidad DIR/*/tls.crt

La clave de la CA de producción NO vive en la máquina: está cifrada con SOPS en infra/secretos/ca-<entorno>.key y solo
se descifra en tu Mac, hacia la entrada estándar de este script (`--ca-clave -`), sin tocar el disco. Lo hace
infra/aws/subir-certificados.sh, que además sube los certificados emitidos a SSM. La EC2 recibe el certificado de la CA
(público) y el certificado y la clave de cada servicio, nunca la clave de la CA: quien entre en la máquina no puede
emitir certificados nuevos.

Rotar = volver a emitir y desplegar: los certificados duran 90 días (las alertas avisan a 14) y cada emisión crea una
clave nueva. La CA dura 5 años; cambiarla sin cortes es el ejercicio 2 (dos CA en el ca.crt de confianza).

Claves EC P-256 (ECDSA con SHA-256), también la de la CA: con la misma seguridad que RSA de 3072 bits, la clave ocupa
unos 240 bytes y el certificado unos 750 (caben de sobra en un parámetro de SSM de 4 KB), la firma del handshake es más
rápida y la admiten todos los que la van a usar (gRPC con BoringSSL, Python con OpenSSL, httpx, y Erlang y Java para
los brokers). RSA solo haría falta para un cliente antiguo que no tuviera ECDSA.

Lo que sale, por servicio, en <salida>/<unidad>/ (el mismo reparto que en la EC2, infra/aws/desplegar-desde-ssm.sh):
    ca.crt   el certificado (o los certificados) de la CA en los que confía
    tls.crt  su certificado: 90 días, SAN DNS con su nombre en la red de Docker, EKU según lo que haga
    tls.key  su clave privada (PKCS#8, sin cifrar: la lee el proceso al arrancar)
Permisos: el directorio raíz 0700 (en el equipo, nadie más llega a las claves) y dentro 0755/0644, para que el usuario
de cada contenedor (otro uid) pueda leer la suya en el volumen de solo lectura en el que se monta.
"""

from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

RAIZ = Path(__file__).resolve().parents[2]
DESARROLLO = RAIZ / "infra" / "local" / "ca"  # en .gitignore
DIAS_CA = 5 * 365
DIAS_SERVICIO = 90
MARGEN_DE_RELOJ = dt.timedelta(minutes=5)  # not_valid_before un poco antes: un reloj algo atrasado no lo rechaza
ORGANIZACION = "Gastos"

SERVIDOR, CLIENTE = ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH


@dataclass(frozen=True)
class Perfil:
    """Un certificado de servicio: su identidad (CN y primer SAN), dónde se despliega y para qué vale."""

    identidad: str  # lo que comprueba quien lo recibe (el maquetador: «el cliente es gastos-backend»)
    unidad: str  # el directorio y el prefijo de SSM (/gastos/<entorno>/<unidad>/TLS_*): el servicio que lo usa
    dns: tuple[str, ...]  # los nombres con los que se le llama en la red de Docker (los comprueba el cliente)
    usos: frozenset = field(default_factory=frozenset)  # EKU: SERVIDOR (serverAuth), CLIENTE (clientAuth) o los dos
    por_defecto: bool = True  # False: se emite solo si se pide con --servicio


# Los servicios y lo que hace cada uno. Un certificado por servicio LÓGICO, no por proceso: web, worker, beat… son todos
# gastos-backend (la misma identidad que su cliente de OAuth, módulo 119)
SERVICIOS: dict[str, Perfil] = {
    p.identidad: p
    for p in (
        # Django solo llama (al maquetador por gRPC y a estadísticas por REST): solo clientAuth
        Perfil("gastos-backend", "backend", ("gastos-backend",), frozenset({CLIENTE})),
        # Los que reciben llamadas internas: solo serverAuth (con su certificado no pueden hacerse pasar por un cliente)
        Perfil("maquetador", "maquetador", ("maquetador",), frozenset({SERVIDOR})),
        Perfil("estadisticas-interno", "estadisticas", ("estadisticas-interno",), frozenset({SERVIDOR})),
        # Módulo 122: el broker de RabbitMQ. Solo servidor: los clientes se identifican con usuario y contraseña (SASL
        # PLAIN dentro del TLS, infra/rabbitmq/rabbitmq.conf), no con certificado
        Perfil("rabbitmq", "rabbitmq", ("rabbitmq",), frozenset({SERVIDOR})),
        # Módulo 121: el broker de Kafka. Servidor para los clientes (SASL_SSL) y también cliente: en KRaft, el broker se
        # conecta a su propio controller y a su listener entre brokers con mTLS (infra/kafka/broker.env)
        Perfil("kafka", "kafka", ("kafka",), frozenset({SERVIDOR, CLIENTE})),
    )
}
# En desarrollo los servicios corren también como procesos dentro de `dev`, y se les llama por localhost
LOCALES = ("localhost",)
IP_LOCAL = ipaddress.ip_address("127.0.0.1")


@dataclass(frozen=True)
class Autoridad:
    certificado: x509.Certificate
    clave: ec.EllipticCurvePrivateKey


@dataclass(frozen=True)
class Emitido:
    perfil: Perfil
    certificado: x509.Certificate
    clave: ec.EllipticCurvePrivateKey


def _ahora() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _nombre(cn: str) -> x509.Name:
    return x509.Name(
        [x509.NameAttribute(NameOID.ORGANIZATION_NAME, ORGANIZACION), x509.NameAttribute(NameOID.COMMON_NAME, cn)]
    )


def crear_ca(nombre: str, *, dias: int = DIAS_CA, ahora: dt.datetime | None = None) -> Autoridad:
    """Una CA raíz: solo firma certificados de servicio (path_length=0: no puede crear CA intermedias)."""
    ahora = ahora or _ahora()
    clave = ec.generate_private_key(ec.SECP256R1())
    publica = clave.public_key()
    certificado = (
        x509.CertificateBuilder()
        .subject_name(_nombre(nombre))
        .issuer_name(_nombre(nombre))
        .public_key(publica)
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - MARGEN_DE_RELOJ)
        .not_valid_after(ahora + dt.timedelta(days=dias))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(publica), critical=False)
        .sign(clave, hashes.SHA256())
    )
    return Autoridad(certificado, clave)


def emitir(
    ca: Autoridad,
    perfil: Perfil,
    *,
    dias: int = DIAS_SERVICIO,
    desarrollo: bool = False,
    ahora: dt.datetime | None = None,
) -> Emitido:
    """El certificado de un servicio, con una clave nueva. `desarrollo`: los servidores, más localhost y 127.0.0.1."""
    if not perfil.usos:
        raise ValueError(f"{perfil.identidad}: sin usos (serverAuth o clientAuth)")
    ahora = ahora or _ahora()
    clave = ec.generate_private_key(ec.SECP256R1())
    nombres: list[x509.GeneralName] = [x509.DNSName(d) for d in perfil.dns]
    if desarrollo and SERVIDOR in perfil.usos:
        nombres += [x509.DNSName(d) for d in LOCALES] + [x509.IPAddress(IP_LOCAL)]
    caduca = min(ahora + dt.timedelta(days=dias), ca.certificado.not_valid_after_utc)  # nunca más que la CA
    certificado = (
        x509.CertificateBuilder()
        .subject_name(_nombre(perfil.identidad))
        .issuer_name(ca.certificado.subject)
        .public_key(clave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - MARGEN_DE_RELOJ)
        .not_valid_after(caduca)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(  # ECDSA: solo firma (el handshake); nada de cifrar con la clave
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage(sorted(perfil.usos, key=lambda o: o.dotted_string)), critical=False)
        .add_extension(x509.SubjectAlternativeName(nombres), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(clave.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.certificado.public_key()), critical=False)
        .sign(ca.clave, hashes.SHA256())
    )
    return Emitido(perfil, certificado, clave)


# ── PEM y archivos ──
def pem_certificado(c: x509.Certificate) -> bytes:
    return c.public_bytes(serialization.Encoding.PEM)


def pem_clave(k: ec.EllipticCurvePrivateKey) -> bytes:
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def leer_ca(certificado: bytes, clave: bytes) -> Autoridad:
    ca = Autoridad(x509.load_pem_x509_certificate(certificado), serialization.load_pem_private_key(clave, None))
    if ca.certificado.public_key().public_numbers() != ca.clave.public_key().public_numbers():
        raise ValueError("La clave no es la del certificado de la CA")
    return ca


def _escribir(ruta: Path, contenido: bytes, modo: int) -> None:
    """Sin pasar nunca por otros permisos: el archivo nace con los suyos (y se reemplaza de golpe)."""
    temporal = ruta.with_name(f".{ruta.name}.nuevo")
    fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "wb") as f:
        f.write(contenido)
    os.chmod(temporal, modo)  # por si el umask quitó algo
    os.replace(temporal, ruta)


def _directorio(ruta: Path, modo: int) -> None:
    ruta.mkdir(parents=True, exist_ok=True)
    os.chmod(ruta, modo)


def guardar_ca(ca: Autoridad, salida: Path) -> None:
    """ca.crt y ca.key en `salida` (0700). No sobrescribe: una CA nueva invalida todos los certificados emitidos."""
    _directorio(salida, 0o700)
    if (salida / "ca.key").exists():
        raise FileExistsError(f"{salida / 'ca.key'} ya existe: una CA nueva deja sin validez todo lo emitido")
    _escribir(salida / "ca.key", pem_clave(ca.clave), 0o600)
    _escribir(salida / "ca.crt", pem_certificado(ca.certificado), 0o644)


def guardar(emitidos: list[Emitido], confianza: bytes, salida: Path) -> list[Path]:
    """<salida>/<unidad>/{ca.crt,tls.crt,tls.key}. `confianza`: el ca.crt (una CA o varias, durante una rotación)."""
    _directorio(salida, 0o700)
    escritos = []
    for e in emitidos:
        d = salida / e.perfil.unidad
        _directorio(d, 0o755)
        _escribir(d / "ca.crt", confianza, 0o644)
        _escribir(d / "tls.crt", pem_certificado(e.certificado), 0o644)
        _escribir(d / "tls.key", pem_clave(e.clave), 0o644)  # 0644 DENTRO de un 0700: ver la cabecera
        escritos.append(d)
    return escritos


def dias_para_caducar(certificado: x509.Certificate, ahora: dt.datetime | None = None) -> float:
    return (certificado.not_valid_after_utc - (ahora or _ahora())).total_seconds() / 86400


def perfiles(nombres: list[str] | None) -> list[Perfil]:
    if not nombres:
        return [p for p in SERVICIOS.values() if p.por_defecto]
    desconocidos = sorted(set(nombres) - SERVICIOS.keys())
    if desconocidos:
        raise SystemExit(f"Servicio desconocido: {', '.join(desconocidos)} (hay: {', '.join(SERVICIOS)})")
    return [SERVICIOS[n] for n in nombres]


# ── Órdenes ──
def _orden_desarrollo(args) -> None:
    ca_dir = DESARROLLO / "ca"
    if not (ca_dir / "ca.key").exists():
        guardar_ca(crear_ca("Gastos CA interna (desarrollo)"), ca_dir)
        print(f"CA de desarrollo nueva en {ca_dir.relative_to(RAIZ)}")
    ca = leer_ca((ca_dir / "ca.crt").read_bytes(), (ca_dir / "ca.key").read_bytes())
    emitidos = [emitir(ca, p, desarrollo=True, dias=args.dias) for p in perfiles(args.servicio)]
    for d in guardar(emitidos, (ca_dir / "ca.crt").read_bytes(), DESARROLLO):
        print(f"{d.relative_to(RAIZ)}/  {_resumen(x509.load_pem_x509_certificate((d / 'tls.crt').read_bytes()))}")


def _orden_ca(args) -> None:
    ca = crear_ca(args.nombre, dias=args.dias)
    guardar_ca(ca, Path(args.salida))
    print(f"CA nueva en {args.salida}: cifra ca.key con SOPS (infra/secretos/ca-<entorno>.key) y bórrala de aquí")


def _orden_emitir(args) -> None:
    confianza = Path(args.ca_cert).read_bytes()
    clave = sys.stdin.buffer.read() if args.ca_clave == "-" else Path(args.ca_clave).read_bytes()
    # La CA que firma es la PRIMERA del ca.crt; detrás pueden ir otras en las que también se confía (rotación)
    ca = leer_ca(confianza, clave)
    emitidos = [emitir(ca, p, dias=args.dias) for p in perfiles(args.servicio)]
    for d in guardar(emitidos, confianza, Path(args.salida)):
        print(f"{d}/  {_resumen(x509.load_pem_x509_certificate((d / 'tls.crt').read_bytes()))}")


def _orden_caducidad(args) -> int:
    peor = None
    for ruta in args.certificados:
        for c in x509.load_pem_x509_certificates(Path(ruta).read_bytes()):
            dias = dias_para_caducar(c)
            peor = dias if peor is None else min(peor, dias)
            print(f"{dias:7.1f} días  {c.subject.rfc4514_string()}  ({ruta})")
    return 1 if peor is not None and peor < args.aviso else 0


def _resumen(c: x509.Certificate) -> str:
    san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    eku = c.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    usos = "+".join(sorted({SERVIDOR: "servidor", CLIENTE: "cliente"}[u] for u in eku))
    nombres = ",".join(str(n.value) for n in san)
    return f"{c.subject.rfc4514_string()}  SAN={nombres}  {usos}  hasta {c.not_valid_after_utc:%Y-%m-%d}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="La CA interna de Gastos y los certificados de servicio (módulo 120)")
    ordenes = p.add_subparsers(dest="orden", required=True)

    d = ordenes.add_parser(
        "desarrollo", help="CA de desarrollo (si no existe) y certificados nuevos en infra/local/ca/"
    )
    d.add_argument("--servicio", action="append", help="solo estos (repetible); por defecto, los de uso normal")
    d.add_argument("--dias", type=int, default=DIAS_SERVICIO)
    d.set_defaults(funcion=_orden_desarrollo)

    c = ordenes.add_parser("ca", help="una CA raíz nueva (ca.crt y ca.key)")
    c.add_argument("--nombre", required=True)
    c.add_argument("--salida", required=True)
    c.add_argument("--dias", type=int, default=DIAS_CA)
    c.set_defaults(funcion=_orden_ca)

    e = ordenes.add_parser("emitir", help="certificados de servicio firmados por una CA que ya existe")
    e.add_argument("--ca-cert", required=True, help="el ca.crt (la primera, la que firma; detrás, otras de confianza)")
    e.add_argument("--ca-clave", required=True, help="su clave; '-' para leerla de la entrada estándar (sops decrypt)")
    e.add_argument("--salida", required=True)
    e.add_argument("--servicio", action="append", help="solo estos (repetible); por defecto, los de uso normal")
    e.add_argument("--dias", type=int, default=DIAS_SERVICIO)
    e.set_defaults(funcion=_orden_emitir)

    k = ordenes.add_parser("caducidad", help="los días que le quedan a cada certificado (1 si alguno baja del aviso)")
    k.add_argument("certificados", nargs="+")
    k.add_argument("--aviso", type=float, default=14)
    k.set_defaults(funcion=_orden_caducidad)

    args = p.parse_args(argv)
    return args.funcion(args) or 0


if __name__ == "__main__":
    sys.exit(main())
