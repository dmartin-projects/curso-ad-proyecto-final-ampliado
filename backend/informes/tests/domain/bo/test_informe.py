"""El informe mensual (módulo 88), sin base de datos."""

from core.domain.vo.mes import Mes
from informes.domain.bo.informe import Informe


def test_automatico_si_no_lo_pidio_nadie():
    assert Informe(1, Mes(2026, 9)).automatico and not Informe(1, Mes(2026, 9), generado_por_id=3).automatico


def test_el_automatico_se_manda_una_vez_y_el_que_pide_alguien_cada_vez():
    """La coordinadora relanzada o una tarea que se vuelve a entregar generan el informe otra vez: el email, no."""
    from datetime import UTC, datetime

    ahora = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
    automatico = Informe(hogar_id=1, mes=Mes(2026, 10))
    assert automatico.mandar(True, ahora) is True and automatico.enviado_en == ahora
    assert automatico.mandar(True, ahora) is False  # Beat, otra vez: no
    pedido = Informe(hogar_id=1, mes=Mes(2026, 10), generado_por_id=7, enviado_en=ahora)
    assert pedido.mandar(True, ahora) is True  # alguien pide que se mande: se manda
    assert Informe(hogar_id=1, mes=Mes(2026, 10)).mandar(False, ahora) is False
