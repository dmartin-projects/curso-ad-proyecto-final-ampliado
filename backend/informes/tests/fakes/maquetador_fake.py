# informes/tests/fakes/maquetador_fake.py — IMaquetador: un «PDF» de unos bytes (módulo 88)
from informes.application.ports.i_maquetador import IMaquetador


class MaquetadorFake(IMaquetador):
    def __init__(self):
        self.maquetados = []  # los datos que ha recibido, para comprobar qué le da el use case

    def pdf(self, datos, idioma=None):
        self.maquetados.append(datos)
        return b"%PDF-1.7 " + f"{datos.hogar} {datos.resumen.mes:%Y-%m}".encode()
