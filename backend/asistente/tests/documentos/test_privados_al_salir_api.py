"""Revisión del 100b, de punta a punta: salir del hogar (la API de hogares) o borrar la cuenta se lleva los privados."""

from datetime import UTC, datetime

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from asistente.infrastructure.database.models.documento_del_hogar_model import DocumentoDelHogar
from conftest import HogarFactory, MembresiaFactory, UsuarioFactory
from hogares.models import Membresia

pytestmark = pytest.mark.django_db(transaction=True)  # miembros_cambiados se envía en on_commit


def documento(hogar, usuario, visibilidad):
    ruta = default_storage.save(f"documentos/{hogar.pk}/{visibilidad}.pdf", ContentFile(b"%PDF-1.4"))
    return DocumentoDelHogar.objects.create(
        hogar=hogar, subido_por=usuario, nombre=visibilidad, tipo="otro", formato="pdf", visibilidad=visibilidad,
        ruta=ruta, huella=visibilidad, tamano=8, estado="indexado", creado=datetime.now(UTC),
    )  # fmt: skip


def test_al_salir_del_hogar_sus_privados_se_borran(cliente):
    hogar = HogarFactory()
    MembresiaFactory(hogar=hogar)  # alguien que administra y se queda
    luis = MembresiaFactory(hogar=hogar, rol=Membresia.Rol.MIEMBRO).usuario
    privado, compartido = documento(hogar, luis, "privado"), documento(hogar, luis, "hogar")

    assert cliente(luis).post(f"/api/v1/hogares/{hogar.pk}/miembros/salir/").status_code == 204

    assert list(DocumentoDelHogar.objects.values_list("pk", flat=True)) == [compartido.pk]
    assert not default_storage.exists(privado.ruta) and default_storage.exists(compartido.ruta)


def test_al_borrar_la_cuenta_sus_privados_se_borran():
    hogar = HogarFactory()
    ana = UsuarioFactory()
    privado, compartido = documento(hogar, ana, "privado"), documento(hogar, ana, "hogar")

    ana.delete()

    assert list(DocumentoDelHogar.objects.values_list("pk", flat=True)) == [compartido.pk]
    assert not default_storage.exists(privado.ruta)
