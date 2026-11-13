# informes/domain/services/meses.py — de qué meses se puede generar un informe (módulos 78 y 88)
from datetime import date, datetime

from core.domain.vo.mes import Mes
from informes.domain.exceptions.mes_futuro_exception import MesFuturoException


def comprobar_mes(mes: Mes, hoy: date) -> Mes:
    """No se genera el informe de un mes que aún no ha empezado (el mes en curso sí: "lo que llevamos")."""
    if mes.inicio > hoy:
        raise MesFuturoException()
    return mes


HORA_INFORMES = 7  # la hora DEL HOGAR a la que sale el informe del mes anterior


def mes_a_informar(ahora_local: datetime) -> Mes | None:
    """El mes cuyo informe toca a esa hora local: el anterior, si allí ya es día 1 y son las 7:00. Si no, None.
    "Este mes" es el de la zona del hogar (módulo 77): en Los Ángeles, el 1 de noviembre empieza nueve horas después
    que en Madrid, y un informe de octubre hecho a las 7:00 de Madrid se quedaría sin el último día."""
    if ahora_local.day != 1 or ahora_local.hour < HORA_INFORMES:
        return None
    return Mes.de(ahora_local.date()).anterior()
