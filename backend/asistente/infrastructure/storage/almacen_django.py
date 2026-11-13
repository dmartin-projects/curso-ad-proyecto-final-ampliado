# asistente/infrastructure/storage/almacen_django.py — IAlmacenDeArchivos con el almacenamiento de Django (módulo 97)
#
# El de toda la app (módulos 20 y 67): S3/R2 en producción, con URLs firmadas que caducan; el disco en desarrollo y E2E.
import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos


class AlmacenDjango(IAlmacenDeArchivos):
    def guardar(self, carpeta, contenido):
        # Un nombre nuevo, nunca el del cliente (módulo 20): ni rutas con "../" ni nombres que pisen otros
        return default_storage.save(f"{carpeta}/{uuid.uuid4().hex}", ContentFile(contenido))

    def url(self, ruta):
        return default_storage.url(ruta)

    def leer(self, ruta):  # módulo 100b: el documento, para indexarlo en la tarea
        with default_storage.open(ruta, "rb") as f:
            return f.read()

    def borrar(self, ruta):
        default_storage.delete(ruta)  # en S3 y en disco, sin error si ya no está

    def listar(self, carpeta):
        # listdir de Django: (carpetas, archivos) de UN nivel, en disco, en S3 (django-storages) y en memoria (tests)
        try:
            carpetas, archivos = default_storage.listdir(carpeta)
        except FileNotFoundError:  # en disco, si nunca se ha guardado nada ahí
            return []
        encontrados = [(f"{carpeta}/{a}", default_storage.get_modified_time(f"{carpeta}/{a}")) for a in archivos]
        for sub in carpetas:
            encontrados += self.listar(f"{carpeta}/{sub}")
        return encontrados
