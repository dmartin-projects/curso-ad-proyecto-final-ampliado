"""Módulo 107: el interruptor y la degradación (503 y lo que ve la interfaz), y la retención de las conversaciones."""

import uuid
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from asistente.application.purgar_conversaciones_use_case.purgar_conversaciones_use_case import (
    PurgarConversacionesUseCase,
)
from asistente.domain.bo.conversacion import Conversacion
from asistente.domain.vo.mensaje import Mensaje
from asistente.domain.vo.mensaje_de_conversacion import MensajeDeConversacion
from asistente.infrastructure import container
from asistente.infrastructure.database.models.conversacion_model import Conversacion as ConversacionModel
from asistente.infrastructure.database.repositories.conversacion_command_repository_orm import (
    ConversacionCommandRepositoryORM,
)
from asistente.tests.fakes.almacen_de_archivos_fake import AlmacenDeArchivosFake
from asistente.tests.infrastructure.api.v1.test_api_chat import url
from core.infrastructure.clock.reloj_django import RelojDjango
from core.infrastructure.database.unidad_de_trabajo_django import UnidadDeTrabajoDjango

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def circuitos_cerrados():
    cache.clear()


def test_apagado_el_chat_y_el_analisis_contestan_503_y_la_interfaz_lo_sabe(casa, cliente, llm, settings):
    ana, hogar = casa
    assert cliente(ana).get(url(hogar, "estado")).json() == {"activo": True, "motivo": "", "mensaje": ""}
    settings.ASISTENTE_ACTIVO = False
    estado = cliente(ana).get(url(hogar, "estado")).json()
    assert (estado["activo"], estado["motivo"]) == (False, "apagado")
    assert "desactivado" in estado["mensaje"]
    conversacion = cliente(ana).post(url(hogar), {}, format="json").json()["conversacion"]["id"]
    r = cliente(ana).post(url(hogar, "conversaciones", conversacion, "preguntar"), {"texto": "¿Cuánto?"}, format="json")
    assert (r.status_code, r.json()["type"].rsplit("/", 1)[-1]) == (503, "asistente_no_disponible")
    assert cliente(ana).post(url(hogar, "analisis"), {"tarea": str(uuid.uuid4())}).status_code == 503
    assert llm.peticiones == []  # ni una llamada al modelo


def test_sin_ningun_modelo_disponible_tambien(casa, cliente, settings):
    ana, hogar = casa
    settings.ASISTENTE_MODELO, settings.ASISTENTE_MODELOS_RESERVA = "a", ["b"]
    container._circuito("a").abrir(60)
    r = cliente(ana).get(url(hogar, "estado"))
    assert r.json()["activo"] is True, r.json()  # queda la reserva
    container._circuito("b").abrir(60)
    assert cliente(ana).get(url(hogar, "estado")).json()["motivo"] == "sin_modelos"


def test_sin_clave_503_con_un_mensaje_corto_y_el_detalle_solo_en_el_log(casa, cliente, settings, caplog):
    """Sin el estado, la pregunta empezaría (el 200 ya enviado) y reventaría al crear el cliente del modelo."""
    ana, hogar = casa
    settings.GROQ_API_KEY = ""
    settings.ASISTENTE_MODELO, settings.ASISTENTE_MODELOS_RESERVA = "openai/gpt-oss-120b", ["openai/gpt-oss-20b"]
    estado = cliente(ana).get(url(hogar, "estado")).json()
    assert (estado["activo"], estado["motivo"]) == (False, "sin_configurar")
    assert "falta configuración" in estado["mensaje"]
    conversacion = cliente(ana).post(url(hogar), {}, format="json").json()["conversacion"]["id"]
    r = cliente(ana).post(url(hogar, "conversaciones", conversacion, "preguntar"), {"texto": "¿Cuánto?"}, format="json")
    assert (r.status_code, r.json()["type"].rsplit("/", 1)[-1]) == (503, "asistente_no_disponible")
    # Quien usa la app no ve qué falta; quien la opera, sí (en el log)
    assert "GROQ_API_KEY" not in estado["mensaje"] + r.content.decode()
    assert "falta GROQ_API_KEY para openai/gpt-oss-120b" in caplog.text
    assert caplog.text.count("Asistente sin configurar") == 1  # dos consultas del estado, un solo aviso (cada 5 min)


