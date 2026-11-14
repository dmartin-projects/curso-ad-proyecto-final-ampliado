# finanzas/infrastructure/signals/finanzas_signals.py — los avisos internos de finanzas para el resto del monolito
# (módulos 15 y 87)
#
# Solo las definiciones. Las envía el publicador (messaging/publicador_eventos_django.py) cuando se confirma la
# transacción, y las escuchan finanzas (signals/receivers.py), notificaciones, importaciones y el backoffice.
from django.dispatch import Signal

# Argumentos: hogar_id, meses (set de date, día 1). Lo escuchan el dashboard (77), las alertas (76) y el WebSocket.
# Se envía con send_robust() y en on_commit: el movimiento ya está guardado, así que un receiver que falla (Redis o
# RabbitMQ caídos) no puede convertir la respuesta en un 500 (el usuario reintentaría y lo duplicaría) ni dejar sin
# ejecutar a los demás, como haría send(). Django registra el error de cada receiver que falla (send_robust lo loguea).
movimientos_cambiados = Signal()

# Argumentos: presupuesto (el modelo de Django, con `gastado` y su categoría). Lo escuchan las notificaciones (76).
presupuesto_superado = Signal()

# Argumentos: hogar_id. Una categoría creada, cambiada o borrada (revisión del módulo 83): el WebSocket avisa a los
# demás miembros para que sus pantallas no sigan con la lista de antes hasta el staleTime. send_robust, en on_commit
categorias_cambiadas = Signal()
