"""Ejercicio 2 del 119: rotar la clave de gastos-backend sin cortes. En cada paso, el cliente de verdad
(TokensDeServicioOAuth) consigue su token: ni un invalid_client mientras se cambia."""

import json
from io import StringIO

import httpx
import pytest
from django.core.management import CommandError, call_command
from django.test import Client

from core.infrastructure.identidad.claves_de_servicio import jwk_publica, nueva_clave_de_servicio
from core.infrastructure.identidad.tokens_de_servicio_oauth import TokensDeServicioOAuth
from oauth.tests.infrastructure.servicio import EMISOR, MAQUETADOR, registrar_backend

pytestmark = pytest.mark.django_db
MAQUETAR = frozenset({"maquetador:maquetar"})


def a_django(peticion: httpx.Request) -> httpx.Response:
    r = Client().generic(
        peticion.method, peticion.url.raw_path.decode(), peticion.content, content_type=peticion.headers["content-type"]
    )
    return httpx.Response(r.status_code, headers=dict(r.items()), content=r.content)


def cliente_con(clave: str) -> TokensDeServicioOAuth:
    """El Django que llama, con GASTOS_BACKEND_CLAVE_OAUTH = `clave` (un despliegue: un proceso nuevo, sin caché)."""
    return TokensDeServicioOAuth(
        client_id="gastos-backend",
        clave_privada=clave,
        emisor=EMISOR,
        token_url="http://testserver/api/oauth/token/",
        transporte=httpx.MockTransport(a_django),
    )


def claves(*argumentos) -> list[str]:
    salida = StringIO()
    call_command("claves_de_cliente", "gastos-backend", *argumentos, stdout=salida)
    return salida.getvalue().split()


def test_rotar_en_tres_pasos(tmp_path):
    vieja, nueva = nueva_clave_de_servicio(), nueva_clave_de_servicio()
    registrar_backend(vieja)
    kid_vieja, kid_nueva = jwk_publica(vieja)["kid"], jwk_publica(nueva)["kid"]
    archivo = tmp_path / "nueva.jwks.json"
    archivo.write_text(json.dumps({"keys": [jwk_publica(nueva)]}))

    # 1. Se publica la nueva: el servidor acepta las dos; el cliente sigue firmando con la vieja
    assert claves("--anadir", str(archivo)) == [kid_vieja, kid_nueva]
    assert cliente_con(vieja).token(MAQUETADOR, MAQUETAR)
    # 2. El cliente se despliega con la nueva (GASTOS_BACKEND_CLAVE_OAUTH en SSM): funciona, y la vieja también
    #    (otros procesos que aún no se han reiniciado)
    assert cliente_con(nueva).token(MAQUETADOR, MAQUETAR) and cliente_con(vieja).token(MAQUETADOR, MAQUETAR)
    # 3. Se retira la vieja: con ella, ya no se entra; con la nueva, sí
    assert claves(f"--retirar={kid_vieja}") == [kid_nueva]
    with pytest.raises(Exception, match="401 invalid_client"):
        cliente_con(vieja).token(MAQUETADOR, MAQUETAR)
    assert cliente_con(nueva).token(MAQUETADOR, MAQUETAR)


def test_ni_la_ultima_ni_una_que_no_esta_ni_el_mismo_kid_dos_veces(tmp_path):
    clave = nueva_clave_de_servicio()
    registrar_backend(clave)
    with pytest.raises(CommandError, match="última clave"):
        claves(f"--retirar={jwk_publica(clave)['kid']}")
    with pytest.raises(CommandError, match="no tiene la clave"):
        claves("--retirar=otra")
    archivo = tmp_path / "la-misma.jwks.json"
    archivo.write_text(json.dumps({"keys": [jwk_publica(clave)]}))
    with pytest.raises(CommandError, match="JWKS no válido"):
        claves("--anadir", str(archivo))
    with pytest.raises(CommandError, match="ningún cliente"):
        call_command("claves_de_cliente", "no-existe")
