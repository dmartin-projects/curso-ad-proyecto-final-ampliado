"""El token exchange (RFC 8693, módulo 123): gastos-backend cambia el token de una persona por uno para estadísticas,
en su nombre (`sub` = la persona, `act` = gastos-backend). Lo que se emite y, sobre todo, un test de ataque por cada
regla del grant: subject_token de otra audiencia, caducado, revocado, de una sesión cerrada, alg=none, un ID token,
cliente sin permiso, audiencia no permitida, scope ampliado, requested_token_type no admitido…"""

import base64
import hashlib
import hmac
import json
import time
from datetime import timedelta

import jwt
import pytest
from django.conf import settings
from django.test import Client
from oauth2_provider.models import AccessToken
from rest_framework.test import APIClient

from conftest import UsuarioFactory
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.infrastructure.database.models.intercambio_de_token_model import IntercambioDeToken
from oauth.tests.infrastructure.flujo import registrar, tokens
from oauth.tests.infrastructure.servicio import (
    ACCESS_TOKEN,
    EMISOR,
    ESTADISTICAS,
    JWT,
    MAQUETADOR,
    asercion,
    intercambiar,
    jwks_del_servidor,
    pedir,
    registrar_backend,
)
from usuarios.application.cambiar_contrasena_use_case.dtos.cambiar_contrasena_input_dto import (
    CambiarContrasenaInputDTO,
)
from usuarios.application.cerrar_sesion_use_case.dtos.cerrar_sesion_input_dto import CerrarSesionInputDTO
from usuarios.application.iniciar_sesion_use_case.dtos.iniciar_sesion_input_dto import IniciarSesionInputDTO
from usuarios.domain.enums.factor import Factor
from usuarios.infrastructure import container as cuentas

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def backend():
    return registrar_backend()


@pytest.fixture
def ana():
    return UsuarioFactory(email="ana@example.com", is_active=True)


def de_la_spa(usuario) -> str:
    """El access token de una sesión de la SPA de verdad (simplejwt, con su sid)."""
    return cuentas.iniciar_sesion().ejecutar(IniciarSesionInputDTO(usuario.pk, Factor.CONTRASENA)).tokens.access


def del_cli(usuario, scope="openid gastos:leer") -> dict:
    """Los tokens de gastos-cli (authorization code + PKCE): un gst_at_ y, con openid, su ID token."""
    registrar()
    return tokens(usuario, scope=scope)


def leer(token, audiencia=ESTADISTICAS) -> dict:
    """Como lo comprueba estadísticas (RFC 9068 §4): typ, firma con el JWKS del servidor, iss, aud."""
    assert jwt.get_unverified_header(token)["typ"] == "at+jwt"
    clave = jwt.PyJWK(jwks_del_servidor()["keys"][0]).key
    return jwt.decode(token, clave, algorithms=["RS256"], audience=audiencia, issuer=EMISOR)


def sin_verificar(token) -> dict:
    return jwt.decode(token, options={"verify_signature": False})


def firmado_como_la_spa(claims: dict, **cabecera) -> str:
    return jwt.encode(claims, settings.SIMPLE_JWT["SIGNING_KEY"], algorithm="RS256", headers=cabecera or None)


def rechazo(r, error="invalid_request"):
    assert r.status_code in (400, 401), r.content
    assert r.json()["error"] == error, r.content
    assert r["Content-Type"] == "application/json"
    assert "access_token" not in r.json()
    return r.json()


def ultimo() -> IntercambioDeToken:
    return IntercambioDeToken.objects.order_by("-id").first()


