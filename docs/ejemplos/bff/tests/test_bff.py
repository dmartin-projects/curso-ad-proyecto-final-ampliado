"""El BFF del ejemplo (módulo 124), en memoria: el navegador es un httpx.AsyncClient contra el BFF (con su tarro de
cookies, como un navegador) y el BFF habla con el proveedor por otro transporte ASGI, sin red."""

import asyncio
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from bff import bff, proveedor

BFF = "https://bff.test"
PROVEEDOR = "https://proveedor.test"


def montar(**cambios):
    estado = proveedor.Estado(
        clientes={"bff": proveedor.Cliente("secreto-del-bff", frozenset({f"{BFF}/bff/callback"}))}, vida_access=60
    )
    app_proveedor = proveedor.crear_app(estado)
    ajustes = bff.Ajustes(
        **({"proveedor": PROVEEDOR, "proveedor_publico": PROVEEDOR, "api": PROVEEDOR, "client_id": "bff",
            "secreto": "secreto-del-bff", "redirect_uri": f"{BFF}/bff/callback"} | cambios)
    )  # fmt: skip
    app_bff = bff.crear_app(ajustes, transporte=httpx.ASGITransport(app=app_proveedor))
    navegador = httpx.AsyncClient(transport=httpx.ASGITransport(app=app_bff), base_url=BFF)
    al_proveedor = httpx.AsyncClient(transport=httpx.ASGITransport(app=app_proveedor), base_url=PROVEEDOR)
    return estado, app_bff, navegador, al_proveedor


async def iniciar_sesion(navegador, al_proveedor, *, contrasena="contraseña-de-ana") -> list[httpx.Response]:
    """Lo que hace el navegador: /bff/login → el proveedor (formulario) → /bff/callback. Devuelve las respuestas que
    ve el navegador."""
    vistas = [await navegador.get("/bff/login")]
    autorizar = urlparse(vistas[0].headers["location"])
    consulta = {k: v[0] for k, v in parse_qs(autorizar.query).items()}
    vistas.append(await al_proveedor.get("/authorize", params=consulta))
    formulario = {k: consulta[k] for k in ("client_id", "redirect_uri", "state", "code_challenge", "scope")}
    vistas.append(await al_proveedor.post("/authorize", data=formulario | {"usuario": "ana", "contrasena": contrasena}))
    vuelta = urlparse(vistas[-1].headers["location"])
    vistas.append(await navegador.get(vuelta.path, params={k: v[0] for k, v in parse_qs(vuelta.query).items()}))
    return vistas


@pytest.fixture
async def mundo():
    estado, app_bff, navegador, al_proveedor = montar()
    vistas = await iniciar_sesion(navegador, al_proveedor)
    yield estado, app_bff, navegador, vistas
    await navegador.aclose()
    await al_proveedor.aclose()


def la_sesion(app_bff) -> bff.Sesion:
    [s] = app_bff.state.sesiones.values()
    return s


async def test_la_cookie_de_sesion_y_ningun_token_en_el_navegador(mundo):
    _estado, app_bff, navegador, vistas = mundo
    s = la_sesion(app_bff)
    set_cookie = vistas[-1].headers["set-cookie"]
    assert set_cookie.startswith("__Host-sesion=")
    for atributo in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert atributo.lower() in set_cookie.lower()
    assert "domain=" not in set_cookie.lower()  # __Host-: ni la pone ni la lee un subdominio
    # Nada de lo que ha visto el navegador lleva el access ni el refresh: ni cuerpos, ni cabeceras, ni cookies
    visto = " ".join(r.text + str(r.headers) for r in vistas) + str(dict(navegador.cookies))
    assert s.access not in visto and s.refresh not in visto
    assert set(navegador.cookies.keys()) == {"__Host-sesion"}  # la del login ya se borró
    assert (await navegador.get("/bff/sesion")).json() == {"usuario": "ana"}


async def test_la_api_recibe_el_token_y_no_la_cookie(mundo):
    estado, app_bff, navegador, _ = mundo
    r = await navegador.get("/bff/api/yo", headers={"X-BFF": "1"})
    assert r.status_code == 200 and r.json() == {"usuario": "ana", "scope": "api"}
    [llamada] = estado.llamadas_a_la_api
    assert llamada["cabeceras"]["authorization"] == f"Bearer {la_sesion(app_bff).access}"
    assert "cookie" not in llamada["cabeceras"] and "x-bff" not in llamada["cabeceras"]
    r = await navegador.post("/bff/api/notas", json={"texto": "hola"}, headers={"X-BFF": "1"})
    assert r.json() == {"de": "ana", "nota": "hola"}


