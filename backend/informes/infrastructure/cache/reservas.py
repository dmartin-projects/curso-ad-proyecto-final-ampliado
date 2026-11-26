# informes/infrastructure/cache/reservas.py — la reserva de la coordinadora del día 1 (módulos 26, 78 y 122)
from django.core.cache import cache

from core.domain.vo.mes import Mes

DURACION = 50 * 60  # caduca antes de la siguiente hora, que recoge los que fallaron


def _clave(hogar_id: int, mes: Mes) -> str:
    return f"informes:reservado:{hogar_id}:{mes}"


def reservar(hogar_id: int, mes: Mes) -> bool:
    """La coordinadora, relanzada dentro de la misma hora, no vuelve a encolar lo que ya encoló (cache.add: atómico)."""
    return cache.add(_clave(hogar_id, mes), 1, timeout=DURACION)


def liberar(hogar_id: int, mes: Mes) -> None:
    """Módulo 122: un encargo FALLIDO libera su reserva (la compensación): la siguiente pasada de la coordinadora
    puede volver a encargarlo, sin esperar a que caduque."""
    cache.delete(_clave(hogar_id, mes))