# ── Lo que se emite ──
def test_el_jwt_de_la_spa_se_cambia_por_uno_para_estadisticas_en_nombre_de_la_persona(ana):
    subject = de_la_spa(ana)
    r = intercambiar(subject)

    assert r.status_code == 200, r.content
    cuerpo = r.json()
    assert cuerpo["issued_token_type"] == ACCESS_TOKEN and cuerpo["token_type"] == "Bearer"
    assert cuerpo["scope"] == "gastos:leer" and 0 < cuerpo["expires_in"] <= 300 and "refresh_token" not in cuerpo
    claims = leer(cuerpo["access_token"])
    assert claims["sub"] == str(ana.pk) and claims["act"] == {"sub": "gastos-backend"}
    assert claims["client_id"] == "gastos-backend" and claims["scope"] == "gastos:leer"
    assert claims["sid"] == sin_verificar(subject)["sid"]  # para que estadísticas lo corte al cerrarse la sesión
    assert claims["exp"] <= sin_verificar(subject)["exp"] and claims["exp"] - claims["iat"] == cuerpo["expires_in"]
    assert len(claims["jti"]) == 32
    # Guardado como cualquier token (su hash): a nombre de la persona, del cliente que actúa y para esa audiencia
    fila = AccessToken.objects.get(user=ana)
    assert fila.application.client_id == "gastos-backend" and fila.resource == [ESTADISTICAS]
    assert fila.scope == "gastos:leer" and fila.token != cuerpo["access_token"]
    # Y auditado (sin el token)
    auditado = ultimo()
    assert (auditado.resultado, auditado.actor, auditado.usuario_id) == ("concedido", "gastos-backend", ana.pk)
    assert auditado.jti == claims["jti"] and auditado.token == fila and auditado.tipo_de_sujeto == JWT
    assert subject not in str(auditado.__dict__) and cuerpo["access_token"] not in str(auditado.__dict__)


def test_no_vive_mas_que_el_token_de_partida(ana, time_machine):
    subject = de_la_spa(ana)  # 10 minutos
    time_machine.move_to(timedelta(minutes=8), tick=False)
    cuerpo = intercambiar(subject).json()
    assert 110 <= cuerpo["expires_in"] <= 120  # le quedaban 2 minutos: no 5
    assert leer(cuerpo["access_token"])["exp"] <= sin_verificar(subject)["exp"]


def test_un_gst_at_de_una_aplicacion_tambien(ana):
    cli = del_cli(ana)
    r = intercambiar(cli["access_token"], ACCESS_TOKEN)
    assert r.status_code == 200, r.content
    claims = leer(r.json()["access_token"])
    assert claims["sub"] == str(ana.pk) and claims["act"] == {"sub": "gastos-backend"} and "sid" not in claims
    assert ultimo().tipo_de_sujeto == ACCESS_TOKEN


def test_el_destino_como_audience(ana):
    r = intercambiar(de_la_spa(ana), resource=None, audience=ESTADISTICAS)
    assert r.status_code == 200, r.content
    assert leer(r.json()["access_token"])["aud"] == ESTADISTICAS


def test_requested_token_type_access_token_vale(ana):
    assert intercambiar(de_la_spa(ana), requested_token_type=ACCESS_TOKEN).status_code == 200


# ── El token de la persona (invalid_request, sin decir por qué; el porqué, en la auditoría) ──
def test_un_subject_token_de_otra_audiencia(ana):
    claims = sin_verificar(de_la_spa(ana)) | {"aud": ["gastos-estadisticas"]}  # firmado de verdad, pero no para Django
    cuerpo = rechazo(intercambiar(firmado_como_la_spa(claims)))
    assert cuerpo["error_description"] == "El subject_token no vale."
    assert ultimo().motivo.startswith("JWT para otra audiencia") and ultimo().usuario_id is None


def test_un_subject_token_caducado(ana, time_machine):
    subject = de_la_spa(ana)
    time_machine.move_to(timedelta(minutes=11), tick=False)
    rechazo(intercambiar(subject))
    assert "expired" in ultimo().motivo


def test_una_sesion_cerrada_corta_el_intercambio(ana):
    subject = de_la_spa(ana)
    cuentas.cerrar_sesion().ejecutar(CerrarSesionInputDTO(ana.pk, sin_verificar(subject)["sid"]))
    rechazo(intercambiar(subject))
    assert "sesion_cerrada" in ultimo().motivo


def test_cerrar_la_sesion_revoca_lo_ya_intercambiado(ana):
    subject = de_la_spa(ana)
    emitido = intercambiar(subject).json()["access_token"]
    assert AccessToken.objects.filter(user=ana).exists()

    cuentas.cerrar_sesion().ejecutar(CerrarSesionInputDTO(ana.pk, sin_verificar(subject)["sid"]))

    assert not AccessToken.objects.filter(user=ana).exists()  # la introspección ya dice active=false
    assert leer(emitido)  # el JWT sigue firmado: vale hasta su exp donde no se mire el sid (estadísticas sí lo mira)


