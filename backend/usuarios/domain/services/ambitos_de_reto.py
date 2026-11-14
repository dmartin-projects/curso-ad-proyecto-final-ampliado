# usuarios/domain/services/ambitos_de_reto.py — de quién es un reto de WebAuthn (módulo 92)
#
# Un reto se guarda con un ámbito y se consume una vez. Con solo el usuario, dos pestañas o dos dispositivos de la
# misma persona se pisarían el reto: la primera ceremonia fallaría (y en el step-up contaría como un fallo del
# segundo factor). Con la sesión, cada una tiene el suyo. No da ventaja a nadie: el reto sigue siendo de ese usuario.


def ambito_registro(usuario_id: int, sid: str | None) -> str:
    return f"registro:{usuario_id}:{sid or ''}"


def ambito_reautenticar(usuario_id: int, sid: str | None) -> str:
    return f"reautenticar:{usuario_id}:{sid or ''}"
