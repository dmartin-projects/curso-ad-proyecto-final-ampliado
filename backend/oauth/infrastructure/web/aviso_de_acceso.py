# oauth/infrastructure/web/aviso_de_acceso.py — avisar por email cuando se da acceso a una aplicación (módulo 92)
from oauth2_provider.models import get_application_model

from usuarios.application.avisar_acceso_concedido_use_case.dtos.avisar_acceso_concedido_input_dto import (
    AvisarAccesoConcedidoInputDTO,
)
from usuarios.infrastructure import container as cuentas


def avisar_del_acceso(usuario_id: int, client_id: str) -> None:
    """Al dar acceso (en el consentimiento o aprobando un código de dispositivo), un email a la cuenta. Las
    aplicaciones de casa (skip_authorization) ni preguntan ni avisan."""
    aplicacion = get_application_model().objects.filter(client_id=client_id).first()
    if aplicacion is not None and not aplicacion.skip_authorization:
        cuentas.avisar_acceso_concedido().ejecutar(AvisarAccesoConcedidoInputDTO(usuario_id, aplicacion.name))