async def test_csrf_sin_la_cabecera_propia_no(mundo):
    _estado, _app, navegador, _ = mundo
    assert (await navegador.post("/bff/api/notas", json={"texto": "x"})).status_code == 403
    assert (await navegador.get("/bff/api/yo")).status_code == 403
    assert (await navegador.post("/bff/logout")).status_code == 403  # tampoco cerrar la sesión de otro


async def test_sin_la_cookie_no_hay_nada_aunque_tengas_la_cabecera(mundo):
    """El atacante desde su máquina: puede poner X-BFF, pero no tiene la cookie (HttpOnly: un XSS no la lee)."""
    _estado, _app, _navegador, _ = mundo
    async with httpx.AsyncClient(transport=_navegador._transport, base_url=BFF) as otro:
        assert (await otro.get("/bff/api/yo", headers={"X-BFF": "1"})).status_code == 401


async def test_el_refresh_es_del_servidor_y_rota(mundo, caplog):
    caplog.set_level("INFO", logger="bff")
    _estado, app_bff, navegador, _ = mundo
    s = la_sesion(app_bff)
    antes = (s.access, s.refresh)
    s.caduca = time.time()  # el access ha caducado
    r = await navegador.get("/bff/api/yo", headers={"X-BFF": "1"})
    assert r.status_code == 200
    assert s.access != antes[0] and s.refresh != antes[1]  # los dos nuevos, y el navegador ni se ha enterado
    assert "renovado en el servidor" in caplog.text


async def test_dos_peticiones_a_la_vez_gastan_un_solo_refresh(mundo):
    """Sin el cerrojo, las dos usarían el mismo refresh; el segundo uso revocaría la familia (y la sesión)."""
    estado, app_bff, navegador, _ = mundo
    la_sesion(app_bff).caduca = time.time()
    respuestas = await asyncio.gather(*(navegador.get("/bff/api/yo", headers={"X-BFF": "1"}) for _ in range(5)))
    assert [r.status_code for r in respuestas] == [200] * 5
    assert not estado.familias_revocadas
    assert sum(d["usado"] for d in estado.refrescos.values()) == 1


async def test_un_refresh_revocado_cierra_la_sesion(mundo):
    estado, app_bff, navegador, _ = mundo
    s = la_sesion(app_bff)
    estado.familias_revocadas.add(estado.refrescos[s.refresh]["familia"])  # revocado en el proveedor
    s.caduca = time.time()
    assert (await navegador.get("/bff/api/yo", headers={"X-BFF": "1"})).status_code == 401


async def test_logout_revoca_en_el_proveedor_y_borra_la_cookie(mundo):
    estado, app_bff, navegador, _ = mundo
    refresh = la_sesion(app_bff).refresh
    r = await navegador.post("/bff/logout", headers={"X-BFF": "1"})
    assert r.status_code == 200 and "max-age=0" in r.headers["set-cookie"].lower()
    assert estado.refrescos[refresh]["familia"] in estado.familias_revocadas
    assert app_bff.state.sesiones == {}
    assert (await navegador.get("/bff/api/yo", headers={"X-BFF": "1"})).status_code == 401


async def test_solo_las_rutas_publicadas():
    _estado, _app, navegador, al_proveedor = montar(rutas=r"^/api/yo$")
    await iniciar_sesion(navegador, al_proveedor)
    assert (await navegador.get("/bff/api/yo", headers={"X-BFF": "1"})).status_code == 200
    assert (await navegador.post("/bff/api/notas", json={"texto": "x"}, headers={"X-BFF": "1"})).status_code == 404
    assert (await navegador.get("/bff/api/../api/notas", headers={"X-BFF": "1"})).status_code == 404


async def test_el_login_con_otro_state_no_vale():
    _estado, _app, navegador, al_proveedor = montar()
    await navegador.get("/bff/login")  # su cookie de login
    r = await navegador.get("/bff/callback", params={"code": "x", "state": "otro"})
    assert r.status_code == 400 and not _app.state.sesiones


async def test_el_proveedor_no_da_tokens_sin_el_secreto_del_bff():
    """Lo que la SPA no podría hacer: guardar un secreto. El BFF es un cliente confidencial."""
    _estado, _app, _navegador, al_proveedor = montar()
    r = await al_proveedor.post("/token", data={"grant_type": "refresh_token", "refresh_token": "x"})
    assert r.status_code == 401
