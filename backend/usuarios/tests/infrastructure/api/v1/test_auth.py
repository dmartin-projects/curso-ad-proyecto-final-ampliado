import re

import pytest
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework.test import APIClient

from usuarios.models import Usuario

pytestmark = pytest.mark.django_db
A = "/api/v1/auth/"


@pytest.fixture(autouse=True)
def limpiar_cache():
    cache.clear()


def enlace_del_email() -> tuple[str, str]:
    return re.search(r"uid=(\S+)&token=(\S+)", mail.outbox[-1].body).groups()


@pytest.fixture
def registrar(django_capture_on_commit_callbacks):
    def registrar(email, **datos):
        with django_capture_on_commit_callbacks(execute=True):
            return APIClient().post(A + "registro/", {"email": email, **datos})

    return registrar


def completar(uid, token, password):
    return APIClient().post(A + "completar-registro/", {"uid": uid, "token": token, "password": password})


def entrar(email, password):
    return APIClient().post(A + "login/", {"email": email, "password": password})


def test_registro_completar_login_refresh_logout(registrar):
    r = registrar("Ana@Example.com", nombre="Ana", password="la-ignora-77")  # sin contraseña: se ignora
    assert r.status_code == 202, r.json()
    ana = Usuario.objects.get(email="ana@example.com")  # normalizado
    assert not ana.is_active and not ana.has_usable_password()
    assert entrar("ana@example.com", "la-ignora-77").status_code == 401
    assert mail.outbox[-1].subject == "Completa tu registro"
    assert "http://localhost:4200/completar-registro?uid=" in mail.outbox[-1].body
    uid, token = enlace_del_email()
    assert completar(uid, token, "una-clave-muy-larga-77").status_code == 204
    assert completar(uid, token, "otra-clave-muy-larga").status_code == 400  # de un solo uso
    c = APIClient()
    r = c.post(A + "login/", {"email": "ana@example.com", "password": "una-clave-muy-larga-77"})
    assert r.status_code == 200 and "access" in r.json() and r.cookies["refresh"]["httponly"]
    c2 = APIClient()
    c2.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
    assert c2.get(A + "me/").json()["email"] == "ana@example.com"
    assert c.post(A + "refresh/").status_code == 200
    assert c.post(A + "logout/").status_code == 204
    assert c.post(A + "refresh/").status_code == 401


def test_registro_misma_respuesta_para_email_nuevo_pendiente_o_con_cuenta(registrar):
    from conftest import UsuarioFactory

    UsuarioFactory(email="ana@example.com")
    nuevo = registrar("luis@example.com")
    pendiente = registrar("luis@example.com")
    con_cuenta = registrar("ana@example.com")
    assert nuevo.status_code == pendiente.status_code == con_cuenta.status_code == 202
    assert nuevo.json() == pendiente.json() == con_cuenta.json()
    assert [(m.to, m.subject) for m in mail.outbox] == [
        (["luis@example.com"], "Completa tu registro"),
        (["luis@example.com"], "Completa tu registro"),  # el mismo enlace, otra vez
        (["ana@example.com"], "Ya tienes una cuenta"),  # se lo decimos a Ana, no a quien rellena el formulario
    ]
    assert "http://localhost:4200/nueva-password?uid=" in mail.outbox[-1].body
    assert entrar("ana@example.com", "clave-segura-123").status_code == 200  # su cuenta no ha cambiado


def test_registrar_un_email_ajeno_no_da_acceso(registrar):
    # Alguien registra el email de Eva antes que ella, con una contraseña que conoce.
    registrar("eva@example.com", password="clave-del-otro-123")
    assert entrar("eva@example.com", "clave-del-otro-123").status_code == 401
    # Solo quien lee el buzón de Eva puede elegir la contraseña; y será la de Eva.
    uid, token = enlace_del_email()
    assert completar(uid, token, "clave-de-eva-456").status_code == 204
    assert entrar("eva@example.com", "clave-de-eva-456").status_code == 200
    assert entrar("eva@example.com", "clave-del-otro-123").status_code == 401


