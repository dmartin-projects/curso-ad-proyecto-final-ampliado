# informes/domain/vo/encargo_de_maquetacion.py — lo que Django le encarga al maquetador por la cola (módulo 122)
from dataclasses import dataclass
from datetime import datetime

from informes.domain.read_models.datos_del_informe import DatosDelInforme


@dataclass(frozen=True, slots=True)
class Entrega:
    """Dónde deja el maquetador el PDF (claim check): una URL de subida para ESA clave, que caduca. Por la cola viaja
    la referencia; los bytes van directos al almacenamiento de Django."""

    url: str
    clave: str


@dataclass(frozen=True, slots=True)
class ProblemaDeEntrega:
    """Lo que no cuadra entre una respuesta buena y lo que hay en su clave."""

    motivo: str
    # En la clave hay un PDF, pero no el de esta respuesta: otra subida del mismo trabajo (un reenvío) lo ha
    # sustituido. Los PDF no son deterministas, así que no es un fallo: la respuesta de esa subida viene detrás
    sustituida: bool = False


@dataclass(frozen=True, slots=True)
class EncargoDeMaquetacion:
    trabajo_id: str  # la clave del trabajo: el correlation_id, y la del objeto en el almacenamiento
    intento: int  # 1, 2…: cada reenvío es otro mensaje (otro message_id) del mismo trabajo
    datos: DatosDelInforme
    # El momento de este envío: el «Generado el …» del pie, el `timestamp` del mensaje y desde cuándo cuenta su
    # caducidad. Cada reenvío lleva el suyo; una entrega repetida del mismo mensaje, el mismo (y el mismo texto)
    generado_en: datetime
    entrega: Entrega
    caduca_en: datetime  # pasado este momento ya no vale hacerlo: Django lo habrá reenviado o dado por fallido