def test_con_la_contrasena_cambiada_el_jwt_de_la_spa_ya_no_vale(ana):
    subject = de_la_spa(ana)
    cuentas.cambiar_contrasena().ejecutar(
        CambiarContrasenaInputDTO(ana.pk, "clave-segura-123", "otra-clave-segura-456")
    )
    rechazo(intercambiar(subject))


def test_un_gst_at_revocado(ana):
    cli = del_cli(ana)
    revocado = Client().post("/api/oauth/revoke_token/", {"token": cli["access_token"], "client_id": "gastos-cli"})
    assert revocado.status_code == 200
    rechazo(intercambiar(cli["access_token"], ACCESS_TOKEN))
    assert ultimo().motivo == "gst_at_ desconocido o revocado"


def test_un_gst_at_caducado(ana, time_machine):
    cli = del_cli(ana)
    time_machine.move_to(timedelta(minutes=11), tick=False)
    rechazo(intercambiar(cli["access_token"], ACCESS_TOKEN))
    assert ultimo().motivo == "gst_at_ caducado"


def test_alg_none(ana):
    claims = sin_verificar(de_la_spa(ana))
    rechazo(intercambiar(jwt.encode(claims, None, algorithm="none")))


def test_hs256_con_la_clave_publica_de_la_spa(ana):
    """La confusión de algoritmos: HS256 con la pública (la del JWKS de la SPA) como secreto, a mano (PyJWT se niega a
    usar un PEM como secreto, que es justo lo que haría una biblioteca descuidada)."""
    claims = sin_verificar(de_la_spa(ana))

    def b64(datos: bytes) -> str:
        return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()

    firmado = f"{b64(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode())}.{b64(json.dumps(claims).encode())}"
    secreto = settings.SIMPLE_JWT["VERIFYING_KEY"].encode()
    falso = f"{firmado}.{b64(hmac.new(secreto, firmado.encode(), hashlib.sha256).digest())}"
    rechazo(intercambiar(falso))


@pytest.mark.parametrize("tipo", [JWT, ACCESS_TOKEN])
def test_un_id_token_no_es_un_subject_token(ana, tipo):
    id_token = del_cli(ana, scope="openid email gastos:leer")["id_token"]
    rechazo(intercambiar(id_token, tipo))


def test_el_refresh_de_la_spa_tampoco(ana):
    abierta = cuentas.iniciar_sesion().ejecutar(IniciarSesionInputDTO(ana.pk, Factor.CONTRASENA))
    rechazo(intercambiar(abierta.tokens.refresh))


def test_un_token_de_servicio_no_tiene_persona():
    servicio = pedir(resource=ESTADISTICAS, scope="estadisticas:informes").json()["access_token"]
    rechazo(intercambiar(servicio))
    rechazo(intercambiar(servicio, ACCESS_TOKEN))


def test_un_token_ya_intercambiado_no_se_vuelve_a_cambiar(ana):
    delegado = intercambiar(de_la_spa(ana)).json()["access_token"]
    rechazo(intercambiar(delegado))
    rechazo(intercambiar(delegado, ACCESS_TOKEN))


def test_cada_token_con_su_tipo(ana):
    cli = del_cli(ana)
    rechazo(intercambiar(cli["access_token"], JWT))
    rechazo(intercambiar(de_la_spa(ana), ACCESS_TOKEN))


def test_una_cuenta_desactivada(ana):
    subject = de_la_spa(ana)
    ana.is_active = False
    ana.save(update_fields=["is_active"])
    rechazo(intercambiar(subject))


# ── El cliente y la política ──
def test_un_cliente_sin_politica_no_cambia_tokens(ana):
    registrar_backend(client_id="otro-servicio", intercambios={})
    r = intercambiar(de_la_spa(ana), asercion_=asercion(iss="otro-servicio", sub="otro-servicio"))
    rechazo(r, "unauthorized_client")
    auditado = ultimo()
    assert auditado.actor == "otro-servicio" and auditado.usuario_id is None  # ni se miró el token de la persona


