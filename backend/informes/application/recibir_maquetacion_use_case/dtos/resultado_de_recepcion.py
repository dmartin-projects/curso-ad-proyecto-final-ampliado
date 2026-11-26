# informes/application/recibir_maquetacion_use_case/dtos/resultado_de_recepcion.py (módulo 122)
from enum import StrEnum


class ResultadoDeRecepcion(StrEnum):
    ACEPTADA = "aceptada"  # el informe, LISTO
    DESCARTADA = "descartada"  # repetida, tardía o de un trabajo que no es el en curso: el inbox no hace nada
    REENVIADA = "reenviada"  # un fallo que se puede reintentar, con intentos: otro encargo del mismo trabajo
    FALLIDA = "fallida"  # el informe, FALLIDO (y la compensación)
