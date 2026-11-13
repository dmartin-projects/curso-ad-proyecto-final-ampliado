# usuarios/domain/enums/estado_cuenta.py — el estado de una cuenta de usuario (módulos 35, 88 y 91)
from enum import StrEnum


class EstadoCuenta(StrEnum):
    """En qué punto está una cuenta: decide qué correo recibe quien se registra o pide una contraseña nueva."""

    PENDIENTE = "pendiente"  # registrada, sin contraseña todavía: le falta completar el registro
    ACTIVA = "activa"
    DESACTIVADA = "desactivada"  # por soporte: ni el registro ni la recuperación la reactivan

    @classmethod
    def de(cls, *, activa: bool, con_contrasena: bool, con_otro_acceso: bool) -> "EstadoCuenta":
        """con_otro_acceso: un proveedor social vinculado o una passkey. Desde el módulo 91 una cuenta activa
        puede no tener contraseña: si soporte la desactiva, "inactiva y sin contraseña" ya no basta para
        decir que es un registro sin completar, y el enlace de completarlo la reactivaría."""
        if activa:
            return cls.ACTIVA
        return cls.DESACTIVADA if con_contrasena or con_otro_acceso else cls.PENDIENTE
