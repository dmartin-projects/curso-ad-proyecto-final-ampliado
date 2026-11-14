# finanzas/infrastructure/api/v1/views/cuenta_viewset.py — adapter de entrada HTTP (módulos 33-38, 87, 88 y 90)
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.response import Response

from core.infrastructure.api.views import consultas
from core.infrastructure.database.guardado import nombre_constraint
from finanzas.application.eliminar_cuenta_use_case.dtos.eliminar_cuenta_input_dto import EliminarCuentaInputDTO
from finanzas.application.listar_cuentas_use_case.dtos.listar_cuentas_input_dto import ListarCuentasInputDTO
from finanzas.application.obtener_cuenta_use_case.dtos.obtener_cuenta_input_dto import ObtenerCuentaInputDTO
from finanzas.infrastructure import container
from finanzas.infrastructure.api.v1.presenters.cuenta_presenter import presentar
from finanzas.infrastructure.api.v1.serializers.cuenta_serializer import CuentaSerializer
from finanzas.infrastructure.database.models.cuenta_model import Cuenta as CuentaModel
from hogares.infrastructure.api.base.del_hogar_viewset import DelHogarViewSet
from hogares.models import Membresia
from oauth.domain.enums.scope import Scope
from oauth.infrastructure.api.views.acepta_oauth import AceptaOAuth


# CRUD puro al escribir: sin reglas ni efectos, no hay use case de comando que escribir (módulo 87); crea y edita con
# el ORM… salvo el borrado, que tiene la primera regla del dominio y su use case (ejercicio 1). Leer (con el saldo),
# como cualquier otro recurso: use cases de consulta.
# (Un comentario y no un docstring: el docstring de una view es la descripción del endpoint en OpenAPI.)
class CuentaViewSet(AceptaOAuth, DelHogarViewSet):
    modelo = CuentaModel
    serializer_class = CuentaSerializer
    pagination_class = None
    roles_por_metodo = {
        "GET": Membresia.Rol.LECTOR,
        "POST": Membresia.Rol.ADMIN,
        "PUT": Membresia.Rol.ADMIN,
        "PATCH": Membresia.Rol.ADMIN,
        "DELETE": Membresia.Rol.ADMIN,
    }
    scopes_por_accion = {"list": Scope.GASTOS_LEER}  # módulo 90: una aplicación ve las cuentas (para apuntar en ellas)

    def _leer(self, cuenta_id: int):
        leida = container.obtener_cuenta().ejecutar(ObtenerCuentaInputDTO(self.hogar.pk, self.actor, cuenta_id))
        if leida is None:
            raise consultas.no_encontrado(CuentaModel)
        return presentar(leida)

    def list(self, request, *args, **kwargs):
        entrada = ListarCuentasInputDTO(self.hogar.pk, self.actor, consultas.orden(self, request, CuentaModel))
        cuentas = container.listar_cuentas().ejecutar(entrada)
        return Response(self.get_serializer([presentar(c) for c in cuentas], many=True).data)

    def retrieve(self, request, *args, **kwargs):
        return Response(self.get_serializer(self._leer(consultas.id_de_la_url(self))).data)

    def _guardar(self, serializer, **extra):
        # validate_nombre mira antes, pero dos POST iguales a la vez pasan los dos esa comprobación: el segundo choca
        # con la UniqueConstraint. El mismo error de campo que da validate_nombre, no un 500. En un savepoint: la
        # transacción de la petición sigue viva
        try:
            with transaction.atomic():
                serializer.save(**extra)
        except IntegrityError as e:
            if nombre_constraint(e) == "cuenta_nombre_unico_por_hogar":
                raise serializers.ValidationError({"nombre": ["Ya hay una cuenta con ese nombre."]}) from e
            raise

    def perform_create(self, serializer):
        self._guardar(serializer, hogar=self.hogar)

    def perform_update(self, serializer):
        self._guardar(serializer)
        serializer.instance = self._leer(serializer.instance.pk)  # la response, con su saldo

    def perform_destroy(self, instance):  # ejercicio 1: la regla del borrado, en un use case
        container.eliminar_cuenta().ejecutar(EliminarCuentaInputDTO(self.hogar.pk, self.actor, instance.pk))
