"""Los comandos del authorization server (módulo 90)."""

import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from jwcrypto import jwk

from conftest import UsuarioFactory
from oauth.models import ClienteOAuth
from oauth.tests.infrastructure.flujo import con_sesion, peticion, pkce, registrar

pytestmark = pytest.mark.django_db


def test_crear_cliente_nativo():
    salida = StringIO()
    call_command(
        "crear_cliente_oauth", "gastos-cli", "--tipo", "nativa", "--client-id", "gastos-cli",
        "--scopes", "openid email gastos:leer gastos:escribir", "--redirect-uri", "http://127.0.0.1/callback",
        stdout=salida,
    )  # fmt: skip
    assert salida.getvalue() == "client_id: gastos-cli\n"  # sin secreto: es un public client
    assert ClienteOAuth.objects.get().scopes == ["email", "gastos:escribir", "gastos:leer", "openid"]


def test_crear_un_servicio_enseña_el_secreto_una_vez():
    salida = StringIO()
    call_command("crear_cliente_oauth", "Monitor", "--tipo", "servicio", "--scopes", "operaciones:leer", stdout=salida)
    lineas = salida.getvalue().splitlines()
    assert lineas[0].startswith("client_id: ") and lineas[1].startswith("client_secret: ")
    assert "no se puede volver a ver" in lineas[2]


def test_crear_cliente_con_reglas_que_no_cumple():
    with pytest.raises(CommandError, match="http solo a 127.0.0.1"):
        call_command("crear_cliente_oauth", "Web", "--tipo", "web", "--scopes", "openid",
                     "--redirect-uri", "http://app.example.com/callback")  # fmt: skip


def test_generar_clave_oidc():
    salida = StringIO()
    call_command("generar_clave_oidc", stdout=salida)
    linea = salida.getvalue().strip()
    assert linea.startswith('OIDC_RSA_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\\n') and "\n" not in linea
    pem = linea.split("=", 1)[1].strip('"').replace("\\n", "\n")
    assert jwk.JWK.from_pem(pem.encode())["kty"] == "RSA"


def test_no_eres_tu():
    """En la pantalla de consentimiento, "Entra con otra cuenta" cierra la sesión del authorization server y vuelve
    al login con la misma petición."""
    registrar()
    navegador = con_sesion(UsuarioFactory())
    _, challenge = pkce()
    pantalla = navegador.get("/api/oauth/authorize/", peticion(challenge))
    siguiente = pantalla.context["request"].get_full_path()
    r = navegador.post("/api/oauth/salir/", {"next": f"/api/oauth/login/?next={siguiente}"})
    assert r.status_code == 302 and r.headers["Location"].startswith("/api/oauth/login/?next=/api/oauth/authorize/")
    assert navegador.get("/api/oauth/authorize/", peticion(challenge)).status_code == 302  # ya sin sesión


# ── Módulo 119: gastos-backend, con su clave (private_key_jwt) y sus audiencias ──
def test_generar_la_clave_y_registrar_gastos_backend(tmp_path):
    publica = tmp_path / "gastos-backend.jwks.json"
    salida, aviso = StringIO(), StringIO()
    call_command("generar_clave_de_servicio", "--jwks", str(publica), stdout=salida, stderr=aviso)
    linea = salida.getvalue().strip()
    assert linea.startswith('GASTOS_BACKEND_CLAVE_OAUTH="-----BEGIN PRIVATE KEY-----\\n') and "\n" not in linea
    (clave,) = json.loads(publica.read_text())["keys"]
    assert clave["kty"] == "RSA" and clave["alg"] == "RS256" and "d" not in clave and clave["kid"] in aviso.getvalue()

    salida = StringIO()
    call_command(
        "crear_cliente_oauth", "Gastos (backend)", "--tipo", "servicio", "--client-id", "gastos-backend",
        "--scopes", "maquetador:maquetar estadisticas:informes",
        "--audiencia", "https://maquetador.gastos.internal=maquetador:maquetar",
        "--audiencia", "https://estadisticas.gastos.internal=estadisticas:informes",
        "--intercambio", "https://estadisticas.gastos.internal=gastos:leer",  # módulo 123: la vista previa
        "--jwks", str(publica), stdout=salida,
    )  # fmt: skip
    assert salida.getvalue() == "client_id: gastos-backend\n"  # con claves, ni secreto que enseñar
    cliente = ClienteOAuth.objects.get()
    assert cliente.audiencias == {
        "https://maquetador.gastos.internal": ["maquetador:maquetar"],
        "https://estadisticas.gastos.internal": ["estadisticas:informes"],
    }
    assert cliente.jwks == {"keys": [clave]}
    assert cliente.intercambios == {"https://estadisticas.gastos.internal": ["gastos:leer"]}


def test_una_audiencia_mal_escrita():
    with pytest.raises(CommandError, match="URL=scope"):
        call_command("crear_cliente_oauth", "X", "--tipo", "servicio", "--scopes", "maquetador:maquetar",
                     "--audiencia", "https://maquetador.gastos.internal")  # fmt: skip


def test_un_intercambio_mal_escrito_o_con_un_scope_de_servicio():
    with pytest.raises(CommandError, match="--intercambio"):
        call_command("crear_cliente_oauth", "X", "--tipo", "servicio", "--scopes", "estadisticas:informes",
                     "--intercambio", "https://estadisticas.gastos.internal")  # fmt: skip
    with pytest.raises(CommandError, match="solo scopes de la API"):
        call_command("crear_cliente_oauth", "X", "--tipo", "servicio", "--scopes", "estadisticas:informes",
                     "--intercambio", "https://estadisticas.gastos.internal=estadisticas:informes")  # fmt: skip


def test_dar_y_quitar_la_politica_a_un_cliente_ya_registrado():
    from oauth.tests.infrastructure.servicio import registrar_backend

    registrar_backend(intercambios={})  # como quedó registrado en el 119: sin política
    salida = StringIO()
    call_command("intercambios_de_cliente", "gastos-backend", stdout=salida)
    assert salida.getvalue() == ""
    salida = StringIO()
    call_command(
        "intercambios_de_cliente", "gastos-backend", "--poner",
        "HTTPS://estadisticas.gastos.internal/=gastos:leer", stdout=salida,
    )  # fmt: skip
    assert salida.getvalue() == "https://estadisticas.gastos.internal=gastos:leer\n"
    assert ClienteOAuth.objects.get().intercambios == {"https://estadisticas.gastos.internal": ["gastos:leer"]}
    call_command("intercambios_de_cliente", "gastos-backend", "--quitar", "https://estadisticas.gastos.internal")
    assert ClienteOAuth.objects.get().intercambios == {}
    with pytest.raises(CommandError):
        call_command("intercambios_de_cliente", "no-existe")
