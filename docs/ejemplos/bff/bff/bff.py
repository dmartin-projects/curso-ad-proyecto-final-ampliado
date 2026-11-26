# bff/bff.py — el Backend for Frontend (módulo 124): el navegador no tiene ningún token
#
# Lo que recomienda el RFC 10017 (BCP 212, OAuth 2.0 for Browser-Based Applications, §6.1) como lo más seguro cuando
# los datos lo merecen: la SPA habla SOLO con su BFF, en su mismo sitio, y el BFF es un cliente OAuth CONFIDENCIAL que
# guarda el access token y el refresh token en el servidor. Lo que el navegador tiene es una cookie de sesión:
#
#   __Host-sesion=<64 caracteres al azar>; HttpOnly; Secure; SameSite=Strict; Path=/
#
#   HttpOnly           JavaScript no la lee (document.cookie no la ve): un XSS no se la lleva.
#   Secure + __Host-   solo por HTTPS, sin Domain (no la pone ni la lee un subdominio) y con Path=/.
#   SameSite=Strict    el navegador no la manda en ninguna petición que empiece en otro sitio: ni un formulario ni un
#                      enlace de otra web pueden usar la sesión (la primera capa contra CSRF).
#
# Y en cada /bff/api/…, una cabecera propia (X-BFF: 1). Un formulario o un <img> de otra web no pueden ponerla, y un
# fetch de otro origen con ella necesita un preflight de CORS que el BFF no contesta: la segunda capa contra CSRF,
# por si un navegador viejo no sabe de SameSite o la petición viene de un subdominio (mismo sitio, otro origen).
#
# Lo que NO arregla: un XSS en la página ya no se lleva el token, pero SÍ puede llamar a /bff/api/… mientras la página
# está abierta (el navegador pone la cookie y el script, la cabecera). El BFF reduce el daño a «mientras dura la
# visita», no lo evita: lo que evita el XSS es la CSP y el escapado de siempre.
#
# El coste: una sesión en el servidor (aquí en memoria; en producción, Redis o la base de datos), CSRF en toda la API y
# todo el tráfico de la SPA pasando por el BFF (otro salto, y el BFF tiene que escalar con ella).
import asyncio
import base64
import hashlib
import logging
import re
import secrets
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

logger = logging.getLogger("bff")
COOKIE = "__Host-sesion"
COOKIE_LOGIN = "__Host-login"  # el state y el verifier de PKCE mientras dura el login
CABECERA_CSRF = "x-bff"
MARGEN = 10  # s: el access token se renueva si le queda menos que esto (y no a mitad de una petición a la API)
# Las cabeceras que no se reenvían a la API: las de la conexión (hop-by-hop) y las que son del navegador con el BFF
NO_REENVIAR = {"host", "cookie", "authorization", "connection", "content-length", "transfer-encoding", CABECERA_CSRF,
               "origin", "referer", "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest"}  # fmt: skip
NO_DEVOLVER = {"set-cookie", "content-length", "transfer-encoding", "connection", "content-encoding"}


@dataclass(frozen=True)
class Ajustes:
    proveedor: str  # el authorization server, por el canal de servidor a servidor
    proveedor_publico: str  # el mismo, como lo ve el navegador (adonde se le redirige para iniciar sesión)
    api: str  # la API a la que se reenvía /bff/api/…
    client_id: str
    secreto: str
    redirect_uri: str
    scope: str = "api"
    rutas: str = r"^/api/.*$"  # qué rutas de la API se pueden pedir por el BFF (ejercicio 1: solo una pantalla)
    vida_sesion: int = 8 * 3600  # s: sin actividad, la sesión se olvida aunque el refresh siguiera valiendo
    ruta_api: str = "/api"  # el prefijo de la API detrás de /bff (lo que sustituye a /bff/api)
    # Las rutas del proveedor (ejercicio 1: las de django-oauth-toolkit llevan barra al final, revoke es revoke_token/)
    ruta_authorize: str = "/authorize"
    ruta_token: str = "/token"
    ruta_revoke: str = "/revoke"


@dataclass
class Sesion:
    usuario: str
    access: str
    refresh: str
    caduca: float  # cuándo deja de valer el access
    ultima: float = field(default_factory=time.time)
    cerrojo: asyncio.Lock = field(default_factory=asyncio.Lock)  # un solo refresh a la vez por sesión


