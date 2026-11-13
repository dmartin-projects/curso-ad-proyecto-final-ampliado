"""El estado de una cuenta (módulo 88), sin base de datos."""

from usuarios.domain.enums.estado_cuenta import EstadoCuenta


def test_el_estado_de_una_cuenta():
    assert (
        EstadoCuenta.de(activa=False, con_contrasena=False, con_otro_acceso=False) is EstadoCuenta.PENDIENTE
    )  # sin completar el registro
    assert EstadoCuenta.de(activa=True, con_contrasena=True, con_otro_acceso=False) is EstadoCuenta.ACTIVA
    assert EstadoCuenta.de(activa=True, con_contrasena=False, con_otro_acceso=True) is EstadoCuenta.ACTIVA
    assert (
        EstadoCuenta.de(activa=False, con_contrasena=True, con_otro_acceso=False) is EstadoCuenta.DESACTIVADA
    )  # por soporte
    # Módulo 91: creada con un proveedor (sin contraseña) y desactivada por soporte. NO es un registro pendiente:
    # si lo fuera, "completar el registro" le pondría contraseña y la reactivaría
    assert EstadoCuenta.de(activa=False, con_contrasena=False, con_otro_acceso=True) is EstadoCuenta.DESACTIVADA
