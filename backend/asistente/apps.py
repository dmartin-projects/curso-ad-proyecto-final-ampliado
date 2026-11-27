from django.apps import AppConfig


class AsistenteConfig(AppConfig):
    name = "asistente"
    verbose_name = "Asistente (agente de IA)"

    def ready(self):
        # Los adapters de entrada que Django y Celery no descubren solos (módulos 98 y 99)
        from .infrastructure.metrics import metricas_asistente
        from .infrastructure.signals import receivers  # noqa: F401 (módulo 100b: los privados de quien se va)
        from .infrastructure.tarifas import comprobar_precios  # noqa: F401 (un system check: se registra al importarlo)
        from .infrastructure.tasks import (
            analizar_mes_task,  # noqa: F401 (módulo 105)
            barrer_archivos_task,  # noqa: F401 (módulo 107)
            compactar_conversacion_task,  # noqa: F401 (módulo 99)
            indexar_documento_task,  # noqa: F401 (módulo 100b)
            purgar_conversaciones_task,  # noqa: F401 (módulo 107)
        )

        metricas_asistente.registrar()  # sin OpenTelemetry activo, el SDK nunca llama a la función
