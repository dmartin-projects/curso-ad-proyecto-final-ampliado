"""RelojSistema: "hoy" en la zona del proyecto, no en la del contenedor (UTC). Sin base de datos."""

from datetime import UTC, date, datetime

from estadisticas.infrastructure.clock.reloj_sistema import RelojSistema


def a_las(instante_utc: datetime):
    return lambda zona: instante_utc.astimezone(zona)


def test_a_las_00_30_de_madrid_ya_es_el_dia_siguiente():
    # 31 de octubre, 23:30 UTC: en Madrid (UTC+1 en noviembre) es 1 de noviembre, 00:30. El mes en curso, noviembre
    instante = datetime(2026, 10, 31, 23, 30, tzinfo=UTC)
    assert RelojSistema("Europe/Madrid", ahora=a_las(instante)).hoy() == date(2026, 11, 1)
    assert RelojSistema("UTC", ahora=a_las(instante)).hoy() == date(2026, 10, 31)


def test_sin_ahora_usa_el_reloj_de_verdad():
    assert isinstance(RelojSistema("Europe/Madrid").hoy(), date)