def test_completar_valida_la_password_sin_gastar_el_enlace(registrar):
    registrar("luisgarcia@example.com", nombre="Luis")
    uid, token = enlace_del_email()
    r = completar(uid, token, "luisgarcia")
    assert r.status_code == 400 and set(r.json()["errors"]) == {"password"}  # demasiado parecida al email
    assert completar(uid, token, "una-clave-muy-larga-77").status_code == 204  # el enlace sigue valiendo


def test_el_enlace_de_otro_usuario_no_vale(registrar):
    registrar("luis@example.com")
    uid_luis, _ = enlace_del_email()
    registrar("eva@example.com")
    _, token_eva = enlace_del_email()
    assert completar(uid_luis, token_eva, "una-clave-muy-larga-77").status_code == 400


def test_recuperar_con_el_registro_pendiente_envia_el_de_completar(registrar, django_capture_on_commit_callbacks):
    registrar("luis@example.com")
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post(A + "recuperar-password/", {"email": "luis@example.com"})
    assert len(mail.outbox) == 2 and mail.outbox[-1].subject == "Completa tu registro"
    uid, token = enlace_del_email()
    datos = {"uid": uid, "token": token, "password": "una-clave-muy-larga-77"}
    assert APIClient().post(A + "recuperar-password/confirmar/", datos).status_code == 400  # no tiene qué recuperar
    assert completar(uid, token, "una-clave-muy-larga-77").status_code == 204


def test_completar_no_vale_para_una_cuenta_activa(django_capture_on_commit_callbacks):
    from conftest import UsuarioFactory

    UsuarioFactory(email="ana@example.com")
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post(A + "recuperar-password/", {"email": "ana@example.com"})
    uid, token = enlace_del_email()  # un enlace válido… de recuperar la contraseña
    assert completar(uid, token, "una-clave-muy-larga-77").status_code == 400


def test_cuenta_desactivada_no_recibe_enlaces(registrar, django_capture_on_commit_callbacks):
    from conftest import UsuarioFactory

    UsuarioFactory(email="ana@example.com", is_active=False)  # la desactivó soporte: nada la reactiva desde fuera
    assert registrar("ana@example.com").status_code == 202
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post(A + "recuperar-password/", {"email": "ana@example.com"})
    assert mail.outbox == []


def test_cambiar_password_cierra_las_demas_sesiones_y_esta_sigue():
    from conftest import UsuarioFactory

    u = UsuarioFactory()
    otra = APIClient()  # el móvil, con su propia sesión
    assert otra.post(A + "login/", {"email": u.email, "password": "clave-segura-123"}).status_code == 200
    esta = APIClient()
    viejo = esta.post(A + "login/", {"email": u.email, "password": "clave-segura-123"}).json()["access"]
    esta.credentials(HTTP_AUTHORIZATION="Bearer " + viejo)
    r = esta.post(A + "cambiar-password/", {"actual": "clave-segura-123", "nueva": "otra-clave-larga-99"})
    assert r.status_code == 200
    assert esta.get(A + "me/").status_code == 401  # el access de antes ya no vale (CHECK_REVOKE_TOKEN)…
    esta.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
    assert esta.get(A + "me/").status_code == 200  # …pero esta pestaña sigue dentro, con el nuevo
    assert esta.post(A + "refresh/").status_code == 200  # y con su cookie nueva
    assert otra.post(A + "refresh/").status_code == 401  # el móvil vuelve a entrar


def test_el_email_no_distingue_mayusculas():
    from conftest import UsuarioFactory

    UsuarioFactory(email="ana@example.com")
    r = APIClient().post(A + "login/", {"email": "ANA@Example.com", "password": "clave-segura-123"})
    assert r.status_code == 200 and "access" in r.json()  # get_by_natural_key del manager
    with pytest.raises(IntegrityError), transaction.atomic():  # y la BD no admite otra "Ana@…"
        Usuario.objects.create_user("Ana@Example.com", "otra-clave-larga-99")


