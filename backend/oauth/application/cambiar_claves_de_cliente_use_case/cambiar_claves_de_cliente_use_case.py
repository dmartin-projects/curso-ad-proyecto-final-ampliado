# oauth/application/cambiar_claves_de_cliente_use_case/cambiar_claves_de_cliente_use_case.py — rotar las claves de un
# cliente de servicio sin cortes (ejercicio 2 del módulo 119)
#
# Con un secreto compartido, rotar es coordinar los dos lados a la vez (o aceptar un corte). Con private_key_jwt, el
# servidor guarda VARIAS públicas: 1) se añade la nueva; 2) el cliente pasa a firmar con ella (un despliegue suyo);
# 3) se retira la vieja. En ningún momento hay una aserción buena que el servidor rechace.
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from oauth.application.cambiar_claves_de_cliente_use_case.dtos.cambiar_claves_de_cliente_input_dto import (
    CambiarClavesDeClienteInputDTO,
)
from oauth.application.cambiar_claves_de_cliente_use_case.i_cambiar_claves_de_cliente_use_case import (
    ICambiarClavesDeClienteUseCase,
)
from oauth.domain.repositories.i_cliente_command_repository import IClienteCommandRepository
from oauth.domain.services.jwks import con_clave, sin_clave


class CambiarClavesDeClienteUseCase(ICambiarClavesDeClienteUseCase):
    def __init__(self, *, clientes: IClienteCommandRepository, uow: IUnidadDeTrabajo):
        self.clientes, self.uow = clientes, uow

    def ejecutar(self, entrada: CambiarClavesDeClienteInputDTO) -> list[str]:
        with self.uow:
            jwks = self.clientes.jwks(entrada.client_id)
            if entrada.anadir is not None:
                jwks = con_clave(jwks, entrada.anadir)
            if entrada.retirar is not None:
                jwks = sin_clave(jwks, entrada.retirar)
            if entrada.anadir is not None or entrada.retirar is not None:
                self.clientes.guardar_jwks(entrada.client_id, jwks)
            return [c["kid"] for c in (jwks or {}).get("keys", [])]
