# informes/tests/fakes/encargos_fake.py — IEncargosDeMaquetacion y IEntregas en memoria (módulo 122)
import hashlib
import uuid

from informes.application.ports.i_encargos_de_maquetacion import IEncargosDeMaquetacion
from informes.application.ports.i_entregas import IEntregas
from informes.domain.vo.encargo_de_maquetacion import Entrega, ProblemaDeEntrega


class EncargosFake(IEncargosDeMaquetacion):
    """Lo que se habría escrito en el outbox (participa en la unidad de trabajo: si se deshace, no salió)."""

    def __init__(self):
        self.enviados = []

    def encargar(self, encargo):
        self.enviados.append(encargo)


class EntregasFake(IEntregas):
    """El almacenamiento: lo que «sube» el maquetador, en `objetos` (no transaccional)."""

    def __init__(self):
        self.objetos: dict[str, bytes] = {}

    def clave(self, hogar_id, mes, trabajo_id):
        return f"informes/{hogar_id}/{mes}-{uuid.UUID(trabajo_id).hex}.pdf"

    def preparar(self, hogar_id, mes, trabajo_id, validez):
        clave = self.clave(hogar_id, mes, trabajo_id)
        return Entrega(url=f"https://s3.example/{clave}?caduca={int(validez.total_seconds())}", clave=clave)

    def subir(self, clave, pdf=b"%PDF-1.7 informe"):
        """Lo que haría el maquetador; devuelve (tamaño, sha256) para la respuesta."""
        self.objetos[clave] = pdf
        return len(pdf), hashlib.sha256(pdf).hexdigest()

    def comprobar(self, clave, tamano, sha256):
        if clave not in self.objetos:
            return ProblemaDeEntrega("no hay nada en la clave")
        pdf = self.objetos[clave]
        if not pdf.startswith(b"%PDF-"):
            return ProblemaDeEntrega("no es un PDF")
        if (len(pdf), hashlib.sha256(pdf).hexdigest()) != (tamano, sha256):
            return ProblemaDeEntrega("no cuadra", sustituida=True)
        return None