def test_enlaces_y_contrasenas_con_el_formato_de_error(api):
    from conftest import UsuarioFactory
    from usuarios.infrastructure.auth.enlaces_django import crear_enlace

    falso = {"uid": "MQ", "token": "falso"}
    for ruta in ("completar-registro/", "recuperar-password/confirmar/"):
        r = api.post(A + ruta, falso | {"password": "una-clave-muy-larga-77"})
        assert r.status_code == 400 and r.json()["type"] == "enlace_no_valido"
        assert r.json()["title"] == "Enlace no válido o caducado."
    enlace = crear_enlace(UsuarioFactory(), "nueva-password")
    uid, token = re.search(r"uid=(\S+)&token=(\S+)", enlace).groups()
    r = api.post(A + "recuperar-password/confirmar/", {"uid": uid, "token": token, "password": "123"})
    assert r.status_code == 400 and set(r.json()["errors"]) == {"password"}  # todos los motivos, en su campo


def test_recuperar_la_contrasena_cierra_las_sesiones(django_capture_on_commit_callbacks):
    from conftest import UsuarioFactory

    u = UsuarioFactory()
    c = APIClient()
    assert c.post(A + "login/", {"email": u.email, "password": "clave-segura-123"}).status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post(A + "recuperar-password/", {"email": u.email})
    uid, token = enlace_del_email()
    datos = {"uid": uid, "token": token, "password": "otra-clave-larga-99"}
    assert APIClient().post(A + "recuperar-password/confirmar/", datos).status_code == 204
    # quien recupera la contraseña suele creer que alguien más la tiene: la sesión de antes, fuera
    assert c.post(A + "refresh/").status_code == 401


def test_la_cola_no_guarda_el_enlace(django_capture_on_commit_callbacks):
    """Los argumentos de una task se quedan en la tabla de la cola: solo el id; el token lo genera la task."""
    from django.tasks.signals import task_enqueued

    from conftest import UsuarioFactory

    u, encoladas = UsuarioFactory(), []
    task_enqueued.connect(apuntar := lambda sender, task_result, **_: encoladas.append(task_result.args))
    try:
        with django_capture_on_commit_callbacks(execute=True):
            APIClient().post(A + "recuperar-password/", {"email": u.email})
    finally:
        task_enqueued.disconnect(apuntar)
    assert encoladas == [[u.pk]]  # lo que guardaría django_tasks_db: el id, sin enlace
    assert enlace_del_email()  # y el email lleva su enlace


def test_el_access_va_firmado_con_rs256_para_las_dos_apis():
    import jwt
    from django.conf import settings

    from conftest import UsuarioFactory
    from core.infrastructure.security.claves_jwt import jwk_de

    u = UsuarioFactory()
    access = APIClient().post(A + "login/", {"email": u.email, "password": "clave-segura-123"}).json()["access"]
    publica = settings.SIMPLE_JWT["VERIFYING_KEY"]
    assert jwt.get_unverified_header(access) == {"alg": "RS256", "kid": jwk_de(publica)["kid"], "typ": "JWT"}
    datos = jwt.decode(access, publica, algorithms=["RS256"], audience="gastos-estadisticas", issuer="gastos")
    assert datos["aud"] == ["gastos-api", "gastos-estadisticas"] and datos["token_type"] == "access"


def test_jwks_publica_la_clave_con_su_kid():
    import jwt
    from rest_framework_simplejwt.tokens import RefreshToken

    from conftest import UsuarioFactory

    respuesta = APIClient().get(A + "jwks/")  # sin autenticar: es para otros servicios
    assert respuesta.status_code == 200
    (clave,) = respuesta.json()["keys"]
    assert clave["alg"] == "RS256" and "d" not in clave  # solo la pública: sin el exponente privado
    access = str(RefreshToken.for_user(UsuarioFactory()).access_token)
    assert jwt.get_unverified_header(access)["kid"] == clave["kid"]
    datos = jwt.decode(access, jwt.PyJWK(clave).key, algorithms=["RS256"], audience="gastos-estadisticas")
    assert datos["token_type"] == "access"


