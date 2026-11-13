# usuarios/infrastructure/tasks/enviar_email_cuenta_existente_task.py — un email de la cuenta (django.tasks) (módulos 26, 35 y 88)
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.tasks import task
from django.utils import translation
from django.utils.translation import gettext as _

from core.infrastructure.tasks.ruta_estable import ruta_estable
from usuarios.infrastructure.auth.enlaces_django import crear_enlace


@task(queue_name="emails")
@ruta_estable("usuarios.tasks")  # la ruta que guarda la cola (ruta_estable.py)
def enviar_email_cuenta_existente(usuario_id: int) -> None:
    usuario = get_user_model().objects.get(pk=usuario_id)
    enlace = crear_enlace(usuario, "nueva-password")  # aquí, no al encolar: el token no se guarda en la cola
    with translation.override(usuario.idioma):
        send_mail(
            _("Ya tienes una cuenta"),
            _(
                "Hola %(nombre)s:\n\nAlguien ha intentado registrarse con este email, pero ya tienes una cuenta. "
                "Si no recuerdas la contraseña, elige una nueva aquí:\n%(enlace)s\n\n"
                "Si no has sido tú, ignora este mensaje: tu cuenta no ha cambiado."
            )
            % {"nombre": usuario.nombre or usuario.email, "enlace": enlace},
            None,
            [usuario.email],
        )
