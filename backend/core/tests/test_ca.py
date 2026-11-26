"""infra/ca/crear.py (módulo 120): la CA interna y los certificados de servicio. Lo que se emite (claves, SAN, EKU,
vigencia, restricciones de la CA), dónde y con qué permisos, y las órdenes de la línea de comandos."""

import datetime as dt
import io
import stat
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID

from core.infrastructure.telemetry import caducidad_tls
from core.tests import pki

ca = pki.script()
AHORA = dt.datetime(2026, 11, 26, 12, tzinfo=dt.UTC)


def _ext(certificado, clase):
    return certificado.extensions.get_extension_for_class(clase)


def test_la_ca_solo_firma_certificados_finales():
    autoridad = ca.crear_ca("Gastos CA interna (produccion)", ahora=AHORA)
    c = autoridad.certificado
    assert isinstance(autoridad.clave, ec.EllipticCurvePrivateKey) and autoridad.clave.curve.name == "secp256r1"
    restricciones = _ext(c, x509.BasicConstraints)
    assert restricciones.critical and restricciones.value.ca and restricciones.value.path_length == 0
    usos = _ext(c, x509.KeyUsage).value
    assert usos.key_cert_sign and usos.crl_sign and not usos.digital_signature
    assert c.not_valid_after_utc - AHORA == dt.timedelta(days=5 * 365)
    assert c.subject == c.issuer  # raíz


@pytest.mark.parametrize(
    ("identidad", "usos", "dns"),
    [
        ("gastos-backend", {ExtendedKeyUsageOID.CLIENT_AUTH}, ["gastos-backend"]),
        ("maquetador", {ExtendedKeyUsageOID.SERVER_AUTH}, ["maquetador"]),
        ("estadisticas-interno", {ExtendedKeyUsageOID.SERVER_AUTH}, ["estadisticas-interno"]),
        ("rabbitmq", {ExtendedKeyUsageOID.SERVER_AUTH}, ["rabbitmq"]),
        # Módulo 121: el broker también es cliente (de su controller, con mTLS)
        ("kafka", {ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH}, ["kafka"]),
    ],
)
def test_cada_servicio_con_su_nombre_y_sus_usos(identidad, usos, dns):
    autoridad = ca.crear_ca("CA", ahora=AHORA)
    e = ca.emitir(autoridad, ca.SERVICIOS[identidad], ahora=AHORA)
    c = e.certificado
    assert c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value == identidad
    assert _ext(c, x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName) == dns
    assert set(_ext(c, x509.ExtendedKeyUsage).value) == usos
    assert not _ext(c, x509.BasicConstraints).value.ca and _ext(c, x509.KeyUsage).value.digital_signature
    assert c.not_valid_after_utc - AHORA == dt.timedelta(days=90)
    assert AHORA - c.not_valid_before_utc == dt.timedelta(minutes=5)  # el margen de reloj
    assert c.issuer == autoridad.certificado.subject
    assert (
        _ext(c, x509.AuthorityKeyIdentifier).value.key_identifier
        == _ext(autoridad.certificado, x509.SubjectKeyIdentifier).value.digest
    )
    c.verify_directly_issued_by(autoridad.certificado)  # la firma de la CA


def test_en_desarrollo_los_servidores_tambien_son_localhost():
    autoridad = ca.crear_ca("CA", ahora=AHORA)
    san = _ext(
        ca.emitir(autoridad, ca.SERVICIOS["maquetador"], desarrollo=True).certificado, x509.SubjectAlternativeName
    )
    assert san.value.get_values_for_type(x509.DNSName) == ["maquetador", "localhost"]
    assert [str(i) for i in san.value.get_values_for_type(x509.IPAddress)] == ["127.0.0.1"]
    cliente = ca.emitir(autoridad, ca.SERVICIOS["gastos-backend"], desarrollo=True).certificado
    assert _ext(cliente, x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName) == ["gastos-backend"]


def test_un_certificado_nunca_dura_mas_que_su_ca():
    autoridad = ca.crear_ca("CA", dias=30, ahora=AHORA)
    c = ca.emitir(autoridad, ca.SERVICIOS["maquetador"], ahora=AHORA).certificado
    assert c.not_valid_after_utc == autoridad.certificado.not_valid_after_utc


def test_cada_emision_lleva_una_clave_nueva():
    autoridad = ca.crear_ca("CA")
    una, otra = (ca.emitir(autoridad, ca.SERVICIOS["maquetador"]) for _ in range(2))
    assert una.clave.private_numbers() != otra.clave.private_numbers()


def test_los_de_por_defecto_y_los_que_se_piden():
    por_defecto = ["gastos-backend", "maquetador", "estadisticas-interno", "rabbitmq", "kafka"]  # brokers: 121 y 122
    assert [p.identidad for p in ca.perfiles(None)] == por_defecto
    assert [p.identidad for p in ca.perfiles(["rabbitmq"])] == ["rabbitmq"]
    with pytest.raises(SystemExit, match="Servicio desconocido: otro"):
        ca.perfiles(["otro"])


def _modo(ruta: Path) -> int:
    return stat.S_IMODE(ruta.stat().st_mode)


