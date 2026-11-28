"""Las piezas de Django del informe por la cola (módulo 122), sin broker: el repositorio, lo que se lista, la
coordinadora con FALLIDO, la URL de subida, la compensación con su aviso, el contrato de los mensajes y la tarea."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from google.protobuf import json_format

from conftest import HogarFactory, MembresiaFactory
from core.domain.vo.mes import Mes
from informes.domain.bo.informe import Informe
from informes.domain.enums.estado_del_informe import EstadoDelInforme as E
from informes.domain.events.informe_fallido_event import InformeFallidoEvent
from informes.domain.read_models.datos_del_informe import DatosDelInforme, ResumenDelInforme
from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion, Entrega, ProblemaDeEntrega
from informes.infrastructure.cache.reservas import reservar
from informes.infrastructure.cola import mensajes
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual
from informes.infrastructure.database.repositories.informe_command_repository_orm import InformeCommandRepositoryORM
from informes.infrastructure.database.repositories.informe_query_service_orm import InformeQueryServiceORM
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from informes.infrastructure.messaging.publicador_eventos_django import PublicadorEventosDjango
from informes.infrastructure.storage.entregas_en_el_almacen import EntregasEnElAlmacen, ruta_de_entrega
from notificaciones.models import Notificacion

OCT = Mes(2026, 10)
AHORA = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)


@pytest.mark.django_db
def test_el_repositorio_guarda_el_encargo_sin_tocar_el_pdf():
    repo, hogar = InformeCommandRepositoryORM(), HogarFactory()
    listo = Informe(hogar.pk, OCT, tamano=3)
    repo.guardar(listo, repo.subir(hogar.pk, OCT, b"pdf"))
    informe = repo.del_mes(hogar.pk, OCT)
    trabajo = str(uuid.uuid4())
    assert informe.encargar(trabajo, usuario_id=None, enviar=True, ahora=AHORA)
    repo.guardar_encargo(informe)

    leido = repo.del_trabajo(trabajo)
    assert (leido.estado, leido.trabajo_id, leido.encargado_en, leido.intentos) == (E.PENDIENTE, trabajo, AHORA, 1)
    assert leido.archivo == listo.archivo  # el PDF anterior sigue
    assert (
        repo.confirmar_encargos([trabajo, str(uuid.uuid4())]) == 1 and repo.del_trabajo(trabajo).estado == E.ENCARGADO
    )
    assert repo.confirmar_encargos([trabajo]) == 0
    assert [i.trabajo_id for i in repo.en_curso_desde_antes_de(AHORA + timedelta(seconds=1))] == [trabajo]
    assert repo.en_curso_desde_antes_de(AHORA) == []
    assert repo.del_trabajo(str(uuid.uuid4())) is None


@pytest.mark.django_db
def test_lo_que_aun_no_tiene_pdf_no_se_lista_y_la_coordinadora_vuelve_a_por_lo_fallido():
    con_pdf, encargado, fallido = HogarFactory(), HogarFactory(), HogarFactory()
    InformeMensual.objects.create(hogar=con_pdf, mes=OCT.inicio, archivo="informes/x.pdf")
    InformeMensual.objects.create(hogar=encargado, mes=OCT.inicio, estado="encargado", trabajo_id=uuid.uuid4())
    InformeMensual.objects.create(hogar=fallido, mes=OCT.inicio, estado="fallido", trabajo_id=uuid.uuid4())
    q = InformeQueryServiceORM()
    assert len(q.listar(con_pdf.pk)) == 1 and q.listar(encargado.pk) == [] and q.detalle(encargado.pk, OCT) is None

    from conftest import CuentaFactory, MovimientoFactory
    from finanzas.models import Movimiento

    for h in (con_pdf, encargado, fallido):
        MovimientoFactory(cuenta=CuentaFactory(hogar=h), fecha=OCT.inicio, concepto="x")
    assert Movimiento.objects.count() == 3
    assert q.hogares_sin_informe(OCT, con_pdf.zona_horaria) == [fallido.pk]


def test_la_url_de_subida_es_una_firma_de_s3_para_esa_clave_y_ese_tipo():
    from storages.backends.s3 import S3Storage

    almacen = S3Storage(
        bucket_name="gastos-archivos", access_key="AKIAEJEMPLO", secret_key="x", region_name="eu-west-1",
        signature_version="s3v4", endpoint_url="https://s3.eu-west-1.amazonaws.com",
    )  # fmt: skip
    trabajo = str(uuid.uuid4())
    entrega = EntregasEnElAlmacen(almacen).preparar(7, OCT, trabajo, timedelta(minutes=15))
    assert entrega.clave == f"informes/7/2026-10-{uuid.UUID(trabajo).hex}.pdf"
    assert entrega.url.startswith(f"https://s3.eu-west-1.amazonaws.com/gastos-archivos/{entrega.clave}?")
    assert "X-Amz-Expires=900" in entrega.url and "content-type" in entrega.url.lower()


def test_sin_s3_no_hay_urls_de_subida():
    from django.core.exceptions import ImproperlyConfigured

    with pytest.raises(ImproperlyConfigured, match="necesita un almacenamiento S3"):
        EntregasEnElAlmacen().preparar(7, OCT, str(uuid.uuid4()), timedelta(minutes=1))


def test_comprobar_mira_lo_que_hay_de_verdad():
    import hashlib

    pdf = b"%PDF-1.7 x"
    clave = default_storage.save(f"informes/9/{uuid.uuid4().hex}.pdf", ContentFile(pdf))
    e = EntregasEnElAlmacen()
    assert e.comprobar(clave, len(pdf), hashlib.sha256(pdf).hexdigest()) is None
    # Hay un PDF, pero no el de la respuesta: otra subida del mismo trabajo (sustituida)
    assert e.comprobar(clave, 3, hashlib.sha256(pdf).hexdigest()) == ProblemaDeEntrega(f"{len(pdf)} bytes, no 3", True)
    assert e.comprobar(clave, len(pdf), "0" * 64) == ProblemaDeEntrega("el SHA-256 no es el de la respuesta", True)
    assert e.comprobar("informes/9/no.pdf", 1, "") == ProblemaDeEntrega("no hay nada en la clave")
    html = default_storage.save(f"informes/9/{uuid.uuid4().hex}.pdf", ContentFile(b"<html>"))
    assert e.comprobar(html, 6, hashlib.sha256(b"<html>").hexdigest()) == ProblemaDeEntrega("no es un PDF")


@pytest.mark.django_db
def test_fallido_borra_lo_subido_libera_la_reserva_y_avisa_a_quien_lo_pidio(django_capture_on_commit_callbacks):
    membresia = MembresiaFactory()
    hogar, persona = membresia.hogar, membresia.usuario
    trabajo = str(uuid.uuid4())
    clave = default_storage.save(ruta_de_entrega(hogar.pk, OCT, trabajo), ContentFile(b"%PDF"))
    reservar(hogar.pk, OCT)
    with django_capture_on_commit_callbacks(execute=True):
        PublicadorEventosDjango().publicar(InformeFallidoEvent(1, hogar.pk, OCT, persona.pk, "color", clave))
    assert not default_storage.exists(clave)
    assert reservar(hogar.pk, OCT)  # libre otra vez
    [aviso] = Notificacion.objects.filter(usuario=persona)
    assert aviso.tipo == "informe_fallido" and "10/2026" in aviso.titulo and "color" not in aviso.mensaje
    cache.clear()


def test_el_encargo_viaja_como_el_json_canonico_del_contrato():
    datos = DatosDelInforme("Casa", ResumenDelInforme(OCT.inicio, 0, 0, 0, None, (), ()), ())
    trabajo = str(uuid.uuid4())
    e = EncargoDeMaquetacion(
        trabajo, 2, datos, AHORA, Entrega("https://s3/x", "informes/1/x.pdf"), AHORA + timedelta(minutes=10)
    )
    cuerpo, props = mensajes.encargo(e)
    leido = json_format.ParseDict(cuerpo, pb.MaquetarInformeEncargo())
    assert (
        leido.trabajo_id == trabajo
        and leido.peticion.datos.hogar == "Casa"
        and leido.entrega.clave == "informes/1/x.pdf"
    )
    assert leido.generado_en.ToDatetime(tzinfo=UTC) == AHORA and "trabajoId" in cuerpo  # camelCase: el canónico
    assert (props["message_id"], props["correlation_id"], props["reply_to"]) == (
        f"{trabajo}.2",
        trabajo,
        "gastos.informes.respuestas",
    )
    assert props["expiration"] == "600000" and props["headers"]["x-version-esquema"] == "2"


def test_una_respuesta_con_campos_nuevos_se_lee_y_una_rota_no():
    t = str(uuid.uuid4())
    cuerpo = f'{{"trabajoId": "{t}", "clave": "k", "tamano": "3", "sha256": "ab", "unCampoNuevo": 1}}'.encode()
    r = mensajes.respuesta(mensajes.MAQUETADO, cuerpo, t)
    assert (r.maquetado, r.clave, r.tamano) == (True, "k", 3)
    for tipo, malo, correlacion in (
        ("x", cuerpo, t),
        (mensajes.MAQUETADO, b"{", t),
        (mensajes.MAQUETADO, cuerpo, "otro"),
    ):
        with pytest.raises(mensajes.MensajeNoValidoException):
            mensajes.respuesta(tipo, malo, correlacion)


@pytest.mark.django_db
def test_con_cola_la_tarea_encarga_en_vez_de_maquetar(settings, mocker, hogar_con_datos, time_machine):
    from informes.infrastructure.tasks.generar_informe_task import generar_informe

    settings.INFORMES_MAQUETADOR = "cola"
    hogar, _ = hogar_con_datos
    preparar = mocker.patch.object(EntregasEnElAlmacen, "preparar", return_value=Entrega("https://s3/x", "k"))
    time_machine.move_to(datetime(2026, 11, 1, 7, 0, tzinfo=ZoneInfo("Europe/Madrid")))
    informe_id = generar_informe(hogar.pk, "2026-10-01")
    fila = InformeMensual.objects.get(pk=informe_id)
    assert fila.estado == "pendiente" and not fila.archivo and preparar.call_count == 1
    from eventos.models import EventoPendiente

    assert EventoPendiente.objects.filter(destino="rabbitmq", tipo=mensajes.ENCARGO).count() == 1
