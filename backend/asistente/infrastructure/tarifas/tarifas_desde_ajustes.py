# asistente/infrastructure/tarifas/tarifas_desde_ajustes.py — precios y cuotas, de los ajustes de Django (módulo 98)
import logging
from decimal import Decimal

from django.conf import settings

from asistente.application.ports.i_tarifas import ITarifas
from asistente.domain.vo.cuota import Cuota
from asistente.domain.vo.precio import Precio

logger = logging.getLogger(__name__)


class TarifasDesdeAjustes(ITarifas):
    def precio(self, modelo):
        p = settings.ASISTENTE_PRECIOS.get(modelo)
        if not p:  # el system check lo impide para los modelos de los ajustes; uno pedido a mano (--modelo), no
            logger.warning("Modelo sin precio: su consumo no cuenta para la cuota del hogar", extra={"modelo": modelo})
            return None
        return Precio(*(Decimal(x) for x in p))

    def cuota(
        self, plan
    ):  # un plan sin cuota en los ajustes es un KeyError al arrancar la primera pregunta (y un test)
        c = settings.ASISTENTE_PLANES[str(plan)]
        return Cuota(tokens_dia_persona=int(c["tokens_dia_persona"]), coste_mes_hogar=Decimal(c["coste_mes_hogar"]))