def test_claude_de_principal_sin_clave_de_groq_es_sin_configurar_si_el_auxiliar_o_el_clasificador_son_de_groq(
    casa, cliente, settings, caplog
):
    # Módulo 106: con Claude de principal y sin reserva, el auxiliar y el clasificador siguen en Groq si no se cambian
    ana, hogar = casa
    settings.GROQ_API_KEY, settings.ANTHROPIC_API_KEY = "", "clave"
    settings.ASISTENTE_MODELO, settings.ASISTENTE_MODELOS_RESERVA = "claude-sonnet-5-5", []
    settings.ASISTENTE_MODELO_AUXILIAR = "openai/gpt-oss-20b"
    settings.ASISTENTE_DETECTOR_INYECCION = "meta-llama/llama-prompt-guard-2-86m"
    assert cliente(ana).get(url(hogar, "estado")).json()["motivo"] == "sin_configurar"
    assert "falta GROQ_API_KEY para openai/gpt-oss-20b" in caplog.text
    assert "falta GROQ_API_KEY para meta-llama/llama-prompt-guard-2-86m" in caplog.text

    # Todo en Claude y sin clasificador (una decisión explícita): ya no hace falta la de Groq
    settings.ASISTENTE_MODELO_AUXILIAR, settings.ASISTENTE_DETECTOR_INYECCION = "claude-haiku-5-5", ""
    assert cliente(ana).get(url(hogar, "estado")).json()["activo"] is True


def conversacion_de(usuario, hogar, hace_dias: int, almacen: AlmacenDeArchivosFake) -> int:
    repo = ConversacionCommandRepositoryORM()
    c = Conversacion(usuario.pk, hogar.pk)
    repo.guardar(c)
    foto = almacen.guardar(f"asistente/{hogar.pk}", b"jpg")
    repo.anadir(c.id, [MensajeDeConversacion(Mensaje.usuario("¿Y esto?"), visible=True, adjunto=foto)])
    ConversacionModel.objects.filter(pk=c.id).update(actualizado=timezone.now() - timedelta(days=hace_dias))
    return c.id


def test_la_retencion_borra_las_que_nadie_toca_con_sus_archivos(casa):
    ana, hogar = casa
    almacen = AlmacenDeArchivosFake()
    vieja = conversacion_de(ana, hogar, 400, almacen)
    reciente = conversacion_de(ana, hogar, 30, almacen)
    purgar = PurgarConversacionesUseCase(
        conversaciones=ConversacionCommandRepositoryORM(),
        almacen=almacen,
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
        dias=365,
    )
    assert purgar.ejecutar() == 1
    assert list(ConversacionModel.objects.values_list("pk", flat=True)) == [reciente]
    assert len(almacen.archivos) == 1  # la foto de la reciente
    assert purgar.ejecutar() == 0
    assert vieja not in ConversacionModel.objects.values_list("pk", flat=True)


