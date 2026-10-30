# asistente/tests/fakes/programador_de_indexado_fake.py (módulo 100b)
from asistente.application.ports.i_programador_de_indexado import IProgramadorDeIndexado


class ProgramadorDeIndexadoFake(IProgramadorDeIndexado):
    def __init__(self):
        self.programados: list[tuple[int, int]] = []

    def programar(self, hogar_id, documento_id):
        self.programados.append((hogar_id, documento_id))
