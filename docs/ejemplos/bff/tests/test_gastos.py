"""Ejercicio 1 del 124: el BFF delante de la vista previa de Gastos. Lo que se publica y adónde va cada cosa; el flujo
entero contra el Django de verdad, en el Pruébalo del ejercicio (con el E2E en marcha)."""

import re

import httpx
import pytest

from bff import bff
from bff.gastos import VISTA_PREVIA, ajustes_de_gastos

GASTOS, BFF = "http://gastos.test", "https://bff.test"


def test_las_rutas_del_authorization_server_de_gastos():
    a = ajustes_de_gastos(GASTOS, bff=BFF, secreto="s")
    assert (a.proveedor, a.ruta_authorize, a.ruta_token, a.ruta_revoke) == (
        f"{GASTOS}/api/oauth", "/authorize/", "/token/", "/revoke_token/"
    )  # fmt: skip
    assert a.redirect_uri == f"{BFF}/bff/callback" and a.scope == "openid gastos:leer"


@pytest.mark.parametrize(
    ("ruta", "publicada"),
    [
        ("/api/v1/hogares/3/informes/2026-10/vista-previa/", True),
        ("/api/v1/hogares/3/informes/2026-10/pdf/", False),  # el informe guardado: por donde siempre
        ("/api/v1/hogares/3/informes/", False),
        ("/api/v1/hogares/3/movimientos/", False),
        ("/api/v1/hogares/3/informes/2026-10/vista-previa/../pdf/", False),
        ("/api/v1/auth/login/", False),
    ],
)
def test_solo_la_vista_previa(ruta, publicada):
    assert bool(re.fullmatch(VISTA_PREVIA, ruta)) is publicada


async def test_el_login_va_al_authorize_de_gastos():
    app = bff.crear_app(ajustes_de_gastos(GASTOS, bff=BFF, secreto="s"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BFF) as navegador:
        r = await navegador.get("/bff/login")
        assert r.headers["location"].startswith(
            f"{GASTOS}/api/oauth/authorize/?response_type=code&client_id=gastos-bff"
        )
        assert "scope=openid+gastos%3Aleer" in r.headers["location"]
        otra = await navegador.get("/bff/api/v1/hogares/3/movimientos/", headers={"X-BFF": "1"})
        assert otra.status_code == 404  # ni se mira la sesión: esa ruta no existe en el BFF
