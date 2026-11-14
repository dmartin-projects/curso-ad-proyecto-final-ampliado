"""Generar un informe: el PDF se guarda, se avisa y se envía; el reemplazado se borra (módulos 78 y 88)."""

from datetime import date

import pytest
from django.core import mail

from core.domain.vo.mes import Mes
from informes.application.generar_informe_use_case.dtos.generar_informe_input_dto import GenerarInformeInputDTO
from informes.infrastructure import container
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual
from notificaciones.models import Notificacion

pytestmark = pytest.mark.django_db
OCT = date(2026, 10, 1)


def test_generar_guarda_notifica_y_envia_por_email(hogar_con_datos, django_capture_on_commit_callbacks, monkeypatch):
    hogar, roles = hogar_con_datos
    eventos = []
    monkeypatch.setattr("notificaciones.infrastructure.signals.receivers.emitir_a_hogar", lambda *a: eventos.append(a))

    with django_capture_on_commit_callbacks(execute=True):
        informe = InformeMensual.objects.get(
            pk=container.generar_informe().ejecutar(GenerarInformeInputDTO(hogar.pk, Mes.de(OCT))).id
        )

    assert eventos == [(hogar.pk, "informes_cambiados", {"id": informe.pk})]  # la lista se refresca sola

    assert informe.tamano > 1000 and informe.archivo.name.startswith(f"informes/{hogar.pk}/2026-10-")
    assert Notificacion.objects.filter(tipo="informe_listo").count() == 3  # admin, miembro y lector
    assert len(mail.outbox) == 3
    correo = mail.outbox[0]
    assert correo.subject == "Tu informe de 10/2026 · Piso Ruzafa"
    assert correo.attachments[0][0] == "gastos-2026-10.pdf" and correo.attachments[0][2] == "application/pdf"
    assert "Ver en la app" in correo.alternatives[0][0] and "1\xa0254,50 €" in correo.body


def test_regenerar_reemplaza_el_archivo(hogar_con_datos, django_capture_on_commit_callbacks):
    hogar, _ = hogar_con_datos
    with django_capture_on_commit_callbacks(execute=True):
        primero = InformeMensual.objects.get(
            pk=container.generar_informe().ejecutar(GenerarInformeInputDTO(hogar.pk, Mes.de(OCT), enviar=False)).id
        )
    viejo = primero.archivo.name
    with django_capture_on_commit_callbacks(execute=True):
        segundo = InformeMensual.objects.get(
            pk=container.generar_informe().ejecutar(GenerarInformeInputDTO(hogar.pk, Mes.de(OCT), enviar=False)).id
        )

    assert segundo.pk == primero.pk and segundo.archivo.name != viejo
    assert not segundo.archivo.storage.exists(viejo)
    assert len(mail.outbox) == 0


@pytest.mark.django_db(transaction=True)
def test_dos_generaciones_a_la_vez_la_primera_vez_no_chocan(hogar_con_datos, mocker):
    """El SELECT … FOR UPDATE del informe no bloquea nada cuando aún no existe: el repositorio bloquea el hogar."""
    import threading

    from django.db import connection

    from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint

    hogar, _ = hogar_con_datos
    mocker.patch.object(MaquetadorWeasyPrint, "pdf", return_value=b"%PDF-1.7 informe")
    errores, barrera = [], threading.Barrier(2)

    def generar():
        try:
            barrera.wait()
            container.generar_informe().ejecutar(GenerarInformeInputDTO(hogar.pk, Mes.de(OCT), enviar=False))
        except Exception as e:  # noqa: BLE001  (se comprueba abajo)
            errores.append(e)
        finally:
            connection.close()

    hilos = [threading.Thread(target=generar) for _ in range(2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert errores == [] and InformeMensual.objects.filter(hogar=hogar, mes=OCT).count() == 1
