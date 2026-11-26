# eventos/infrastructure/signals/eventos_signals.py — lo que el relay cuenta a las demás apps (módulo 122)
from django.dispatch import Signal

# Unos comandos ya están en el broker (confirmados). Argumentos: comandos, [(tipo, correlation_id)]. Se envía después
# de la transacción del lote: si nadie la escucha, o el receptor falla, el comando ha salido igual
comandos_publicados = Signal()
