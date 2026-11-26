# bff/proveedor.py — lo que el BFF tiene detrás: un authorization server y una API, en una sola aplicación (módulo 124)
#
# Lo justo para que el ejemplo se ejecute sin Gastos: authorization code con PKCE (S256) para un cliente
# CONFIDENCIAL (el BFF, con su secreto), refresh tokens que ROTAN (cada uno vale una vez; uno reutilizado revoca toda
# la familia, como recomienda el RFC 9700 §4.14), revocación (RFC 7009) y una API que exige un Bearer JWT de vida corta.
# En el ejercicio 1, el proveedor es el authorization server de Gastos (módulo 90) y la API, la de Django.
#
# Lo que NO es: un servidor de autorización de verdad. El usuario y su contraseña están en el código, los JWT van con
# HS256 y una clave compartida (en uno de verdad, RS256 y un JWKS), y todo vive en memoria.
import base64
import hashlib
import secrets
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

import jwt
from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

CLAVE = "solo-para-el-ejemplo-no-es-un-secreto-de-verdad"
AUDIENCIA = "https://api.ejemplo.test"
USUARIOS = {"ana": "contraseña-de-ana"}


@dataclass
class Cliente:
    secreto: str
    redirect_uris: frozenset[str]


@dataclass
class Estado:
    """Todo lo que el proveedor recuerda (en memoria)."""

    clientes: dict[str, Cliente]
    vida_access: int = 60  # s: corto, como debe ser; el BFF lo renueva sin que el navegador se entere
    codigos: dict[str, dict] = field(default_factory=dict)  # code → {cliente, usuario, redirect_uri, reto, scope}
    refrescos: dict[str, dict] = field(default_factory=dict)  # refresh → {cliente, usuario, scope, familia, usado}
    familias_revocadas: set[str] = field(default_factory=set)
    llamadas_a_la_api: list[dict] = field(default_factory=list)  # lo que llega a la API (para la demostración)


def crear_app(estado: Estado) -> FastAPI:
    app = FastAPI(title="Proveedor del ejemplo (authorization server + API)")

    # ── Authorization endpoint: la persona inicia sesión AQUÍ, no en el BFF ni en la SPA ──
    @app.get("/authorize", response_class=HTMLResponse)
    def autorizar(
        response_type: str, client_id: str, redirect_uri: str, state: str, code_challenge: str,
        code_challenge_method: str, scope: str = "api",
    ):  # fmt: skip
        _cliente_y_redirect(estado, client_id, redirect_uri)
        if response_type != "code" or code_challenge_method != "S256":
            raise HTTPException(400, "Solo authorization code con PKCE S256")
        ocultos = "".join(
            f'<input type="hidden" name="{k}" value="{v}">'
            for k, v in {"client_id": client_id, "redirect_uri": redirect_uri, "state": state,
                         "code_challenge": code_challenge, "scope": scope}.items()
        )  # fmt: skip
        return f"""<form method="post" action="/authorize">{ocultos}
            <input name="usuario" placeholder="usuario"><input name="contrasena" type="password">
            <button>Entrar</button></form>"""

    @app.post("/authorize")
    def autorizar_post(
        client_id: str = Form(), redirect_uri: str = Form(), state: str = Form(), code_challenge: str = Form(),
        scope: str = Form(), usuario: str = Form(), contrasena: str = Form(),
    ):  # fmt: skip
        _cliente_y_redirect(estado, client_id, redirect_uri)
        if USUARIOS.get(usuario) != contrasena:
            raise HTTPException(401, "Usuario o contraseña incorrectos")
        code = secrets.token_urlsafe(24)
        estado.codigos[code] = {"cliente": client_id, "usuario": usuario, "redirect_uri": redirect_uri,
                                "reto": code_challenge, "scope": scope, "caduca": time.time() + 60}  # fmt: skip
        return RedirectResponse(f"{redirect_uri}?{urlencode({'code': code, 'state': state})}", status_code=303)

    # ── Token endpoint: solo lo llama el BFF, de servidor a servidor, con su secreto ──
    @app.post("/token")
    def token(grant_type: str = Form(), cliente: str = Depends(_cliente_autenticado(estado)),
              code: str | None = Form(None), redirect_uri: str | None = Form(None),
              code_verifier: str | None = Form(None), refresh_token: str | None = Form(None)):  # fmt: skip
        if grant_type == "authorization_code":
            datos = estado.codigos.pop(code or "", None)  # un code vale UNA vez
            if datos is None or datos["cliente"] != cliente or datos["caduca"] < time.time():
                return _error("invalid_grant")
            if datos["redirect_uri"] != redirect_uri or _s256(code_verifier or "") != datos["reto"]:
                return _error("invalid_grant")  # sin el verifier, un code robado no sirve
            return _emitir(estado, cliente, datos["usuario"], datos["scope"], familia=secrets.token_hex(8))
        if grant_type == "refresh_token":
            datos = estado.refrescos.get(refresh_token or "")
            if datos is None or datos["cliente"] != cliente or datos["familia"] in estado.familias_revocadas:
                return _error("invalid_grant")
            if datos["usado"]:  # reutilizado: alguien tiene una copia. Se revoca la familia entera
                estado.familias_revocadas.add(datos["familia"])
                return _error("invalid_grant")
            datos["usado"] = True
            return _emitir(estado, cliente, datos["usuario"], datos["scope"], familia=datos["familia"])
        return _error("unsupported_grant_type")

    @app.post("/revoke")
    def revocar(token: str = Form(), cliente: str = Depends(_cliente_autenticado(estado))):
        if (datos := estado.refrescos.get(token)) is not None and datos["cliente"] == cliente:
            estado.familias_revocadas.add(datos["familia"])
        return JSONResponse({})  # RFC 7009: 200 aunque no exista

    # ── La API: un resource server corriente, que solo entiende Bearer ──
    def persona(authorization: str = Header("")) -> dict:
        esquema, _, token = authorization.partition(" ")
        if esquema.lower() != "bearer":
            raise HTTPException(401, "Falta el token", headers={"WWW-Authenticate": "Bearer"})
        try:
            claims = jwt.decode(token, CLAVE, algorithms=["HS256"], audience=AUDIENCIA)
        except jwt.InvalidTokenError as e:
            raise HTTPException(
                401, "Token no válido", headers={"WWW-Authenticate": 'Bearer error="invalid_token"'}
            ) from e
        return claims

    @app.get("/api/yo")
    def yo(request: Request, claims: dict = Depends(persona)):
        estado.llamadas_a_la_api.append({"ruta": "/api/yo", "cabeceras": dict(request.headers)})
        return {"usuario": claims["sub"], "scope": claims["scope"]}

    @app.post("/api/notas")
    async def nota(request: Request, claims: dict = Depends(persona)):
        estado.llamadas_a_la_api.append({"ruta": "/api/notas", "cabeceras": dict(request.headers)})
        return {"de": claims["sub"], "nota": (await request.json())["texto"]}

    return app


