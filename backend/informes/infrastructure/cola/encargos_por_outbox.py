# informes/infrastructure/cola/encargos_por_outbox.py — IEncargosDeMaquetacion con el outbox de eventos (módulo 122)
#
# No habla con RabbitMQ: escribe el encargo en el outbox, en la transacción del use case. El relay (manage.py
# publicar_eventos) lo publica después, con su usuario (gastos-comandos) y con publisher confirms. Así el encargo sale
# si y solo si se guarda PENDIENTE, aunque RabbitMQ esté caído en ese momento (el dual write sin outbox: guardar el
# estado y publicar, y que una de las dos falle).
from eventos.application.ports.i_outbox import IOutbox
from eventos.domain.enums.destino import Destino
from eventos.domain.vo.mensaje import Mensaje
from informes.application.ports.i_encargos_de_maquetacion import IEncargosDeMaquetacion
from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion
from informes.infrastructure.cola import firma, mensajes
from informes.infrastructure.cola.nombres import CLAVE_ENCARGOS, EXCHANGE_ENCARGOS


class EncargosPorOutbox(IEncargosDeMaquetacion):
    def __init__(self, outbox: IOutbox, *, firma_con: tuple[str, str] | None = None):
        """`firma_con` (ejercicio 1): (emisor, clave privada en PEM) para firmar cada encargo; None, sin firma."""
        self.outbox, self.firma_con = outbox, firma_con

    def encargar(self, encargo: EncargoDeMaquetacion) -> None:
        cuerpo, propiedades = mensajes.encargo(encargo)
        if self.firma_con is not None:
            emisor, clave = self.firma_con
            propiedades["headers"][firma.CABECERA] = firma.firmar(
                cuerpo, propiedades, mensajes.ENCARGO, clave=clave, emisor=emisor,
                ahora=encargo.generado_en, caduca=encargo.caduca_en,
            )  # fmt: skip
        self.outbox.comando(
            Mensaje(EXCHANGE_ENCARGOS, CLAVE_ENCARGOS, mensajes.ENCARGO, cuerpo, Destino.RABBITMQ, propiedades)
        )
