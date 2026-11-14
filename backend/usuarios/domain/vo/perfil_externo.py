# usuarios/domain/vo/perfil_externo.py — quién dice el proveedor que es la persona (módulos 91 y 92)
from dataclasses import dataclass

from usuarios.domain.enums.proveedor import Proveedor
from usuarios.domain.exceptions.email_no_valido_exception import EmailNoValidoException
from usuarios.domain.exceptions.login_social_no_valido_exception import LoginSocialNoValidoException
from usuarios.domain.services.emails import normalizar_email

# Lo que cabe (los de las columnas). El proveedor no los respeta: el `name` de GitHub admite 255 y el `user` de
# Apple es un JSON SIN firmar que escribe el navegador. Más largo, un DataError en la vuelta: un 500
MAXIMO_NOMBRE, MAXIMO_EMAIL, MAXIMO_SUB = 150, 254, 255


@dataclass(frozen=True, slots=True)
class PerfilExterno:
    """Quién dice el proveedor que es la persona, ya comprobado por el adapter (firma, iss, aud, nonce…).

    La identidad es (proveedor, sub): el `sub` es estable y no se reasigna. El email puede cambiar, repetirse en otro
    proveedor o no estar verificado: es un dato, nunca la clave.
    """

    proveedor: Proveedor
    sub: str
    email: str | None = None
    email_verificado: bool = False
    nombre: str = ""
    apellidos: str = ""
    autenticado_en: int | None = None  # módulo 92, ej. 3: el auth_time del ID token (cuándo pidió la contraseña)

    def __post_init__(self):
        if not self.sub or len(self.sub) > MAXIMO_SUB:
            raise LoginSocialNoValidoException("El proveedor no ha dicho quién eres.")
        object.__setattr__(self, "nombre", (self.nombre or "")[:MAXIMO_NOMBRE])  # un nombre recortado sigue valiendo
        object.__setattr__(self, "apellidos", (self.apellidos or "")[:MAXIMO_NOMBRE])
        if self.email is not None and len(self.email.strip()) > MAXIMO_EMAIL:  # no es un email: como si no lo hubiera
            object.__setattr__(self, "email", None)
            object.__setattr__(self, "email_verificado", False)
        if self.email is not None:
            try:
                object.__setattr__(self, "email", normalizar_email(self.email))
            except EmailNoValidoException:  # un email que no es un email no sirve para nada: como si no lo hubiera
                object.__setattr__(self, "email", None)
                object.__setattr__(self, "email_verificado", False)