@pytest.mark.parametrize(
    ("ruta", "cuerpo", "codigo"),
    [
        ("recuperar-password/", {"email": 5}, 200),  # CharField lo lee como "5": la respuesta de un email que no existe
        ("recuperar-password/", {"email": ["ana@example.com"]}, 400),
        ("completar-registro/", {"uid": 5, "token": 5, "password": 123456789012}, 400),  # "5": enlace_no_valido
        ("recuperar-password/confirmar/", {"uid": "MQ", "token": ["x"], "password": "una-clave-muy-larga-77"}, 400),
        ("recuperar-password/confirmar/", {"uid": {"a": 1}, "token": "x", "password": "una-clave-muy-larga-77"}, 400),
    ],
)
def test_lo_que_no_es_texto_en_las_vistas_publicas_no_es_un_500(ruta, cuerpo, codigo):
    """Sin autenticación y en JSON, un número o una lista llegaban tal cual al use case: urlsafe_base64_decode(5),
    check_token(u, 5), validate_password(123) o email__iexact=[…] eran un 500. Ahora los lee un serializer."""
    r = APIClient(raise_request_exception=False).post(A + ruta, cuerpo, format="json")
    assert r.status_code == codigo


@pytest.mark.parametrize("ruta", ["/api/v1/auth/recuperar-password/confirmar/", "/api/v1/auth/completar-registro/"])
def test_los_enlaces_del_correo_tienen_limite_por_ip(api, ruta):
    # El token no se adivina, pero sin límite cada intento cuesta un hash de contraseña (y llena el log)
    from django.core.cache import cache

    cache.clear()
    codigos = [
        api.post(ruta, {"uid": "x", "token": "y", "password": "otra-clave-larga"}).status_code for _ in range(11)
    ]
    assert codigos[:10] == [400] * 10 and codigos[10] == 429


@pytest.fixture
def con_sesion():
    """Un navegador con la cookie del refresh."""
    from conftest import UsuarioFactory

    UsuarioFactory(email="eva@example.com")
    c = APIClient()
    assert c.post(A + "login/", {"email": "eva@example.com", "password": "clave-segura-123"}).status_code == 200
    return c


@pytest.mark.parametrize("cabeceras", [{"HTTP_ORIGIN": "http://testserver"}, {"HTTP_REFERER": "http://testserver/x"}])
def test_refresh_y_logout_desde_la_web_de_gastos(con_sesion, cabeceras):
    assert con_sesion.post(A + "refresh/", **cabeceras).status_code == 200
    assert con_sesion.post(A + "logout/", **cabeceras).status_code == 204


@pytest.mark.parametrize(
    "cabeceras",
    [
        {"HTTP_ORIGIN": "https://www.tudominio.com"},  # otro subdominio: el mismo *site*, la cookie viaja
        {"HTTP_ORIGIN": "null"},  # un iframe con sandbox, un documento sin origen
        {"HTTP_REFERER": "https://www.tudominio.com/tienda"},  # sin Origin, el Referer
        {"HTTP_ORIGIN": "https://www.tudominio.com", "HTTP_REFERER": "http://testserver/x"},  # manda Origin
    ],
)
def test_refresh_y_logout_desde_otra_pagina_son_403_y_la_sesion_sigue(con_sesion, cabeceras):
    assert con_sesion.post(A + "refresh/", **cabeceras).status_code == 403
    assert con_sesion.post(A + "logout/", **cabeceras).status_code == 403
    assert con_sesion.post(A + "refresh/").status_code == 200  # contraprueba: ni rotó ni cerró la sesión


@override_settings(
    WS_ORIGENES=["https://gastos.tudominio.com"], VERCEL_PREVIEW_PROYECTO="gastos", VERCEL_PREVIEW_EQUIPO="equipo"
)
@pytest.mark.parametrize(
    ("origen", "esperado"),
    [
        ("https://gastos.tudominio.com", 200),  # la web, a través del rewrite de Vercel
        ("https://gastos-a1b2c3d4e-equipo.vercel.app", 200),  # una preview de este proyecto
        ("https://www.tudominio.com", 403),  # la tienda: mismo *site*, otro origen
        ("https://otro-a1b2c3d4e-equipo.vercel.app", 403),
    ],
)
def test_con_vercel_la_misma_lista_que_el_websocket(con_sesion, origen, esperado):
    assert con_sesion.post(A + "refresh/", HTTP_ORIGIN=origen).status_code == esperado
