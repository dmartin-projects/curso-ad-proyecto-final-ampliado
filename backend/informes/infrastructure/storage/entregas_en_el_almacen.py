# informes/infrastructure/storage/entregas_en_el_almacen.py — IEntregas con el almacenamiento de Django (módulo 122)
#
# El claim check con una valet key: Django firma una URL de subida (PUT) a SU bucket, para una clave y por un rato, y
# el maquetador sube ahí. El maquetador no tiene credenciales de S3 (ni de nada de Django), y Django no tiene que leer
# el almacenamiento de otro servicio: el PDF es un dato de Django desde el primer byte.
#
# La URL viaja en el encargo (y se queda en el outbox, en el broker y, si acaba ahí, en la DLQ): es un permiso de
# escritura sobre UNA clave que caduca con el encargo. Quien la tenga solo puede escribir ese PDF, que Django
# comprueba (tamaño, SHA-256 y cabecera de PDF) antes de darlo por bueno.
import hashlib
import uuid
from datetime import timedelta

from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import default_storage

from core.domain.vo.mes import Mes
from informes.application.ports.i_entregas import IEntregas
from informes.domain.vo.encargo_de_maquetacion import Entrega, ProblemaDeEntrega

TIPO = "application/pdf"


def ruta_de_entrega(hogar_id: int, mes: Mes, trabajo_id: str) -> str:
    """Fija por trabajo (no aleatoria, como ruta_informe): repetir el trabajo (un reenvío, una entrega repetida)
    sobrescribe el mismo objeto, no deja otro. Junto a los demás PDF del hogar."""
    return f"informes/{hogar_id}/{mes.inicio:%Y-%m}-{uuid.UUID(trabajo_id).hex}.pdf"


class EntregasEnElAlmacen(IEntregas):
    def __init__(self, almacen=None):
        self.almacen = almacen or default_storage

    def clave(self, hogar_id: int, mes: Mes, trabajo_id: str) -> str:
        return ruta_de_entrega(hogar_id, mes, trabajo_id)

    def preparar(self, hogar_id: int, mes: Mes, trabajo_id: str, validez: timedelta) -> Entrega:
        clave = self.clave(hogar_id, mes, trabajo_id)
        conexion = getattr(self.almacen, "connection", None)  # S3Storage (django-storages): el recurso de boto3
        if conexion is None:
            raise ImproperlyConfigured(
                f"INFORMES_MAQUETADOR=cola necesita un almacenamiento S3 (URLs de subida firmadas); hay {self.almacen!r}"
            )
        url = conexion.meta.client.generate_presigned_url(
            "put_object",
            # El Content-Type va en la firma: el maquetador tiene que subir exactamente un application/pdf
            Params={
                "Bucket": self.almacen.bucket_name,
                "Key": self.almacen._normalize_name(clave),
                "ContentType": TIPO,
            },
            ExpiresIn=int(validez.total_seconds()),
            HttpMethod="PUT",
        )
        return Entrega(url=url, clave=clave)

    def comprobar(self, clave: str, tamano: int, sha256: str) -> ProblemaDeEntrega | None:
        if not self.almacen.exists(clave):
            return ProblemaDeEntrega("no hay nada en la clave")
        with self.almacen.open(clave, "rb") as f:
            contenido = f.read()
        if not contenido.startswith(b"%PDF-"):
            return ProblemaDeEntrega("no es un PDF")
        # Un PDF, pero no el de esta respuesta: otra subida del mismo trabajo lo ha sustituido
        if len(contenido) != tamano:
            return ProblemaDeEntrega(f"{len(contenido)} bytes, no {tamano}", sustituida=True)
        if hashlib.sha256(contenido).hexdigest() != sha256.lower():
            return ProblemaDeEntrega("el SHA-256 no es el de la respuesta", sustituida=True)
        return None