def test_un_cliente_con_secreto_y_sin_politica(ana):
    monitor = registrar("monitor", tipo=TipoCliente.SERVICIO, scopes="operaciones:leer", redirect_uris=())
    datos = {"grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "subject_token": de_la_spa(ana)}
    datos |= {"subject_token_type": JWT, "resource": ESTADISTICAS, "scope": "gastos:leer"}
    r = Client().post("/api/oauth/token/", datos | {"client_id": "monitor", "client_secret": monitor.client_secret})
    rechazo(r, "unauthorized_client")


def test_sin_autenticar_el_cliente_ni_se_audita(ana):
    r = intercambiar(de_la_spa(ana), asercion_=asercion(exp=int(time.time()) - 10))
    rechazo(r, "invalid_client")
    assert not IntercambioDeToken.objects.exists()


@pytest.mark.parametrize(
    "destino",
    [
        {"resource": MAQUETADOR},  # una audiencia del cliente, pero no para esto
        {"resource": "https://otro.gastos.internal"},
        {"resource": "urn:gastos:estadisticas"},  # DOT: sin host no es un resource
        {"resource": [ESTADISTICAS, MAQUETADOR]},  # dos: un token por audiencia
        {"resource": ESTADISTICAS, "audience": MAQUETADOR},
        {"resource": None},  # ninguna
    ],
)
def test_audiencia_no_permitida(ana, destino):
    rechazo(intercambiar(de_la_spa(ana), **destino), "invalid_target")


def test_el_mismo_destino_en_resource_y_audience_es_uno(ana):
    assert intercambiar(de_la_spa(ana), audience="HTTPS://Estadisticas.gastos.internal/").status_code == 200


@pytest.mark.parametrize("scope", ["gastos:escribir", "gastos:leer gastos:escribir", "estadisticas:informes", None])
def test_scope_ampliado_o_ajeno(ana, scope):
    rechazo(intercambiar(de_la_spa(ana), scope=scope), "invalid_scope")


def test_no_mas_scopes_que_los_del_gst_at(ana):
    cli = del_cli(ana, scope="openid email")  # sin gastos:leer: la persona no dio acceso a sus datos
    rechazo(intercambiar(cli["access_token"], ACCESS_TOKEN), "invalid_scope")
    assert ultimo().motivo == "Más scopes que los del token de la persona."


def test_un_gst_at_con_gastos_escribir_incluye_gastos_leer(ana):
    cli = del_cli(ana, scope="openid gastos:escribir")
    assert intercambiar(cli["access_token"], ACCESS_TOKEN).status_code == 200


# ── La forma de la petición ──
@pytest.mark.parametrize(
    "pedido",
    [
        "urn:ietf:params:oauth:token-type:id_token",
        "urn:ietf:params:oauth:token-type:refresh_token",
        "urn:ietf:params:oauth:token-type:jwt",
    ],
)
def test_requested_token_type_no_admitido(ana, pedido):
    cuerpo = rechazo(intercambiar(de_la_spa(ana), requested_token_type=pedido))
    assert "requested_token_type" in cuerpo["error_description"]


def test_sin_actor_token(ana):
    subject = de_la_spa(ana)
    rechazo(intercambiar(subject, actor_token=subject, actor_token_type=JWT))
    rechazo(intercambiar(subject, actor_token_type=JWT))


@pytest.mark.parametrize(
    ("con_token", "tipo"),
    [(False, JWT), (True, None), (True, "urn:ietf:params:oauth:token-type:saml2"), (True, "jwt")],
)
def test_peticion_incompleta_o_de_otro_tipo(ana, con_token, tipo):
    rechazo(intercambiar(de_la_spa(ana) if con_token else None, tipo))


def test_un_subject_token_repetido(ana):
    datos = {"grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "subject_token": [de_la_spa(ana), "x"]}
    r = Client().post("/api/oauth/token/", datos | {"subject_token_type": JWT, "client_assertion": asercion()})
    rechazo(r)


# ── El token emitido, donde no toca ──
def test_el_delegado_no_vale_en_la_api_de_django(ana):
    delegado = intercambiar(de_la_spa(ana)).json()["access_token"]
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {delegado}")
    assert api.get("/api/v1/hogares/").status_code == 401


def test_el_delegado_no_vale_para_otra_audiencia(ana):
    delegado = intercambiar(de_la_spa(ana)).json()["access_token"]
    with pytest.raises(jwt.InvalidAudienceError):
        leer(delegado, audiencia=MAQUETADOR)


def test_el_discovery_lo_anuncia():
    datos = Client().get("/api/oauth/.well-known/openid-configuration").json()
    assert "urn:ietf:params:oauth:grant-type:token-exchange" in datos["grant_types_supported"]
