"""Staging con datos de producción, sin datos personales (módulo 86, ejercicio 2).

    docker compose run --rm web python manage.py anonimizar --si      # SOLO con ENTORNO=staging en el .env

Lo usa infra/staging-desde-produccion.sh justo después de restaurar en staging la copia de producción.
Quita lo que identifica a alguien (emails, nombres, IBAN, notas, texto de los tickets, notificaciones y
auditoría) y lo que no debe viajar de un entorno a otro (sesiones, refresh tokens, el outbox de eventos, desde el
módulo 91 las cuentas de Google, GitHub o Apple vinculadas y, desde el 92, el segundo factor, las passkeys y las
sesiones de Gastos, que son las que hacen valer cada refresh token).
Los importes, fechas, categorías y conceptos se quedan: es lo que hace útil probar con datos de verdad.

Una lista que se queda vieja en cuanto un módulo añade un modelo es justo lo que no puede pasar aquí: por eso
TRATADOS y SIN_DATOS_PERSONALES clasifican TODOS los modelos con texto, y un test falla si aparece uno nuevo sin
decidir qué se hace con él (core/tests/management/commands/test_anonimizar.py).
Todos los usuarios quedan con la misma contraseña (la que diga STAGING_PASSWORD) para poder entrar como ellos.
"""

import os

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.contrib.auth.hashers import make_password
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import CharField, F, Value
from django.db.models.functions import Cast, Concat
from oauth2_provider.models import AccessToken, DeviceGrant, Grant, IDToken, RefreshToken

from asistente.models import (
    Carpeta,
    Conversacion,
    DocumentoDelHogar,
    GraficoFijado,
    Mensaje,
    Propuesta,
    Recuerdo,
    TrozoDeDocumento,
    Valoracion,
)
from core.models import Adjunto, ClaveIdempotencia, RegistroAuditoria
from eventos.models import EventoPendiente
from finanzas.models import Cuenta, Movimiento
from hogares.models import Hogar, Invitacion
from importaciones.models import Importacion
from notificaciones.models import Notificacion
from oauth.models import AutenticacionDeConcesion, IntercambioDeToken
from tickets.models import Ticket
from usuarios.models import (
    CodigoRecuperacion,
    IdentidadExterna,
    ManijaWebAuthn,
    Passkey,
    SegundoFactor,
    Sesion,
    Usuario,
)

# Lo que este comando cambia o borra…
TRATADOS = {
    "usuarios.Usuario",
    "usuarios.IdentidadExterna",
    "usuarios.SegundoFactor",
    "usuarios.CodigoRecuperacion",
    "usuarios.Passkey",
    "usuarios.ManijaWebAuthn",
    "usuarios.Sesion",
    "hogares.Invitacion",
    "hogares.Hogar",
    "finanzas.Cuenta",
    "finanzas.Movimiento",
    "tickets.Ticket",
    "importaciones.Importacion",
    "core.Adjunto",
    "core.ClaveIdempotencia",
    "core.RegistroAuditoria",
    "notificaciones.Notificacion",
    "eventos.EventoPendiente",
    "oauth.AutenticacionDeConcesion",
    "oauth.IntercambioDeToken",
    "asistente.Carpeta",
    "asistente.Conversacion",
    "asistente.Mensaje",
    "asistente.Propuesta",
    "asistente.Valoracion",
    "asistente.Recuerdo",
    "asistente.GraficoFijado",
    "asistente.DocumentoDelHogar",
    "asistente.TrozoDeDocumento",
    "axes.AccessAttempt",
    "axes.AccessFailureLog",
    "axes.AccessLog",
    "oauth2_provider.AccessToken",
    "oauth2_provider.RefreshToken",
    "oauth2_provider.IDToken",
    "oauth2_provider.Grant",
    "oauth2_provider.DeviceGrant",
}
# …y lo que se queda tal cual, con el motivo
SIN_DATOS_PERSONALES = {
    "finanzas.Categoria": "nombres de categoría (Comida, Ocio…)",
    "finanzas.Comercio": "comercios de cada hogar: nombre y NIF de empresas, como el concepto de un movimiento",
    "tickets.LineaTicket": "descripción de lo comprado: como el concepto de un movimiento",
    "importaciones.FilaImportacion": "concepto del banco: como el de un movimiento",
    "informes.InformeMensual": "ruta del PDF (el archivo no viaja: staging tiene su almacenamiento)",
    "asistente.Consumo": "tokens y coste por modelo",
    "asistente.PlanDelHogar": "el plan contratado",
    "asistente.TrozoDeAyuda": "la ayuda de la app, igual para todos",
    "asistente.Apagado": "el apagado de emergencia: cuándo y por qué (lo escribe quien opera la app)",
    "oauth.ClienteOAuth": "aplicaciones cliente, sin datos de usuarios",
    "oauth2_provider.Application": "aplicaciones cliente (módulo 90), sin datos de usuarios",
    "django_celery_beat.CrontabSchedule": "horarios de las tareas periódicas",
    "django_celery_beat.PeriodicTask": "tareas periódicas y sus argumentos (sin datos de usuarios)",
}