def _cliente_y_redirect(estado: Estado, client_id: str, redirect_uri: str) -> None:
    cliente = estado.clientes.get(client_id)
    if cliente is None or redirect_uri not in cliente.redirect_uris:  # comparación exacta (RFC 9700 §4.1.3)
        raise HTTPException(400, "Cliente o redirect_uri desconocidos")


def _cliente_autenticado(estado: Estado):
    """client_secret_basic: el BFF es un cliente confidencial (una SPA no podría guardar el secreto)."""

    def dependencia(authorization: str = Header("")) -> str:
        esquema, _, valor = authorization.partition(" ")
        try:
            client_id, _, secreto = base64.b64decode(valor).decode().partition(":")
        except ValueError:
            client_id = secreto = ""
        cliente = estado.clientes.get(client_id)
        if esquema.lower() != "basic" or cliente is None or not secrets.compare_digest(cliente.secreto, secreto):
            raise HTTPException(401, "invalid_client", headers={"WWW-Authenticate": "Basic"})
        return client_id

    return dependencia


def _s256(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def _emitir(estado: Estado, cliente: str, usuario: str, scope: str, *, familia: str) -> JSONResponse:
    ahora = int(time.time())
    access = jwt.encode(
        {"sub": usuario, "aud": AUDIENCIA, "scope": scope, "client_id": cliente, "iat": ahora,
         "exp": ahora + estado.vida_access, "jti": secrets.token_hex(8)},
        CLAVE, algorithm="HS256",
    )  # fmt: skip
    refresh = secrets.token_urlsafe(32)
    estado.refrescos[refresh] = {"cliente": cliente, "usuario": usuario, "scope": scope, "familia": familia,
                                 "usado": False}  # fmt: skip
    cuerpo = {"access_token": access, "token_type": "Bearer", "expires_in": estado.vida_access,
              "refresh_token": refresh, "scope": scope}  # fmt: skip
    return JSONResponse(cuerpo, headers={"Cache-Control": "no-store"})


def _error(codigo: str) -> JSONResponse:
    return JSONResponse({"error": codigo}, status_code=400, headers={"Cache-Control": "no-store"})