def _huella(valor: str) -> str:
    """Las sesiones se guardan por la huella de su cookie: quien lea el almacén no tiene cookies que valgan."""
    return hashlib.sha256(valor.encode()).hexdigest()


def crear_app(a: Ajustes, *, transporte: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    app = FastAPI(title="BFF del ejemplo", docs_url=None, openapi_url=None, redoc_url=None)
    sesiones: dict[str, Sesion] = {}
    logins: dict[str, dict] = {}
    app.state.sesiones = sesiones  # para los tests y la demostración: ver que los tokens están AQUÍ
    rutas = re.compile(a.rutas)

    def http() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=transporte, timeout=10)

    def cookie(respuesta: Response, nombre: str, valor: str, *, max_age: int, same_site: str = "strict") -> None:
        respuesta.set_cookie(nombre, valor, max_age=max_age, httponly=True, secure=True, samesite=same_site, path="/")

    # ── Login: authorization code con PKCE, como un cliente confidencial ──
    @app.get("/bff/login")
    def login():
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        clave = secrets.token_urlsafe(24)
        logins[_huella(clave)] = {"state": state, "verifier": verifier, "caduca": time.time() + 600}
        reto = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        consulta = {
            "response_type": "code", "client_id": a.client_id, "redirect_uri": a.redirect_uri, "state": state,
            "code_challenge": reto, "code_challenge_method": "S256", "scope": a.scope,
        }  # fmt: skip
        respuesta = RedirectResponse(f"{a.proveedor_publico}{a.ruta_authorize}?{urlencode(consulta)}", status_code=303)
        # Lax y no Strict: tiene que volver en la redirección desde el proveedor (una navegación que viene de otro
        # sitio). Solo sirve para este login, dura 10 minutos y no da acceso a nada
        cookie(respuesta, COOKIE_LOGIN, clave, max_age=600, same_site="lax")
        return respuesta

    @app.get("/bff/callback")
    async def callback(request: Request, code: str, state: str):
        datos = logins.pop(_huella(request.cookies.get(COOKIE_LOGIN, "")), None)
        if datos is None or datos["caduca"] < time.time() or not secrets.compare_digest(datos["state"], state):
            raise HTTPException(400, "Login caducado o de otro navegador")  # el state: CSRF del propio login
        async with http() as c:
            r = await c.post(f"{a.proveedor}{a.ruta_token}", auth=(a.client_id, a.secreto),
                             data={"grant_type": "authorization_code", "code": code, "redirect_uri": a.redirect_uri,
                                   "code_verifier": datos["verifier"]})  # fmt: skip
        if r.status_code != 200:
            raise HTTPException(401, "El proveedor no da los tokens")
        valor = secrets.token_urlsafe(48)
        sesiones[_huella(valor)] = _sesion(r.json(), usuario=_usuario(r.json()))
        # La cookie Strict no viaja en una navegación que empieza en otro sitio (la del proveedor), ni en la redirección
        # que la sigue: por eso esta página y no un 303 a /. Con ella, la navegación a / empieza en este sitio
        respuesta = HTMLResponse('<!doctype html><meta http-equiv="refresh" content="0;url=/"><a href="/">Entrar</a>')
        cookie(respuesta, COOKIE, valor, max_age=a.vida_sesion)
        respuesta.delete_cookie(COOKIE_LOGIN, path="/", secure=True, httponly=True, samesite="lax")
        return respuesta

    # ── La sesión: qué ve el navegador (sin tokens) ──
    @app.get("/bff/sesion")
    def sesion(request: Request):
        s = _de(request)
        return {"usuario": s.usuario}  # ni el token ni cuándo caduca: el navegador no los necesita

    @app.post("/bff/logout")
    async def logout(request: Request):
        _exigir_cabecera(request)
        s = sesiones.pop(_huella(request.cookies.get(COOKIE, "")), None)
        if s is not None:
            async with http() as c:  # que el refresh deje de valer también en el proveedor
                await c.post(f"{a.proveedor}{a.ruta_revoke}", auth=(a.client_id, a.secreto), data={"token": s.refresh})
        respuesta = JSONResponse({})
        respuesta.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return respuesta

    # ── El proxy: /bff/api/<ruta> → <api>/api/<ruta>, con el token que el navegador no tiene ──
    @app.api_route("/bff/api/{ruta:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def reenviar(request: Request, ruta: str):
        _exigir_cabecera(request)
        destino = f"{a.ruta_api}/{ruta}"
        if not rutas.fullmatch(destino):
            raise HTTPException(404, "No encontrado")  # lo que el BFF no publica no existe
        s = _de(request)
        access = await _vigente(s)
        cabeceras = {k: v for k, v in request.headers.items() if k.lower() not in NO_REENVIAR}
        async with http() as c:
            r = await c.request(
                request.method, f"{a.api}{destino}", params=request.query_params, content=await request.body(),
                headers=cabeceras | {"authorization": f"Bearer {access}"},
            )  # fmt: skip
        if r.status_code == 401:  # revocado en el proveedor: la sesión ya no sirve
            sesiones.pop(_huella(request.cookies.get(COOKIE, "")), None)
        return Response(r.content, status_code=r.status_code,
                        headers={k: v for k, v in r.headers.items() if k.lower() not in NO_DEVOLVER})  # fmt: skip

    # ── Una página de la «SPA», para verlo en un navegador ──
    @app.get("/", response_class=HTMLResponse)
    def pagina():
        return """<!doctype html><title>BFF</title><p>document.cookie: <code id="c"></code></p>
<button onclick="yo()">GET /bff/api/yo</button> <a href="/bff/login">Iniciar sesión</a><pre id="r"></pre>
<script>
document.getElementById('c').textContent = JSON.stringify(document.cookie); // "" : HttpOnly
async function yo() {
  const r = await fetch('/bff/api/yo', {headers: {'X-BFF': '1'}});  // la cookie la pone el navegador
  document.getElementById('r').textContent = r.status + ' ' + await r.text();
}
</script>"""

    def _de(request: Request) -> Sesion:
        s = sesiones.get(_huella(request.cookies.get(COOKIE, "")))
        if s is None or time.time() - s.ultima > a.vida_sesion:
            raise HTTPException(401, "Sin sesión")
        s.ultima = time.time()
        return s

    async def _vigente(s: Sesion) -> str:
        """El access token de la sesión, renovado en el servidor si está a punto de caducar. Con el cerrojo, dos
        peticiones a la vez no gastan el mismo refresh (rota: el segundo uso revocaría toda la familia)."""
        async with s.cerrojo:
            if s.caduca - time.time() > MARGEN:
                return s.access
            async with http() as c:
                r = await c.post(f"{a.proveedor}{a.ruta_token}", auth=(a.client_id, a.secreto),
                                 data={"grant_type": "refresh_token", "refresh_token": s.refresh})  # fmt: skip
            if r.status_code != 200:
                raise HTTPException(401, "La sesión ha caducado")
            nuevo = _sesion(r.json(), usuario=s.usuario)
            s.access, s.refresh, s.caduca = nuevo.access, nuevo.refresh, nuevo.caduca
            logger.info("Access token de %s renovado en el servidor (refresh rotado)", s.usuario)
            return s.access

    return app


def _exigir_cabecera(request: Request) -> None:
    if request.headers.get(CABECERA_CSRF) != "1":
        raise HTTPException(403, "Falta la cabecera X-BFF")


def _sesion(tokens: dict, *, usuario: str) -> Sesion:
    return Sesion(usuario, tokens["access_token"], tokens["refresh_token"], time.time() + int(tokens["expires_in"]))


def _usuario(tokens: dict) -> str:
    """Quién es, para mostrarlo: el `sub` del access token si es un JWT (o del ID token, si lo hay). El BFF los recibió
    del proveedor por su canal TLS, sin pasar por el navegador: para un nombre en pantalla no hace falta validarlos (la
    API sí valida el access token en cada petición). Un token opaco (los `gst_at_` de Gastos) sin ID token: «-»."""
    for nombre in ("access_token", "id_token"):
        try:
            return str(jwt.decode(tokens.get(nombre, ""), options={"verify_signature": False})["sub"])
        except (jwt.InvalidTokenError, KeyError):
            continue
    return "-"