def test_los_archivos_y_sus_permisos(tmp_path):
    autoridad = ca.crear_ca("CA")
    ca.guardar_ca(autoridad, tmp_path / "ca")
    assert (_modo(tmp_path / "ca"), _modo(tmp_path / "ca" / "ca.key"), _modo(tmp_path / "ca" / "ca.crt")) == (
        0o700,
        0o600,
        0o644,
    )
    salida = tmp_path / "tls"
    ca.guardar([ca.emitir(autoridad, p) for p in ca.perfiles(None)], ca.pem_certificado(autoridad.certificado), salida)
    assert sorted(d.name for d in salida.iterdir()) == ["backend", "estadisticas", "kafka", "maquetador", "rabbitmq"]
    assert _modo(salida) == 0o700  # en el equipo, nadie más llega a las claves…
    for d in salida.iterdir():  # …y dentro, legibles para el uid del contenedor que las monta
        assert _modo(d) == 0o755 and {_modo(d / n) for n in ("ca.crt", "tls.crt", "tls.key")} == {0o644}
    assert not list(salida.rglob(".*.nuevo"))


def test_una_ca_nueva_no_pisa_la_que_hay(tmp_path):
    ca.guardar_ca(ca.crear_ca("CA"), tmp_path)
    with pytest.raises(FileExistsError, match="deja sin validez todo lo emitido"):
        ca.guardar_ca(ca.crear_ca("Otra"), tmp_path)


def test_la_clave_tiene_que_ser_la_de_la_ca():
    una, otra = ca.crear_ca("Una"), ca.crear_ca("Otra")
    with pytest.raises(ValueError, match="no es la del certificado"):
        ca.leer_ca(ca.pem_certificado(una.certificado), ca.pem_clave(otra.clave))


def test_emitir_con_la_clave_por_la_entrada_estandar(tmp_path, monkeypatch, capsys):
    """Como lo hace subir-certificados.sh: `sops decrypt … | crear.py emitir --ca-clave -` (la clave no toca el disco)."""
    autoridad = ca.crear_ca("CA de producción")
    (tmp_path / "ca.crt").write_bytes(ca.pem_certificado(autoridad.certificado))
    entrada = io.TextIOWrapper(io.BytesIO(ca.pem_clave(autoridad.clave)))
    monkeypatch.setattr("sys.stdin", entrada)

    codigo = ca.main(
        ["emitir", "--ca-cert", str(tmp_path / "ca.crt"), "--ca-clave", "-", "--salida", str(tmp_path / "out")]
    )

    assert codigo == 0 and sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "backend",
        "estadisticas",
        "kafka",
        "maquetador",
        "rabbitmq",
    ]
    c = x509.load_pem_x509_certificate((tmp_path / "out" / "maquetador" / "tls.crt").read_bytes())
    assert "localhost" not in str(_ext(c, x509.SubjectAlternativeName).value)  # producción: solo su nombre
    assert "BEGIN" not in capsys.readouterr().out  # ni una clave en la salida


def test_desarrollo_conserva_la_ca_y_renueva_los_certificados(tmp_path, monkeypatch):
    monkeypatch.setattr(ca, "DESARROLLO", tmp_path / "infra" / "local" / "ca")
    monkeypatch.setattr(ca, "RAIZ", tmp_path)
    ca.main(["desarrollo"])
    primera = (tmp_path / "infra/local/ca/ca/ca.crt").read_bytes()
    clave = (tmp_path / "infra/local/ca/maquetador/tls.key").read_bytes()
    ca.main(["desarrollo"])
    assert (tmp_path / "infra/local/ca/ca/ca.crt").read_bytes() == primera
    assert (tmp_path / "infra/local/ca/maquetador/tls.key").read_bytes() != clave  # rotar = volver a ejecutar


def test_caducidad_avisa_por_debajo_de_14_dias(tmp_path, capsys):
    autoridad = ca.crear_ca("CA")
    vieja = ca.emitir(autoridad, ca.SERVICIOS["maquetador"], ahora=dt.datetime.now(dt.UTC) - dt.timedelta(days=80))
    (tmp_path / "vieja.crt").write_bytes(ca.pem_certificado(vieja.certificado))
    (tmp_path / "nueva.crt").write_bytes(
        ca.pem_certificado(ca.emitir(autoridad, ca.SERVICIOS["maquetador"]).certificado)
    )
    assert ca.main(["caducidad", str(tmp_path / "nueva.crt")]) == 0
    assert ca.main(["caducidad", str(tmp_path / "nueva.crt"), str(tmp_path / "vieja.crt")]) == 1
    assert "10.0 días  CN=maquetador,O=Gastos" in capsys.readouterr().out


def test_la_metrica_de_django_lee_su_certificado_y_su_ca():
    medidas = caducidad_tls.dias_restantes(pki.directorio() / "backend")
    assert [(a["certificado"], a["tipo"]) for _, a in medidas] == [
        ("gastos-backend", "servicio"),
        ("Gastos CA interna (tests)", "ca"),
    ]
    assert 89 < medidas[0][0] <= 90
