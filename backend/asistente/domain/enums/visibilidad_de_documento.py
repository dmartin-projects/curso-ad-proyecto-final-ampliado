# asistente/domain/enums/visibilidad_de_documento.py — quién puede ver un documento del hogar (módulo 100b)
from enum import StrEnum


class VisibilidadDeDocumento(StrEnum):
    HOGAR = "hogar"  # todos los miembros (el contrato de la luz, la garantía de la lavadora)
    PRIVADO = "privado"  # solo quien lo subió (su nómina, su seguro de vida)
