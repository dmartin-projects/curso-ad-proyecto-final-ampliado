import random
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.domain.vo.actor import Actor
from finanzas.application.apuntar_movimientos_use_case.dtos.apuntar_movimientos_input_dto import (
    ApuntarMovimientosInputDTO,
)
from finanzas.application.apuntar_movimientos_use_case.dtos.movimiento_apuntado_input_dto import (
    MovimientoApuntadoInputDTO,
)
from finanzas.application.crear_presupuesto_use_case.dtos.crear_presupuesto_input_dto import CrearPresupuestoInputDTO
from finanzas.domain.enums.origen import Origen
from finanzas.infrastructure import container as finanzas
from finanzas.models import Categoria, Comercio, Cuenta
from hogares.application.crear_hogar_use_case.dtos.crear_hogar_input_dto import CrearHogarInputDTO
from hogares.infrastructure import container as hogares
from usuarios.models import Usuario

COMERCIOS = [
    ("Mercadona", "Supermercado", (-120, -8)),
    ("Lidl", "Supermercado", (-80, -5)),
    ("Repsol", "Combustible", (-70, -30)),
    ("Metro de Madrid", "Transporte público", (-20, -2)),
    ("Netflix", "Suscripciones", (-13, -13)),
    ("Farmacia Sol", "Farmacia", (-35, -4)),
    ("Bar Manolo", "Restaurantes", (-45, -6)),
    ("Zara", "Ropa", (-90, -15)),
]


class Command(BaseCommand):
    help = "Crea un usuario demo con un hogar y movimientos de ejemplo (solo desarrollo)."

    def add_arguments(self, parser):
        parser.add_argument("--movimientos", type=int, default=2000)
        parser.add_argument("--email", default="demo@example.com")
        parser.add_argument("--forzar", action="store_true", help="Sin DEBUG (la CI de producción, los tests)")

    @transaction.atomic
    def handle(self, *args, movimientos, email, forzar=False, **opciones):
        # Crea un usuario con una contraseña publicada en el curso: en producción, solo si se pide a sabiendas
        if not settings.DEBUG and not forzar:
            raise CommandError("seed crea demo@example.com con una contraseña conocida: solo con DEBUG, o --forzar.")
        usuario, creado = Usuario.objects.get_or_create(email=email, defaults={"nombre": "Demo", "is_active": True})
        if creado:
            usuario.set_password("demo12345-demo")
            usuario.save()
        hogar_id = hogares.crear_hogar().ejecutar(CrearHogarInputDTO(usuario.pk, "Casa demo")).id
        cuenta = Cuenta.objects.create(hogar_id=hogar_id, nombre="Cuenta común")
        categorias = dict(Categoria.objects.filter(hogar_id=hogar_id).values_list("nombre", "id"))
        comercios = [
            (Comercio.objects.get_or_create(hogar_id=hogar_id, nombre=n)[0], cat, r) for n, cat, r in COMERCIOS
        ]

        hoy = date.today()
        nuevos = []
        for _ in range(movimientos):
            comercio, cat, (minimo, maximo) = random.choice(comercios)
            nuevos.append(
                MovimientoApuntadoInputDTO(
                    fecha=hoy - timedelta(days=random.randint(0, 540)),
                    importe=Decimal(random.uniform(minimo, maximo)).quantize(Decimal("0.01")),
                    concepto=comercio.nombre.upper(),
                    comercio_id=comercio.pk,
                    categoria_id=categorias.get(cat),
                )
            )
        for mes in range(18):  # nóminas
            # meses del calendario (año * 12 + mes), no "30 días por mes": desde el 1 de marzo, enero y dos diciembres
            anio, indice = divmod(hoy.year * 12 + hoy.month - 1 - mes, 12)
            dia = date(anio, indice + 1, 28)
            if dia > hoy:  # la de este mes, solo si ya ha llegado el 28
                continue
            nuevos.append(
                MovimientoApuntadoInputDTO(
                    fecha=dia, importe=Decimal("2150.00"), concepto="NOMINA", categoria_id=categorias["Nómina"]
                )
            )
        # Como cualquier otro proceso: por los use cases de finanzas (un INSERT y sus eventos para Kafka)
        actor = Actor.sistema(en_nombre_de=usuario.pk)
        finanzas.apuntar_movimientos().ejecutar(
            ApuntarMovimientosInputDTO(hogar_id, actor, cuenta.pk, Origen.MANUAL, tuple(nuevos))
        )
        finanzas.crear_presupuesto().ejecutar(
            CrearPresupuestoInputDTO(hogar_id, actor, categorias["Supermercado"], hoy.replace(day=1), Decimal("400"))
        )
        self.stdout.write(self.style.SUCCESS(f"Hogar {hogar_id} con {len(nuevos)} movimientos para {email}"))
