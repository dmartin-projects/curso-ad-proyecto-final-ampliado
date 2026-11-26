from django.apps import AppConfig


class InformesConfig(AppConfig):
    name = "informes"

    def ready(self):
        # Las tareas de Celery: Celery solo busca <app>.tasks y las nuestras están en infrastructure/tasks/ (módulo 87)
        from .infrastructure.signals import receivers  # noqa: F401 — módulo 122: los encargos que publica el relay
        from .infrastructure.tasks import (  # noqa: F401
            barrer_encargos_task,
            enviar_informe_task,
            generar_informe_task,
            generar_informes_mensuales_task,
        )
