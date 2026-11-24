"""IGeneradorDePdf: un «PDF» de unos bytes, y lo que ha recibido (módulo 118)."""

import threading

from maquetador.application.ports.i_generador_de_pdf import IGeneradorDePdf


class GeneradorFake(IGeneradorDePdf):
    def __init__(self, contenido: bytes = b"%PDF-1.7 fake", *, espera: threading.Event | None = None):
        self.contenido, self.espera = contenido, espera
        self.llamadas = []  # (datos, idioma, generado)

    def pdf(self, datos, idioma, generado):
        self.llamadas.append((datos, idioma, generado))
        if self.espera is not None:  # un PDF que tarda lo que el test quiera: hasta que suelte el evento
            self.espera.wait(timeout=10)
        return self.contenido