def test_el_barrido_borra_lo_que_dejan_un_hogar_y_una_cuenta_borrados(casa):
    """La cascada se lleva las filas, no los archivos. El barrido borra lo que ya no señala nada (y nada más)."""
    from asistente.application.barrer_archivos_use_case.barrer_archivos_use_case import BarrerArchivosUseCase
    from asistente.infrastructure.database.models.documento_del_hogar_model import DocumentoDelHogar
    from asistente.infrastructure.database.repositories.archivos_en_uso_orm import ArchivosEnUsoORM
    from conftest import MembresiaFactory, UsuarioFactory

    ana, hogar = casa
    almacen = AlmacenDeArchivosFake()
    conversacion_de(ana, hogar, 0, almacen)  # la foto de Ana: en uso
    contrato = almacen.guardar(f"documentos/{hogar.pk}", b"%PDF")  # un documento del hogar: en uso
    DocumentoDelHogar.objects.create(
        hogar=hogar,
        nombre="contrato.pdf",
        tipo="contrato",
        formato="pdf",
        visibilidad="hogar",
        ruta=contrato,
        huella="0" * 64,
        tamano=4,
        estado="indexado",
        creado=timezone.now(),
    )
    de_ana = set(almacen.archivos)
    luis = UsuarioFactory(email="luis@example.com")
    MembresiaFactory(hogar=hogar, usuario=luis, rol="miembro")
    conversacion_de(luis, hogar, 0, almacen)
    (foto_de_luis,) = set(almacen.archivos) - de_ana
    luis.delete()  # se da de baja: su conversación, en cascada; su foto se queda
    de_otro_hogar = almacen.guardar("asistente/999999/exportaciones", b"csv")  # un hogar ya borrado
    recien_subido = almacen.guardar(f"asistente/{hogar.pk}", b"jpg")  # aún sin su mensaje: no se toca
    almacen.modificados[recien_subido] = timezone.now()
    ajeno = almacen.guardar("asistente/plantillas", b"?")  # no es de un hogar: tampoco

    barrer = BarrerArchivosUseCase(almacen=almacen, en_uso=ArchivosEnUsoORM(), reloj=RelojDjango())

    assert barrer.ejecutar() == 2
    assert foto_de_luis not in almacen.archivos and de_otro_hogar not in almacen.archivos
    assert set(almacen.archivos) == de_ana | {recien_subido, ajeno}
    assert barrer.ejecutar() == 0


def test_el_almacen_lista_las_subcarpetas_con_su_fecha():
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage

    from asistente.infrastructure.storage.almacen_django import AlmacenDjango

    carpeta = f"asistente/{uuid.uuid4().int % 10**9}"
    foto = AlmacenDjango().guardar(carpeta, b"jpg")
    csv = AlmacenDjango().guardar(f"{carpeta}/exportaciones", b"csv")
    default_storage.save("tickets/1/otro.jpg", ContentFile(b"x"))  # otra carpeta: fuera
    listado = dict(AlmacenDjango().listar(carpeta))
    assert set(listado) == {foto, csv} and all(f <= timezone.now() for f in listado.values())
    assert AlmacenDjango().listar("asistente/no-existe") == []


def test_la_retencion_se_programa_cada_noche_en_la_cola_del_asistente(settings):
    tarea = settings.CELERY_BEAT_SCHEDULE["purgar-conversaciones"]["task"]
    assert tarea == "asistente.tasks.purgar_conversaciones"
    barrido = settings.CELERY_BEAT_SCHEDULE["barrer-archivos-del-asistente"]
    assert barrido["task"] == "asistente.tasks.barrer_archivos"
    assert settings.CELERY_TASK_ROUTES["asistente.tasks.*"] == {"queue": "asistente"}


@pytest.mark.django_db(transaction=True)  # el servidor MCP consulta en su propio hilo: tiene que ver los datos
def test_apagado_el_servidor_mcp_tambien_contesta_503(casa, settings):
    """El interruptor es para un incidente: lo que el asistente ofrece a otros clientes (sus tools por MCP), también
    fuera. El Protected Resource Metadata sigue (no da datos). Sin modelos, en cambio, las tools sí sirven."""
    from asistente.tests.mcp.conftest import mcp, token
    from oauth.tests.infrastructure.flujo import registrar

    registrar()  # gastos-cli
    ana, hogar = casa
    t = token(ana)
    llamada = {"name": "resumen_mes", "arguments": {"hogar": hogar.pk, "mes": "2026-09"}}
    settings.ASISTENTE_ACTIVO = False
    r = mcp("tools/call", llamada, token=t)
    assert r.status_code == 503 and "desactivado" in r.json()["detail"] and r.headers["Retry-After"] == "300"
    assert mcp("", ruta="/.well-known/oauth-protected-resource/api/mcp", get=True).status_code == 200
    settings.ASISTENTE_ACTIVO = True
    assert mcp("tools/call", llamada, token=t).status_code == 200
