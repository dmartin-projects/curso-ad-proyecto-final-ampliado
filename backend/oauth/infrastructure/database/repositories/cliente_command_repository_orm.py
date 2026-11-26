# oauth/infrastructure/database/repositories/cliente_command_repository_orm.py — IClienteCommandRepository con las Application de django-oauth-toolkit (módulos 90, 119 y 123)
from django.db import IntegrityError, transaction
from oauth2_provider.generators import generate_client_secret
from oauth2_provider.models import get_application_model

from oauth.domain.bo.cliente_nuevo import ClienteNuevo
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.domain.exceptions.cliente_no_encontrado_exception import ClienteNoEncontradoException
from oauth.domain.exceptions.cliente_ya_existe_exception import ClienteYaExisteException
from oauth.domain.repositories.i_cliente_command_repository import IClienteCommandRepository
from oauth.domain.vo.credenciales import Credenciales
from oauth.infrastructure.database.models.cliente_oauth_model import ClienteOAuth as ClienteOAuthModel

Application = get_application_model()

GRANT = {  # un flujo por tipo de cliente
    TipoCliente.NATIVA: Application.GRANT_AUTHORIZATION_CODE,
    TipoCliente.WEB: Application.GRANT_AUTHORIZATION_CODE,
    TipoCliente.SERVICIO: Application.GRANT_CLIENT_CREDENTIALS,
    TipoCliente.DISPOSITIVO: Application.GRANT_DEVICE_CODE,  # ejercicio 3
}


class ClienteCommandRepositoryORM(IClienteCommandRepository):
    def existe(self, client_id):
        return Application.objects.filter(client_id=client_id).exists()

    def crear(self, cliente: ClienteNuevo) -> Credenciales:
        secreto = generate_client_secret() if cliente.tipo.confidencial else ""
        # Módulo 119: con claves (private_key_jwt), un secreto que no se enseña y que el servidor no acepta
        # (ValidadorGastos.authenticate_client): DOT pide uno a un confidencial, pero este cliente no lo tiene
        visible = "" if cliente.con_claves else secreto
        aplicacion = Application(
            name=cliente.nombre,
            client_type=Application.CLIENT_CONFIDENTIAL if cliente.tipo.confidencial else Application.CLIENT_PUBLIC,
            authorization_grant_type=GRANT[cliente.tipo],
            redirect_uris=" ".join(cliente.redirect_uris),
            # El ID token, firmado con la clave privada del servidor (RS256): cualquiera lo verifica con la pública
            # (JWKS). HS256 usaría el client secret como clave: imposible en un public client.
            algorithm=Application.RS256_ALGORITHM if cliente.tipo.con_redirect else Application.NO_ALGORITHM,
            client_secret=secreto,
            hash_client_secret=True,  # en la base de datos, solo su hash (como una contraseña)
            skip_authorization=False,  # siempre la pantalla de consentimiento
        )
        if cliente.client_id is not None:
            aplicacion.client_id = cliente.client_id
        # Las validaciones de django-oauth-toolkit, además de las del dominio. La unicidad, no: la decide la base de
        # datos al guardar (dos registros a la vez pasarían los dos un SELECT previo)
        aplicacion.full_clean(validate_unique=False)
        try:
            with transaction.atomic():  # savepoint: el mismo client_id registrado a la vez
                aplicacion.save()
        except IntegrityError as e:
            raise ClienteYaExisteException() from e
        ClienteOAuthModel.objects.create(
            aplicacion=aplicacion,
            tipo=TipoCliente(cliente.tipo).value,
            scopes=sorted(cliente.scopes),
            audiencias={a: sorted(s) for a, s in cliente.audiencias.items()},
            jwks=cliente.jwks,
            intercambios={a: sorted(s) for a, s in cliente.intercambios.items()},
        )
        return Credenciales(client_id=aplicacion.client_id, client_secret=visible or None)

    # ── Ejercicio 2 del 119 ──
    def jwks(self, client_id):
        cliente = ClienteOAuthModel.objects.select_for_update().filter(aplicacion__client_id=client_id).first()
        if cliente is None:  # (select_for_update: dos rotaciones a la vez, una detrás de otra)
            raise ClienteNoEncontradoException()
        return cliente.jwks

    def guardar_jwks(self, client_id, jwks):
        ClienteOAuthModel.objects.filter(aplicacion__client_id=client_id).update(jwks=jwks)

    # ── Módulo 123 ──
    def intercambios(self, client_id):
        cliente = ClienteOAuthModel.objects.select_for_update().filter(aplicacion__client_id=client_id).first()
        if cliente is None:
            raise ClienteNoEncontradoException()
        return TipoCliente(cliente.tipo), {a: frozenset(s) for a, s in (cliente.intercambios or {}).items()}

    def guardar_intercambios(self, client_id, intercambios):
        datos = {a: sorted(s) for a, s in intercambios.items()}
        ClienteOAuthModel.objects.filter(aplicacion__client_id=client_id).update(intercambios=datos)