def _con_id(prefijo: str, sufijo: str = ""):
    return Concat(Value(prefijo), Cast(F("id"), CharField()), Value(sufijo))


class Command(BaseCommand):
    help = "Anonimiza una copia de producción restaurada en staging (módulo 86)"

    def add_arguments(self, parser):
        parser.add_argument("--si", action="store_true", help="Confirmo que esta base de datos es una COPIA")

    def handle(self, *args, si, **options):
        # La comprobación que importa: el .env del entorno. En producción, este comando no hace nada.
        if (entorno := os.environ.get("ENTORNO")) != "staging":
            raise CommandError(f"Solo en staging (ENTORNO=staging). Aquí ENTORNO={entorno!r}")
        if not si:
            raise CommandError("Sobrescribe datos de todos los usuarios. Para hacerlo: --si")
        clave = os.environ.get("STAGING_PASSWORD")
        if not clave or len(clave) < 12:
            raise CommandError("Falta STAGING_PASSWORD (12 caracteres o más): será la contraseña de todos")

        with transaction.atomic():
            # update() en bloque: sin signals (ni auditoría ni eventos por cada fila) y en segundos
            usuarios = Usuario.objects.update(
                email=_con_id("usuario", "@staging.invalid"), nombre=_con_id("Usuario "), password=make_password(clave)
            )
            Invitacion.objects.update(email=_con_id("invitado", "@staging.invalid"))
            Hogar.objects.update(nombre=_con_id("Hogar "))
            Cuenta.objects.exclude(iban="").update(iban="")
            Movimiento.objects.exclude(notas="").update(notas="")
            Ticket.objects.update(texto_ocr="", datos_ia={}, nombre_original=_con_id("ticket-", ".jpg"))
            Importacion.objects.update(nombre_original=_con_id("extracto-", ".csv"), error="")
            Adjunto.objects.update(nombre=_con_id("adjunto-"))
            borrados = {
                "notificaciones": Notificacion.objects.all().delete()[0],
                "auditoría": RegistroAuditoria.objects.all().delete()[0],
                "sesiones": Session.objects.all().delete()[0],
                "outbox": EventoPendiente.objects.all().delete()[0],  # los de producción, publicados o no
                # Módulo 91: su email y su `sub` identifican a la persona; y con ellos, su Google entraría en staging
                "identidades externas": IdentidadExterna.objects.all().delete()[0],
                # Módulo 92: con el MFA de producción nadie entraría en staging (su secreto está cifrado con la clave
                # de producción, que staging no tiene), y las passkeys son del dominio de producción (su rp_id)
                "segundos factores": SegundoFactor.objects.all().delete()[0],
                "códigos de recuperación": CodigoRecuperacion.objects.all().delete()[0],
                "passkeys": Passkey.objects.all().delete()[0] + ManijaWebAuthn.objects.all().delete()[0],
                "sesiones de Gastos": Sesion.objects.all().delete()[0],
                "autenticaciones OAuth": AutenticacionDeConcesion.objects.all().delete()[0],
                # Módulo 123: la auditoría del token exchange dice quién vio qué y desde qué sesión
                "intercambios de tokens": IntercambioDeToken.objects.all().delete()[0],
                # Módulo 29: los intentos de login de django-axes guardan el email y la IP de quien lo intentó
                "intentos de login": AccessAttempt.objects.all().delete()[0]
                + AccessFailureLog.objects.all().delete()[0]
                + AccessLog.objects.all().delete()[0],
                # Módulo 90: los tokens OAuth de producción no deben valer en staging (y dicen quién usa qué aplicación)
                "tokens OAuth": sum(
                    modelo.objects.all().delete()[0]
                    for modelo in (IDToken, AccessToken, RefreshToken, Grant, DeviceGrant)
                ),
                # Las respuestas guardadas para repetir un POST (módulo 39): llevan el cuerpo, con lo que se escribió
                "claves de idempotencia": ClaveIdempotencia.objects.all().delete()[0],
                # Parte 7: lo que la persona habló con el asistente, lo que recuerda de ella y sus documentos (contratos,
                # facturas…). Nada de eso hace falta para probar; los consumos (tokens y coste) se quedan
                "valoraciones": Valoracion.objects.all().delete()[0],
                "propuestas": Propuesta.objects.all().delete()[0],
                "mensajes": Mensaje.objects.all().delete()[0],
                "conversaciones": Conversacion.objects.all().delete()[0] + Carpeta.objects.all().delete()[0],
                "recuerdos": Recuerdo.objects.all().delete()[0],
                "gráficos fijados": GraficoFijado.objects.all().delete()[0],
                "documentos del hogar": TrozoDeDocumento.objects.all().delete()[0]
                + DocumentoDelHogar.objects.all().delete()[0],
            }
        self.stdout.write(f"{usuarios} usuarios anonimizados; borrado: {borrados}")
        self.stdout.write("Siguiente: publicar_estado (staging tiene topics nuevos) y reconstruir las estadísticas")
