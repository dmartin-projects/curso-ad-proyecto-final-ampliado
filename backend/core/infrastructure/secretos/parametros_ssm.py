# core/infrastructure/secretos/parametros_ssm.py — los secretos, de SSM Parameter Store (módulo 86)
"""En AWS los secretos viven en SSM Parameter Store (SecureString, cifrados con KMS; el nivel estándar es gratis), no
en variables de entorno ni en archivos: una variable de entorno se ve en la consola de la Lambda, en `docker inspect`
y en cualquier volcado del proceso. Quien los lee necesita ssm:GetParameters sobre SU prefijo (/gastos/produccion/…)
y kms:Decrypt: lo da su rol de IAM."""

import boto3


def parametros_de_ssm(prefijo: str, nombres: list[str], *, region: str, cliente=None) -> dict[str, str]:
    """{nombre: valor} de /prefijo/NOMBRE. Uno que falte es un error al arrancar, no a la primera petición."""
    ssm = cliente or boto3.client("ssm", region_name=region)
    rutas = {f"{prefijo.rstrip('/')}/{n}": n for n in nombres}
    valores = {}
    lista = list(rutas)
    for i in range(0, len(lista), 10):  # GetParameters admite 10 nombres por llamada
        respuesta = ssm.get_parameters(Names=lista[i : i + 10], WithDecryption=True)
        if respuesta["InvalidParameters"]:
            raise RuntimeError(f"Faltan en SSM: {', '.join(respuesta['InvalidParameters'])}")
        valores |= {rutas[p["Name"]]: p["Value"] for p in respuesta["Parameters"]}
    return valores
