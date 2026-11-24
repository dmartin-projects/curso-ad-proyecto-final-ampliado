"""manage.py crear_topics (módulo 85): todos los topics, también el de aparcados de estadísticas."""

from django.core.management import call_command

from eventos.management.commands import crear_topics


class Futuro:
    def result(self):
        return None


class AdminFake:
    def __init__(self):
        self.creados = {}

    def create_topics(self, nuevos, request_timeout):
        self.creados |= {t.topic: t for t in nuevos}
        return {t.topic: Futuro() for t in nuevos}


def test_crea_tambien_el_topic_de_aparcados_de_estadisticas(monkeypatch):
    """El consumidor de estadísticas no crea topics: solo comprueba al arrancar que el suyo existe."""
    admin = AdminFake()
    monkeypatch.setattr(crear_topics, "admin", lambda: admin)

    call_command("crear_topics")

    assert set(admin.creados) == {
        "gastos.movimientos",
        "gastos.membresias",
        "gastos.sesiones",
        "estadisticas.aparcados",
    }
    aparcados = admin.creados["estadisticas.aparcados"]
    assert (aparcados.num_partitions, aparcados.config) == (1, {"retention.ms": str(30 * 86_400_000)})
