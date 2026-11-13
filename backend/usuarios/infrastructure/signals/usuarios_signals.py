# usuarios/infrastructure/signals/usuarios_signals.py — el contrato de las cuentas con las demás apps (módulo 92)
from django.dispatch import Signal

# Argumentos: sids (list[str]) y hasta (datetime: cuándo caduca el último access token que pudo emitirse). Se envía
# DENTRO de la transacción que cierra las sesiones, desde el único sitio que las cierra (SesionesORM): el logout,
# «Cerrar las demás», cambiar o recuperar la contraseña, un refresh reutilizado. Lo escuchan quienes validan un access
# token sin preguntar aquí (el servicio de estadísticas, por el outbox de Kafka) o que tienen una conexión abierta
# (el WebSocket de las notificaciones).
sesiones_cerradas = Signal()
