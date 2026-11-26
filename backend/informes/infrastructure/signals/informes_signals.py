# informes/infrastructure/signals/informes_signals.py — el contrato con las notificaciones (módulos 78, 88 y 122)
from django.dispatch import Signal

# Argumentos: informe, enviar (bool: si hay que mandarlo por email). Lo escuchan las notificaciones.
informe_generado = Signal()
# Módulo 122: un encargo que no ha salido. Argumentos: hogar_id, mes (date, día 1), usuario_id (quién lo pidió; None: el
# del día 1) y motivo (para el log; no va en el aviso)
informe_fallido = Signal()
