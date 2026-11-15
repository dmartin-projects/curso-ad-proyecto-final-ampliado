# infra/aws/costes/apagar.py — el freno de emergencia: el presupuesto llega al 100 % y la EC2 se para (módulo 86c)
"""La llama SNS cuando AWS Budgets avisa de que se ha superado el presupuesto del mes. Para (stop, no destruye) la
máquina de Gastos: el disco y la IP se quedan, y Aurora, sin conexiones, se pausa sola a los 5 minutos.

Para volver: terraform apply con encendida = false y luego true (Terraform no arranca una máquina parada)."""

import boto3


def manejar(evento, contexto=None, *, ec2=None) -> list[str]:
    ec2 = ec2 or boto3.client("ec2")
    r = ec2.describe_instances(
        Filters=[
            {"Name": "tag:Name", "Values": ["gastos"]},
            {"Name": "instance-state-name", "Values": ["pending", "running"]},
        ]
    )
    ids = [i["InstanceId"] for res in r["Reservations"] for i in res["Instances"]]
    if ids:
        ec2.stop_instances(InstanceIds=ids)
    print(f"Presupuesto superado: paradas {ids or 'ninguna (ya estaba apagada)'}")
    return ids
